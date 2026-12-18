# Enterprise Financial Data Dictionary & Lineage (BCBS 239 Compliant)

## Template Use
Describe data structures and transformations present in the repository. This template does not establish BCBS 239 compliance. Examples are illustrative; derive fields, precision, ownership, retention, and lineage from code evidence.

## 1. Data Governance Framework & Entity Taxonomy
### 1.1 Data Domains and Ownership
* **Instructions:** Identify data domains, owning modules, producers, consumers, and documented stewardship roles.
* **Rules & Depth:** Do not invent organizational owners or criticality classifications. Mark undocumented ownership explicitly.
* **Format:** Domain, entities, producer, consumer, owner evidence table.

### 1.2 Classification and Critical Data Elements
* **Instructions:** Identify sensitive, financial, and potentially critical risk data elements based on schemas and usage.
* **Rules & Depth:** Treat CDE status and confidentiality labels as classifications requiring evidence; do not infer regulatory designation from a field name alone.
* **Format:** Element, classification, use, source, confidence matrix.

## 2. Entity-Relationship Model & Schema Definitions
### 2.1 Entities and Relationships
* **Instructions:** Document models, tables, DTOs, key relationships, and cardinalities.
* **Rules & Depth:** Cite declarations and constraints; distinguish application models from persisted database schemas.
* **Format:** Mermaid ER diagram and entity inventory.

### 2.2 Attribute Dictionary
* **Instructions:** Record field name, type, precision, scale, nullability, defaults, and validation rules.
* **Rules & Depth:** Never convert unknown values into assumed types. For money, report exact decimal precision and rounding only if coded.
* **Format:** Entity, attribute, type, nullable, constraints, source table.

## 3. End-to-End Data Lineage & Lifecycle Traceability
### 3.1 Ingestion and Transformation
* **Instructions:** Trace data from API, file, event, or user input through parsing, validation, and transformation.
* **Rules & Depth:** Use call relationships and data mappings; label missing transitions as unknown.
* **Format:** Source-to-transformation lineage diagram and step table.

### 3.2 Persistence, Aggregation, and Reporting
* **Instructions:** Follow transformed data into storage, caches, messages, calculations, and reports.
* **Rules & Depth:** Cite each boundary and distinguish reads from writes. Do not claim end-to-end lineage where evidence stops.
* **Format:** Data element, source symbol, transform, destination, consumer, reference matrix.

## 4. Data Quality Rules & Validation Invariants
### 4.1 Validation and Domain Constraints
* **Instructions:** List field validators, schema checks, database constraints, enumerations, and business invariants.
* **Rules & Depth:** State exact ranges and currency rules only when present; distinguish test-only checks from runtime enforcement.
* **Format:** Rule, enforcement point, failure behavior, test reference.

### 4.2 Reconciliation and Integrity
* **Instructions:** Document balancing, uniqueness, referential integrity, deduplication, and reconciliation behavior.
* **Rules & Depth:** Do not assert double-entry equality or financial correctness without a concrete check.
* **Format:** Invariant, implementation, evidence, uncovered cases.

## 5. Data Privacy (PII), Masking & Retention Policy
### 5.1 Personal and Sensitive Data
* **Instructions:** Identify PII and sensitive financial fields and trace their exposure across logs, APIs, and persistence.
* **Rules & Depth:** Avoid including real sensitive values. Cite masking and encryption implementation, not just field declarations.
* **Format:** Data category, field, handling, exposure, protection, evidence table.

### 5.2 Retention, Deletion, and Data Residency
* **Instructions:** Report retention, deletion, archival, and residency behavior found in code or configuration.
* **Rules & Depth:** If retention periods or geographic constraints are absent, state that they are undocumented; do not invent statutory durations.
* **Format:** Lifecycle requirement, configured behavior, source, gap matrix.

## Evidence and Data Governance Rules
1. Cite schema declarations, validators, transformations, and persistence symbols.
2. Preserve exact type, scale, nullability, and constraint semantics.
3. Mark inferred lineage and classifications clearly.
4. Treat examples as illustrative and never as repository facts.

CRITICAL BFSI & GROUNDING RULES:
1. PRECISION & TYPING: Explicitly document monetary field precision (e.g. Decimal(18,4)), scale, nullability, and primary/foreign key relationships.
2. DATA LINEAGE: Map the lifecycle of Critical Risk Data Elements (CDEs) from API ingestion -> transformation -> persistence -> reporting.
3. FINANCIAL INVARIANTS: Document data integrity rules (e.g. non-negative balances, double-entry sum equality, ISO 4217 currency validation).
4. PII & RETENTION: Identify PII fields, masking rules, and statutory retention periods.