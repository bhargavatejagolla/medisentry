from __future__ import annotations

import hashlib
import pickle
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.medications.intelligence.features import FEATURE_VERSION
from app.medications.intelligence.trainer import DEFAULT_ARTIFACT_DIR

ModelLifecycleState = Literal[
    "draft",
    "trained",
    "evaluated",
    "pending_approval",
    "approved",
    "deployed",
    "deprecated",
    "rejected",
]


class ModelRegistryEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_id: str
    version: str
    algorithm: str
    dataset_version: str
    feature_version: str
    catalogue_version: str | None = None
    training_code_revision: str
    calibration_method: str
    artifact_filename: str
    artifact_sha256: str
    evaluation_metrics: dict[str, Any] = Field(default_factory=dict)
    status: ModelLifecycleState = "trained"
    approver_id: str | None = None
    approved_at: str | None = None
    rollback_target: str | None = None
    limitations: list[str] = Field(default_factory=list)


def compute_file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ModelGovernanceRegistry:
    """Controlled model lifecycle registry with SHA-256 integrity, approval gates, and rollback."""

    def __init__(self, *, allowed_dir: Path = DEFAULT_ARTIFACT_DIR) -> None:
        self._allowed_dir = allowed_dir.resolve()
        self._models: dict[str, ModelRegistryEntry] = {}
        self._deployed_key: str | None = None
        self._drift_counters: dict[str, int] = {"accepted": 0, "rejected": 0, "abstained": 0, "fallback": 0}

    def _safe_artifact_path(self, filename: str) -> Path:
        if "/" in filename or "\\" in filename or ".." in filename:
            raise ValueError("Arbitrary artifact paths are forbidden; provide a bare filename inside the controlled directory.")
        candidate = (self._allowed_dir / filename).resolve()
        if candidate.parent != self._allowed_dir:
            raise ValueError("Artifact path escaped controlled directory.")
        return candidate

    def register_trained_model(
        self,
        *,
        model_id: str,
        version: str,
        algorithm: str,
        dataset_version: str,
        feature_version: str,
        training_code_revision: str,
        calibration_method: str,
        artifact_filename: str,
        catalogue_version: str | None = None,
        limitations: list[str] | None = None,
    ) -> ModelRegistryEntry:
        artifact_path = self._safe_artifact_path(artifact_filename)
        if not artifact_path.exists():
            raise FileNotFoundError(f"Artifact not found: {artifact_filename}")
        sha = compute_file_sha256(artifact_path)
        key = f"{model_id}:{version}"
        entry = ModelRegistryEntry(
            model_id=model_id,
            version=version,
            algorithm=algorithm,
            dataset_version=dataset_version,
            feature_version=feature_version,
            catalogue_version=catalogue_version,
            training_code_revision=training_code_revision,
            calibration_method=calibration_method,
            artifact_filename=artifact_filename,
            artifact_sha256=sha,
            status="trained",
            limitations=list(limitations or []),
        )
        self._models[key] = entry
        return entry

    def record_evaluation(
        self,
        model_id: str,
        version: str,
        *,
        metrics: dict[str, Any],
        passed_red_team: bool,
    ) -> ModelRegistryEntry:
        key = f"{model_id}:{version}"
        if key not in self._models:
            raise KeyError(f"Unknown model: {key}")
        new_status: ModelLifecycleState = "evaluated" if passed_red_team else "rejected"
        updated = self._models[key].model_copy(update={"evaluation_metrics": metrics, "status": new_status})
        self._models[key] = updated
        return updated

    def submit_for_approval(self, model_id: str, version: str) -> ModelRegistryEntry:
        key = f"{model_id}:{version}"
        entry = self._models[key]
        if entry.status != "evaluated":
            raise ValueError(f"Model must be in 'evaluated' state before approval submission (current: {entry.status})")
        updated = entry.model_copy(update={"status": "pending_approval"})
        self._models[key] = updated
        return updated

    def approve_model(self, model_id: str, version: str, *, approver_id: str) -> ModelRegistryEntry:
        key = f"{model_id}:{version}"
        entry = self._models[key]
        if entry.status not in ("evaluated", "pending_approval"):
            raise ValueError(f"Model cannot be approved from state '{entry.status}'")
        updated = entry.model_copy(
            update={
                "status": "approved",
                "approver_id": approver_id,
                "approved_at": datetime.now(UTC).isoformat(),
            }
        )
        self._models[key] = updated
        return updated

    def verify_artifact_integrity(self, model_id: str, version: str) -> bool:
        key = f"{model_id}:{version}"
        entry = self._models[key]
        artifact_path = self._safe_artifact_path(entry.artifact_filename)
        if not artifact_path.exists():
            return False
        if compute_file_sha256(artifact_path) != entry.artifact_sha256:
            return False
        try:
            with artifact_path.open("rb") as f:
                bundle = pickle.load(f)
        except Exception:
            return False
        if not isinstance(bundle, dict) or bundle.get("feature_version") != FEATURE_VERSION:
            return False
        return True

    def deploy_model(self, model_id: str, version: str) -> ModelRegistryEntry:
        key = f"{model_id}:{version}"
        entry = self._models[key]
        if entry.status != "approved":
            raise ValueError(f"Only explicitly approved models may be deployed (current: {entry.status})")
        if not self.verify_artifact_integrity(model_id, version):
            raise ValueError("Artifact integrity or feature_version check failed; deployment blocked.")

        prev_key = self._deployed_key
        if prev_key and prev_key in self._models and prev_key != key:
            self._models[prev_key] = self._models[prev_key].model_copy(update={"status": "deprecated"})
        updated = entry.model_copy(update={"status": "deployed", "rollback_target": prev_key})
        self._models[key] = updated
        self._deployed_key = key
        return updated

    def rollback_deployed_model(self) -> ModelRegistryEntry:
        if not self._deployed_key or self._deployed_key not in self._models:
            raise ValueError("No deployed model to roll back.")
        curr = self._models[self._deployed_key]
        target_key = curr.rollback_target
        if not target_key or target_key not in self._models:
            raise ValueError("No rollback_target recorded for the current deployed model.")
        self._models[self._deployed_key] = curr.model_copy(update={"status": "deprecated"})
        restored = self._models[target_key].model_copy(update={"status": "deployed"})
        self._models[target_key] = restored
        self._deployed_key = target_key
        return restored

    def record_monitoring_event(self, kind: Literal["accepted", "rejected", "abstained", "fallback"]) -> None:
        self._drift_counters[kind] = self._drift_counters.get(kind, 0) + 1

    def get_monitoring_summary(self) -> dict[str, Any]:
        return {
            "deployed_model": self._deployed_key,
            "counters": dict(self._drift_counters),
            "total_models_registered": len(self._models),
        }
