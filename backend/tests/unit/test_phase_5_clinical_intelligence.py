from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser
from app.clinical.contracts import ExpandedMedication
from app.clinical.evidence import (
    ClinicalEvidenceError,
    approve_evidence_record,
    seed_default_clinical_evidence_and_interactions,
)
from app.clinical.interactions import evaluate_ingredient_interactions, expand_patient_medications
from app.db.base import Base
from app.db.models.identity import (
    OrganizationMembershipRow,
    OrganizationRow,
    PermissionRow,
    ProfileRow,
    RolePermissionRow,
    RoleRow,
)
from app.db.models.medication import (
    MedicationCatalogueVersionRow,
    MedicationConceptIngredientRow,
    MedicationConceptRow,
    MedicationIngredientRow,
    MedicationProductRow,
    PatientMedicationRow,
    ProductIngredientStrengthRow,
)
from app.db.models.patient import PatientRow
from app.db.models.safety import (
    AssessmentMedicationSnapshotRow,
    ClinicalEvidenceRegistryRow,
    ClinicalRuleEvidenceRow,
    ClinicalRuleRow,
    ClinicalSourceRow,
    DrugInteractionRuleRow,
)
from app.db.session import get_db
from app.main import app
from app.services.assessment_service import get_assessment, run_and_persist_assessment


def _mem_session_factory() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def test_governed_evidence_lifecycle_blocks_draft_until_approved() -> None:
    factory = _mem_session_factory()
    db = factory()
    try:
        org = OrganizationRow(slug="clinic-gov", name="Clinic Gov")
        reviewer = ProfileRow(display_name="Dr. Review", status="active")
        db.add_all([org, reviewer])
        db.flush()

        seed_default_clinical_evidence_and_interactions(db)
        db.flush()

        src = ClinicalSourceRow(
            source_code="LOCAL-GUIDELINE",
            organization="Hospital P&T",
            source_name="Local Formulary Note",
            source_type="guideline",
            publication_version="2026.1",
            permitted_use="Internal clinical decision support.",
            review_status="approved",
        )
        db.add(src)
        db.flush()

        draft_ev = ClinicalEvidenceRegistryRow(
            evidence_code="EV-DRAFT-TEST",
            source_id=src.id,
            locator="Section 4.2",
            summary_text="Draft interaction note for atorvastatin + clarithromycin.",
            evidence_quality="moderate",
            applicable_concepts_json='["atorvastatin", "clarithromycin"]',
            limitations="Pending committee sign-off.",
            review_status="draft",
        )
        db.add(draft_ev)
        db.flush()

        rule = ClinicalRuleRow(
            rule_code="DDI-ATOR-CLAR-DRAFT",
            version="1.0.0",
            rule_type="interaction",
            title="Atorvastatin + Clarithromycin",
            description="Increased myopathy / rhabdomyolysis risk.",
            severity="high",
            clinical_significance="major",
            suggested_action="Suspend atorvastatin or use azithromycin.",
            status="approved",
        )
        db.add(rule)
        db.flush()

        db.add(ClinicalRuleEvidenceRow(rule_id=rule.id, evidence_id=draft_ev.id))
        db.add(
            DrugInteractionRuleRow(
                rule_id=rule.id,
                ingredient_a_key="atorvastatin",
                ingredient_b_key="clarithromycin",
                severity="high",
                clinical_significance="major",
                mechanism="CYP3A4 inhibition increases atorvastatin exposure.",
                suggested_action="Suspend atorvastatin or use azithromycin.",
                limitations="Dose-dependent.",
                evidence_status="approved",
            )
        )
        db.flush()

        expanded = [
            ExpandedMedication(
                entry_index=0,
                patient_medication_id=None,
                original_name="Atorvastatin 20mg",
                status="active",
                concept_id=None,
                product_id=None,
                ingredients=("atorvastatin",),
                identity_confidence=1.0,
                is_unresolved=False,
                is_ambiguous=False,
                resolution_method="test",
            ),
            ExpandedMedication(
                entry_index=1,
                patient_medication_id=None,
                original_name="Clarithromycin 500mg",
                status="active",
                concept_id=None,
                product_id=None,
                ingredients=("clarithromycin",),
                identity_confidence=1.0,
                is_unresolved=False,
                is_ambiguous=False,
                resolution_method="test",
            ),
        ]

        # Draft evidence must NOT produce an authoritative finding
        before_findings = evaluate_ingredient_interactions(db, expanded)
        assert before_findings == []

        # Approving the evidence unlocks the approved rule
        approved = approve_evidence_record(
            db,
            str(draft_ev.id),
            reviewed_by=str(reviewer.id),
            organization_id=str(org.id),
        )
        assert approved.review_status == "approved"
        db.flush()

        after_findings = evaluate_ingredient_interactions(db, expanded)
        assert len(after_findings) == 1
        assert after_findings[0].rule_code == "DDI-ATOR-CLAR-DRAFT"
        assert [ev.evidence_id for ev in after_findings[0].evidence_records] == [str(draft_ev.id)]
    finally:
        db.close()


def test_combo_expansion_no_self_interaction_and_discontinued_skipped() -> None:
    factory = _mem_session_factory()
    db = factory()
    try:
        seed_default_clinical_evidence_and_interactions(db, auto_approve=True)
        src = db.scalar(select(ClinicalSourceRow).limit(1))
        assert src is not None

        ev = ClinicalEvidenceRegistryRow(
            evidence_code="EV-COMBO-CROSS",
            source_id=src.id,
            locator="Table 1",
            summary_text="Ingredient A + Ingredient C interaction.",
            evidence_quality="high",
            applicable_concepts_json='["amoxicillin", "warfarin"]',
            limitations="Observational INR elevation.",
            review_status="approved",
        )
        db.add(ev)
        db.flush()

        # Also add a rule between amoxicillin + clavulanic acid (same combo!) to verify no self-interaction
        self_rule = ClinicalRuleRow(
            rule_code="DDI-AMOX-CLAV-SELF",
            version="1.0.0",
            rule_type="interaction",
            title="Self combo guard test",
            description="Test",
            severity="low",
            clinical_significance="minor",
            suggested_action="Test",
            status="approved",
        )
        cross_rule = ClinicalRuleRow(
            rule_code="DDI-AMOX-WARF",
            version="1.0.0",
            rule_type="interaction",
            title="Amoxicillin + Warfarin",
            description="Elevated INR / bleeding risk.",
            severity="medium",
            clinical_significance="moderate",
            suggested_action="Monitor INR closely during antibiotic course.",
            status="approved",
        )
        db.add_all([self_rule, cross_rule])
        db.flush()
        db.add_all(
            [
                ClinicalRuleEvidenceRow(rule_id=self_rule.id, evidence_id=ev.id),
                ClinicalRuleEvidenceRow(rule_id=cross_rule.id, evidence_id=ev.id),
                DrugInteractionRuleRow(
                    rule_id=self_rule.id,
                    ingredient_a_key="amoxicillin",
                    ingredient_b_key="clavulanic acid",
                    severity="low",
                    clinical_significance="minor",
                    mechanism="Test",
                    suggested_action="Test",
                    limitations="Test",
                    evidence_status="approved",
                ),
                DrugInteractionRuleRow(
                    rule_id=cross_rule.id,
                    ingredient_a_key="amoxicillin",
                    ingredient_b_key="warfarin",
                    severity="medium",
                    clinical_significance="moderate",
                    mechanism="Gut flora alteration alters vitamin K synthesis.",
                    suggested_action="Monitor INR closely during antibiotic course.",
                    limitations="Variable magnitude.",
                    evidence_status="approved",
                ),
            ]
        )

        ver = MedicationCatalogueVersionRow(
            version_tag="v5-test", source_name="local", status="published", is_active=True
        )
        ing_amox = MedicationIngredientRow(canonical_name="Amoxicillin", normalized_name="amoxicillin")
        ing_clav = MedicationIngredientRow(canonical_name="Clavulanic Acid", normalized_name="clavulanic acid")
        ing_warf = MedicationIngredientRow(canonical_name="Warfarin", normalized_name="warfarin")
        db.add_all([ver, ing_amox, ing_clav, ing_warf])
        db.flush()

        combo_concept = MedicationConceptRow(
            catalogue_version_id=ver.id,
            concept_name="Amoxicillin + Clavulanic Acid",
            normalized_name="amoxicillin + clavulanic acid",
        )
        warf_concept = MedicationConceptRow(
            catalogue_version_id=ver.id,
            concept_name="Warfarin 5mg",
            normalized_name="warfarin 5mg",
        )
        db.add_all([combo_concept, warf_concept])
        db.flush()

        db.add_all(
            [
                MedicationConceptIngredientRow(concept_id=combo_concept.id, ingredient_id=ing_amox.id),
                MedicationConceptIngredientRow(concept_id=combo_concept.id, ingredient_id=ing_clav.id),
                MedicationConceptIngredientRow(concept_id=warf_concept.id, ingredient_id=ing_warf.id),
            ]
        )

        combo_product = MedicationProductRow(
            catalogue_version_id=ver.id,
            concept_id=combo_concept.id,
            product_name="Augmentin 625 Duo",
            normalized_product_name="augmentin 625 duo",
        )
        db.add(combo_product)
        db.flush()

        db.add_all(
            [
                ProductIngredientStrengthRow(
                    product_id=combo_product.id, ingredient_id=ing_amox.id, raw_strength_value=500, raw_strength_unit="mg"
                ),
                ProductIngredientStrengthRow(
                    product_id=combo_product.id, ingredient_id=ing_clav.id, raw_strength_value=125, raw_strength_unit="mg"
                ),
            ]
        )

        org = OrganizationRow(slug="clinic-combo", name="Clinic Combo")
        db.add(org)
        db.flush()
        patient = PatientRow(organization_id=org.id, display_name="Test Patient", age=66, egfr=58.0)
        db.add(patient)
        db.flush()

        med_combo = PatientMedicationRow(
            patient_id=patient.id,
            original_name="Augmentin 625 Duo",
            concept_id=combo_concept.id,
            resolved_med_id=str(combo_product.id),
            status="active",
        )
        med_warf = PatientMedicationRow(
            patient_id=patient.id,
            original_name="Warfarin 5mg",
            concept_id=warf_concept.id,
            status="active",
        )
        med_stopped = PatientMedicationRow(
            patient_id=patient.id,
            original_name="Ibuprofen 400mg",
            status="discontinued",
        )
        db.add_all([med_combo, med_warf, med_stopped])
        db.flush()

        expanded = expand_patient_medications(db, [med_combo, med_warf, med_stopped], catalogue_version_id=str(ver.id))
        assert len(expanded) == 2
        assert set(expanded[0].ingredients) == {"amoxicillin", "clavulanic acid"}
        assert expanded[1].ingredients == ("warfarin",)

        findings = evaluate_ingredient_interactions(db, expanded)
        rule_codes = [f.rule_code for f in findings]
        assert "DDI-AMOX-WARF" in rule_codes
        assert "DDI-AMOX-CLAV-SELF" not in rule_codes
        # Stopped ibuprofen must not interact with warfarin
        assert not any("ibuprofen" in (f.ingredient_a, f.ingredient_b) for f in findings)
    finally:
        db.close()


def test_assessment_persists_governed_ddi_and_evidence_records() -> None:
    factory = _mem_session_factory()
    db = factory()
    try:
        seed_default_clinical_evidence_and_interactions(db, auto_approve=True)
        org = OrganizationRow(slug="clinic-assess", name="Clinic Assess")
        db.add(org)
        db.flush()

        patient = PatientRow(
            organization_id=org.id,
            display_name="Asha Devi",
            age=70,
            weight_kg=60.0,
            egfr=48.0,
        )
        db.add(patient)
        db.flush()

        db.add_all(
            [
                PatientMedicationRow(
                    patient_id=patient.id,
                    original_name="Warfarin 5mg",
                    normalized_name="warfarin",
                    status="active",
                ),
                PatientMedicationRow(
                    patient_id=patient.id,
                    original_name="Ibuprofen 400mg",
                    normalized_name="ibuprofen",
                    status="active",
                ),
            ]
        )
        db.commit()

        result = run_and_persist_assessment(db, str(patient.id))
        alerts = result["alerts"]
        assert any(a["rule_id"] == "DDI-WARFARIN-NSAID" for a in alerts)
        ddi_alert = next(a for a in alerts if a["rule_id"] == "DDI-WARFARIN-NSAID")
        assert len(ddi_alert["evidence_records"]) >= 1

        loaded = get_assessment(db, str(result["id"]))
        assert loaded is not None
        loaded_ddi = next(a for a in loaded["alerts"] if a["rule_id"] == "DDI-WARFARIN-NSAID")
        assert len(loaded_ddi["evidence_records"]) >= 1
        assert loaded_ddi["evidence_records"][0]["source_name"]
        # Summary counts must reconcile against persisted alerts and snapshots must be stored
        assert loaded["summary"]["total_alerts"] == len(loaded["alerts"])
        assert loaded["summary"]["high"] == sum(1 for a in loaded["alerts"] if a["severity"] == "high")
        snaps = list(db.scalars(select(AssessmentMedicationSnapshotRow)).all())
        assert len(snaps) == 2
    finally:
        db.close()


def test_clinical_intelligence_api_endpoints_and_rbac() -> None:
    factory = _mem_session_factory()
    db = factory()
    try:
        org = OrganizationRow(slug="clinic-api", name="Clinic API")
        user = ProfileRow(display_name="Clinician User", status="active")
        role = RoleRow(name="clinician", description="Clinician")
        p_read = PermissionRow(code="patient.read", description="Read patients")
        p_write = PermissionRow(code="patient.write", description="Write patients")
        db.add_all([org, user, role, p_read, p_write])
        db.flush()
        db.add_all(
            [
                RolePermissionRow(role_id=role.id, permission_id=p_read.id),
                RolePermissionRow(role_id=role.id, permission_id=p_write.id),
                OrganizationMembershipRow(
                    organization_id=org.id,
                    user_id=user.id,
                    role_id=role.id,
                    status="active",
                ),
            ]
        )
        db.commit()

        def override_db():
            s = factory()
            try:
                yield s
            finally:
                s.close()

        def override_user():
            return AuthenticatedUser(id=str(user.id), email="clinician@example.com", role="authenticated")

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = override_user

        client = TestClient(app)
        headers = {"X-Organization-Id": str(org.id)}

        # Read-only endpoints must NOT auto-seed an empty database
        sources_empty = client.get("/clinical/sources", headers=headers)
        assert sources_empty.status_code == 200
        assert sources_empty.json() == []

        ev_empty = client.get("/clinical/evidence", headers=headers)
        assert ev_empty.status_code == 200
        assert ev_empty.json() == []

        # Default demo seed creates draft records (not auto-approved)
        s2 = factory()
        try:
            seed_default_clinical_evidence_and_interactions(s2, auto_approve=False)
            s2.commit()
        finally:
            s2.close()

        sources_res = client.get("/clinical/sources", headers=headers)
        assert sources_res.status_code == 200
        assert len(sources_res.json()) >= 1

        ev_res = client.get("/clinical/evidence", headers=headers)
        assert ev_res.status_code == 200
        assert len(ev_res.json()) >= 1
        assert all(item["review_status"] == "draft" for item in ev_res.json())

        # Draft evidence/rules must NOT fire on /clinical/interactions/evaluate
        draft_eval = client.post(
            "/clinical/interactions/evaluate",
            headers=headers,
            json={
                "medications": [
                    {"name": "Warfarin 5mg", "ingredients": ["warfarin"]},
                    {"name": "Ibuprofen 400mg", "ingredients": ["ibuprofen"]},
                ]
            },
        )
        assert draft_eval.status_code == 200
        assert draft_eval.json()["findings"] == []

        # Approve demo fixtures explicitly and verify user-supplied ingredients remain marked unverified/uncertain
        s3 = factory()
        try:
            seed_default_clinical_evidence_and_interactions(s3, auto_approve=True)
            for ev in s3.scalars(select(ClinicalEvidenceRegistryRow)).all():
                ev.review_status = "approved"
            for r in s3.scalars(select(ClinicalRuleRow)).all():
                r.status = "approved"
            for d in s3.scalars(select(DrugInteractionRuleRow)).all():
                d.evidence_status = "approved"
            s3.commit()
        finally:
            s3.close()

        eval_res = client.post(
            "/clinical/interactions/evaluate",
            headers=headers,
            json={
                "medications": [
                    {"name": "Warfarin 5mg", "ingredients": ["warfarin"]},
                    {"name": "Ibuprofen 400mg", "ingredients": ["ibuprofen"]},
                ]
            },
        )
        assert eval_res.status_code == 200
        body = eval_res.json()
        assert len(body["findings"]) >= 1
        assert body["findings"][0]["rule_code"] == "DDI-WARFARIN-NSAID"
        assert body["findings"][0]["uncertainty"] is True
        assert body["expanded_medications"][0]["identity_confidence"] == 0.0
        assert body["expanded_medications"][0]["resolution_method"] == "user_supplied_unverified"
        assert "not establish that the medication list is safe" in body["disclaimer"]
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_approve_evidence_requires_provenance_and_approved_source() -> None:
    factory = _mem_session_factory()
    db = factory()
    try:
        org = OrganizationRow(slug="clinic-prov", name="Clinic Prov")
        reviewer = ProfileRow(display_name="Dr. Prov", status="active")
        draft_src = ClinicalSourceRow(
            source_code="UNAPPROVED-SRC",
            organization="External",
            source_name="Unapproved Source",
            source_type="guideline",
            publication_version="1.0",
            permitted_use="Reference",
            review_status="draft",
        )
        db.add_all([org, reviewer, draft_src])
        db.flush()

        ev = ClinicalEvidenceRegistryRow(
            evidence_code="EV-UNAPPROVED-SRC",
            source_id=draft_src.id,
            locator="Sec 1",
            summary_text="Test evidence",
            evidence_quality="moderate",
            applicable_concepts_json='["warfarin"]',
            limitations="",
            review_status="draft",
        )
        db.add(ev)
        db.flush()

        try:
            approve_evidence_record(db, str(ev.id), reviewed_by=str(reviewer.id), organization_id=str(org.id))
            raise AssertionError("Expected ClinicalEvidenceError for unapproved source")
        except ClinicalEvidenceError as exc:
            assert "source is not approved" in str(exc)
    finally:
        db.close()
