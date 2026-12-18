"""Document Generation & Validation Wrapper around Code Knowledge Agent.

Coordinates:
1. Multi-section document generation for BFSI knowledge archetypes.
2. Context relevancy & evidence alignment validation via ValidationHarness.
3. Conditional persistence (local disk and/or cloud storage) only upon passing validation.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4

from code_fabric.archetypes.catalog import (
    ARCHETYPES_CATALOG,
    ArchetypeSection,
    KnowledgeArchetype,
    get_archetype,
)
from code_fabric.prompts.prompt_library import (
    build_agent_query_for_section,
    build_section_prompt,
    build_system_prompt,
    get_template_section_blocks,
    get_template_numbered_headings,
    load_markdown_template,
)
from code_fabric.storage.storage_manager import (
    CloudStorageProvider,
    StorageManager,
    StorageResult,
)
from code_fabric.utils.logging import get_logger
from code_fabric.validation.relevancy_harness import (
    ContextRelevancyHarness,
    ValidationReport,
)

logger = get_logger(__name__)


class KnowledgeAgentProtocol(Protocol):
    """Protocol for Code Knowledge Agent (e.g. RepoBAChatbot)."""

    def ask(self, question: str, session_id: str = "default") -> dict[str, Any]:
        ...


@dataclass
class GeneratedDocument:
    id: str
    archetype_id: str
    title: str
    standard_norm: str
    repository: str
    content_markdown: str
    sections: dict[str, str] = field(default_factory=dict)
    evidence_items: list[dict[str, Any]] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "archetype_id": self.archetype_id,
            "title": self.title,
            "standard_norm": self.standard_norm,
            "repository": self.repository,
            "sections_count": len(self.sections),
            "evidence_count": len(self.evidence_items),
            "created_at": self.created_at,
        }


@dataclass
class DocumentGenerationResponse:
    status: str  # "SUCCESS" or "VALIDATION_FAILED"
    document: GeneratedDocument
    validation_report: ValidationReport
    storage_result: StorageResult | None
    retries_used: int = 0
    error_message: str | None = None
    metadata_path: str | None = None

    @property
    def is_success(self) -> bool:
        return self.status == "SUCCESS" and self.validation_report.passed

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "is_success": self.is_success,
            "document": self.document.to_dict(),
            "validation_report": self.validation_report.to_dict(),
            "storage_result": self.storage_result.to_dict() if self.storage_result else None,
            "retries_used": self.retries_used,
            "error_message": self.error_message,
            "metadata_path": self.metadata_path,
        }


class CodeKnowledgeAgentWrapper:
    """Production wrapper around Code Knowledge Agent enforcing context relevancy & conditional persistence."""

    def __init__(
        self,
        agent: Any,
        validation_harness: ContextRelevancyHarness | None = None,
        storage_manager: StorageManager | None = None,
        local_output_dir: str | Path = "./generated_documents",
        cloud_provider: CloudStorageProvider | None = None,
    ) -> None:
        self.agent = agent
        self.validator = validation_harness or ContextRelevancyHarness()
        self.storage = storage_manager or StorageManager(
            local_output_dir=local_output_dir,
            cloud_provider=cloud_provider,
        )

    def _query_agent(self, question: str, session_id: str) -> dict[str, Any]:
        """Query agent handling both dictionary response and raw string response."""
        try:
            if hasattr(self.agent, "ask"):
                resp = self.agent.ask(question, session_id=session_id)
                if isinstance(resp, dict):
                    return resp
                return {"answer": str(resp), "evidence": []}
            elif callable(self.agent):
                resp = self.agent(question)
                if isinstance(resp, dict):
                    return resp
                return {"answer": str(resp), "evidence": []}
            else:
                raise AttributeError("Agent does not implement .ask() method or __call__")
        except Exception as e:
            logger.warning("Error querying code knowledge agent: %s", e)
            return {"answer": f"Error querying repository: {e}", "evidence": []}

    def _synthesize_section(
        self,
        archetype: KnowledgeArchetype,
        section_idx: int,
        section: Any,
        repository_name: str,
        previous_summary: str,
        session_id: str,
        remediation_hints: list[str] | None = None,
        template_guidance: str = "",
    ) -> tuple[str, list[dict[str, Any]]]:
        """Query agent for evidence, assemble prompt, and generate section content."""
        query = build_agent_query_for_section(archetype, section)
        agent_response = self._query_agent(query, session_id)

        evidence_items = agent_response.get("evidence", [])
        evidence_text = (
            json.dumps(evidence_items, indent=2, default=str)
            if evidence_items
            else "No structured repository evidence was returned for this retrieval. Treat implementation details as unknown and disclose the evidence gap."
        )

        section_prompt = build_section_prompt(
            archetype=archetype,
            section=section,
            code_evidence=evidence_text,
            repository_overview=f"Repository: {repository_name}",
            previous_context=previous_summary or "None",
            template_guidance=template_guidance,
        )

        if remediation_hints:
            section_prompt += (
                f"\n\nPRIOR VALIDATION FEEDBACK TO REMEDIATE:\n"
                + "\n".join(f"- {h}" for h in remediation_hints)
            )

        # Generate section via agent's LLM or agent's answer mechanism
        system_prompt = build_system_prompt(archetype.id)
        if hasattr(self.agent, "_llm"):
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": section_prompt},
            ]
            try:
                content = self.agent._llm(messages, temperature=0.1)
            except Exception as e:
                logger.warning("Agent _llm failed (%s); using answer fallback", e)
                content = agent_response.get("answer", "")
        else:
            # High-level agent: answer from targeted section query is already synthesized
            content = agent_response.get("answer", "")

        return content, evidence_items

    def generate_document(
        self,
        archetype_id: str,
        repository_name: str,
        document_id: str | None = None,
        save_local: bool = True,
        save_cloud: bool = True,
        max_retries: int = 1,
        session_id: str | None = None,
    ) -> DocumentGenerationResponse:
        """Generate, validate with context relevancy, and conditionally save a BFSI document."""
        session_id = session_id or uuid4().hex[:12]
        archetype = get_archetype(archetype_id)
        doc_id = document_id or f"{repository_name}_{archetype_id}".replace("/", "_").replace(" ", "_").lower()
        title = f"{archetype.name} — {repository_name}"

        retries = 0
        remediation_hints: list[str] = []
        template_blocks: list[tuple[str, str]] = []
        sections = archetype.sections
        markdown_template = load_markdown_template(archetype_id)
        if markdown_template:
            template_blocks = get_template_section_blocks(markdown_template, logger)
            if len(template_blocks) != len(archetype.sections):
                raise ValueError(
                    f"Markdown template primary sections for {archetype_id} must match the archetype section catalog"
                )
            sections = [
                ArchetypeSection(
                    id=f"ieee_section_{index + 1}",
                    title=title,
                    description=section.description,
                    is_mandatory=True,
                    code_evidence_targets=section.code_evidence_targets,
                    bfsi_domain_focus=section.bfsi_domain_focus,
                    validation_keywords=section.validation_keywords,
                    template_headings=section.template_headings,
                )
                for index, (section, (title, _)) in enumerate(zip(archetype.sections, template_blocks))
            ]

        total_section_retries = 0
        section_failures: list[dict[str, Any]] = []
        document_retry_limit = 0 if template_blocks else max_retries
        while retries <= document_retry_limit:
            logger.info("Generating %s (Attempt %d/%d)", title, retries + 1, max_retries + 1)
            sections_content: dict[str, str] = {}
            all_evidence: list[dict[str, Any]] = []
            running_summary = ""

            for idx, section in enumerate(sections):
                logger.info("Generating section [%d/%d]: %s", idx + 1, len(sections), section.title)
                section_retries = 0
                section_hints: list[str] | None = None
                while True:
                    sec_content, sec_evidence = self._synthesize_section(
                        archetype=archetype,
                        section_idx=idx,
                        section=section,
                        repository_name=repository_name,
                        previous_summary=running_summary,
                        session_id=session_id,
                        remediation_hints=(
                            section_hints
                            if template_blocks
                            else remediation_hints if retries > 0 else None
                        ),
                        template_guidance=template_blocks[idx][1] if template_blocks else "",
                    )
                    if not template_blocks:
                        break

                    section_report = self.validator.validate_section(
                        section_title=section.title,
                        section_content=sec_content,
                        evidence=sec_evidence,
                        expected_headings=get_template_numbered_headings(template_blocks[idx][1], logging=logger),
                        archetype=archetype,
                    )
                    if section_report.passed:
                        break

                    rca_items = list(section_report.missing_sections)
                    rca_items.extend(
                        f"Ungrounded claim: {claim}"
                        for claim in section_report.ungrounded_claims[:3]
                    )
                    rca = "; ".join(rca_items) or section_report.summary()
                    if section_retries >= max_retries:
                        section_failures.append({
                            "section": section.title,
                            "rca": rca,
                            "report": section_report,
                        })
                        break

                    section_retries += 1
                    total_section_retries += 1
                    section_hints = [
                        f"Root-cause analysis: {rca}",
                        *section_report.remediation_suggestions,
                    ]
                    logger.warning(
                        "Section validation failed for %s; retry %d/%d. RCA: %s",
                        section.title,
                        section_retries,
                        max_retries,
                        rca,
                    )
                sections_content[section.id] = sec_content
                all_evidence.extend(sec_evidence)
                running_summary += f"\n- {section.title}: {sec_content[:150]}..."

            # Assemble full markdown document
            doc_parts = [
                f"# {title}",
                f"\n**Governing Standard / Industry Norm:** {archetype.standard_norm}  ",
                f"**Domain & Use Case:** {archetype.bfsi_use_case}  ",
                f"**Target System / Repository:** `{repository_name}`  ",
                f"**Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
                "\n## Table of Contents",
            ]
            for sec in sections:
                doc_parts.append(f"- [{sec.title}](#{sec.id})")

            for sec in sections:
                doc_parts.append(f"\n<a name='{sec.id}'></a>")
                doc_parts.append(f"\n## {sec.title}")
                doc_parts.append(sections_content.get(sec.id, "Section content not generated."))

            full_markdown = "\n".join(doc_parts)

            generated_doc = GeneratedDocument(
                id=doc_id,
                archetype_id=archetype_id,
                title=title,
                standard_norm=archetype.standard_norm,
                repository=repository_name,
                content_markdown=full_markdown,
                sections=sections_content,
                evidence_items=all_evidence,
            )

            # -------------------------------------------------------------
            # Validate with Context Relevancy Harness
            # -------------------------------------------------------------
            logger.info("Validating document against context relevancy and archetype schema")
            validation_report = self.validator.validate_document(
                archetype_id=archetype_id,
                document_title=title,
                document_content=full_markdown,
                evidence=all_evidence,
            )
            if section_failures:
                failure_details = [
                    f"{item['section']}: {item['rca']}"
                    for item in section_failures
                ]
                validation_report.passed = False
                validation_report.missing_sections.extend(failure_details)
                validation_report.remediation_suggestions.extend(
                    f"Regenerate section {item['section']} after addressing: {item['rca']}"
                    for item in section_failures
                )
                validation_report.details["section_failures"] = failure_details

            # -------------------------------------------------------------
            # Check Validation Decision Gate
            # -------------------------------------------------------------
            if validation_report.passed:
                logger.info("Validation PASSED for %s! Proceeding to persistence.", doc_id)
                storage_result = self.storage.save(
                    document_id=doc_id,
                    archetype_id=archetype_id,
                    content=full_markdown,
                    save_local=save_local,
                    save_cloud=save_cloud,
                    metadata={
                        "status": "SUCCESS",
                        "document_title": title,
                        "repository": repository_name,
                        "standard_norm": archetype.standard_norm,
                        "evidence": all_evidence,
                        "evidence_count": len(all_evidence),
                        "validation_report": validation_report.to_dict(),
                        "retries_used": retries + total_section_retries,
                        "validation_scores": {
                            "composite": validation_report.composite_score,
                            "relevancy": validation_report.context_relevancy_score,
                            "completeness": validation_report.completeness_score,
                            "domain": validation_report.bfsi_domain_score,
                        },
                    },
                    session_id=session_id,
                )
                return DocumentGenerationResponse(
                    status="SUCCESS",
                    document=generated_doc,
                    validation_report=validation_report,
                    storage_result=storage_result,
                    retries_used=retries + total_section_retries,
                    metadata_path=(
                        str(Path(storage_result.local_path).with_suffix(".meta.json"))
                        if storage_result.local_path else None
                    ),
                )

            # If validation failed, collect remediation hints and retry if attempts remain
            logger.warning(
                "Validation FAILED (Attempt %d/%d): %s",
                retries + 1,
                max_retries + 1,
                validation_report.summary(),
            )
            remediation_hints = validation_report.remediation_suggestions
            retries += 1

        # All retries exhausted and validation still failed
        logger.error(
            "Document generation failed validation gates for %s after %d retries.",
            doc_id,
            max_retries,
        )
        retries_used = retries - 1 + total_section_retries
        failure_reason = (
            "Document failed context relevancy or schema completeness validation. "
            "Document was not published. " + validation_report.summary()
        )
        metadata_path = self.storage.save_metadata(
            document_id=doc_id,
            archetype_id=archetype_id,
            metadata={
                "status": "VALIDATION_FAILED",
                "document_title": title,
                "repository": repository_name,
                "standard_norm": archetype.standard_norm,
                "evidence": all_evidence,
                "evidence_count": len(all_evidence),
                "validation_report": validation_report.to_dict(),
                "validation_scores": {
                    "composite": validation_report.composite_score,
                    "relevancy": validation_report.context_relevancy_score,
                    "completeness": validation_report.completeness_score,
                    "domain": validation_report.bfsi_domain_score,
                },
                "retries_used": retries_used,
                "failure_reason": failure_reason,
            },
            session_id=session_id,
            save_local=save_local,
        )
        return DocumentGenerationResponse(
            status="VALIDATION_FAILED",
            document=generated_doc,
            validation_report=validation_report,
            storage_result=None,
            retries_used=retries_used,
            error_message=failure_reason,
            metadata_path=metadata_path,
        )

    def generate_all_documents(
        self,
        repository_name: str,
        archetype_ids: list[str] | None = None,
        save_local: bool = True,
        save_cloud: bool = True,
        session_id: str | None = None,
    ) -> dict[str, DocumentGenerationResponse]:
        """Generate and validate a suite of BFSI documents for a repository."""
        target_ids = archetype_ids or list(ARCHETYPES_CATALOG.keys())
        session_id = session_id or uuid4().hex[:12]
        results = {}
        for arch_id in target_ids:
            logger.info("Starting batch generation for archetype: %s", arch_id)
            resp = self.generate_document(
                archetype_id=arch_id,
                repository_name=repository_name,
                save_local=save_local,
                save_cloud=save_cloud,
                session_id=session_id,
            )
            results[arch_id] = resp
        return results