from __future__ import annotations

import hashlib
import hmac
import json
import pickle
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models.phase9 import ModelGovernanceAuditRow, ModelRegistryRow
from app.medications.intelligence.features import FEATURE_VERSION
from app.medications.intelligence.ranker import ActiveDeployedModel, set_active_deployed_model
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
    artifact_signature: str = ""
    evaluation_metrics: dict[str, Any] = Field(default_factory=dict)
    status: ModelLifecycleState = "trained"
    approver_id: str | None = None
    approved_at: str | None = None
    rollback_target: str | None = None
    limitations: list[str] = Field(default_factory=list)


def compute_file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compute_file_hmac_sha256(path: Path, signing_key: bytes) -> str:
    return hmac.new(signing_key, path.read_bytes(), hashlib.sha256).hexdigest()


def _resolve_signing_key(explicit_secret: str | None) -> bytes:
    if explicit_secret:
        return explicit_secret.encode("utf-8")
    settings = get_settings()
    if settings.model_signing_secret:
        return settings.model_signing_secret.encode("utf-8")
    if settings.supabase_secret_key:
        return hashlib.sha256(f"medisentry-model-hmac:{settings.supabase_secret_key}".encode("utf-8")).digest()
    if settings.app_env in ("local", "test"):
        return b"medisentry-local-dev-model-signing-key"
    raise RuntimeError("MODEL_SIGNING_SECRET must be configured outside local/test environments.")


class ModelGovernanceRegistry:
    """Controlled model lifecycle registry with HMAC-SHA256 integrity, DB persistence, approval gates, and rollback."""

    def __init__(
        self,
        *,
        allowed_dir: Path = DEFAULT_ARTIFACT_DIR,
        db: Session | None = None,
        signing_secret: str | None = None,
    ) -> None:
        self._allowed_dir = allowed_dir.resolve()
        self._db = db
        self._signing_key = _resolve_signing_key(signing_secret)
        self._models: dict[str, ModelRegistryEntry] = {}
        self._deployed_key: str | None = None
        self._drift_counters: dict[str, int] = {"accepted": 0, "rejected": 0, "abstained": 0, "fallback": 0}
        if self._db is not None:
            self._load_from_db()

    def _row_to_entry(self, row: ModelRegistryRow) -> ModelRegistryEntry:
        return ModelRegistryEntry(
            model_id=row.model_id,
            version=row.version,
            algorithm=row.algorithm,
            dataset_version=row.dataset_version,
            feature_version=row.feature_version,
            catalogue_version=row.catalogue_version,
            training_code_revision=row.training_code_revision,
            calibration_method=row.calibration_method,
            artifact_filename=row.artifact_filename,
            artifact_sha256=row.artifact_sha256,
            artifact_signature=row.artifact_signature,
            evaluation_metrics=json.loads(row.evaluation_metrics_json or "{}"),
            status=row.status,  # type: ignore[arg-type]
            approver_id=row.approver_id,
            approved_at=row.approved_at,
            rollback_target=row.rollback_target,
            limitations=json.loads(row.limitations_json or "[]"),
        )

    def _load_from_db(self) -> None:
        assert self._db is not None
        rows = self._db.execute(select(ModelRegistryRow)).scalars().all()
        for row in rows:
            key = f"{row.model_id}:{row.version}"
            entry = self._row_to_entry(row)
            self._models[key] = entry
            if entry.status == "deployed":
                self._deployed_key = key

    def _get_db_row(self, model_id: str, version: str) -> ModelRegistryRow | None:
        if self._db is None:
            return None
        return self._db.execute(
            select(ModelRegistryRow).where(
                ModelRegistryRow.model_id == model_id,
                ModelRegistryRow.version == version,
            )
        ).scalar_one_or_none()

    def _append_audit(self, model_row_id: str, actor_id: str, action: str, reason: str) -> None:
        if self._db is None:
            return
        self._db.add(
            ModelGovernanceAuditRow(
                model_row_id=model_row_id,
                actor_id=actor_id,
                action=action,
                reason=reason,
            )
        )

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
        expected_signature: str | None = None,
        actor_id: str = "system",
    ) -> ModelRegistryEntry:
        key = f"{model_id}:{version}"
        if key in self._models or self._get_db_row(model_id, version) is not None:
            raise ValueError(f"Model version '{key}' is immutable and already registered.")
        artifact_path = self._safe_artifact_path(artifact_filename)
        if not artifact_path.exists():
            raise FileNotFoundError(f"Artifact not found: {artifact_filename}")
        sha = compute_file_sha256(artifact_path)
        sig = compute_file_hmac_sha256(artifact_path, self._signing_key)
        if expected_signature is not None and not hmac.compare_digest(sig, expected_signature):
            raise ValueError("Artifact HMAC-SHA256 signature verification failed during registration.")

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
            artifact_signature=sig,
            status="trained",
            limitations=list(limitations or []),
        )
        if self._db is not None:
            row = ModelRegistryRow(
                model_id=entry.model_id,
                version=entry.version,
                algorithm=entry.algorithm,
                dataset_version=entry.dataset_version,
                feature_version=entry.feature_version,
                catalogue_version=entry.catalogue_version,
                training_code_revision=entry.training_code_revision,
                calibration_method=entry.calibration_method,
                artifact_filename=entry.artifact_filename,
                artifact_sha256=entry.artifact_sha256,
                artifact_signature=entry.artifact_signature,
                evaluation_metrics_json="{}",
                status="trained",
                limitations_json=json.dumps(entry.limitations),
            )
            self._db.add(row)
            self._db.flush()
            self._append_audit(row.id, actor_id, "register", f"Registered trained model {key} (sha256={sha[:12]}...).")
            self._db.flush()

        self._models[key] = entry
        return entry

    def record_evaluation(
        self,
        model_id: str,
        version: str,
        *,
        metrics: dict[str, Any],
        passed_red_team: bool,
        actor_id: str = "system",
    ) -> ModelRegistryEntry:
        key = f"{model_id}:{version}"
        if key not in self._models:
            raise KeyError(f"Unknown model: {key}")
        new_status: ModelLifecycleState = "evaluated" if passed_red_team else "rejected"
        updated = self._models[key].model_copy(update={"evaluation_metrics": metrics, "status": new_status})
        if self._db is not None:
            row = self._get_db_row(model_id, version)
            if row is not None:
                row.evaluation_metrics_json = json.dumps(metrics)
                row.status = new_status
                self._append_audit(
                    row.id,
                    actor_id,
                    "evaluate",
                    f"Evaluation recorded: passed_red_team={passed_red_team}, status={new_status}.",
                )
                self._db.flush()
        self._models[key] = updated
        return updated

    def submit_for_approval(self, model_id: str, version: str, *, actor_id: str = "system") -> ModelRegistryEntry:
        key = f"{model_id}:{version}"
        entry = self._models[key]
        if entry.status != "evaluated":
            raise ValueError(f"Model must be in 'evaluated' state before approval submission (current: {entry.status})")
        updated = entry.model_copy(update={"status": "pending_approval"})
        if self._db is not None:
            row = self._get_db_row(model_id, version)
            if row is not None:
                row.status = "pending_approval"
                self._append_audit(row.id, actor_id, "submit_approval", f"Submitted {key} for approval.")
                self._db.flush()
        self._models[key] = updated
        return updated

    def approve_model(self, model_id: str, version: str, *, approver_id: str) -> ModelRegistryEntry:
        if not approver_id or not approver_id.strip():
            raise ValueError("approver_id is required.")
        key = f"{model_id}:{version}"
        entry = self._models[key]
        if entry.status not in ("evaluated", "pending_approval"):
            raise ValueError(f"Model cannot be approved from state '{entry.status}'")
        approved_at = datetime.now(UTC).isoformat()
        updated = entry.model_copy(
            update={
                "status": "approved",
                "approver_id": approver_id,
                "approved_at": approved_at,
            }
        )
        if self._db is not None:
            row = self._get_db_row(model_id, version)
            if row is not None:
                row.status = "approved"
                row.approver_id = approver_id
                row.approved_at = approved_at
                self._append_audit(row.id, approver_id, "approve", f"Approved {key} for deployment.")
                self._db.flush()
        self._models[key] = updated
        return updated

    def verify_artifact_integrity(self, model_id: str, version: str) -> bool:
        key = f"{model_id}:{version}"
        entry = self._models[key]
        artifact_path = self._safe_artifact_path(entry.artifact_filename)
        if not artifact_path.exists():
            return False
        raw = artifact_path.read_bytes()
        if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), entry.artifact_sha256):
            return False
        expected_sig = entry.artifact_signature
        if not expected_sig:
            return False
        actual_sig = hmac.new(self._signing_key, raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(actual_sig, expected_sig):
            return False
        try:
            bundle = pickle.loads(raw)
        except Exception:
            return False
        if not isinstance(bundle, dict) or bundle.get("feature_version") != FEATURE_VERSION:
            return False
        return True

    def _activate_for_inference(self, entry: ModelRegistryEntry) -> None:
        artifact_path = self._safe_artifact_path(entry.artifact_filename)
        set_active_deployed_model(
            ActiveDeployedModel(
                model_id=entry.model_id,
                version=entry.version,
                artifact_path=artifact_path,
                expected_sha256=entry.artifact_sha256,
                expected_signature=entry.artifact_signature,
                signing_key=self._signing_key,
            )
        )

    def deploy_model(self, model_id: str, version: str, *, actor_id: str = "system") -> ModelRegistryEntry:
        key = f"{model_id}:{version}"
        entry = self._models[key]
        if entry.status != "approved":
            raise ValueError(f"Only explicitly approved models may be deployed (current: {entry.status})")
        if not self.verify_artifact_integrity(model_id, version):
            raise ValueError("Artifact integrity, HMAC signature, or feature_version check failed; deployment blocked.")

        prev_key = self._deployed_key
        if prev_key and prev_key in self._models and prev_key != key:
            self._models[prev_key] = self._models[prev_key].model_copy(update={"status": "deprecated"})
            if self._db is not None:
                prev_id, prev_ver = prev_key.split(":", 1)
                prev_row = self._get_db_row(prev_id, prev_ver)
                if prev_row is not None:
                    prev_row.status = "deprecated"
        updated = entry.model_copy(update={"status": "deployed", "rollback_target": prev_key})
        if self._db is not None:
            row = self._get_db_row(model_id, version)
            if row is not None:
                row.status = "deployed"
                row.rollback_target = prev_key
                self._append_audit(row.id, actor_id, "deploy", f"Deployed {key} (rollback_target={prev_key}).")
                self._db.flush()
        self._models[key] = updated
        self._deployed_key = key
        self._activate_for_inference(updated)
        return updated

    def rollback_deployed_model(self, *, actor_id: str = "system") -> ModelRegistryEntry:
        if not self._deployed_key or self._deployed_key not in self._models:
            raise ValueError("No deployed model to roll back.")
        curr = self._models[self._deployed_key]
        target_key = curr.rollback_target
        if not target_key or target_key not in self._models:
            raise ValueError("No rollback_target recorded for the current deployed model.")
        target_id, target_ver = target_key.split(":", 1)
        if not self.verify_artifact_integrity(target_id, target_ver):
            raise ValueError("Rollback target artifact failed integrity/HMAC verification.")

        self._models[self._deployed_key] = curr.model_copy(update={"status": "deprecated"})
        restored = self._models[target_key].model_copy(update={"status": "deployed"})
        if self._db is not None:
            curr_row = self._get_db_row(curr.model_id, curr.version)
            if curr_row is not None:
                curr_row.status = "deprecated"
            target_row = self._get_db_row(target_id, target_ver)
            if target_row is not None:
                target_row.status = "deployed"
                self._append_audit(target_row.id, actor_id, "rollback", f"Rolled back from {self._deployed_key} to {target_key}.")
                self._db.flush()
        self._models[target_key] = restored
        self._deployed_key = target_key
        self._activate_for_inference(restored)
        return restored

    def resolve_active_deployed_model(self) -> ActiveDeployedModel | None:
        """Resolve the currently deployed model from PostgreSQL/DB (authoritative across workers/restarts)."""
        if self._db is not None:
            row = self._db.execute(
                select(ModelRegistryRow).where(ModelRegistryRow.status == "deployed")
            ).scalar_one_or_none()
            if row is None:
                return None
            entry = self._row_to_entry(row)
            self._models[f"{entry.model_id}:{entry.version}"] = entry
        elif self._deployed_key and self._deployed_key in self._models:
            entry = self._models[self._deployed_key]
        else:
            return None

        if not self.verify_artifact_integrity(entry.model_id, entry.version):
            return None
        return ActiveDeployedModel(
            model_id=entry.model_id,
            version=entry.version,
            artifact_path=self._safe_artifact_path(entry.artifact_filename),
            expected_sha256=entry.artifact_sha256,
            expected_signature=entry.artifact_signature,
            signing_key=self._signing_key,
        )

    def list_models(self) -> list[ModelRegistryEntry]:
        return list(self._models.values())

    def get_model(self, model_id: str, version: str) -> ModelRegistryEntry | None:
        return self._models.get(f"{model_id}:{version}")

    def get_audit_history(self, model_id: str, version: str) -> list[dict[str, str]]:
        if self._db is None:
            return []
        row = self._get_db_row(model_id, version)
        if row is None:
            return []
        audits = (
            self._db.execute(
                select(ModelGovernanceAuditRow)
                .where(ModelGovernanceAuditRow.model_row_id == row.id)
                .order_by(ModelGovernanceAuditRow.created_at.asc())
            )
            .scalars()
            .all()
        )
        return [
            {
                "actor_id": a.actor_id,
                "action": a.action,
                "reason": a.reason,
                "created_at": a.created_at.isoformat() if a.created_at else "",
            }
            for a in audits
        ]

    def record_monitoring_event(self, kind: Literal["accepted", "rejected", "abstained", "fallback"]) -> None:
        self._drift_counters[kind] = self._drift_counters.get(kind, 0) + 1

    def get_monitoring_summary(self) -> dict[str, Any]:
        return {
            "deployed_model": self._deployed_key,
            "counters": dict(self._drift_counters),
            "total_models_registered": len(self._models),
        }
