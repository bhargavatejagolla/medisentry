from __future__ import annotations

from dataclasses import dataclass

from .features import extract_features_from_text

DATASET_VERSION = "med-rank-v1"


@dataclass(frozen=True, slots=True)
class CandidatePairExample:
    query_id: str
    identity_group: str
    category: str  # exact | misspelling | hard_neg_strength | hard_neg_form | hard_neg_release | hard_neg_combo | lookalike
    query_text: str
    candidate_text: str
    query_ingredients: tuple[str, ...]
    candidate_ingredients: tuple[str, ...]
    label: int  # 1=positive, 0=negative
    features: tuple[float, ...]


def build_med_rank_v1_dataset() -> list[CandidatePairExample]:
    """Build a curated, identity-grouped non-PHI candidate ranking dataset with deliberate hard negatives."""
    # (identity_group, canonical_ing, pos_queries, cand_pos, hard_negs: [(category, cand_text, cand_ings)])
    specs: list[
        tuple[
            str,
            tuple[str, ...],
            list[str],
            str,
            list[tuple[str, str, tuple[str, ...]]],
        ]
    ] = [
        (
            "metformin",
            ("metformin",),
            ["Tab Metformin 500 mg PO", "Metfornin 500 mg Tablet oral", "Glycomet 500 mg Tab"],
            "Metformin 500 mg Tablet oral",
            [
                ("hard_neg_strength", "Metformin 850 mg Tablet oral", ("metformin",)),
                ("hard_neg_release", "Metformin 500 mg ER Tablet oral", ("metformin",)),
                ("hard_neg_combo", "Metformin 500 mg + Glimepiride 1 mg Tablet oral", ("metformin", "glimepiride")),
                ("lookalike", "Metoprolol 50 mg Tablet oral", ("metoprolol",)),
            ],
        ),
        (
            "atorvastatin",
            ("atorvastatin",),
            ["Tab Atorvastatin 10 mg PO", "Atorvastatn 10 mg Tablet oral", "Atorva 10 mg Tab"],
            "Atorvastatin 10 mg Tablet oral",
            [
                ("hard_neg_strength", "Atorvastatin 20 mg Tablet oral", ("atorvastatin",)),
                ("hard_neg_strength", "Atorvastatin 40 mg Tablet oral", ("atorvastatin",)),
                ("lookalike", "Rosuvastatin 10 mg Tablet oral", ("rosuvastatin",)),
            ],
        ),
        (
            "telmisartan",
            ("telmisartan",),
            ["Tab Telmisartan 40 mg PO", "Telmisartn 40 mg Tablet oral", "Telma 40 mg Tab"],
            "Telmisartan 40 mg Tablet oral",
            [
                ("hard_neg_strength", "Telmisartan 80 mg Tablet oral", ("telmisartan",)),
                ("hard_neg_combo", "Telmisartan 40 mg + Hydrochlorothiazide 12.5 mg Tablet oral", ("telmisartan", "hydrochlorothiazide")),
                ("lookalike", "Losartan 50 mg Tablet oral", ("losartan",)),
            ],
        ),
        (
            "amoxicillin_clavulanate",
            ("amoxicillin", "clavulanate"),
            ["Tab Amoxicillin 500 mg/125 mg oral", "Augmentin 500 mg/125 mg Tablet oral"],
            "Amoxicillin 500 mg/125 mg Tablet oral",
            [
                ("hard_neg_combo", "Amoxicillin 500 mg Capsule oral", ("amoxicillin",)),
                ("hard_neg_form", "Amoxicillin 228.5 mg/5 ml Syrup oral", ("amoxicillin", "clavulanate")),
                ("lookalike", "Azithromycin 500 mg Tablet oral", ("azithromycin",)),
            ],
        ),
        (
            "omeprazole",
            ("omeprazole",),
            ["Cap Omeprazole 20 mg PO", "Omeprazol 20 mg Capsule oral", "Omez 20 mg Cap"],
            "Omeprazole 20 mg Capsule oral",
            [
                ("hard_neg_strength", "Omeprazole 40 mg Capsule oral", ("omeprazole",)),
                ("hard_neg_form", "Omeprazole 20 mg Injection intravenous", ("omeprazole",)),
                ("lookalike", "Pantoprazole 40 mg Tablet oral", ("pantoprazole",)),
            ],
        ),
        (
            "furosemide",
            ("furosemide",),
            ["Tab Furosemide 40 mg PO", "Furosemid 40 mg Tablet oral", "Lasix 40 mg Tab"],
            "Furosemide 40 mg Tablet oral",
            [
                ("hard_neg_form", "Furosemide 20 mg Injection intravenous", ("furosemide",)),
                ("hard_neg_strength", "Furosemide 20 mg Tablet oral", ("furosemide",)),
                ("lookalike", "Torsemide 10 mg Tablet oral", ("torsemide",)),
            ],
        ),
        (
            "levothyroxine",
            ("levothyroxine",),
            ["Tab Levothyroxine 50 mcg PO", "Levothyroxin 50 mcg Tablet oral", "Thyronorm 50 mcg Tab"],
            "Levothyroxine 50 mcg Tablet oral",
            [
                ("hard_neg_strength", "Levothyroxine 100 mcg Tablet oral", ("levothyroxine",)),
                ("hard_neg_strength", "Levothyroxine 25 mcg Tablet oral", ("levothyroxine",)),
                ("lookalike", "Liothyronine 25 mcg Tablet oral", ("liothyronine",)),
            ],
        ),
        (
            "amlodipine",
            ("amlodipine",),
            ["Tab Amlodipine 5 mg PO", "Amlodipin 5 mg Tablet oral", "Amlogard 5 mg Tab"],
            "Amlodipine 5 mg Tablet oral",
            [
                ("hard_neg_strength", "Amlodipine 10 mg Tablet oral", ("amlodipine",)),
                ("hard_neg_combo", "Amlodipine 5 mg + Atenolol 50 mg Tablet oral", ("amlodipine", "atenolol")),
                ("lookalike", "Amiloride 5 mg Tablet oral", ("amiloride",)),
            ],
        ),
        (
            "aspirin",
            ("aspirin",),
            ["Tab Aspirin 75 mg PO", "Aspirin 75 mg DR Tablet oral", "Ecosprin 75 mg Tab"],
            "Aspirin 75 mg Tablet oral",
            [
                ("hard_neg_strength", "Aspirin 325 mg Tablet oral", ("aspirin",)),
                ("hard_neg_combo", "Aspirin 75 mg + Clopidogrel 75 mg Tablet oral", ("aspirin", "clopidogrel")),
                ("lookalike", "Apixaban 5 mg Tablet oral", ("apixaban",)),
            ],
        ),
        (
            "paracetamol",
            ("paracetamol",),
            ["Tab Paracetamol 500 mg PO", "Paracetmol 500 mg Tablet oral", "Dolo 500 mg Tab"],
            "Paracetamol 500 mg Tablet oral",
            [
                ("hard_neg_strength", "Paracetamol 650 mg Tablet oral", ("paracetamol",)),
                ("hard_neg_form", "Paracetamol 250 mg/5 ml Syrup oral", ("paracetamol",)),
                ("lookalike", "Tramadol 50 mg Tablet oral", ("tramadol",)),
            ],
        ),
        (
            "losartan",
            ("losartan",),
            ["Tab Losartan 50 mg PO", "Losartn 50 mg Tablet oral", "Losar 50 mg Tab"],
            "Losartan 50 mg Tablet oral",
            [
                ("hard_neg_strength", "Losartan 25 mg Tablet oral", ("losartan",)),
                ("hard_neg_combo", "Losartan 50 mg + Hydrochlorothiazide 12.5 mg Tablet oral", ("losartan", "hydrochlorothiazide")),
                ("lookalike", "Valsartan 80 mg Tablet oral", ("valsartan",)),
            ],
        ),
        (
            "clopidogrel",
            ("clopidogrel",),
            ["Tab Clopidogrel 75 mg PO", "Clopidogrl 75 mg Tablet oral", "Clopilet 75 mg Tab"],
            "Clopidogrel 75 mg Tablet oral",
            [
                ("hard_neg_strength", "Clopidogrel 300 mg Tablet oral", ("clopidogrel",)),
                ("hard_neg_combo", "Clopidogrel 75 mg + Aspirin 75 mg Tablet oral", ("clopidogrel", "aspirin")),
                ("lookalike", "Prasugrel 10 mg Tablet oral", ("prasugrel",)),
            ],
        ),
        (
            "pantoprazole",
            ("pantoprazole",),
            ["Tab Pantoprazole 40 mg PO", "Pantoprazol 40 mg DR Tablet oral", "Pan 40 mg Tab"],
            "Pantoprazole 40 mg Tablet oral",
            [
                ("hard_neg_strength", "Pantoprazole 20 mg Tablet oral", ("pantoprazole",)),
                ("hard_neg_form", "Pantoprazole 40 mg Injection intravenous", ("pantoprazole",)),
                ("lookalike", "Rabeprazole 20 mg Tablet oral", ("rabeprazole",)),
            ],
        ),
        (
            "azithromycin",
            ("azithromycin",),
            ["Tab Azithromycin 500 mg PO", "Azithromycyn 500 mg Tablet oral", "Azee 500 mg Tab"],
            "Azithromycin 500 mg Tablet oral",
            [
                ("hard_neg_strength", "Azithromycin 250 mg Tablet oral", ("azithromycin",)),
                ("hard_neg_form", "Azithromycin 200 mg/5 ml Suspension oral", ("azithromycin",)),
                ("lookalike", "Erythromycin 500 mg Tablet oral", ("erythromycin",)),
            ],
        ),
        (
            "glimepiride",
            ("glimepiride",),
            ["Tab Glimepiride 2 mg PO", "Glimeprid 2 mg Tablet oral", "Amaryl 2 mg Tab"],
            "Glimepiride 2 mg Tablet oral",
            [
                ("hard_neg_strength", "Glimepiride 1 mg Tablet oral", ("glimepiride",)),
                ("hard_neg_combo", "Glimepiride 2 mg + Metformin 500 mg Tablet oral", ("glimepiride", "metformin")),
                ("lookalike", "Glipizide 5 mg Tablet oral", ("glipizide",)),
            ],
        ),
        (
            "ramipril",
            ("ramipril",),
            ["Cap Ramipril 5 mg PO", "Ramiprl 5 mg Capsule oral", "Cardace 5 mg Cap"],
            "Ramipril 5 mg Capsule oral",
            [
                ("hard_neg_strength", "Ramipril 2.5 mg Capsule oral", ("ramipril",)),
                ("hard_neg_strength", "Ramipril 10 mg Capsule oral", ("ramipril",)),
                ("lookalike", "Enalapril 5 mg Tablet oral", ("enalapril",)),
            ],
        ),
        (
            "rosuvastatin",
            ("rosuvastatin",),
            ["Tab Rosuvastatin 10 mg PO", "Rosuvastatn 10 mg Tablet oral", "Rosuvas 10 mg Tab"],
            "Rosuvastatin 10 mg Tablet oral",
            [
                ("hard_neg_strength", "Rosuvastatin 20 mg Tablet oral", ("rosuvastatin",)),
                ("hard_neg_combo", "Rosuvastatin 10 mg + Aspirin 75 mg Capsule oral", ("rosuvastatin", "aspirin")),
                ("lookalike", "Simvastatin 20 mg Tablet oral", ("simvastatin",)),
            ],
        ),
        (
            "bisoprolol",
            ("bisoprolol",),
            ["Tab Bisoprolol 5 mg PO", "Bisoprol 5 mg Tablet oral", "Concor 5 mg Tab"],
            "Bisoprolol 5 mg Tablet oral",
            [
                ("hard_neg_strength", "Bisoprolol 2.5 mg Tablet oral", ("bisoprolol",)),
                ("hard_neg_strength", "Bisoprolol 10 mg Tablet oral", ("bisoprolol",)),
                ("lookalike", "Nebivolol 5 mg Tablet oral", ("nebivolol",)),
            ],
        ),
        (
            "cefixime",
            ("cefixime",),
            ["Tab Cefixime 200 mg PO", "Cefixim 200 mg Tablet oral", "Taxim-O 200 mg Tab"],
            "Cefixime 200 mg Tablet oral",
            [
                ("hard_neg_strength", "Cefixime 100 mg Tablet oral", ("cefixime",)),
                ("hard_neg_form", "Cefixime 100 mg/5 ml Suspension oral", ("cefixime",)),
                ("lookalike", "Cefuroxime 250 mg Tablet oral", ("cefuroxime",)),
            ],
        ),
        (
            "ibuprofen",
            ("ibuprofen",),
            ["Tab Ibuprofen 400 mg PO", "Ibuprofn 400 mg Tablet oral", "Brufen 400 mg Tab"],
            "Ibuprofen 400 mg Tablet oral",
            [
                ("hard_neg_strength", "Ibuprofen 200 mg Tablet oral", ("ibuprofen",)),
                ("hard_neg_form", "Ibuprofen 100 mg/5 ml Syrup oral", ("ibuprofen",)),
                ("lookalike", "Naproxen 500 mg Tablet oral", ("naproxen",)),
            ],
        ),
    ]

    examples: list[CandidatePairExample] = []
    for group_idx, (group, canonical_ings, queries, pos_cand, negs) in enumerate(specs):
        for q_idx, q_text in enumerate(queries):
            qid = f"q_{group_idx}_{q_idx}"
            cat = "exact" if q_idx == 0 else "misspelling"
            fv_pos = extract_features_from_text(
                q_text,
                pos_cand,
                query_ingredients=list(canonical_ings),
                candidate_ingredients=list(canonical_ings),
            )
            examples.append(
                CandidatePairExample(
                    query_id=qid,
                    identity_group=group,
                    category=cat,
                    query_text=q_text,
                    candidate_text=pos_cand,
                    query_ingredients=canonical_ings,
                    candidate_ingredients=canonical_ings,
                    label=1,
                    features=fv_pos.values,
                )
            )
            for neg_cat, neg_text, neg_ings in negs:
                fv_neg = extract_features_from_text(
                    q_text,
                    neg_text,
                    query_ingredients=list(canonical_ings),
                    candidate_ingredients=list(neg_ings),
                )
                examples.append(
                    CandidatePairExample(
                        query_id=qid,
                        identity_group=group,
                        category=neg_cat,
                        query_text=q_text,
                        candidate_text=neg_text,
                        query_ingredients=canonical_ings,
                        candidate_ingredients=neg_ings,
                        label=0,
                        features=fv_neg.values,
                    )
                )
    return examples
