# MediSentry — Medication Catalogue ERD

This is the proposed target conceptual ERD. It deliberately separates shared identity from patient records and safety rules. It is not a migration script.

```mermaid
erDiagram
  CATALOGUE_RELEASE ||--o{ SOURCE_RECORD : captures
  SOURCE_RECORD ||--o{ SOURCE_ASSERTION : asserts
  INGREDIENT ||--o{ CONCEPT_INGREDIENT : participates
  MEDICATION_CONCEPT ||--|{ CONCEPT_INGREDIENT : contains
  MEDICATION_CONCEPT ||--o{ MEDICATION_PRODUCT : marketed_as
  MANUFACTURER ||--o{ MEDICATION_PRODUCT : manufactures
  MEDICATION_PRODUCT ||--o{ PRODUCT_PACKAGE : packaged_as
  INGREDIENT ||--o{ MEDICATION_IDENTIFIER : identified_by
  MEDICATION_CONCEPT ||--o{ MEDICATION_IDENTIFIER : identified_by
  MEDICATION_PRODUCT ||--o{ MEDICATION_IDENTIFIER : identified_by
  MEDICATION_CONCEPT ||--o{ MEDICATION_ALIAS : has_alias
  MEDICATION_PRODUCT ||--o{ MEDICATION_ALIAS : has_alias
  PATIENT ||--o{ PATIENT_MEDICATION : reports
  MEDICATION_CONCEPT o|--o{ PATIENT_MEDICATION : confirmed_identity
  ASSESSMENT ||--o{ ASSESSMENT_MEDICATION_SNAPSHOT : records
  PATIENT_MEDICATION ||--o{ ASSESSMENT_MEDICATION_SNAPSHOT : assessed
  CATALOGUE_RELEASE ||--o{ ASSESSMENT_MEDICATION_SNAPSHOT : catalogue_used

  CATALOGUE_RELEASE {
    uuid id PK
    string version_tag UK
    string source_name
    string source_release
    string checksum_sha256
    string licence
    string status
    datetime imported_at
    datetime published_at
  }
  INGREDIENT {
    uuid id PK
    string preferred_name
    string normalized_name
    string identity_status
  }
  MEDICATION_CONCEPT {
    uuid id PK
    uuid catalogue_release_id FK
    string stable_key
    string concept_kind
    string dosage_form_code
    string route_code
    string release_characteristic
  }
  CONCEPT_INGREDIENT {
    uuid concept_id FK
    uuid ingredient_id FK
    int sequence
    string role
  }
  INGREDIENT_STRENGTH {
    uuid id PK
    uuid concept_id FK
    uuid ingredient_id FK
    decimal numerator_value
    string numerator_unit
    decimal denominator_value
    string denominator_unit
    string basis
    string raw_strength
  }
  MEDICATION_PRODUCT {
    uuid id PK
    uuid concept_id FK
    uuid catalogue_release_id FK
    uuid manufacturer_id FK
    string market_country
    string product_name
    string product_status
  }
  PRODUCT_PACKAGE {
    uuid id PK
    uuid product_id FK
    string package_description
    decimal quantity
    string quantity_unit
  }
  MANUFACTURER {
    uuid id PK
    string legal_name
    string normalized_name
    string jurisdiction
  }
  MEDICATION_IDENTIFIER {
    uuid id PK
    uuid ingredient_id FK
    uuid concept_id FK
    uuid product_id FK
    uuid catalogue_release_id FK
    string system
    string code
  }
  SOURCE_RECORD {
    uuid id PK
    uuid catalogue_release_id FK
    string source_record_id
    string source_uri
    string raw_payload_hash
  }
  SOURCE_ASSERTION {
    uuid id PK
    uuid source_record_id FK
    string field_path
    string raw_value
    string normalized_value
    string validation_status
  }
  MEDICATION_ALIAS {
    uuid id PK
    uuid concept_id FK
    uuid product_id FK
    string alias
    string alias_type
    string provenance
  }
  PATIENT_MEDICATION {
    uuid id PK
    uuid patient_id FK
    uuid confirmed_concept_id FK
    string original_name
    string resolution_status
    string source
  }
  ASSESSMENT_MEDICATION_SNAPSHOT {
    uuid id PK
    uuid assessment_id FK
    uuid patient_medication_id FK
    uuid catalogue_release_id FK
    string resolved_entity_type
    string resolved_entity_id
    string evidence_json
  }
```

## Important modelling notes

- Ingredient identity can be shared across multiple catalogue releases; source-specific names/identifiers belong in source assertions and identifier mappings.
- A concept can contain one or more active ingredients. Ingredient-specific strength is separate from the relationship itself because concentrations and fixed-dose combinations need numerator/denominator/basis semantics.
- Product belongs to a market and catalogue release; the same concept may have multiple products.
- Package is a presentation of a product, not a different ingredient/concept.
- Alias rows must identify what they alias (concept or product) using FK-backed targets or separate tables, not an unconstrained polymorphic ID.
- Source assertions preserve conflicting source claims rather than overwriting one provider's value with another.
- Patient medication records retain the reported name even after a clinician confirms a concept.
- Assessment snapshots must preserve the exact catalogue release and resolution evidence used at assessment time.
- Clinical safety rules and interactions are intentionally not part of this ERD; they remain a separate versioned domain.
