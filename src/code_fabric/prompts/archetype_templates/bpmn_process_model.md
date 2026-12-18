# BPMN 2.0 Business Process Model & Execution Specification

## Template Use
Use this outline to document one repository process. The examples below are illustrative formatting only, not claims about the target system. Derive process behavior from source evidence; disclose anything the repository does not establish.

## 1. Process Overview & Domain Context
### 1.1 Purpose and Boundary
* **Instructions:** Name the process, its business purpose, initiating event, completion state, and scope boundaries. Distinguish implemented behavior from inferred business context.
* **Rules & Depth:** Cite source paths and symbols for triggers, handlers, and terminal outcomes. Do not invent actors, service levels, or transaction amounts.
* **Format:** Concise prose followed by a boundary table.
* **Illustrative Example:** A payment workflow starts at a documented API handler and ends after the ledger operation returns; include exact names only when found in evidence.

### 1.2 Trigger, Inputs, and Outputs
* **Instructions:** Identify event sources, request/message schemas, state changes, and observable results.
* **Rules & Depth:** Include configured queue names, API routes, and state fields only when present in repository evidence.
* **Format:** Input/process/output table with source references.

## 2. Process Participants, Pools & Swimlanes
### 2.1 Participants and Responsibilities
* **Instructions:** Separate human actors, internal services, external systems, and automated workers.
* **Rules & Depth:** Map each participant to a class, module, route, or external integration. Mark unknown ownership as undocumented.
* **Format:** Participant and responsibility matrix.

### 2.2 Pools, Lanes, and Handoffs
* **Instructions:** Describe process ownership and message handoffs across boundaries.
* **Rules & Depth:** Document maker-checker or approval controls only when implemented. Do not assume a human review lane.
* **Format:** Mermaid flowchart or sequence diagram plus a source-evidence table.

## 3. BPMN Workflow Specification (Mermaid / Process Graph)
### 3.1 Start, Intermediate, and End Events
* **Instructions:** Enumerate process start conditions, waits, callbacks, and completion conditions.
* **Rules & Depth:** Trace each event to its handler or state transition; distinguish synchronous calls from asynchronous messages.
* **Format:** Event table with event type, condition, and implementation reference.

### 3.2 End-to-End Process Flow
* **Instructions:** Show the implemented happy path and relevant branches in execution order.
* **Rules & Depth:** Mermaid nodes and edges must correspond to code paths and relationships. Label unsupported steps as gaps, not facts.
* **Format:** Mermaid diagram followed by a numbered narrative.

## 4. Service Tasks & Activity Catalog
### 4.1 Task Inventory
* **Instructions:** List service, script, user, and external-call tasks supported by the code.
* **Rules & Depth:** Include inputs, outputs, side effects, and calls only when evidenced.
* **Format:** Task matrix with symbol and file references.

### 4.2 Data and Transaction Effects
* **Instructions:** Explain persistence changes, transaction boundaries, emitted events, and idempotency behavior.
* **Rules & Depth:** Never claim atomicity, exactly-once delivery, or rollback unless implementation proves it.
* **Format:** Per-task effects table with explicit unknowns.

## 5. Decision Gateways & Business Rules Engine
### 5.1 Gateway Conditions
* **Instructions:** Document conditional branches and the predicates controlling them.
* **Rules & Depth:** Copy exact comparisons, constants, units, and default behavior from code. Do not invent thresholds.
* **Format:** Gateway, condition, true path, false path, and source table.

### 5.2 Financial and Compliance Rules
* **Instructions:** Explain any amount, currency, limit, eligibility, or screening rules implemented in the process.
* **Rules & Depth:** Identify rounding, precision, and currency handling only if present; label absent controls as gaps.
* **Format:** Rule matrix with implementation and test references.

## 6. Exception Handling & Saga Compensation
### 6.1 Failure Paths and Recovery
* **Instructions:** Cover exceptions, timeouts, retries, compensating actions, dead-letter handling, and operator intervention.
* **Rules & Depth:** Separate implemented recovery from recommended recovery. Cite exception handlers and retry configuration.
* **Format:** Failure trigger, detected condition, action, resulting state, and reference table.

### 6.2 Financial Consistency and Reconciliation
* **Instructions:** Describe how partial execution, duplicate delivery, or compensation affects financial state.
* **Rules & Depth:** Do not imply reversals or reconciliation guarantees without code evidence.
* **Format:** Scenario matrix; explicitly record unhandled failure modes.

## Evidence and Modeling Rules
1. Cite every process task, gateway, actor, and failure action to a source file or symbol.
2. Keep the Mermaid diagram consistent with the cited implementation.
3. Use unknown or not-found disclosures instead of placeholder values.
4. Treat example names and amounts as illustrative; never copy them as repository facts.

CRITICAL BFSI & GROUNDING RULES:
1. STRICT EVIDENCE FIDELITY: Describe ONLY workflows, activities, gateways, and state transitions evidenced in the supplied repository symbols and relationships. Never fabricate unevidenced external systems or service calls.
2. CITATION OF EVIDENCE: Cite the concrete file paths and symbols responsible for every task, gateway, or compensation event (e.g. `[src/payment/processor.py::execute_transfer]`).
3. EXECUTABLE BPMN CONVENTIONS: Use standard BPMN elements: Start Event, Service Task, User Task, Exclusive Gateway (XOR), Parallel Gateway (AND), Boundary Error Event, Compensation Intermediate Event, and End Event.
4. FINANCIAL SAGA & REVERSALS: For every mutating financial transaction, explicitly define the compensation/reversal logic (e.g. fund unlock, ledger credit memo, notification) evidenced in error handlers.
5. MERMAID WORKFLOW SPECIFICATION: Provide clear, valid Mermaid diagrams representing sequence or state diagrams for visual clarity.
6. GAP DISCLOSURE: If a transition or parameter cannot be deduced from code evidence, explicitly note: 'Evidence Gap: <detail> not defined in codebase.'
