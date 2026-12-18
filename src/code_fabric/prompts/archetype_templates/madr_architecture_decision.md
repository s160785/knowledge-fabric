# Architecture Decision Record (ADR - MADR Standard)

## Template Use
This template records a decision that can be reconstructed from repository evidence. Do not invent an author, date, approval state, alternatives, or rationale. Any example is illustrative only.

## 1. Title, Status & Metadata
### 1.1 Decision Identity
* **Instructions:** Provide a concise decision title and stable identifier when repository history or project conventions supply one.
* **Rules & Depth:** Do not fabricate an ADR number or author. Use “not recorded” when metadata is absent.
* **Format:** Title, identifier, date, status, authors, and source fields.

### 1.2 Status and Change History
* **Instructions:** State whether the decision is proposed, accepted, deprecated, or superseded only when evidence supports the status.
* **Rules & Depth:** A current implementation does not prove formal approval.
* **Format:** Status statement and dated history table.

## 2. Context and Problem Statement
### 2.1 Technical and Business Context
* **Instructions:** Describe the problem, constraints, and conditions that led to the decision.
* **Rules & Depth:** Separate repository facts from inferred business drivers. Cite code, configuration, tests, and docs.
* **Format:** Problem narrative and context/evidence table.

### 2.2 Financial and Regulatory Context
* **Instructions:** Explain evidenced impacts on consistency, transaction correctness, auditability, latency, or compliance.
* **Rules & Depth:** Do not imply a regulatory obligation or financial risk unless documented or directly implemented.
* **Format:** Concern, evidence, impact, uncertainty matrix.

## 3. Decision Drivers & Quality Attributes
### 3.1 Drivers and Constraints
* **Instructions:** Rank the drivers that can be supported by repository evidence.
* **Rules & Depth:** Label priorities as inferred if the project does not state them explicitly.
* **Format:** Ordered driver list with evidence references.

### 3.2 Quality Attribute Trade-offs
* **Instructions:** Analyze consistency, availability, performance, security, maintainability, and operability where relevant.
* **Rules & Depth:** Avoid unsupported quantitative targets. State trade-offs rather than claiming universal benefits.
* **Format:** Attribute, decision implication, evidence, unresolved risk table.

## 4. Considered Options & Technical Alternatives
### 4.1 Alternatives Found in Evidence
* **Instructions:** List alternatives actually represented in code, configuration, history, tests, or documentation.
* **Rules & Depth:** Do not claim an option was evaluated merely because a dependency is absent.
* **Format:** Option, evidence of consideration, advantages, disadvantages.

### 4.2 Comparative Analysis
* **Instructions:** Compare alternatives against the decision drivers and BFSI concerns.
* **Rules & Depth:** Clearly mark analytical judgments that are not recorded in project artifacts.
* **Format:** Comparison matrix with evidence and confidence.

## 5. Decision Outcome & Justification
### 5.1 Selected Outcome
* **Instructions:** State the observed or documented choice and its scope.
* **Rules & Depth:** Cite implementation artifacts and distinguish the current state from a formal decision record.
* **Format:** Decision statement followed by implementation references.

### 5.2 Rationale and Financial Properties
* **Instructions:** Explain how the choice addresses drivers and affects financial correctness, consistency, and auditability.
* **Rules & Depth:** Do not claim ACID, idempotency, exactly-once, or zero data loss without direct evidence.
* **Format:** Rationale-to-driver table with evidence.

## 6. Consequences & Operational Impact
### 6.1 Positive and Negative Consequences
* **Instructions:** Record benefits, costs, risks, limitations, and rejected trade-offs.
* **Rules & Depth:** Label consequences inferred from implementation where they are not documented.
* **Format:** Positive, negative, and neutral consequence lists.

### 6.2 Operations, Migration, and Follow-up
* **Instructions:** Describe deployment, monitoring, recovery, migration, and future decision triggers supported by evidence.
* **Rules & Depth:** Do not prescribe operational procedures as though they already exist.
* **Format:** Action, owner if known, evidence, and trigger table.

## Evidence and ADR Rules
1. Cite the chosen implementation and each factual constraint.
2. Distinguish a reconstructed decision from a formally approved ADR.
3. Include uncertainty and missing decision history explicitly.
4. Do not copy illustrative examples as repository facts.

CRITICAL BFSI & GROUNDING RULES:
1. REAL ARCHITECTURAL RATIONALE: Reconstruct the architectural context, evaluated trade-offs, and decisions based on the technologies, libraries, and design patterns implemented in the code.
2. FINANCIAL TRADE-OFF ANALYSIS: Explicitly analyze the decision's impact on financial consistency (ACID vs BASE), latency, regulatory compliance, and operational complexity.
3. GROUNDED DECISION OUTCOME: Anchor the decision outcome to concrete implementation artifacts (classes, frameworks, configs) found in the repository evidence.
4. CLEAR CONSEQUENCES: List positive, negative, and neutral consequences, including operational runbook requirements.