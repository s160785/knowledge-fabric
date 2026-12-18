"""Catalog-independent document generation directly from Markdown templates."""

from dataclasses import dataclass
from datetime import datetime, timezone
import re
from pathlib import Path
from typing import Any
from uuid import uuid4

from code_fabric.storage.storage_manager import StorageManager, StorageResult
from code_fabric.utils.logging import get_logger
from code_fabric.validation.relevancy_harness import (
    ContextRelevancyHarness,
    ValidationReport,
)

logger = get_logger(__name__)

_PRIMARY_HEADING = re.compile(r"^#{2,6}\s+(\d+)\.?\s+(.+?)\s*$")
_NUMBERED_HEADING = re.compile(r"^#{1,6}\s+(\d+(?:\.\d+)*?)\.?\s+(.+?)\s*$")
_SCAFFOLD_MARKERS = (
    "[insert ",
    "* **instructions:**",
    "* **rules & depth:**",
    "* **financial business model:**",
)


@dataclass(frozen=True)
class TemplateSection:
    title: str
    body: str
    headings: list[str]


@dataclass
class TemplateGenerationResult:
    passed: bool
    template_id: str
    document_title: str
    content_markdown: str
    validation_report: ValidationReport
    storage_result: StorageResult | None
    retries_used: int
    error_message: str | None = None
    metadata_path: str | None = None


def _numbered_headings(markdown: str) -> list[str]:
    headings = []
    for line in markdown.splitlines():
        match = _NUMBERED_HEADING.match(line)
        if match:
            headings.append(f"{match.group(1)}. {match.group(2)}")
    return headings


def _parse_template(markdown: str) -> tuple[str, list[TemplateSection]]:
    title_match = re.search(r"^#\s+(.+?)\s*$", markdown, re.MULTILINE)
    if not title_match:
        raise ValueError("Template must contain a Markdown H1 document title")

    lines = markdown.splitlines()
    sections: list[TemplateSection] = []
    current_title: str | None = None
    body_start = 0

    for index, line in enumerate(lines):
        match = _PRIMARY_HEADING.match(line)
        if not match:
            continue
        if current_title is not None:
            body = "\n".join(lines[body_start:index]).strip()
            sections.append(TemplateSection(current_title, body, _numbered_headings(body)))
        current_title = f"{match.group(1)}. {match.group(2)}"
        body_start = index + 1

    if current_title is not None:
        body = "\n".join(lines[body_start:]).strip()
        sections.append(TemplateSection(current_title, body, _numbered_headings(body)))

    if not sections:
        raise ValueError("Template must contain at least one numbered primary section")
    return title_match.group(1), sections


def _normalized_heading(heading: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", heading.lower()).strip()


class TemplateDocumentGenerator:
    """Generate and validate documents from a Markdown template without catalog lookup."""

    def __init__(
        self,
        agent: Any,
        validation_harness: ContextRelevancyHarness | None = None,
        storage_manager: StorageManager | None = None,
        local_output_dir: str | Path = "./generated_documents",
    ) -> None:
        self.agent = agent
        self.validator = validation_harness or ContextRelevancyHarness()
        self.storage = storage_manager or StorageManager(local_output_dir=local_output_dir)

    def _generate_section(
        self,
        template_id: str,
        section: TemplateSection,
        repository_name: str,
        session_id: str,
        previous_context: str,
        feedback: list[str],
    ) -> tuple[str, list[dict[str, Any]]]:
        query = (
            f"Retrieve source evidence for {repository_name}, targeting document section "
            f"'{section.title}'. Return relevant symbols, paths, signatures, schemas, "
            "relationships, and tests. Do not infer absent implementation details."
        )
        response = self.agent.ask(query, session_id=session_id)
        if not isinstance(response, dict):
            response = {"answer": str(response), "evidence": []}
        evidence = response.get("evidence", [])
        if not isinstance(evidence, list):
            evidence = []
        evidence_text = str(evidence) if evidence else (
            "No structured repository evidence was returned. Disclose the evidence gap; "
            "do not infer implementation details from the repository name or path."
        )
        prompt = (
            f"Document template: {template_id}\n"
            f"Target repository: {repository_name} (metadata only, not implementation evidence)\n"
            f"Target section: {section.title}\n"
            f"Previous sections summary: {previous_context or 'None'}\n\n"
            "Repository evidence:\n"
            f"{evidence_text}\n\n"
            "Template section guidance (instructions and examples are not repository facts):\n"
            f"{section.body}\n\n"
            "Generate only this section body. Preserve each numbered subsection heading exactly. "
            "Treat template instructions and examples as guidance, not output. Cite code paths and "
            "symbols for implementation claims. If evidence is insufficient, disclose the gap.\n"
        )
        if feedback:
            prompt += "\nValidation feedback to address:\n" + "\n".join(f"- {item}" for item in feedback)

        if hasattr(self.agent, "_llm"):
            generated = self.agent._llm(
                [
                    {
                        "role": "system",
                        "content": (
                            "You generate evidence-grounded technical documents. Never invent "
                            "repository facts or copy illustrative template examples as facts."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
            )
        else:
            generated = response.get("answer", "")
        return str(generated), evidence

    def _validate_section(
        self,
        template_id: str,
        section: TemplateSection,
        content: str,
        evidence: list[dict[str, Any]],
    ) -> ValidationReport:
        relevancy, grounded, ungrounded = self.validator.validate_context_relevancy(content, evidence)
        actual_headings = {
            _normalized_heading(match.group(1))
            for line in content.splitlines()
            if (match := re.match(r"^#{1,6}\s+(.+?)\s*$", line.strip()))
        }
        missing = [
            f"Template heading: {heading}"
            for heading in section.headings
            if _normalized_heading(heading) not in actual_headings
        ]
        lower_content = content.lower()
        missing.extend(
            f"Template scaffold remains: {marker}"
            for marker in _SCAFFOLD_MARKERS
            if marker in lower_content
        )
        completeness = 0.0 if missing else 1.0
        composite = (
            self.validator.weight_relevancy * relevancy
            + self.validator.weight_completeness * completeness
            + self.validator.weight_domain
        )
        passed = (
            relevancy >= self.validator.relevancy_threshold
            and completeness >= self.validator.completeness_threshold
            and composite >= self.validator.composite_threshold
        )
        remediation = []
        if missing:
            remediation.append("Restore the required template headings and remove template scaffold text.")
        if ungrounded:
            remediation.append(f"Ground or remove {len(ungrounded)} unsupported claims.")
        return ValidationReport(
            archetype_id=template_id,
            document_title=section.title,
            passed=passed,
            composite_score=composite,
            context_relevancy_score=relevancy,
            completeness_score=completeness,
            bfsi_domain_score=1.0,
            grounded_claims=grounded,
            ungrounded_claims=ungrounded,
            missing_sections=missing,
            remediation_suggestions=remediation,
            details={"section": section.title, "expected_headings": section.headings},
        )

    def generate_document(
        self,
        template_path: str | Path,
        repository_name: str,
        session_id: str = "default",
        document_id: str | None = None,
        standard_norm: str = "",
        max_retries: int = 1,
        save_local: bool = True,
        save_cloud: bool = False,
    ) -> TemplateGenerationResult:
        """Generate a document directly from the supplied Markdown template."""
        if max_retries < 0:
            raise ValueError("max_retries must be zero or greater")
        template_path = Path(template_path)
        template_id = template_path.stem
        document_id = document_id or f"{repository_name}_{template_id}".replace("/", "_").replace(" ", "_").lower()
        document_title = f"{template_id}—{repository_name}"
        try:
            markdown = template_path.read_text(encoding="utf-8")
            title, sections = _parse_template(markdown)
            document_title = f"{title}—{repository_name}"
        except Exception as exc:
            failure_reason = f"Document generation failed while loading the template: {type(exc).__name__}: {exc}"
            report = ValidationReport(
                archetype_id=template_id,
                document_title=document_title,
                passed=False,
                composite_score=0.0,
                context_relevancy_score=0.0,
                completeness_score=0.0,
                bfsi_domain_score=0.0,
                missing_sections=[failure_reason],
                remediation_suggestions=["Provide a readable template with a title and numbered sections."],
                details={"stage": "template_load", "exception_type": type(exc).__name__},
            )
            metadata_path = self.storage.save_metadata(
                document_id=document_id,
                archetype_id=template_id,
                metadata={
                    "status": "GENERATION_FAILED",
                    "document_title": document_title,
                    "repository": repository_name,
                    "template_path": str(template_path),
                    "evidence": [],
                    "evidence_count": 0,
                    "validation_scores": {
                        "composite": 0.0,
                        "relevancy": 0.0,
                        "completeness": 0.0,
                        "domain": 0.0,
                    },
                    "validation_report": report.to_dict(),
                    "retries_used": 0,
                    "failure_reason": failure_reason,
                },
                session_id=session_id,
                save_local=save_local,
            )
            return TemplateGenerationResult(
                passed=False,
                template_id=template_id,
                document_title=document_title,
                content_markdown="",
                validation_report=report,
                storage_result=None,
                retries_used=0,
                error_message=failure_reason,
                metadata_path=metadata_path,
            )

        section_content: list[str] = []
        section_reports: list[ValidationReport] = []
        all_evidence: list[dict[str, Any]] = []
        generation_errors: list[str] = []
        retries_used = 0
        previous_context = ""

        for section in sections:
            feedback: list[str] = []
            for attempt in range(max_retries + 1):
                generation_error = None
                try:
                    content, evidence = self._generate_section(
                        template_id,
                        section,
                        repository_name,
                        session_id,
                        previous_context,
                        feedback,
                    )
                except Exception as exc:
                    generation_error = f"{type(exc).__name__}: {exc}"
                    generation_errors.append(f"{section.title}: {generation_error}")
                    content, evidence = "", []
                report = self._validate_section(template_id, section, content, evidence)
                if generation_error:
                    report.passed = False
                    report.missing_sections.append(f"Generation error: {generation_error}")
                    report.remediation_suggestions.append("Resolve the generation error and retry this section.")
                    report.details["generation_error"] = generation_error
                if report.passed:
                    break
                if attempt < max_retries:
                    retries_used += 1
                    causes = list(report.missing_sections)
                    causes.extend(f"Ungrounded claim: {claim}" for claim in report.ungrounded_claims[:3])
                    feedback = [*causes, *report.remediation_suggestions]
            section_content.append(content)
            section_reports.append(report)
            all_evidence.extend(evidence)
            previous_context += f"\n- {section.title}: {content[:180]}"

        document_parts = [f"# {document_title}"]
        if standard_norm:
            document_parts.append(f"\n**Governing Standard:** {standard_norm}")
        document_parts.extend([
            f"**Target System / Repository:** `{repository_name}`",
            f"**Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
            "\n## Table of Contents",
        ])
        for index, section in enumerate(sections, 1):
            document_parts.append(f"- [{section.title}](#section-{index})")
        for section_index, (section, content) in enumerate(zip(sections, section_content), 1):
            document_parts.extend([f"\n<a name='section-{section_index}'></a>", f"\n## {section.title}", content])
        output = "\n".join(document_parts)

        relevancy, grounded, ungrounded = self.validator.validate_context_relevancy(output, all_evidence)
        all_expected_headings = _numbered_headings(markdown)
        actual_headings = {
            _normalized_heading(match.group(1))
            for line in output.splitlines()
            if (match := re.match(r"^#{1,6}\s+(.+?)\s*$", line.strip()))
        }
        missing = [
            f"Template heading: {heading}"
            for heading in all_expected_headings
            if _normalized_heading(heading) not in actual_headings
        ]
        missing.extend(
            f"Template scaffold remains: {marker}"
            for marker in _SCAFFOLD_MARKERS
            if marker in output.lower()
        )
        completeness = 1.0 if not missing else 0.0
        domain = 1.0 if all(report.passed for report in section_reports) else 0.0
        composite = (
            self.validator.weight_relevancy * relevancy
            + self.validator.weight_completeness * completeness
            + self.validator.weight_domain * domain
        )
        passed = (
            all(report.passed for report in section_reports)
            and relevancy >= self.validator.relevancy_threshold
            and completeness >= self.validator.completeness_threshold
            and composite >= self.validator.composite_threshold
        )
        failures = [
            f"{report.document_title}: " + "; ".join(report.missing_sections + report.ungrounded_claims[:3])
            for report in section_reports if not report.passed
        ]
        report = ValidationReport(
            archetype_id=template_id,
            document_title=document_title,
            passed=passed,
            composite_score=composite,
            context_relevancy_score=relevancy,
            completeness_score=completeness,
            bfsi_domain_score=domain,
            grounded_claims=grounded,
            ungrounded_claims=ungrounded,
            missing_sections=missing + failures,
            remediation_suggestions=failures,
            details={"section_reports": [item.to_dict() for item in section_reports]},
        )

        storage_result = None
        metadata_path = None
        validation_scores = {
            "composite": report.composite_score,
            "relevancy": report.context_relevancy_score,
            "completeness": report.completeness_score,
            "domain": report.bfsi_domain_score,
        }
        metadata = {
            "status": "SUCCESS" if passed else "VALIDATION_FAILED",
            "document_title": document_title,
            "repository": repository_name,
            "template_path": str(template_path),
            "standard_norm": standard_norm,
            "evidence": all_evidence,
            "evidence_count": len(all_evidence),
            "validation_scores": validation_scores,
            "validation_report": report.to_dict(),
            "retries_used": retries_used,
            "section_count": len(sections),
            "generation_errors": generation_errors,
        }
        if passed:
            storage_result = self.storage.save(
                document_id=document_id,
                archetype_id=template_id,
                content=output,
                save_local=save_local,
                save_cloud=save_cloud,
                session_id=session_id,
                metadata=metadata,
            )
            if storage_result.local_path:
                metadata_path = str(Path(storage_result.local_path).with_suffix(".meta.json"))
        else:
            failure_reason = (
                "Template document failed section or document validation; it was not published. "
                + report.summary()
            )
            if generation_errors:
                failure_reason += " Generation errors: " + "; ".join(generation_errors)
            metadata["failure_reason"] = failure_reason
            metadata_path = self.storage.save_metadata(
                document_id=document_id,
                archetype_id=template_id,
                metadata=metadata,
                session_id=session_id,
                save_local=save_local,
            )
        return TemplateGenerationResult(
            passed=passed,
            template_id=template_id,
            document_title=document_title,
            content_markdown=output,
            validation_report=report,
            storage_result=storage_result,
            retries_used=retries_used,
            error_message=None if passed else failure_reason,
            metadata_path=metadata_path,
        )

    def generate(self, *args: Any, **kwargs: Any) -> TemplateGenerationResult:
        """Backward-compatible alias for :meth:`generate_document`."""
        return self.generate_document(*args, **kwargs)

    def generate_all_documents(
        self,
        template_dir: str | Path,
        repository_name: str,
        session_id: str = "default",
        standard_norm: str = "",
        max_retries: int = 1,
        save_local: bool = True,
        save_cloud: bool = False,
    ) -> list[TemplateGenerationResult]:
        """Generate documents for all Markdown templates in the specified directory."""
        template_dir = Path(template_dir)
        results: list[TemplateGenerationResult] = []
        for template_file in template_dir.glob("*.md"):
            try:
                result = self.generate_document(
                    template_path=template_file,
                    repository_name=repository_name,
                    session_id=session_id,
                    standard_norm=standard_norm,
                    max_retries=max_retries,
                    save_local=save_local,
                    save_cloud=save_cloud,
                )
                results.append(result)
            except Exception as e:
                logger.error(f"Failed to generate document from template {template_file}: {e}")
                results.append(TemplateGenerationResult(
                    passed=False,
                    template_id=template_file.stem,
                    document_title="",
                    content_markdown="",
                    validation_report=ValidationReport(
                        archetype_id=template_file.stem,
                        document_title="",
                        passed=False,
                        composite_score=0.0,
                        context_relevancy_score=0.0,
                        completeness_score=0.0,
                        bfsi_domain_score=0.0,
                        grounded_claims=[],
                        ungrounded_claims=[],
                        missing_sections=[str(e)],
                        remediation_suggestions=[],
                        details={},
                    ),
                    storage_result=None,
                    retries_used=0,
                    error_message=str(e),
                ))
        return results