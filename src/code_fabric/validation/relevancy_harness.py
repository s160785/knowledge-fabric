"""Context Relevancy & Quality Validation Harness for Code Knowledge Agent.

Validates generated BFSI documents against retrieved repository evidence,
structural archetype standards (BPMN, TOGAF, IEEE SRS, MADR, PCI-DSS, etc.),
and domain compliance rules.
"""

from dataclasses import dataclass, field
import json
import re
from typing import Any

from code_fabric.archetypes.catalog import KnowledgeArchetype, get_archetype
from code_fabric.prompts.prompt_library import (
    get_template_numbered_headings,
    load_archetype_template,
)
from code_fabric.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ValidationReport:
    archetype_id: str
    document_title: str
    passed: bool
    composite_score: float
    context_relevancy_score: float
    completeness_score: float
    bfsi_domain_score: float
    grounded_claims: list[str] = field(default_factory=list)
    ungrounded_claims: list[str] = field(default_factory=list)
    missing_sections: list[str] = field(default_factory=list)
    domain_rule_violations: list[str] = field(default_factory=list)
    remediation_suggestions: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def summary(self) -> str:
        status = "PASSED" if self.passed else "FAILED"
        return (
            f"Validation {status} (Composite: {self.composite_score:.2f}, "
            f"Relevancy: {self.context_relevancy_score:.2f}, "
            f"Completeness: {self.completeness_score:.2f}, "
            f"BFSI Domain: {self.bfsi_domain_score:.2f}) | "
            f"Grounded: {len(self.grounded_claims)}, Ungrounded: {len(self.ungrounded_claims)}, "
            f"Missing Sections: {len(self.missing_sections)}"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "archetype_id": self.archetype_id,
            "document_title": self.document_title,
            "passed": self.passed,
            "composite_score": round(self.composite_score, 4),
            "context_relevancy_score": round(self.context_relevancy_score, 4),
            "completeness_score": round(self.completeness_score, 4),
            "bfsi_domain_score": round(self.bfsi_domain_score, 4),
            "grounded_claims_count": len(self.grounded_claims),
            "ungrounded_claims_count": len(self.ungrounded_claims),
            "missing_sections": self.missing_sections,
            "domain_rule_violations": self.domain_rule_violations,
            "remediation_suggestions": self.remediation_suggestions,
            "details": self.details,
        }


class ContextRelevancyHarness:
    """Rigorous validation harness assessing Context Relevancy, Completeness, and BFSI Domain Invariants."""

    def __init__(
        self,
        relevancy_threshold: float = 0.70,
        completeness_threshold: float = 0.75,
        composite_threshold: float = 0.75,
        weight_relevancy: float = 0.45,
        weight_completeness: float = 0.35,
        weight_domain: float = 0.20,
    ) -> None:
        self.relevancy_threshold = relevancy_threshold
        self.completeness_threshold = completeness_threshold
        self.composite_threshold = composite_threshold
        self.weight_relevancy = weight_relevancy
        self.weight_completeness = weight_completeness
        self.weight_domain = weight_domain

    def _extract_evidence_tokens(self, evidence: list[dict[str, Any]] | str) -> set[str]:
        """Extract a canonical set of technical tokens, symbols, files, and keywords from evidence."""
        tokens = set()
        if not evidence:
            return tokens

        if isinstance(evidence, str):
            for word in re.findall(r"[a-zA-Z_][a-zA-Z0-9_./-]{2,}", evidence.lower()):
                tokens.add(word)
                if "/" in word:
                    tokens.add(word.split("/")[-1])
            return tokens

        for item in evidence:
            for key in (
                "symbol", "name", "file", "repository", "kind", "signature",
                "symbol_summary", "summary", "description", "evidence"
            ):
                val = item.get(key)
                if val and isinstance(val, str):
                    val_lower = val.lower().strip()
                    tokens.add(val_lower)
                    for word in re.findall(r"[a-zA-Z_][a-zA-Z0-9_./-]{2,}", val_lower):
                        tokens.add(word)
                        if "/" in word:
                            tokens.add(word.split("/")[-1])
            for rel in item.get("relationships", []):
                if isinstance(rel, dict):
                    for rkey in ("target", "kind", "summary", "relationship_summary"):
                        rval = rel.get(rkey)
                        if rval and isinstance(rval, str):
                            rval_lower = rval.lower().strip()
                            tokens.add(rval_lower)
                            for word in re.findall(r"[a-zA-Z_][a-zA-Z0-9_./-]{2,}", rval_lower):
                                tokens.add(word)
                                if "/" in word:
                                    tokens.add(word.split("/")[-1])
        return tokens

    def _extract_document_claims(self, document_content: str) -> list[str]:
        """Extract substantive technical claim sentences excluding markdown metadata, TOC, and anchors."""
        lines = document_content.splitlines()
        claims = []
        in_code_block = False

        for line in lines:
            line_str = line.strip()
            if not line_str:
                continue
            if line_str.startswith("```"):
                in_code_block = not in_code_block
                continue
            if in_code_block:
                continue

            # Skip document headings, TOC items, anchors, and document metadata
            if (
                line_str.startswith("#")
                or line_str.startswith("- [")
                or line_str.startswith("* [")
                or line_str.startswith("<a ")
                or line_str.startswith("</a>")
                or line_str.startswith("**Governing Standard")
                or line_str.startswith("**Domain & Use Case")
                or line_str.startswith("**Target System")
                or line_str.startswith("**Generated:")
                or line_str.startswith("## Table of Contents")
            ):
                continue

            sentences = re.split(r"(?<=[.!?])\s+", line_str)
            for s in sentences:
                s_clean = s.strip()
                if len(s_clean) >= 20 and not s_clean.startswith("- ["):
                    claims.append(s_clean)
        return claims

    def validate_context_relevancy(
        self,
        document_content: str,
        evidence: list[dict[str, Any]] | str,
    ) -> tuple[float, list[str], list[str]]:
        """Compute the ratio of technical claims supported by retrieved code evidence."""
        evidence_tokens = self._extract_evidence_tokens(evidence)
        claims = self._extract_document_claims(document_content)

        if not claims:
            return 0.0, [], ["Document contains no substantive claim sentences."]

        # If evidence is empty, claims cannot be grounded in repository code
        if not evidence_tokens:
            return 0.0, [], claims

        grounded = []
        ungrounded = []

        standard_exemptions = {
            "xor", "and", "or", "sla", "bpmn", "iso", "start_event", "end_event",
            "service_task", "sequence_diagram", "swimlane", "mermaid", "participant",
            "http", "post", "get", "put", "patch", "delete", "rfc", "json", "rest",
        }

        generic_words = {
            "the", "and", "this", "that", "with", "from", "for", "are", "which", "system",
            "provides", "contains", "following", "overview", "standard", "business", "service",
            "application", "component", "function", "module", "requirement", "process", "rule",
            "include", "includes", "participants", "executed", "triggers", "key", "tasks",
            "gateway", "evaluates", "decision", "handling", "exception", "state", "event",
            "when", "where", "into", "than", "more", "less", "under", "over", "each", "both",
        }

        for claim in claims:
            claim_lower = claim.lower()

            # 1. Direct match with exact tokens or paths from evidence
            has_direct_token = any(tok in claim_lower for tok in evidence_tokens if len(tok) >= 4)
            if has_direct_token:
                grounded.append(claim)
                continue

            # 2. Extract specific technical terms
            backticked = set(re.findall(r"`([^`]+)`", claim))
            paths = set(re.findall(r"[\w-]+\.[\w]+", claim))
            camel_or_snake = set(
                re.findall(r"\b[A-Z][a-zA-Z0-9]+[A-Z0-9][a-zA-Z0-9]*\b|\b[a-z]+_[a-z0-9_]+\b", claim)
            )

            explicit_identifiers = {x.lower().strip() for x in (backticked | paths | camel_or_snake)}
            tech_identifiers = explicit_identifiers - standard_exemptions

            if not tech_identifiers:
                # Check general words against evidence vocabulary
                words = set(re.findall(r"\b[a-zA-Z_][a-zA-Z0-9_]{3,}\b", claim_lower)) - generic_words
                matched_words = words & evidence_tokens
                if matched_words:
                    grounded.append(claim)
                else:
                    ungrounded.append(claim)
                continue

            # Check matching of technical identifiers against evidence tokens
            matched = {
                t for t in tech_identifiers
                if t in evidence_tokens or any(e in t or t in e for e in evidence_tokens)
            }
            unmatched = tech_identifiers - matched

            if not unmatched or (matched and len(matched) >= len(unmatched)):
                grounded.append(claim)
            else:
                ungrounded.append(claim)

        relevancy_score = len(grounded) / len(claims) if claims else 0.0
        return relevancy_score, grounded, ungrounded

    def validate_completeness(
        self,
        document_content: str,
        archetype: KnowledgeArchetype,
    ) -> tuple[float, list[str]]:
        """Validate presence and substance of mandatory sections from the archetype schema."""
        missing = []
        found_count = 0
        doc_lower = document_content.lower()

        if archetype.id == "ieee_srs_document":
            expected_headings = get_template_numbered_headings(
                load_archetype_template(archetype.id), logging=logger
            )
            actual_headings = {
                re.sub(r"[^a-z0-9]+", " ", heading.lower()).strip()
                for line in document_content.splitlines()
                if (match := re.match(r"^#{1,6}\s+(.+?)\s*$", line.strip()))
                for heading in [match.group(1)]
            }
            for heading in expected_headings:
                normalized = re.sub(r"[^a-z0-9]+", " ", heading.lower()).strip()
                if normalized in actual_headings:
                    found_count += 1
                else:
                    missing.append(f"Template heading: {heading}")

            scaffold_markers = (
                "[insert financial system name]",
                "* **instructions:**",
                "* **rules & depth:**",
                "* **financial business model:**",
            )
            for marker in scaffold_markers:
                if marker in doc_lower:
                    missing.append(f"Template scaffold remains: {marker}")

            completeness_score = found_count / len(expected_headings) if expected_headings else 1.0
            if any(item.startswith("Template scaffold remains:") for item in missing):
                completeness_score = 0.0
            return completeness_score, missing

        for section in archetype.mandatory_sections:
            section_keywords = [
                w.lower()
                for w in re.findall(r"\b[a-zA-Z]{4,}\b", section.title)
                if w.lower() not in {"section", "part", "document"}
            ]
            matches_title = any(kw in doc_lower for kw in section_keywords)

            if matches_title:
                found_count += 1
            else:
                missing.append(section.title)

        completeness_score = found_count / len(archetype.mandatory_sections) if archetype.mandatory_sections else 1.0
        return completeness_score, missing

    def validate_section(
        self,
        section_title: str,
        section_content: str,
        evidence: list[dict[str, Any]] | str,
        expected_headings: list[str],
        archetype: KnowledgeArchetype,
    ) -> ValidationReport:
        """Validate one generated section against its template outline and evidence."""
        relevancy_score, grounded, ungrounded = self.validate_context_relevancy(
            section_content, evidence
        )
        actual_headings = {
            re.sub(r"[^a-z0-9]+", " ", match.group(1).lower()).strip()
            for line in section_content.splitlines()
            if (match := re.match(r"^#{1,6}\s+(.+?)\s*$", line.strip()))
        }
        missing_sections = [
            f"Template heading: {heading}"
            for heading in expected_headings
            if re.sub(r"[^a-z0-9]+", " ", heading.lower()).strip() not in actual_headings
        ]
        scaffold_markers = (
            "[insert ",
            "* **instructions:**",
            "* **rules & depth:**",
            "* **financial business model:**",
        )
        section_lower = section_content.lower()
        missing_sections.extend(
            f"Template scaffold remains: {marker}"
            for marker in scaffold_markers
            if marker in section_lower
        )

        completeness_score = 1.0 if not missing_sections else 0.0
        composite_score = (
            self.weight_relevancy * relevancy_score
            + self.weight_completeness * completeness_score
            + self.weight_domain
        )
        passed = (
            relevancy_score >= self.relevancy_threshold
            and completeness_score >= self.completeness_threshold
            and composite_score >= self.composite_threshold
        )
        remediations = []
        if missing_sections:
            remediations.append("Restore the required template headings and remove all template scaffolding.")
        if ungrounded:
            remediations.append(
                f"Ground or remove {len(ungrounded)} claims that are unsupported by repository evidence."
            )

        return ValidationReport(
            archetype_id=archetype.id,
            document_title=section_title,
            passed=passed,
            composite_score=composite_score,
            context_relevancy_score=relevancy_score,
            completeness_score=completeness_score,
            bfsi_domain_score=1.0,
            grounded_claims=grounded,
            ungrounded_claims=ungrounded,
            missing_sections=missing_sections,
            remediation_suggestions=remediations,
            details={"section": section_title, "expected_headings": expected_headings},
        )

    def validate_bfsi_domain_rules(
        self,
        document_content: str,
        archetype: KnowledgeArchetype,
    ) -> tuple[float, list[str]]:
        """Verify presence of required BFSI invariants (idempotency, ACID, audit trail, masking)."""
        violations = []
        doc_lower = document_content.lower()
        passed_rules = 0
        total_rules = len(archetype.mandatory_bfsi_rules)

        if total_rules == 0:
            return 1.0, []

        check_patterns = {
            "rollback/compensation": ["rollback", "compensat", "revers", "saga", "refund", "undone"],
            "quantitative thresholds": ["threshold", "limit", ">", "<", "amount", "sla", "ms", "second", "dollar", "usd"],
            "segregation": ["maker", "checker", "review", "approval", "role", "permission", "segregation", "rbac"],
            "acid": ["acid", "transaction", "isolation", "atomic", "commit", "lock", "consistency"],
            "idempotency": ["idempotent", "idempotency", "x-idempotency", "deduplicat", "duplicate", "replay"],
            "precision": ["precision", "decimal", "scale", "cent", "bigdecimal", "integer"],
            "audit": ["audit", "log", "trail", "immutable", "telemetry", "trace"],
            "masking": ["mask", "hash", "token", "pci", "pan", "truncate", "redact", "encrypt"],
        }

        for rule in archetype.mandatory_bfsi_rules:
            rule_lower = rule.lower()
            matched = False
            for key, patterns in check_patterns.items():
                if key in rule_lower:
                    if any(p in doc_lower for p in patterns):
                        matched = True
                        break
            if not matched:
                rule_words = [
                    w for w in re.findall(r"\b[a-z]{5,}\b", rule_lower)
                    if w not in {"every", "must", "state", "which", "should"}
                ]
                if any(w in doc_lower for w in rule_words):
                    matched = True

            if matched:
                passed_rules += 1
            else:
                violations.append(f"Unsatisfied BFSI Domain Rule: {rule}")

        domain_score = passed_rules / total_rules if total_rules else 1.0
        return domain_score, violations

    def validate_document(
        self,
        archetype_id: str,
        document_title: str,
        document_content: str,
        evidence: list[dict[str, Any]] | str,
    ) -> ValidationReport:
        """Run full validation harness across context relevancy, completeness, and BFSI rules."""
        archetype = get_archetype(archetype_id)

        # 1. Context Relevancy
        relevancy_score, grounded, ungrounded = self.validate_context_relevancy(document_content, evidence)

        # 2. Schema Completeness
        completeness_score, missing_sections = self.validate_completeness(document_content, archetype)

        # 3. BFSI Domain Rules
        domain_score, violations = self.validate_bfsi_domain_rules(document_content, archetype)

        # 4. Composite Score
        composite_score = (
            (self.weight_relevancy * relevancy_score)
            + (self.weight_completeness * completeness_score)
            + (self.weight_domain * domain_score)
        )

        passed = (
            composite_score >= self.composite_threshold
            and relevancy_score >= self.relevancy_threshold
            and completeness_score >= self.completeness_threshold
            and len(missing_sections) == 0
        )

        remediations = []
        if relevancy_score < self.relevancy_threshold:
            remediations.append(
                f"Context relevancy score ({relevancy_score:.2f}) is below threshold ({self.relevancy_threshold:.2f}). "
                f"Remove {len(ungrounded)} ungrounded or fabricated assertions."
            )
        if missing_sections:
            remediations.append(f"Incorporate missing mandatory sections: {', '.join(missing_sections)}.")
        if violations:
            remediations.append(f"Address BFSI domain violations: {'; '.join(violations[:3])}.")

        report = ValidationReport(
            archetype_id=archetype_id,
            document_title=document_title,
            passed=passed,
            composite_score=composite_score,
            context_relevancy_score=relevancy_score,
            completeness_score=completeness_score,
            bfsi_domain_score=domain_score,
            grounded_claims=grounded,
            ungrounded_claims=ungrounded,
            missing_sections=missing_sections,
            domain_rule_violations=violations,
            remediation_suggestions=remediations,
            details={
                "total_claims": len(grounded) + len(ungrounded),
                "relevancy_threshold": self.relevancy_threshold,
                "completeness_threshold": self.completeness_threshold,
                "composite_threshold": self.composite_threshold,
            },
        )
        logger.info("Validation completed for %s: %s", archetype_id, report.summary())
        return report