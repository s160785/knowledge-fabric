# Operational Runbook & Disaster Recovery Specification (SRE / NIST SP 800-34)

## Template Use
Describe operational behavior supported by the repository. Do not turn recommendations or illustrative thresholds into current procedures. Exact commands, thresholds, RTO/RPO, and recovery guarantees require evidence.

## 1. System Health Indicators, SLOs & SLIs
### 1.1 Health and Telemetry Endpoints
* **Instructions:** Inventory health checks, metrics, logs, traces, and readiness/liveness probes.
* **Rules & Depth:** Cite endpoint names and implementations; distinguish health status from full dependency health.
* **Format:** Signal, endpoint/source, measured condition, consumer, reference table.

### 1.2 SLI, SLO, and Alert Thresholds
* **Instructions:** Report service indicators, objectives, thresholds, and alert rules present in configuration.
* **Rules & Depth:** Do not invent availability or latency targets. Label missing objectives as unspecified.
* **Format:** Indicator, formula, target/threshold, window, source, gap matrix.

## 2. Circuit Breakers, Bulkheads & Graceful Degradation
### 2.1 Retry, Timeout, and Circuit-Breaker Behavior
* **Instructions:** Document retry counts, backoff, timeout values, breaker states, and reset behavior.
* **Rules & Depth:** Include exact configured values and failure conditions. Do not assume retries are safe for financial writes.
* **Format:** Dependency, control, configuration, trigger, source table.

### 2.2 Fallbacks and Degraded Modes
* **Instructions:** Explain fallback behavior, bulkheads, queued work, and limitations during dependency failures.
* **Rules & Depth:** Separate automatic behavior from operator recommendation; identify risks of stale or partial data.
* **Format:** Failure scenario, fallback, user impact, recovery condition, evidence.

## 3. Alert Taxonomy & Incident Triage Procedures
### 3.1 Alerts and Severity
* **Instructions:** List configured alerts, severity levels, escalation paths, and on-call ownership when present.
* **Rules & Depth:** Do not invent SEV labels, pager destinations, or regulatory notification duties.
* **Format:** Alert, trigger, severity, notification, source, missing details table.

### 3.2 Diagnostic and Triage Steps
* **Instructions:** Give safe, reproducible diagnostic steps grounded in available commands, endpoints, logs, and dashboards.
* **Rules & Depth:** Do not propose destructive commands or replay operations without documented safeguards. Redact secrets and customer data.
* **Format:** Symptom, checks, expected evidence, escalation condition.

## 4. Disaster Recovery, RTO/RPO & Active-Passive / Active-Active Failover
### 4.1 Backup and Recovery Architecture
* **Instructions:** Describe backups, replication, failover topology, recovery automation, and dependencies.
* **Rules & Depth:** Distinguish deployment configuration from verified recovery capability.
* **Format:** Component, backup/replication mechanism, recovery owner, source.

### 4.2 RTO, RPO, and Failover Procedure
* **Instructions:** State documented RTO/RPO objectives and evidenced failover steps.
* **Rules & Depth:** If targets or runbooks are absent, say they are not established. Do not promise zero data loss.
* **Format:** Scenario, RTO, RPO, trigger, steps, validation, evidence table.

### 4.3 Reconciliation After Recovery
* **Instructions:** Describe checks for in-flight transactions, duplicate processing, ledger consistency, and service restoration.
* **Rules & Depth:** Cite reconciliation code or tests; identify any manual decisions as recommendations.
* **Format:** Recovery checkpoint, verification, safe action, source.

## 5. Dead-Letter Queue (DLQ) Recovery & End-of-Day (EOD) Batch Operations
### 5.1 Queue and Batch Operations
* **Instructions:** Inventory queue consumers, dead-letter paths, scheduled jobs, and settlement/batch entry points.
* **Rules & Depth:** Include actual queue names and schedules only when configured.
* **Format:** Job/queue, trigger, input, output, failure destination, reference.

### 5.2 DLQ Inspection, Replay, and Reconciliation
* **Instructions:** Document implemented inspection, quarantine, replay, and deduplication behavior.
* **Rules & Depth:** Do not provide replay commands unless they exist and safety conditions are known. State idempotency evidence and gaps.
* **Format:** Failure class, inspection method, replay guard, reconciliation step, evidence.

## Evidence and Runbook Rules
1. Commands and procedures must be safe and traceable to repository configuration or documented operations.
2. Report configured thresholds exactly; mark missing RTO/RPO and SLOs as gaps.
3. Clearly distinguish current automated behavior from proposed operator guidance.
4. Treat examples and target values as illustrative only, not operational commitments.

CRITICAL BFSI & GROUNDING RULES:
1. ACTIONABLE RUNBOOK: Formulate step-by-step triage commands, log search queries, and recovery procedures for on-call engineers.
2. RESILIENCE CONTROLS: Document circuit breakers, retry backoffs, fallback paths, and dead-letter queue (DLQ) inspection/replay procedures.
3. QUANTITATIVE SLOS: Detail health check probes, SLA/SLO thresholds, and RTO/RPO commitments.
4. ZERO DATA LOSS: Emphasize idempotency during DLQ drain and reconciliation of in-flight settlement messages.