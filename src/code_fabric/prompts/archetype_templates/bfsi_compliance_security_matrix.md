# BFSI Regulatory Compliance & Security Control Matrix

## Template Use
Assess controls visible in repository evidence; this document is not a certification or legal opinion. Map controls to standards cautiously, cite exact implementation evidence, and label gaps. Examples are illustrative only.

## 1. Regulatory Landscape & Scope Definition
### 1.1 System and Data Scope
* **Instructions:** Identify assessed modules, entry points, data flows, and trust boundaries.
* **Rules & Depth:** Do not assume a cardholder data environment or regulated scope without evidence. Distinguish repository scope from enterprise scope.
* **Format:** Scope statement, component list, and trust-boundary diagram.

### 1.2 Applicable Standards and Control Mapping Basis
* **Instructions:** List standards explicitly referenced by the project and controls that can be assessed from code.
* **Rules & Depth:** State that mappings are indicative unless validated by qualified compliance owners. Cite control identifiers only when the mapping is defensible.
* **Format:** Standard, version, relevant control, applicability, evidence status table.

## 2. Authentication, Authorization & Identity Management (PCI-DSS Req 7 & 8)
### 2.1 Authentication and Credential Handling
* **Instructions:** Describe login, token, password, MFA, service identity, and session handling found in code.
* **Rules & Depth:** Identify hashing and token validation details from implementation; never expose secrets or sample credentials.
* **Format:** Mechanism, location, control objective, gap table.

### 2.2 Authorization and Privilege Boundaries
* **Instructions:** Map roles, permissions, policy checks, and protected routes or operations.
* **Rules & Depth:** Do not claim RBAC, ABAC, least privilege, or segregation of duties without evidence.
* **Format:** Principal, permission, enforcement point, evidence matrix.

## 3. Cryptographic Controls & Data Protection (PCI-DSS Req 3 & 4)
### 3.1 Encryption and Key Management
* **Instructions:** Document encryption at rest and in transit, algorithms, TLS configuration, key storage, rotation, and certificate checks.
* **Rules & Depth:** Report exact algorithms and versions only when configured. Distinguish defaults from explicit settings.
* **Format:** Data state, mechanism, configuration, key lifecycle, source table.

### 3.2 Sensitive Data Exposure and Masking
* **Instructions:** Trace handling of PAN, PII, credentials, tokens, and financial data through logs, serialization, and persistence.
* **Rules & Depth:** Verify masking behavior in code and tests; do not infer protection from field names.
* **Format:** Data category, exposure path, protection, evidence, finding.

## 4. Audit Trail, Logging & Tamper Evidence (PCI-DSS Req 10 / SOC 2)
### 4.1 Security and Financial Event Logging
* **Instructions:** Identify logged events, actor attribution, timestamps, correlation identifiers, and sensitive fields.
* **Rules & Depth:** Do not describe logs as immutable or append-only unless storage and access controls demonstrate it.
* **Format:** Event type, producer, fields, destination, evidence table.

### 4.2 Monitoring, Retention, and Access
* **Instructions:** Document alerting, log access, retention, integrity checks, and monitoring configuration.
* **Rules & Depth:** Mark absent retention or alerting policies as gaps rather than inserting statutory periods.
* **Format:** Control matrix with implementation state and remediation evidence.

## 5. Secure Coding Practices & Vulnerability Defense (PCI-DSS Req 6)
### 5.1 Input, Query, and Output Protections
* **Instructions:** Assess validation, parameterized queries, output encoding, request limits, and error handling.
* **Rules & Depth:** Cite validators, query construction, serializers, and tests; avoid claiming absence of vulnerabilities from a narrow scan.
* **Format:** Threat/control/evidence/findings table.

### 5.2 Dependency and Vulnerability Management
* **Instructions:** Summarize dependency pinning, update workflows, security scanning, and resolved findings.
* **Rules & Depth:** Identify scan date and scope if available; do not invent scanner results.
* **Format:** Finding, severity, package or symbol, status, recommended action.

## 6. Regulatory Requirement to Code Control Traceability Matrix
### 6.1 Control-to-Code Traceability
* **Instructions:** Link each assessed control to concrete files, symbols, tests, and configuration.
* **Rules & Depth:** Distinguish implemented, partial, not found, and not assessed. A code reference alone does not prove control effectiveness.
* **Format:** Standard/control, objective, implementation, evidence, status, gap table.

### 6.2 Findings and Remediation Priorities
* **Instructions:** Summarize material weaknesses and prioritized corrective actions.
* **Rules & Depth:** Separate observed findings from recommendations; include impact and verification criteria.
* **Format:** Finding, risk, remediation, owner if known, validation method.

## Evidence and Compliance Rules
1. Cite every finding to the exact source file, symbol, configuration, or test.
2. Never claim certification, compliance, or complete coverage from code inspection alone.
3. Do not expose credentials or reproduce sensitive values.
4. Treat examples and control mappings as illustrative until evidenced and reviewed.

CRITICAL BFSI & GROUNDING RULES:
1. REGULATORY MAPPING: Map code implementations to specific control IDs (e.g. PCI-DSS Req 3.4 for encryption of PAN, Req 7.1 for RBAC, Req 10.2 for audit logs).
2. CODE EVIDENCE OF CONTROLS: Cite exact middleware, cipher suites, hashing algorithms, and sanitization functions in the codebase.
3. SENSITIVE DATA AUDITING: Verify and document how PII, Cardholder Data (PAN, CVV), and authentication tokens are masked or protected from log leakage.
4. DIAGNOSTIC FINDINGS: Incorporate static security findings (Semgrep/OSV) with clear remediation steps.