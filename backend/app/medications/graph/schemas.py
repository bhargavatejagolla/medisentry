from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

GraphNodeType = Literal[
    "brand",
    "product",
    "clinical_drug",
    "ingredient",
    "ingredient_combination",
    "strength",
    "dosage_form",
    "route",
    "release_characteristic",
    "manufacturer",
    "therapeutic_class",
    "disease",
    "allergy",
    "interaction_evidence",
    "contraindication_evidence",
    "reference",
    "clinical_criterion",
]

GraphEdgeType = Literal[
    "MARKETED_AS",
    "REPRESENTS",
    "HAS_INGREDIENT",
    "HAS_STRENGTH",
    "HAS_DOSAGE_FORM",
    "HAS_ROUTE",
    "HAS_RELEASE_CHARACTERISTIC",
    "BELONGS_TO_CLASS",
    "SUPPORTED_BY",
    "CONTRADICTED_BY",
    "APPLIES_TO",
    "SUPERSEDES",
    "REVIEWED_AGAINST",
    "INTERACTION_EVIDENCE_FOR",
    "CONTRAINDICATION_EVIDENCE_FOR",
]


class GraphNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_id: str
    node_type: GraphNodeType
    label: str
    canonical_key: str
    attributes: dict[str, str] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    relationship_id: str
    edge_type: GraphEdgeType
    source_node_id: str
    target_node_id: str
    source_id: str
    source_name: str
    source_location: str
    source_version: str
    publication_date: str | None = None
    review_date: str | None = None
    jurisdiction: str = "India"
    evidence_type: str
    applicability: str = "general"
    review_status: Literal["approved", "draft", "expired"] = "approved"
    effective_from: str = "2026-01-01"
    effective_until: str = "2028-12-31"
    limitations: str = "Graph relationship does not independently establish clinical safety or risk."


class GraphSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    graph_version: str
    catalogue_version_id: str | None = None
    created_at: str
    status: Literal["draft", "published", "rolled_back"] = "published"
    nodes: dict[str, GraphNode] = Field(default_factory=dict)
    edges: list[GraphEdge] = Field(default_factory=list)
    rejected_edges: list[dict[str, str]] = Field(default_factory=list)
