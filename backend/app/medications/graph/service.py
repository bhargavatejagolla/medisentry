from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    MedicationConceptIngredientRow,
    MedicationConceptRow,
    MedicationIngredientRow,
    MedicationProductRow,
)
from app.medications.shared_contracts import GraphEdgeSummary

from .schemas import GraphEdge, GraphNode, GraphSnapshot


def validate_graph_edge(edge: GraphEdge, nodes: dict[str, GraphNode], *, today_iso: str | None = None) -> str | None:
    """Validate provenance, node existence, approval status, and effective dates. Returns error or None."""
    check_date = today_iso or datetime.now(UTC).date().isoformat()
    if edge.source_node_id not in nodes or edge.target_node_id not in nodes:
        return "missing_endpoint_node"
    if edge.source_node_id == edge.target_node_id:
        return "circular_self_edge"
    if not edge.source_id.strip() or not edge.source_location.strip():
        return "missing_provenance"
    if edge.review_status != "approved":
        return f"unapproved_status:{edge.review_status}"
    if edge.effective_until < check_date:
        return "expired_evidence"
    return None


class MedicationKnowledgeGraphStore:
    """In-memory versioned graph projection built on demand from PostgreSQL catalogue tables.

    Note: Snapshots are held in process memory (not persisted to dedicated PostgreSQL graph tables).
    """

    def __init__(self) -> None:
        self._snapshots: dict[str, GraphSnapshot] = {}
        self._history: list[str] = []
        self._active_version: str | None = None

    @property
    def active_version(self) -> str | None:
        return self._active_version

    def get_active_snapshot(self) -> GraphSnapshot | None:
        if self._active_version is None:
            return None
        return self._snapshots.get(self._active_version)

    def publish_snapshot(
        self,
        *,
        graph_version: str,
        nodes: dict[str, GraphNode],
        candidate_edges: list[GraphEdge],
        catalogue_version_id: str | None = None,
        today_iso: str | None = None,
    ) -> GraphSnapshot:
        valid_edges: list[GraphEdge] = []
        rejected: list[dict[str, str]] = []
        for edge in candidate_edges:
            err = validate_graph_edge(edge, nodes, today_iso=today_iso)
            if err is not None:
                rejected.append({"relationship_id": edge.relationship_id, "reason": err})
            else:
                valid_edges.append(edge)

        snap = GraphSnapshot(
            graph_version=graph_version,
            catalogue_version_id=catalogue_version_id,
            created_at=datetime.now(UTC).isoformat(),
            status="published",
            nodes=nodes,
            edges=valid_edges,
            rejected_edges=rejected,
        )
        self._snapshots[graph_version] = snap
        self._history.append(graph_version)
        self._active_version = graph_version
        return snap

    def rollback_to(self, target_version: str) -> GraphSnapshot:
        if target_version not in self._snapshots:
            raise KeyError(f"Graph version not found: {target_version}")
        if self._active_version and self._active_version in self._snapshots:
            prev = self._snapshots[self._active_version]
            self._snapshots[self._active_version] = prev.model_copy(update={"status": "rolled_back"})
        target = self._snapshots[target_version].model_copy(update={"status": "published"})
        self._snapshots[target_version] = target
        self._active_version = target_version
        return target

    def build_from_catalogue(
        self,
        db: Session,
        *,
        graph_version: str = "kg-9.4.0",
        catalogue_version_id: str | None = None,
    ) -> GraphSnapshot:
        """Project approved PostgreSQL catalogue concepts, ingredients, and products into a versioned graph."""
        nodes: dict[str, GraphNode] = {}
        edges: list[GraphEdge] = []

        ingredients = list(db.scalars(select(MedicationIngredientRow).where(MedicationIngredientRow.is_active.is_(True))).all())
        for ing in ingredients:
            nid = f"ing:{ing.id}"
            nodes[nid] = GraphNode(
                node_id=nid,
                node_type="ingredient",
                label=ing.canonical_name,
                canonical_key=(ing.normalized_name or ing.canonical_name).lower(),
            )
            if ing.drug_class:
                cid = f"cls:{ing.drug_class.lower()}"
                if cid not in nodes:
                    nodes[cid] = GraphNode(
                        node_id=cid,
                        node_type="therapeutic_class",
                        label=ing.drug_class,
                        canonical_key=ing.drug_class.lower(),
                    )
                edges.append(
                    GraphEdge(
                        relationship_id=str(uuid4()),
                        edge_type="BELONGS_TO_CLASS",
                        source_node_id=nid,
                        target_node_id=cid,
                        source_id="catalogue:medication_ingredients",
                        source_name="MediSentry Medication Catalogue",
                        source_location=f"medication_ingredients/{ing.id}",
                        source_version=graph_version,
                        publication_date=ing.created_at.date().isoformat() if ing.created_at else None,
                        review_date=None,
                        evidence_type="catalogue_classification",
                        limitations="Shared therapeutic class is not proof of clinical drug interaction.",
                    )
                )

        concepts = list(db.scalars(select(MedicationConceptRow).where(MedicationConceptRow.is_active.is_(True))).all())
        for c in concepts:
            cnid = f"con:{c.id}"
            nodes[cnid] = GraphNode(
                node_id=cnid,
                node_type="clinical_drug",
                label=c.concept_name,
                canonical_key=(c.normalized_name or c.concept_name).lower(),
            )
            if c.dosage_form:
                df_id = f"df:{c.dosage_form.lower()}"
                if df_id not in nodes:
                    nodes[df_id] = GraphNode(node_id=df_id, node_type="dosage_form", label=c.dosage_form, canonical_key=c.dosage_form.lower())
                edges.append(
                    GraphEdge(
                        relationship_id=str(uuid4()),
                        edge_type="HAS_DOSAGE_FORM",
                        source_node_id=cnid,
                        target_node_id=df_id,
                        source_id="catalogue:medication_concepts",
                        source_name="MediSentry Medication Catalogue",
                        source_location=f"medication_concepts/{c.id}",
                        source_version=graph_version,
                        publication_date=c.created_at.date().isoformat() if c.created_at else None,
                        review_date=None,
                        evidence_type="catalogue_attribute",
                    )
                )

        links = list(db.scalars(select(MedicationConceptIngredientRow)).all())
        for lk in links:
            cnid = f"con:{lk.concept_id}"
            inid = f"ing:{lk.ingredient_id}"
            if cnid in nodes and inid in nodes:
                edges.append(
                    GraphEdge(
                        relationship_id=str(uuid4()),
                        edge_type="HAS_INGREDIENT",
                        source_node_id=cnid,
                        target_node_id=inid,
                        source_id="catalogue:medication_concept_ingredients",
                        source_name="MediSentry Medication Catalogue",
                        source_location=f"medication_concept_ingredients/{lk.concept_id}/{lk.ingredient_id}",
                        source_version=graph_version,
                        publication_date=None,
                        review_date=None,
                        evidence_type="catalogue_composition",
                    )
                )

        products = list(db.scalars(select(MedicationProductRow)).all())
        for p in products:
            pnid = f"prod:{p.id}"
            nodes[pnid] = GraphNode(
                node_id=pnid,
                node_type="product",
                label=p.product_name,
                canonical_key=(p.normalized_product_name or p.product_name).lower(),
            )
            if p.concept_id and f"con:{p.concept_id}" in nodes:
                edges.append(
                    GraphEdge(
                        relationship_id=str(uuid4()),
                        edge_type="REPRESENTS",
                        source_node_id=pnid,
                        target_node_id=f"con:{p.concept_id}",
                        source_id="catalogue:medication_products",
                        source_name="MediSentry Medication Catalogue",
                        source_location=f"medication_products/{p.id}",
                        source_version=graph_version,
                        publication_date=p.created_at.date().isoformat() if p.created_at else None,
                        review_date=None,
                        evidence_type="catalogue_product_mapping",
                    )
                )

        return self.publish_snapshot(
            graph_version=graph_version,
            nodes=nodes,
            candidate_edges=edges,
            catalogue_version_id=catalogue_version_id,
        )

    def query_by_term(self, query: str) -> list[GraphEdgeSummary]:
        snap = self.get_active_snapshot()
        if snap is None:
            return []
        q = query.strip().lower()
        if not q:
            return []
        matching_nodes = {
            nid for nid, node in snap.nodes.items() if q in node.canonical_key or q in node.label.lower()
        }
        out: list[GraphEdgeSummary] = []
        for edge in snap.edges:
            if edge.source_node_id in matching_nodes or edge.target_node_id in matching_nodes:
                target_node = snap.nodes.get(edge.target_node_id)
                out.append(
                    GraphEdgeSummary(
                        relationship_id=edge.relationship_id,
                        edge_type=edge.edge_type,
                        source_node_id=edge.source_node_id,
                        target_node_id=edge.target_node_id,
                        target_label=target_node.label if target_node else edge.target_node_id,
                        source_name=edge.source_name,
                        source_location=edge.source_location,
                        source_version=edge.source_version,
                        review_status=edge.review_status,
                        evidence_type=edge.evidence_type,
                        limitations=edge.limitations,
                    )
                )
        return out
