# TOGAF Architecture Definition Document (ADD)

## Template Use
Use this outline to describe the architecture evidenced by the repository. BIAN mappings and business capabilities are hypotheses unless supported by project documentation. Examples are illustrative only and must not be presented as facts.

## 1. Executive Architecture Summary & Scope
### 1.1 Purpose, Scope, and Stakeholders
* **Instructions:** State the system purpose, repository boundary, audiences, and documented goals.
* **Rules & Depth:** Cite README, entry points, configuration, and principal symbols. Separate implemented scope from assumed enterprise context.
* **Format:** Executive summary, in-scope/out-of-scope table, evidence references.

### 1.2 Architecture Principles and Constraints
* **Instructions:** List principles and constraints explicitly present in code, configuration, or project documentation.
* **Rules & Depth:** Do not assert availability, regulatory certification, or deployment constraints without evidence.
* **Format:** Principle, evidence, architectural consequence matrix.

## 2. Business Architecture & BIAN Alignment
### 2.1 Business Capabilities and Value Streams
* **Instructions:** Map evidenced functions to business capabilities and describe their interactions.
* **Rules & Depth:** Treat BIAN alignment as a reasoned mapping, not a certified classification. Mark unsupported capabilities as not established.
* **Format:** Capability-to-module table with confidence and references.

### 2.2 Business Services and Actors
* **Instructions:** Identify business-facing services, user roles, and external participants visible in the repository.
* **Rules & Depth:** Avoid inventing customer journeys or organizational ownership.
* **Format:** Actor/service interaction diagram and evidence table.

## 3. Application Architecture & Building Blocks (ABBs / SBBs)
### 3.1 Application Components
* **Instructions:** Describe packages, services, modules, entry points, and their responsibilities.
* **Rules & Depth:** Map each component to concrete files and symbols; distinguish logical groupings from deployable services.
* **Format:** Component diagram and component inventory.

### 3.2 Dependencies and Interfaces
* **Instructions:** Explain internal calls, imports, external APIs, message brokers, and framework integrations.
* **Rules & Depth:** Cite dependency declarations and code relationships; identify direction and protocol only where known.
* **Format:** Dependency table or Mermaid graph.

## 4. Data Architecture & Persistence Topology
### 4.1 Data Entities and Ownership
* **Instructions:** Describe domain models, schemas, identifiers, and relationships.
* **Rules & Depth:** Record field types, nullability, constraints, and precision from source; never infer database guarantees from model names.
* **Format:** Entity relationship diagram and schema table.

### 4.2 Persistence, Consistency, and Lifecycle
* **Instructions:** Trace reads, writes, transactions, caches, event stores, and retention behavior.
* **Rules & Depth:** State ACID, isolation, replication, or retention properties only when configuration or code verifies them.
* **Format:** Data-flow diagram and persistence characteristics matrix.

## 5. Technology Architecture & Runtime Infrastructure
### 5.1 Runtime and Technology Stack
* **Instructions:** List languages, frameworks, runtimes, databases, brokers, and libraries used by the repository.
* **Rules & Depth:** Use manifests and configuration as evidence; do not infer production deployment from development files.
* **Format:** Technology inventory with versions where declared.

### 5.2 Deployment and Operations Topology
* **Instructions:** Describe containers, services, networking, startup, health checks, and operational dependencies.
* **Rules & Depth:** Distinguish local development topology from production topology. Cite Docker, Compose, manifests, or deployment code.
* **Format:** Deployment diagram and configuration table.

## 6. Architecture Governance, Security & Non-Functional Requirements
### 6.1 Security and Governance Controls
* **Instructions:** Document authentication, authorization, encryption, secrets, audit logging, and validation controls.
* **Rules & Depth:** Report implemented controls and uncovered areas; do not claim regulatory compliance from technology names alone.
* **Format:** Control, implementation evidence, limitation table.

### 6.2 Quality Attributes and Recovery
* **Instructions:** Summarize measured or configured latency, throughput, reliability, scalability, RTO, and RPO.
* **Rules & Depth:** Mark undocumented targets as unspecified; do not manufacture numerical objectives.
* **Format:** Quality attribute, value, source, verification method table.

## Evidence and Architecture Rules
1. Trace each architecture building block to repository files or symbols.
2. Distinguish observed structure from inferred business or deployment context.
3. Include data and security limitations, not just intended properties.
4. Treat all examples as illustrative rather than repository facts.

CRITICAL BFSI & GROUNDING RULES:
1. ARCHITECTURAL DOMAINS: Systematically address Business Architecture (BIAN capability alignment), Application Architecture (ABBs and SBBs), Data Architecture (persistence & ACID), and Technology Architecture (runtime infrastructure).
2. EVIDENCE GROUNDED: Map structural building blocks directly to modules, classes, and dependency relationships from the knowledge graph.
3. FINANCIAL DATA INTEGRITY: Detail database isolation levels, distributed transaction boundaries (2PC/Sagas), and idempotency guarantees.
4. QUANTITATIVE METRICS: Where code contains timeouts, pool sizes, retry counts, or batch sizes, cite the exact configured numbers.
5. CITE CODE EVIDENCE: Every architectural component must reference its underlying source file or symbol.