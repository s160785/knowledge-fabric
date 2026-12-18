"""BFSI Knowledge Archetypes Catalog.

Defines the comprehensive set of knowledge archetypes that source code in Banking,
Financial Services, and Insurance (BFSI) can answer, grounded in official standards
(BPMN 2.0, TOGAF 10, IEEE 29148 / 830, MADR, ISO 20022, BCBS 239, PCI-DSS v4, NIST).
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ArchetypeCategory(str, Enum):
    BUSINESS_PROCESS = "Business Process & Workflow"
    ENTERPRISE_ARCHITECTURE = "Enterprise Architecture & Design"
    REQUIREMENTS_SPECIFICATION = "Requirements & Domain Logic"
    REGULATORY_COMPLIANCE = "Security, Governance & Regulatory Compliance"
    DATA_GOVERNANCE = "Data Modeling, Dictionary & Lineage"
    INTEGRATION_INTERFACE = "Integration & Financial Messaging"
    OPERATIONS_RESILIENCE = "Operational Resilience & SRE"
    QUALITY_TRACEABILITY = "Verification, Testing & Traceability"


@dataclass(frozen=True)
class ArchetypeSection:
    id: str
    title: str
    description: str
    is_mandatory: bool
    code_evidence_targets: list[str]  # e.g., ["services", "controllers", "models", "configs"]
    bfsi_domain_focus: str
    validation_keywords: list[str] = field(default_factory=list)
    template_headings: list[str] = field(default_factory=list)


@dataclass
class KnowledgeArchetype:
    id: str
    name: str
    standard_norm: str
    category: ArchetypeCategory
    bfsi_use_case: str
    description: str
    sections: list[ArchetypeSection]
    code_elements_answered: list[str]
    mandatory_bfsi_rules: list[str]

    @property
    def mandatory_sections(self) -> list[ArchetypeSection]:
        return [s for s in self.sections if s.is_mandatory]


# ---------------------------------------------------------------------------
# Comprehensive BFSI Knowledge Archetypes Catalog
# ---------------------------------------------------------------------------

ARCHETYPES_CATALOG: dict[str, KnowledgeArchetype] = {
    # 1. BPMN 2.0 Business Process Model
    "bpmn_process_model": KnowledgeArchetype(
        id="bpmn_process_model",
        name="BPMN 2.0 Business Process Model & Execution Specification",
        standard_norm="OMG BPMN 2.0 (ISO/IEC 19510:2013) & ISO 20022 Process Catalogue",
        category=ArchetypeCategory.BUSINESS_PROCESS,
        bfsi_use_case="Straight-Through Processing (STP) of wire payments, Loan Origination System (LOS) approval workflows, KYC/AML screening, Insurance Claims Adjudication, Trade Settlement lifecycle.",
        description="Formal workflow model detailing business processes, activity pools/lanes, service tasks, exclusive/parallel gateways, boundary error events, compensating transactions, and human review steps extracted directly from code orchestrators and state machines.",
        sections=[
            ArchetypeSection(
                id="process_overview",
                title="1. Process Overview & Domain Context",
                description="High-level description of the business process, trigger events, participants, and regulatory operational context.",
                is_mandatory=True,
                code_evidence_targets=["modules", "entrypoints", "controllers"],
                bfsi_domain_focus="Business objective, transaction value thresholds, regulatory turnaround times (SLA).",
                validation_keywords=["process", "trigger", "participant", "sla", "workflow"],
                template_headings=["1.1. Purpose and Boundary", "1.2. Trigger, Inputs, and Outputs"],
            ),
            ArchetypeSection(
                id="pools_and_lanes",
                title="2. Process Participants, Pools & Swimlanes",
                description="Specification of actors, system participants, external clearing houses (e.g. ACH, SWIFT, FedNow), and internal departments.",
                is_mandatory=True,
                code_evidence_targets=["classes", "services", "clients"],
                bfsi_domain_focus="Segregation of duties (maker-checker), automated system actors vs human review lanes.",
                validation_keywords=["pool", "lane", "actor", "participant", "segregation"],
                template_headings=["2.1. Participants and Responsibilities", "2.2. Pools, Lanes, and Handoffs"],
            ),
            ArchetypeSection(
                id="workflow_diagram_mermaid",
                title="3. BPMN Workflow Specification (Mermaid / Process Graph)",
                description="Formal visual process flow representation in Mermaid sequence/flowchart format showing start events, tasks, decision gateways, and end states.",
                is_mandatory=True,
                code_evidence_targets=["services", "state_machines", "orchestrators", "relationships"],
                bfsi_domain_focus="Complete end-to-end execution path with explicit decision criteria.",
                validation_keywords=["mermaid", "graph", "gateway", "task", "event"],
                template_headings=["3.1. Start, Intermediate, and End Events", "3.2. End-to-End Process Flow"],
            ),
            ArchetypeSection(
                id="task_definitions",
                title="4. Service Tasks & Activity Catalog",
                description="Itemized catalog of automated service tasks, script tasks, user tasks, input/output data schemas, and API bindings.",
                is_mandatory=True,
                code_evidence_targets=["methods", "functions", "calls"],
                bfsi_domain_focus="Account balance checks, sanctions list screening, risk score calculation, ledger posting.",
                validation_keywords=["service task", "input", "output", "operation", "method"],
                template_headings=["4.1. Task Inventory", "4.2. Data and Transaction Effects"],
            ),
            ArchetypeSection(
                id="gateways_and_business_rules",
                title="5. Decision Gateways & Business Rules Engine",
                description="Branching logic (exclusive OR, parallel AND, inclusive OR) and quantitative business rules governing transition conditions.",
                is_mandatory=True,
                code_evidence_targets=["conditional_branches", "predicates", "rules"],
                bfsi_domain_focus="Transaction limit rules (e.g. >$10k SAR trigger), credit score cutoffs, fraud score thresholds.",
                validation_keywords=["gateway", "condition", "branch", "threshold", "rule"],
                template_headings=["5.1. Gateway Conditions", "5.2. Financial and Compliance Rules"],
            ),
            ArchetypeSection(
                id="exception_and_compensation",
                title="6. Exception Handling & Saga Compensation",
                description="Handling of boundary error events, network timeouts, rejected payment returns, and compensating reversal transactions.",
                is_mandatory=True,
                code_evidence_targets=["exceptions", "rollback_handlers", "compensations"],
                bfsi_domain_focus="Financial reversal (chargeback, credit memo), unlocking reserved funds, dead-letter recovery.",
                validation_keywords=["compensation", "exception", "rollback", "reversal", "refund"],
                template_headings=["6.1. Failure Paths and Recovery", "6.2. Financial Consistency and Reconciliation"],
            ),
        ],
        code_elements_answered=[
            "Service orchestrators and controllers",
            "State machine transitions and enums",
            "Event listeners and message consumers (Kafka/RabbitMQ)",
            "Database transaction boundaries (@Transactional / db.begin())",
            "Exception classes and compensation routines",
        ],
        mandatory_bfsi_rules=[
            "Every financial state transition must specify rollback/compensation behavior.",
            "Decision gateways must document exact quantitative thresholds extracted from code.",
            "Automated system tasks must be distinguished from human review (maker-checker) tasks.",
        ]
    ),

    # 2. TOGAF Architecture Definition Document (ADD)
    "togaf_architecture_doc": KnowledgeArchetype(
        id="togaf_architecture_doc",
        name="TOGAF Architecture Definition Document (ADD)",
        standard_norm="The Open Group Architecture Framework (TOGAF Standard 10th Ed) & ISO/IEC/IEEE 42010",
        category=ArchetypeCategory.ENTERPRISE_ARCHITECTURE,
        bfsi_use_case="Core Banking Modernisation, Enterprise Payment Platform, Wealth Management Portfolio Engine, Digital Banking Microservices.",
        description="Comprehensive enterprise architecture document detailing Business Architecture (BIAN alignment), Application Architecture (ABBs/SBBs), Data Architecture, and Technology Architecture.",
        sections=[
            ArchetypeSection(
                id="executive_summary",
                title="1. Executive Architecture Summary & Scope",
                description="Context, scope of the system, enterprise goals, and architectural principles.",
                is_mandatory=True,
                code_evidence_targets=["repository_overview", "readme", "entrypoints"],
                bfsi_domain_focus="High availability, zero-data-loss, regulatory compliance, auditability.",
                validation_keywords=["architecture", "scope", "principles", "system", "overview"],
                template_headings=["1.1. Purpose, Scope, and Stakeholders", "1.2. Architecture Principles and Constraints"],
            ),
            ArchetypeSection(
                id="business_architecture",
                title="2. Business Architecture & BIAN Alignment",
                description="Mapping of software components to business capabilities and BIAN Service Domains.",
                is_mandatory=True,
                code_evidence_targets=["modules", "packages", "domain_models"],
                bfsi_domain_focus="BIAN domains: Customer Offer, Current Account, Payment Execution, Card Clearing.",
                validation_keywords=["business capability", "bian", "domain", "service domain"],
                template_headings=["2.1. Business Capabilities and Value Streams", "2.2. Business Services and Actors"],
            ),
            ArchetypeSection(
                id="application_architecture",
                title="3. Application Architecture & Building Blocks (ABBs / SBBs)",
                description="Detailed structural view of services, modules, application building blocks, dependencies, and communication protocols.",
                is_mandatory=True,
                code_evidence_targets=["symbols", "relationships", "classes", "imports"],
                bfsi_domain_focus="Microservices decomposition, API gateways, event buses, service mesh.",
                validation_keywords=["building block", "service", "component", "dependency", "module"],
                template_headings=["3.1. Application Components", "3.2. Dependencies and Interfaces"],
            ),
            ArchetypeSection(
                id="data_architecture",
                title="4. Data Architecture & Persistence Topology",
                description="Data entities, relational/NoSQL storage topology, caching tiers, and event streaming stores.",
                is_mandatory=True,
                code_evidence_targets=["entities", "models", "tables", "database_configs"],
                bfsi_domain_focus="ACID compliance, CQRS, event sourcing for audit log, double-entry ledger persistence.",
                validation_keywords=["data model", "persistence", "database", "ledger", "entity"],
                template_headings=["4.1. Data Entities and Ownership", "4.2. Persistence, Consistency, and Lifecycle"],
            ),
            ArchetypeSection(
                id="technology_architecture",
                title="5. Technology Architecture & Runtime Infrastructure",
                description="Execution runtimes, framework dependencies, containerization, messaging brokers, and deployment topologies.",
                is_mandatory=True,
                code_evidence_targets=["manifests", "dockerfiles", "configs", "dependencies"],
                bfsi_domain_focus="Multi-zone deployment, low-latency clustering, message queue guarantees.",
                validation_keywords=["technology", "runtime", "infrastructure", "deployment", "platform"],
                template_headings=["5.1. Runtime and Technology Stack", "5.2. Deployment and Operations Topology"],
            ),
            ArchetypeSection(
                id="security_and_governance",
                title="6. Architecture Governance, Security & Non-Functional Requirements",
                description="Cross-cutting non-functional requirements: authentication, authorization, encryption, SLA, RTO/RPO.",
                is_mandatory=True,
                code_evidence_targets=["security_configs", "filters", "crypto_calls"],
                bfsi_domain_focus="Zero Trust architecture, hardware security module (HSM) integration, sub-second latency.",
                validation_keywords=["security", "sla", "rto", "rpo", "encryption", "governance"],
                template_headings=["6.1. Security and Governance Controls", "6.2. Quality Attributes and Recovery"],
            ),
        ],
        code_elements_answered=[
            "Module hierarchies and package structures",
            "Class and service dependency graphs (CODE_RELATION)",
            "Data persistence models and connection pool configurations",
            "Build manifests and deployment configurations (Docker/Compose)",
            "Security filter chains and authentication middleware",
        ],
        mandatory_bfsi_rules=[
            "Must define BIAN-aligned business service boundaries.",
            "Must detail persistence guarantees (ACID, isolation level, read-replicas).",
            "Must explicitly state RTO (Recovery Time Objective) and RPO (Recovery Point Objective).",
        ]
    ),

    # 3. Architecture Decision Records (ADR)
    "madr_architecture_decision": KnowledgeArchetype(
        id="madr_architecture_decision",
        name="Architecture Decision Record (ADR - MADR Standard)",
        standard_norm="MADR (Markdown Architectural Decision Records) & Michael Nygard ADR Template",
        category=ArchetypeCategory.ENTERPRISE_ARCHITECTURE,
        bfsi_use_case="Selection of Ledger Database, Idempotency Mechanism, Cryptographic Key Storage, Message Delivery Semantics (Kafka vs JMS), Distributed Lock Strategy.",
        description="Formal record capturing key architectural choices, context, evaluated alternatives, pros/cons, and domain consequences extracted from code implementations.",
        sections=[
            ArchetypeSection(
                id="adr_metadata",
                title="1. Title, Status & Metadata",
                description="Sequential ADR number, title, date, decision status (Accepted / Proposed / Superseded), and authors.",
                is_mandatory=True,
                code_evidence_targets=["git_history", "module_name"],
                bfsi_domain_focus="Audit trail of architectural governance.",
                validation_keywords=["title", "status", "context", "date"],
                template_headings=["1.1. Decision Identity", "1.2. Status and Change History"],
            ),
            ArchetypeSection(
                id="context_and_problem",
                title="2. Context and Problem Statement",
                description="The exact engineering and business problem, financial transaction risks, throughput or compliance constraints.",
                is_mandatory=True,
                code_evidence_targets=["comments", "docstrings", "business_logic"],
                bfsi_domain_focus="High-frequency trading latency, PCI-DSS tokenization requirement, distributed double-spend prevention.",
                validation_keywords=["problem", "context", "constraint", "requirement"],
                template_headings=["2.1. Technical and Business Context", "2.2. Financial and Regulatory Context"],
            ),
            ArchetypeSection(
                id="decision_drivers",
                title="3. Decision Drivers & Quality Attributes",
                description="Prioritized non-functional requirements (e.g. strict consistency over availability, sub-50ms latency, auditability).",
                is_mandatory=True,
                code_evidence_targets=["benchmarks", "configs", "annotations"],
                bfsi_domain_focus="CAP theorem trade-offs in banking, compliance with central bank regulations.",
                validation_keywords=["decision drivers", "consistency", "compliance", "latency"],
                template_headings=["3.1. Drivers and Constraints", "3.2. Quality Attribute Trade-offs"],
            ),
            ArchetypeSection(
                id="considered_options",
                title="4. Considered Options & Technical Alternatives",
                description="Comparative analysis of competing technologies, frameworks, or design patterns with pros and cons.",
                is_mandatory=True,
                code_evidence_targets=["libraries", "alternative_branches"],
                bfsi_domain_focus="Evaluation of financial grade libraries (e.g. Redis Redlock vs RDBMS row locks, Kafka vs ActiveMQ).",
                validation_keywords=["options", "alternatives", "pros", "cons"],
                template_headings=["4.1. Alternatives Found in Evidence", "4.2. Comparative Analysis"],
            ),
            ArchetypeSection(
                id="decision_outcome",
                title="5. Decision Outcome & Justification",
                description="The chosen technical solution, evidence from code showing its realization, and rationale.",
                is_mandatory=True,
                code_evidence_targets=["classes", "framework_usages", "implementations"],
                bfsi_domain_focus="Why the chosen pattern satisfies BFSI safety and throughput criteria.",
                validation_keywords=["decision outcome", "justification", "chosen", "implementation"],
                template_headings=["5.1. Selected Outcome", "5.2. Rationale and Financial Properties"],
            ),
            ArchetypeSection(
                id="consequences",
                title="6. Consequences & Operational Impact",
                description="Positive outcomes, trade-offs, technical debt, and operational requirements.",
                is_mandatory=True,
                code_evidence_targets=["test_suites", "monitoring_configs"],
                bfsi_domain_focus="Operational runbook needs, disaster recovery failover considerations.",
                validation_keywords=["consequences", "trade-off", "impact", "operational"],
                template_headings=["6.1. Positive and Negative Consequences", "6.2. Operations, Migration, and Follow-up"],
            ),
        ],
        code_elements_answered=[
            "Framework and library selection in manifests (e.g. pyproject.toml, pom.xml)",
            "Distributed transaction management implementations (Sagas, 2PC)",
            "Locking mechanisms and concurrency primitives in code",
            "Persistence driver configurations and database dialect settings",
        ],
        mandatory_bfsi_rules=[
            "Must explicitly evaluate data consistency impact (Strong Consistency vs Eventual Consistency).",
            "Must state failure modes and data loss implications.",
        ]
    ),

    # 4. IEEE 830 / ISO 29148 Software Requirements Specification (SRS)
    "ieee_srs_document": KnowledgeArchetype(
        id="ieee_srs_document",
        name="IEEE 830 / ISO/IEC/IEEE 29148 Software Requirements Specification (SRS)",
        standard_norm="ISO/IEC/IEEE 29148:2018 Systems and Software Engineering — Requirements Engineering",
        category=ArchetypeCategory.REQUIREMENTS_SPECIFICATION,
        bfsi_use_case="Core Banking Deposit/Withdrawal Engine, Retail Loan Servicing Module, Foreign Exchange (FX) Rate Engine, Automated Clearing House (ACH) Processor.",
        description="Formal software requirements specification specifying functional requirements, domain business rules, user interfaces, external hardware/software interfaces, and rigorous non-functional constraints.",
        sections=[
            ArchetypeSection(
                id="introduction_and_scope",
                title="1. Introduction",
                description="Purpose, scope, definitions, references, and organization of the SRS.",
                is_mandatory=True,
                code_evidence_targets=["repository_overview", "readme"],
                bfsi_domain_focus="Document only system purpose, scope, terminology, and references supported by repository evidence.",
                validation_keywords=["purpose", "scope", "definitions", "references", "overview"],
                template_headings=["1.1. Purpose", "1.2. Scope", "1.3. Definitions, Acronyms, and Abbreviations", "1.4. References", "1.5. Overview"],
            ),
            ArchetypeSection(
                id="overall_system_description",
                title="2. Overall Description",
                description="Product perspective, functions, users, constraints, assumptions, and dependencies.",
                is_mandatory=True,
                code_evidence_targets=["architecture", "configs", "dependencies", "interfaces", "roles"],
                bfsi_domain_focus="Describe the repository's actual operating context and external interfaces; disclose undocumented assumptions.",
                validation_keywords=["product perspective", "functions", "users", "constraints", "dependencies"],
                template_headings=["2.1. Product Perspective", "2.2. Product Functions", "2.3. User Characteristics", "2.4. Constraints", "2.5. Assumptions and Dependencies"],
            ),
            ArchetypeSection(
                id="specific_requirements",
                title="3. Specific Requirements",
                description="External interfaces, functional behavior, performance targets, design constraints, and non-functional attributes.",
                is_mandatory=True,
                code_evidence_targets=["controllers", "services", "models", "validators", "configs", "tests"],
                bfsi_domain_focus="Derive testable requirements and measurable targets from code; never treat template examples as system facts.",
                validation_keywords=["interfaces", "functional requirements", "performance", "security", "reliability"],
                template_headings=["3.1. External Interface Requirements", "3.1.1. User Interfaces", "3.1.2. Hardware Interfaces", "3.1.3. Software Interfaces", "3.1.4. Communications Interfaces", "3.2. Functional Requirements", "3.2.1. Data Ingestion Engine (DIE)", "3.2.2. Algorithmic Risk Analytics Calculation (RAC)", "3.2.3. Process Orchestration (PRO)", "3.3. Performance Requirements", "3.4. Design Constraints", "3.5. Software System Non-Functional Attributes", "3.5.1. Reliability", "3.5.2. Availability", "3.5.3. Security", "3.5.4. Maintainability", "3.5.5. Portability"],
            ),
            ArchetypeSection(
                id="verification_matrix",
                title="4. Verification Matrix (Model Appendix)",
                description="Map each documented requirement to repository evidence and an explicit verification method.",
                is_mandatory=True,
                code_evidence_targets=["test_suites", "validators", "requirements", "symbols", "source_locations"],
                bfsi_domain_focus="Use tests, validators, and implementation evidence; mark unverifiable requirements as gaps.",
                validation_keywords=["requirement id", "verification method", "test", "analysis", "inspection"],
                template_headings=[],
            ),
        ],
        code_elements_answered=[
            "Controller endpoints and REST/gRPC contracts",
            "Input DTO validation constraints (@NotNull, @Min, Pydantic validators)",
            "Calculation functions (interest, fees, tax withholding)",
            "External HTTP/gRPC client integrations",
            "Error handling code and return status codes",
        ],
        mandatory_bfsi_rules=[
            "All functional requirements must be numbered (FR-01...) and verifiable.",
            "Monetary amounts must specify currency, precision, and rounding rules.",
            "Negative testing requirements (e.g. insufficient funds, expired tokens) must be specified.",
        ]
    ),

    # 5. BFSI Regulatory Compliance & Security Control Matrix
    "bfsi_compliance_security_matrix": KnowledgeArchetype(
        id="bfsi_compliance_security_matrix",
        name="BFSI Regulatory Compliance & Security Control Matrix",
        standard_norm="PCI-DSS v4.0, SOC 2 Type II, FFIEC IT Handbook, GDPR, PSD2 RTS (SCA)",
        category=ArchetypeCategory.REGULATORY_COMPLIANCE,
        bfsi_use_case="Cardholder Data Environment (CDE), Payment Tokenization Engine, Open Banking PSD2 Gateway, Banking PII Data Protection.",
        description="Detailed control mapping verifying compliance with financial security standards, identifying encryption algorithms, audit trails, access controls, and data protection mechanisms in code.",
        sections=[
            ArchetypeSection(
                id="compliance_scope",
                title="1. Regulatory Landscape & Scope Definition",
                description="Applicable banking regulations (PCI-DSS, SOC 2, PSD2, GDPR, FFIEC) and boundaries of regulated software components.",
                is_mandatory=True,
                code_evidence_targets=["modules", "network_configs", "security_rules"],
                bfsi_domain_focus="Cardholder Data Environment (CDE) scope reduction, PII boundary definition.",
                validation_keywords=["regulatory", "pci-dss", "soc 2", "psd2", "compliance"],
                template_headings=["1.1. System and Data Scope", "1.2. Applicable Standards and Control Mapping Basis"],
            ),
            ArchetypeSection(
                id="authentication_and_access_control",
                title="2. Authentication, Authorization & Identity Management (PCI-DSS Req 7 & 8)",
                description="Identity verification, Multi-Factor Authentication (MFA), Strong Customer Authentication (SCA), Role-Based Access Control (RBAC).",
                is_mandatory=True,
                code_evidence_targets=["auth_middleware", "jwt_validators", "rbac_annotations"],
                bfsi_domain_focus="Dynamic linking for payment authentication, session timeout, privileged account separation.",
                validation_keywords=["authentication", "authorization", "rbac", "mfa", "token"],
                template_headings=["2.1. Authentication and Credential Handling", "2.2. Authorization and Privilege Boundaries"],
            ),
            ArchetypeSection(
                id="cryptography_and_data_protection",
                title="3. Cryptographic Controls & Data Protection (PCI-DSS Req 3 & 4)",
                description="Encryption at rest (AES-256), encryption in transit (TLS 1.3), key management, and PAN/PII masking routines.",
                is_mandatory=True,
                code_evidence_targets=["crypto_calls", "cipher_configs", "masking_functions"],
                bfsi_domain_focus="PAN truncation (first 6, last 4), salt generation, secure key rotation.",
                validation_keywords=["encryption", "aes-256", "tls", "masking", "cryptography"],
                template_headings=["3.1. Encryption and Key Management", "3.2. Sensitive Data Exposure and Masking"],
            ),
            ArchetypeSection(
                id="audit_logging_and_tamper_evidence",
                title="4. Audit Trail, Logging & Tamper Evidence (PCI-DSS Req 10 / SOC 2)",
                description="Immutable audit logging of sensitive actions (logins, funds transfers, administrative changes), correlation IDs, and non-repudiation.",
                is_mandatory=True,
                code_evidence_targets=["audit_interceptors", "loggers", "event_publishers"],
                bfsi_domain_focus="Append-only audit logs, masking of cardholder/PII data in logs, NTP timestamp synchronization.",
                validation_keywords=["audit log", "audit trail", "tamper", "correlation id", "non-repudiation"],
                template_headings=["4.1. Security and Financial Event Logging", "4.2. Monitoring, Retention, and Access"],
            ),
            ArchetypeSection(
                id="vulnerability_management_and_secure_coding",
                title="5. Secure Coding Practices & Vulnerability Defense (PCI-DSS Req 6)",
                description="Defenses against SQL injection, Cross-Site Scripting (XSS), Insecure Direct Object References (IDOR), and rate limiting.",
                is_mandatory=True,
                code_evidence_targets=["orm_queries", "sanitizers", "rate_limiters", "security_findings"],
                bfsi_domain_focus="Parameterized queries, request payload size limits, anti-brute-force controls.",
                validation_keywords=["secure coding", "sql injection", "rate limit", "sanitization", "vulnerability"],
                template_headings=["5.1. Input, Query, and Output Protections", "5.2. Dependency and Vulnerability Management"],
            ),
            ArchetypeSection(
                id="compliance_traceability_matrix",
                title="6. Regulatory Requirement to Code Control Traceability Matrix",
                description="Tabular cross-reference matching standard control IDs to specific source code files, classes, and methods.",
                is_mandatory=True,
                code_evidence_targets=["symbols", "locations", "security_diagnostics"],
                bfsi_domain_focus="Demonstration of compliance for external banking auditors.",
                validation_keywords=["matrix", "control", "traceability", "standard", "code location"],
                template_headings=["6.1. Control-to-Code Traceability", "6.2. Findings and Remediation Priorities"],
            ),
        ],
        code_elements_answered=[
            "Security filters and interceptors",
            "Password hashing and cryptographic algorithms",
            "Data masking and sanitization utilities",
            "Audit logging calls and telemetry hooks",
            "Static security audit findings (Semgrep/OSV) integrated with code locations",
        ],
        mandatory_bfsi_rules=[
            "Must verify that primary account numbers (PAN) or passwords are never logged in plaintext.",
            "Must confirm parameterized SQL queries to guarantee injection prevention.",
            "Must provide explicit traceability table linking PCI-DSS/SOC2 controls to code files.",
        ]
    ),

    # 6. BCBS 239 Data Dictionary & Lineage Document
    "bcbs239_data_dictionary_lineage": KnowledgeArchetype(
        id="bcbs239_data_dictionary_lineage",
        name="Enterprise Financial Data Dictionary & Lineage (BCBS 239 Compliant)",
        standard_norm="BCBS 239 (Risk Data Aggregation & Risk Reporting) & DAMA-DMBOK2",
        category=ArchetypeCategory.DATA_GOVERNANCE,
        bfsi_use_case="Capital Adequacy Calculation, Liquidity Risk Reporting (LCR), Customer Master Data Governance, Financial Ledger Reconciliation.",
        description="Comprehensive data dictionary, schema definition, and end-to-end data lineage tracing financial data elements from ingress to persistence, aggregation, and reporting.",
        sections=[
            ArchetypeSection(
                id="data_governance_scope",
                title="1. Data Governance Framework & Entity Taxonomy",
                description="Scope of governed financial entities, classification (Confidential, Restricted, Public), and domain ownership.",
                is_mandatory=True,
                code_evidence_targets=["models", "entities", "schemas"],
                bfsi_domain_focus="Critical Risk Data Elements (CDEs) under BCBS 239.",
                validation_keywords=["governance", "taxonomy", "classification", "data entity"],
                template_headings=["1.1. Data Domains and Ownership", "1.2. Classification and Critical Data Elements"],
            ),
            ArchetypeSection(
                id="entity_relationship_model",
                title="2. Entity-Relationship Model & Schema Definitions",
                description="Formal schema definition of tables, entities, attributes, primary/foreign keys, nullability, precision, and constraints.",
                is_mandatory=True,
                code_evidence_targets=["orm_classes", "database_tables", "columns"],
                bfsi_domain_focus="High-precision monetary values (e.g. DECIMAL(18,4)), immutable transaction log tables.",
                validation_keywords=["schema", "table", "attribute", "primary key", "foreign key", "decimal"],
                template_headings=["2.1. Entities and Relationships", "2.2. Attribute Dictionary"],
            ),
            ArchetypeSection(
                id="data_lineage_traceability",
                title="3. End-to-End Data Lineage & Lifecycle Traceability",
                description="Tracing of data transformation from raw API ingestion through business validation, ledger calculation, and reporting storage.",
                is_mandatory=True,
                code_evidence_targets=["services", "pipelines", "mappers", "converters"],
                bfsi_domain_focus="Auditability of financial calculations, non-repudiation of risk figures.",
                validation_keywords=["data lineage", "transformation", "ingestion", "pipeline", "lifecycle"],
                template_headings=["3.1. Ingestion and Transformation", "3.2. Persistence, Aggregation, and Reporting"],
            ),
            ArchetypeSection(
                id="data_quality_and_invariants",
                title="4. Data Quality Rules & Validation Invariants",
                description="Integrity checks, valid domain ranges, currency codes (ISO 4217), country codes (ISO 3166), and reconciliation assertions.",
                is_mandatory=True,
                code_evidence_targets=["validators", "check_constraints", "assertions"],
                bfsi_domain_focus="Zero tolerance for data corruption, balance sheet equality (Debits == Credits).",
                validation_keywords=["data quality", "validation", "invariant", "reconciliation", "iso 4217"],
                template_headings=["4.1. Validation and Domain Constraints", "4.2. Reconciliation and Integrity"],
            ),
            ArchetypeSection(
                id="pii_and_retention_policy",
                title="5. Data Privacy (PII), Masking & Retention Policy",
                description="Identification of personally identifiable information (PII), masking rules, cryptographic hashing, and statutory retention schedules.",
                is_mandatory=True,
                code_evidence_targets=["annotations", "serializers", "masking_helpers"],
                bfsi_domain_focus="Banking secrecy laws, 7-year financial record retention requirements.",
                validation_keywords=["pii", "privacy", "retention", "masking", "gdpr"],
                template_headings=["5.1. Personal and Sensitive Data", "5.2. Retention, Deletion, and Data Residency"],
            ),
        ],
        code_elements_answered=[
            "ORM Entity definitions (SQLAlchemy, Hibernate/JPA, Django models)",
            "Data transfer objects (DTOs) and request/response models",
            "Field types, nullability, unique constraints, and indices",
            "Transformation functions (Data mappers, converters, serializers)",
        ],
        mandatory_bfsi_rules=[
            "All currency amounts must document data type precision (never float/double).",
            "Double-entry bookkeeping invariants (Sum of Debits == Sum of Credits) must be specified.",
            "End-to-end data lineage must trace source symbols to destination persistence tables.",
        ]
    ),

    # 7. Interface Control Document (ICD) & Financial API Specification
    "financial_api_specification": KnowledgeArchetype(
        id="financial_api_specification",
        name="Financial API Specification & Interface Control Document (ISO 20022 / OpenAPI 3.0)",
        standard_norm="OpenAPI 3.0 / 3.1 & ISO 20022 Financial Messaging Standard (pain / pacs / camt)",
        category=ArchetypeCategory.INTEGRATION_INTERFACE,
        bfsi_use_case="Open Banking PSD2 Payment Initiation (PISP) and Account Information (AISP) APIs, Corporate Treasury Host-to-Host Integration, Card Payment Gateways.",
        description="Rigorous Interface Control Document detailing endpoints, ISO 20022 message schemas, headers, idempotency requirements, signature validation, and error code dictionaries.",
        sections=[
            ArchetypeSection(
                id="api_overview_and_protocols",
                title="1. API Overview, Communication Protocols & SLA",
                description="Base URLs, protocols (HTTPS/REST, gRPC, WebSocket), authentication schemes (mTLS, OAuth2 Bearer), rate limits, and latency SLAs.",
                is_mandatory=True,
                code_evidence_targets=["routes", "controllers", "gateway_configs"],
                bfsi_domain_focus="Financial-grade API (FAPI) security profile, mutual TLS client authentication.",
                validation_keywords=["api", "protocol", "mtls", "oauth2", "sla", "rate limit"],
                template_headings=["1.1. API Boundary and Protocols", "1.2. Authentication, Limits, and Service Objectives"],
            ),
            ArchetypeSection(
                id="endpoint_catalog",
                title="2. Detailed Endpoint Catalog & Operation Contracts",
                description="Complete list of HTTP methods, URI paths, operation descriptions, path parameters, query parameters, and header specifications.",
                is_mandatory=True,
                code_evidence_targets=["route_handlers", "annotations", "decorators"],
                bfsi_domain_focus="Standard banking operations (e.g. POST /v1/payments, GET /v1/accounts/{id}/balance).",
                validation_keywords=["endpoint", "method", "path", "operation", "request", "response"],
                template_headings=["2.1. Endpoint Inventory", "2.2. Request and Response Contracts"],
            ),
            ArchetypeSection(
                id="iso20022_message_schemas",
                title="3. Payload Schemas & ISO 20022 Financial Message Mapping",
                description="JSON/XML payload structures, data types, required fields, and mapping to ISO 20022 messages (pain.001 Credit Transfer, pacs.008 Clearing, camt.053 Statement).",
                is_mandatory=True,
                code_evidence_targets=["schemas", "dtos", "models", "serializers"],
                bfsi_domain_focus="Debtor/Creditor agent BIC, IBAN format validation, remittance information.",
                validation_keywords=["iso 20022", "schema", "pain.001", "iban", "bic", "payload"],
                template_headings=["3.1. Payload Fields and Validation", "3.2. ISO 20022 Mapping"],
            ),
            ArchetypeSection(
                id="idempotency_and_headers",
                title="4. Idempotency, Request Tracking & Security Headers",
                description="Behavior of X-Idempotency-Key header, duplicate detection window, payload hash comparison, and X-Correlation-ID tracing.",
                is_mandatory=True,
                code_evidence_targets=["idempotency_handlers", "interceptors", "header_parsers"],
                bfsi_domain_focus="Guarantee against double-charging bank customers during network retries.",
                validation_keywords=["idempotency", "x-idempotency-key", "correlation id", "header", "retry"],
                template_headings=["4.1. Idempotency and Replay Behavior", "4.2. Correlation, Signatures, and Security Headers"],
            ),
            ArchetypeSection(
                id="error_handling_and_codes",
                title="5. Error Handling, RFC 7807 Problem Details & Error Code Dictionary",
                description="Standardized error response formats, HTTP status codes, business rejection codes, and remediation instructions.",
                is_mandatory=True,
                code_evidence_targets=["exception_handlers", "error_enums", "error_dtos"],
                bfsi_domain_focus="Financial error classifications (INSUFFICIENT_FUNDS, ACCOUNT_BLOCKED, EXCEEDED_LIMIT, SANCTIONS_REJECT).",
                validation_keywords=["error code", "rfc 7807", "exception", "insufficient funds", "rejection"],
                template_headings=["5.1. Error Response Contracts", "5.2. Financial Rejections and Retry Guidance"],
            ),
        ],
        code_elements_answered=[
            "Controller endpoints and HTTP method annotations",
            "Request and Response DTOs and JSON schema definitions",
            "Header validation routines (Idempotency-Key, Signature)",
            "Global exception handlers and ProblemDetail responses",
        ],
        mandatory_bfsi_rules=[
            "All mutating operations (POST, PUT, PATCH) must document idempotency key handling.",
            "Financial error responses must define standard machine-readable error codes.",
            "IBAN and BIC format validations must be specified.",
        ]
    ),

    # 8. Operational Runbook & Disaster Recovery Specification
    "operational_runbook_dr": KnowledgeArchetype(
        id="operational_runbook_dr",
        name="Operational Runbook & Disaster Recovery Specification (SRE / NIST SP 800-34)",
        standard_norm="NIST SP 800-34 Rev. 1 (Contingency Planning) & Google SRE Runbook Standard",
        category=ArchetypeCategory.OPERATIONS_RESILIENCE,
        bfsi_use_case="Payment Gateway Incident Response, High Availability Core Banking Failover, End-of-Day (EOD) Batch Settlement Failure, Dead-Letter Queue Drain Procedure.",
        description="Comprehensive technical runbook detailing system health monitoring, alert thresholds, failover procedures, circuit breakers, backup schedules, and step-by-step incident resolution workflows.",
        sections=[
            ArchetypeSection(
                id="system_overview_and_slos",
                title="1. System Health Indicators, SLOs & SLIs",
                description="Core metrics: Service Level Indicators (availability, latency, error rate, throughput), Service Level Objectives (99.99%), and health check probes.",
                is_mandatory=True,
                code_evidence_targets=["health_checks", "metrics", "probes"],
                bfsi_domain_focus="Payment authorization success rate (PASR), payment pipeline processing latency.",
                validation_keywords=["slo", "sli", "metric", "health check", "latency", "availability"],
                template_headings=["1.1. Health and Telemetry Endpoints", "1.2. SLI, SLO, and Alert Thresholds"],
            ),
            ArchetypeSection(
                id="circuit_breakers_and_rate_limits",
                title="2. Circuit Breakers, Bulkheads & Graceful Degradation",
                description="Resilience patterns implemented in code: circuit breaker thresholds, retry backoff strategies, fallback responses, and bulkheads.",
                is_mandatory=True,
                code_evidence_targets=["resilience_configs", "retries", "fallbacks", "circuit_breakers"],
                bfsi_domain_focus="Preventing cascading failures to central banking clearing networks during outages.",
                validation_keywords=["circuit breaker", "fallback", "retry", "backoff", "resilience"],
                template_headings=["2.1. Retry, Timeout, and Circuit-Breaker Behavior", "2.2. Fallbacks and Degraded Modes"],
            ),
            ArchetypeSection(
                id="incident_triage_and_alerts",
                title="3. Alert Taxonomy & Incident Triage Procedures",
                description="Severity levels (SEV-1 Critical Outage to SEV-3 Warning), on-call escalation paths, diagnostic logs, and root-cause analysis steps.",
                is_mandatory=True,
                code_evidence_targets=["logging_levels", "alert_rules", "telemetry"],
                bfsi_domain_focus="Immediate notification requirements to central bank regulators during payment rail disruptions.",
                validation_keywords=["incident", "alert", "triage", "severity", "escalation", "sev-1"],
                template_headings=["3.1. Alerts and Severity", "3.2. Diagnostic and Triage Steps"],
            ),
            ArchetypeSection(
                id="disaster_recovery_and_failover",
                title="4. Disaster Recovery, RTO/RPO & Active-Passive / Active-Active Failover",
                description="Step-by-step procedures for database failover, read-replica promotion, traffic redirection, and reconciliation of in-flight transactions.",
                is_mandatory=True,
                code_evidence_targets=["database_cluster_configs", "dns_routing", "replication"],
                bfsi_domain_focus="Recovery Time Objective (RTO <= 15 min), Recovery Point Objective (RPO == 0 for ledger data).",
                validation_keywords=["disaster recovery", "failover", "rto", "rpo", "replication", "backup"],
                template_headings=["4.1. Backup and Recovery Architecture", "4.2. RTO, RPO, and Failover Procedure", "4.3. Reconciliation After Recovery"],
            ),
            ArchetypeSection(
                id="eod_batch_and_dlq_recovery",
                title="5. Dead-Letter Queue (DLQ) Recovery & End-of-Day (EOD) Batch Operations",
                description="Procedures to inspect, replay, or quarantine poisoned financial messages, batch settlement execution, and ledger balance verification.",
                is_mandatory=True,
                code_evidence_targets=["queue_consumers", "dlq_handlers", "batch_jobs"],
                bfsi_domain_focus="Replaying failed settlement transactions without duplicating debit/credit postings.",
                validation_keywords=["dead-letter queue", "dlq", "batch", "eod", "replay", "settlement"],
                template_headings=["5.1. Queue and Batch Operations", "5.2. DLQ Inspection, Replay, and Reconciliation"],
            ),
        ],
        code_elements_answered=[
            "Health check endpoints (/health, /metrics)",
            "Circuit breaker and resilience decorators (e.g., tenacity, resilience4j)",
            "Queue consumer error and dead-letter queue handlers",
            "Database retry policies and transaction timeouts",
        ],
        mandatory_bfsi_rules=[
            "Must state RTO and RPO limits explicitly.",
            "DLQ replay procedure must guarantee idempotency to avoid double-crediting.",
            "Alert thresholds must define specific actions for on-call engineers.",
        ]
    ),
}


def get_archetype(archetype_id: str) -> KnowledgeArchetype:
    """Retrieve archetype by ID or raise KeyError."""
    if archetype_id not in ARCHETYPES_CATALOG:
        available = ", ".join(ARCHETYPES_CATALOG.keys())
        raise KeyError(f"Archetype '{archetype_id}' not found. Available archetypes: {available}")
    return ARCHETYPES_CATALOG[archetype_id]


def list_archetypes() -> list[dict[str, Any]]:
    """Return summary list of all registered archetypes."""
    return [
        {
            "id": a.id,
            "name": a.name,
            "standard_norm": a.standard_norm,
            "category": a.category.value,
            "bfsi_use_case": a.bfsi_use_case,
            "sections_count": len(a.sections),
            "mandatory_sections": [s.title for s in a.mandatory_sections],
        }
        for a in ARCHETYPES_CATALOG.values()
    ]

def construct_archetype_sections(markdown_template: str, logger: Any) -> list[ArchetypeSection]:
    """
    Construct a catalog of archetypes from a Markdown template.

    Args:
        markdown_template (str): The Markdown template content.
        logger (Any): Logger instance for logging information.

    Returns:
        list[ArchetypeSection]: A list of ArchetypeSection instances.
    """
    sections = []
    lines = markdown_template.splitlines()
    start: int | None = None
    title = ""
    for index, line in enumerate(lines):
        match = re.match(r"^#{1,9}\s+(\d+)(?:\.)?\s+(.+?)\s*$", line)
        if not match:
            continue
        if start is not None:
            sections.append((title, "\n".join(lines[start:index]).strip()))
        title = match.group(2).strip()
        start = index + 1
    if start is not None:
        sections.append((title, "\n".join(lines[start:]).strip()))
    logging.info(f"Template split into {len(sections)} sections: {[s[0] for s in sections]}")
    return sections
