# Financial API Specification & Interface Control Document (ISO 20022 / OpenAPI 3.0)

## Template Use
Document interfaces implemented or declared by the repository. Do not fabricate endpoints, schemas, security guarantees, SLAs, or ISO 20022 mappings. Examples below are illustrative only.

## 1. API Overview, Communication Protocols & SLA
### 1.1 API Boundary and Protocols
* **Instructions:** Identify API applications, base paths, transports, listeners, and external integrations.
* **Rules & Depth:** Distinguish configured endpoints from deployment URLs. Cite routes and configuration.
* **Format:** Interface inventory with protocol, base path, purpose, and evidence.

### 1.2 Authentication, Limits, and Service Objectives
* **Instructions:** Document authentication, authorization, rate limits, timeouts, and latency objectives.
* **Rules & Depth:** Do not state an SLA or protocol security property unless defined and enforced.
* **Format:** Control, configured value, enforcement point, source, unknowns table.

## 2. Detailed Endpoint Catalog & Operation Contracts
### 2.1 Endpoint Inventory
* **Instructions:** List each endpoint’s method, path, operation, handler, and access controls.
* **Rules & Depth:** Include only implemented or explicitly declared routes; cite the handler symbol.
* **Format:** Method, URI, operation, handler, auth, source matrix.

### 2.2 Request and Response Contracts
* **Instructions:** Document parameters, headers, request bodies, response schemas, status codes, and validation.
* **Rules & Depth:** Preserve optionality, constraints, defaults, and exact types from schemas.
* **Format:** Per-operation request/response tables with schema references.

## 3. Payload Schemas & ISO 20022 Financial Message Mapping
### 3.1 Payload Fields and Validation
* **Instructions:** Describe JSON/XML fields, types, formats, required values, and validation behavior.
* **Rules & Depth:** Do not infer field semantics from similar names; cite the schema or serializer.
* **Format:** Field, type, required, constraints, source table.

### 3.2 ISO 20022 Mapping
* **Instructions:** Map supported payment or reporting fields to ISO 20022 concepts only when a defensible mapping exists.
* **Rules & Depth:** Mark mappings as exact, partial, inferred, or not established; do not claim scheme conformance without evidence.
* **Format:** Repository field, ISO 20022 element, mapping rationale, confidence, reference.

## 4. Idempotency, Request Tracking & Security Headers
### 4.1 Idempotency and Replay Behavior
* **Instructions:** Explain idempotency key names, storage, scope, TTL, payload comparison, and duplicate response behavior.
* **Rules & Depth:** State only behavior implemented in the request path and its tests. Do not promise exactly-once processing.
* **Format:** Request stage, key handling, duplicate behavior, evidence table.

### 4.2 Correlation, Signatures, and Security Headers
* **Instructions:** List correlation IDs, signatures, content-type requirements, and security-related headers.
* **Rules & Depth:** Distinguish required, optional, generated, and forwarded headers.
* **Format:** Header, direction, validation, purpose, implementation reference.

## 5. Error Handling, RFC 7807 Problem Details & Error Code Dictionary
### 5.1 Error Response Contracts
* **Instructions:** Document exception handlers, response envelopes, HTTP statuses, and machine-readable codes.
* **Rules & Depth:** Do not label responses RFC 7807 unless their structure conforms and is implemented.
* **Format:** Trigger, status, error schema, code, source.

### 5.2 Financial Rejections and Retry Guidance
* **Instructions:** Describe business rejection conditions and whether clients may safely retry.
* **Rules & Depth:** Explain idempotency and side effects before recommending retries; do not invent domain error codes.
* **Format:** Rejection, response, retry safety, reconciliation need table.

## Evidence and API Contract Rules
1. Trace each route and field to a handler, schema, serializer, or test.
2. Preserve exact request/response semantics and error behavior.
3. Clearly label unverified standards mappings and undocumented SLA/security properties.
4. Treat example routes and financial payloads as illustrative only.


CRITICAL BFSI & GROUNDING RULES:
1. CONTRACT RIGOR: Detail every endpoint, HTTP method, URI parameters, request/response headers, and body schemas.
2. IDEMPOTENCY SPECIFICATION: Specify the exact behavior of idempotency keys (e.g. `X-Idempotency-Key`), caching TTL, and duplicate collision responses.
3. FINANCIAL MESSAGING ALIGNMENT: Where payloads represent financial transfers, map fields to ISO 20022 equivalents (e.g. EndToEndId, DbtrAgt, CdtrAgt, InstdAmt).
4. ERROR DICTIONARY: Document standard RFC 7807 Problem Details and domain rejection codes.