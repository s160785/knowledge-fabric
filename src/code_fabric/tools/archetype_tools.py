"""Knowledge archetype document generation tools."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

from code_fabric.archetypes.catalog import ARCHETYPES_CATALOG, list_archetypes as catalog_list_archetypes
from code_fabric.storage.storage_manager import StorageManager
from code_fabric.utils.logging import get_logger, log_call
from code_fabric.validation.relevancy_harness import ContextRelevancyHarness
from code_fabric.wrapper.doc_generation_wrapper import CodeKnowledgeAgentWrapper
from code_fabric.wrapper.template_document_generator import TemplateDocumentGenerator

logger = get_logger(__name__)
TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "prompts" / "archetype_templates"


def get_wrapper(
    agent: Any,
    output_dir: str = "./generated_documents",
    relevancy_threshold: float = 0.70,
) -> CodeKnowledgeAgentWrapper:
    """Lazily build a CodeKnowledgeAgentWrapper around an agent instance."""
    validator = ContextRelevancyHarness(relevancy_threshold=relevancy_threshold)
    storage = StorageManager(local_output_dir=output_dir)
    return CodeKnowledgeAgentWrapper(
        agent=agent,
        validation_harness=validator,
        storage_manager=storage,
    )


def get_template_generator(
    agent: Any,
    output_dir: str = "./generated_documents",
    relevancy_threshold: float = 0.70,
) -> TemplateDocumentGenerator:
    """Build a TemplateDocumentGenerator with the standard tool dependencies."""
    validator = ContextRelevancyHarness(relevancy_threshold=relevancy_threshold)
    storage = StorageManager(local_output_dir=output_dir)
    return TemplateDocumentGenerator(
        agent=agent,
        validation_harness=validator,
        storage_manager=storage,
    )


def _generate_template_document(
    generator: TemplateDocumentGenerator,
    archetype_id: str,
    repository_name: str,
    max_retries: int,
    session_id: str,
    emit_event: Callable[[dict[str, Any]], None] | None = None
) -> dict[str, Any]:
    template_path = TEMPLATE_DIR / f"{archetype_id}.md"
    if not template_path.is_file():
        raise ValueError(f"Markdown template not found: {template_path}")

    if emit_event:
        emit_event({"type": "step", "step": f"Generating {archetype_id} for {repository_name}"})
    response = generator.generate_document(
        template_path=template_path,
        repository_name=repository_name,
        standard_norm=ARCHETYPES_CATALOG[archetype_id].standard_norm,
        max_retries=max_retries,
        session_id=session_id,
        save_local=True,
        save_cloud=False,
    )
    report = response.validation_report
    return {
        "status": "SUCCESS" if response.passed else "VALIDATION_FAILED",
        "archetype_id": response.template_id,
        "title": response.document_title,
        "is_success": response.passed,
        "retries_used": response.retries_used,
        "composite_score": round(report.composite_score, 3),
        "context_relevancy_score": round(report.context_relevancy_score, 3),
        "completeness_score": round(report.completeness_score, 3),
        "bfsi_domain_score": round(report.bfsi_domain_score, 3),
        "missing_sections": report.missing_sections,
        "local_path": response.storage_result.local_path if response.storage_result else None,
        "metadata_path": getattr(response, "metadata_path", None),
        "error_message": response.error_message,
        "validation_summary": report.summary(),
    }


@log_call(logger)
def list_archetypes() -> list[dict[str, Any]]:
    """Return a summary list of all available knowledge archetypes."""
    archetypes = catalog_list_archetypes()
    logger.info("Returning %d available archetypes", len(archetypes))
    return archetypes


@log_call(logger)
def generate_archetype_document(
    agent: Any,
    archetype_id: str,
    repository_name: str,
    output_dir: str = "./generated_documents",
    relevancy_threshold: float = 0.70,
    max_retries: int = 1,
    session_id: str = "default",
    generator_mode: str = "catalog",
    emit_event: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Generate, validate, and save a single knowledge archetype document.

    Args:
        agent: Agent instance used for context retrieval.
        archetype_id: One of the keys in ARCHETYPES_CATALOG (e.g. 'bpmn_process_model').
        repository_name: Human-readable name of the target repository or system.
        output_dir: Local directory where the validated document will be saved.
        relevancy_threshold: Minimum context relevancy score (0–1) to pass validation.
        max_retries: Number of self-correction retries if validation fails (default 1).
        session_id: Session ID used for progress messages in chat history.
        emit_event: Optional callback to emit events during generation.
    Returns:
        dict with keys: status, archetype_id, title, is_success,
        composite_score, local_path, error_message, validation_summary.
    """
    if archetype_id not in ARCHETYPES_CATALOG:
        available = ", ".join(ARCHETYPES_CATALOG.keys())
        raise ValueError(
            f"Unknown archetype '{archetype_id}'. Available archetypes: {available}"
        )

    if generator_mode == "template":
        template_generator = get_template_generator(
            agent=agent,
            output_dir=output_dir,
            relevancy_threshold=relevancy_threshold,
        )
        return _generate_template_document(
            generator=template_generator,
            archetype_id=archetype_id,
            repository_name=repository_name,
            max_retries=max_retries,
            session_id=session_id,
            emit_event=emit_event,
        )
    if generator_mode != "catalog":
        raise ValueError("generator_mode must be 'catalog' or 'template'")

    logger.info(
        "Starting archetype document generation archetype_id=%s repository=%s session_id=%s",
        archetype_id, repository_name, session_id,
    )

    wrapper = get_wrapper(agent=agent, output_dir=output_dir, relevancy_threshold=relevancy_threshold)
    response = wrapper.generate_document(
        archetype_id=archetype_id,
        repository_name=repository_name,
        save_local=True,
        save_cloud=False,
        max_retries=max_retries,
        session_id=session_id,
    )

    result: dict[str, Any] = {
        "status": response.status,
        "archetype_id": archetype_id,
        "title": response.document.title,
        "is_success": response.is_success,
        "retries_used": response.retries_used,
        "composite_score": round(response.validation_report.composite_score, 3),
        "context_relevancy_score": round(response.validation_report.context_relevancy_score, 3),
        "completeness_score": round(response.validation_report.completeness_score, 3),
        "bfsi_domain_score": round(response.validation_report.bfsi_domain_score, 3),
        "missing_sections": response.validation_report.missing_sections,
        "local_path": response.storage_result.local_path if response.storage_result else None,
        "metadata_path": getattr(response, "metadata_path", None),
        "error_message": response.error_message,
        "validation_summary": response.validation_report.summary(),
    }

    if response.is_success:
        logger.info(
            "Archetype document generated and saved archetype_id=%s local_path=%s",
            archetype_id, result["local_path"],
        )
    else:
        logger.warning(
            "Archetype document generation failed archetype_id=%s reason=%s",
            archetype_id, response.error_message,
        )

    return result


@log_call(logger)
def generate_all_archetype_documents(
    agent: Any,
    repository_name: str,
    output_dir: str = "./generated_documents",
    relevancy_threshold: float = 0.70,
    max_retries: int = 1,
    archetype_ids: list[str] | None = None,
    session_id: str = "default",
    generator_mode: str = "catalog",
    emit_event: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Generate, validate, and save all (or a subset of) knowledge archetype documents.

    Args:
        agent: Agent instance used for context retrieval.
        repository_name: Human-readable name of the target repository or system.
        output_dir: Local directory where validated documents will be saved.
        relevancy_threshold: Minimum context relevancy score (0–1).
        max_retries: Self-correction retries per archetype if validation fails.
        archetype_ids: Optional list of specific archetype IDs to generate.
                       Defaults to all 8 archetypes in the catalog.
        session_id: Session ID for progress tracking.
        emit_event: Optional callback to emit events during generation.

    Returns:
        dict with keys: total, passed, failed, output_dir, results (per-archetype summary).
    """
    targets = archetype_ids or list(ARCHETYPES_CATALOG.keys())
    logger.info(
        "Starting batch archetype generation for %d archetypes repository=%s session_id=%s",
        len(targets), repository_name, session_id,
    )

    if generator_mode == "template":
        template_generator = get_template_generator(
            agent=agent,
            output_dir=output_dir,
            relevancy_threshold=relevancy_threshold,
        )
        per_archetype = []
        passed = failed = 0
        for arch_id in targets:
            try:
                result = _generate_template_document(
                    generator=template_generator,
                    archetype_id=arch_id,
                    repository_name=repository_name,
                    max_retries=max_retries,
                    session_id=session_id,
                    emit_event=emit_event,
                )
                entry = {
                    "archetype_id": arch_id,
                    "title": result["title"],
                    "is_success": result["is_success"],
                    "composite_score": result["composite_score"],
                    "local_path": result["local_path"],
                    "metadata_path": result["metadata_path"],
                    "error_message": result["error_message"],
                }
            except Exception as exc:
                entry = {
                    "archetype_id": arch_id,
                    "title": ARCHETYPES_CATALOG[arch_id].name if arch_id in ARCHETYPES_CATALOG else arch_id,
                    "is_success": False,
                    "composite_score": 0.0,
                    "local_path": None,
                    "error_message": str(exc),
                }
            per_archetype.append(entry)
            if entry["is_success"]:
                passed += 1
            else:
                failed += 1

        return {
            "total": len(targets),
            "passed": passed,
            "failed": failed,
            "output_dir": str(output_dir),
            "results": per_archetype,
        }
    if generator_mode != "catalog":
        raise ValueError("generator_mode must be 'catalog' or 'template'")

    wrapper = get_wrapper(agent=agent, output_dir=output_dir, relevancy_threshold=relevancy_threshold)
    batch_results = wrapper.generate_all_documents(
        repository_name=repository_name,
        archetype_ids=targets,
        save_local=True,
        save_cloud=False,
        session_id=session_id,
    )

    per_archetype: list[dict[str, Any]] = []
    passed = 0
    failed = 0

    for arch_id, response in batch_results.items():
        entry: dict[str, Any] = {
            "archetype_id": arch_id,
            "title": response.document.title,
            "is_success": response.is_success,
            "composite_score": round(response.validation_report.composite_score, 3),
            "local_path": response.storage_result.local_path if response.storage_result else None,
            "error_message": response.error_message,
        }
        per_archetype.append(entry)
        if response.is_success:
            passed += 1
        else:
            failed += 1

    summary: dict[str, Any] = {
        "total": len(targets),
        "passed": passed,
        "failed": failed,
        "output_dir": str(output_dir),
        "results": per_archetype,
    }

    logger.info(
        "Batch archetype generation complete total=%d passed=%d failed=%d",
        len(targets), passed, failed,
    )
    return summary


@log_call(logger)
def detect_archetype_intent(question: str, repository_name: str = "") -> dict[str, Any] | None:
    """Detect if a question is requesting archetype document generation.

    Returns a dict with keys: tool, archetype_id (optional), repository_name (optional)
    or None if no archetype intent is detected.
    """
    q = question.lower().strip()

    # list intent
    list_patterns = [
        r"list\s+(all\s+)?archetype",
        r"show\s+(me\s+)?(all\s+)?archetype",
        r"what\s+archetype",
        r"available\s+archetype",
        r"which\s+archetype",
    ]
    if any(re.search(p, q) for p in list_patterns):
        return {"tool": "list_archetypes"}

    # generate-all intent
    generate_all_patterns = [
        r"generate\s+all\s+(archetype|document)",
        r"create\s+all\s+(archetype|document)",
        r"produce\s+all\s+(archetype|document)",
        r"run\s+all\s+archetype",
    ]
    if any(re.search(p, q) for p in generate_all_patterns):
        repo = extract_repo_name_from_question(question)
        return {"tool": "generate_all", "repository_name": repo}

    # generate-single intent — match archetype ID keywords
    archetype_keyword_map: dict[str, list[str]] = {
        "bpmn_process_model":            ["bpmn", "business process", "workflow model", "process model", "stp", "bpmn 2"],
        "togaf_architecture_doc":         ["togaf", "architecture definition", "architecture document", "add document", "enterprise architecture"],
        "madr_architecture_decision":     ["adr", "madr", "architecture decision", "decision record"],
        "ieee_srs_document":              ["srs", "software requirement", "ieee 830", "iso 29148", "requirements specification"],
        "bfsi_compliance_security_matrix": ["compliance matrix", "security matrix", "pci-dss", "pci dss", "soc 2", "regulatory compliance"],
        "bcbs239_data_dictionary_lineage": ["bcbs 239", "bcbs239", "data dictionary", "data lineage", "data governance"],
        "financial_api_specification":    ["api specification", "openapi", "iso 20022", "api spec", "interface control"],
        "operational_runbook_dr":         ["runbook", "disaster recovery", "operational runbook", "sre runbook", "dr plan"],
    }

    generate_single_patterns = [
        r"generate\s+(a\s+|an\s+|the\s+)?",
        r"create\s+(a\s+|an\s+|the\s+)?",
        r"produce\s+(a\s+|an\s+|the\s+)?",
        r"write\s+(a\s+|an\s+|the\s+)?",
        r"build\s+(a\s+|an\s+|the\s+)?",
    ]
    has_generate_verb = any(re.search(p, q) for p in generate_single_patterns)
    if not has_generate_verb:
        return None

    for arch_id, keywords in archetype_keyword_map.items():
        if any(kw in q for kw in keywords):
            if repository_name:
                repo = repository_name
            else:
                repo = extract_repo_name_from_question(question)
            return {"tool": "generate_single", "archetype_id": arch_id, "repository_name": repo}

    return None


def extract_repo_name_from_question(question: str) -> str:
    """Best-effort extraction of a repository or system name from the question."""
    patterns = [
        r"for\s+(?:the\s+)?(?:repo(?:sitory)?\s+)?['\"]?([A-Za-z0-9_\-\.]+)['\"]?",
        r"(?:repo(?:sitory)?|system|project)\s+['\"]?([A-Za-z0-9_\-\.]+)['\"]?",
    ]
    for pat in patterns:
        m = re.search(pat, question, re.IGNORECASE)
        if m:
            candidate = m.group(1).strip()
            # Exclude generic stopwords
            if candidate.lower() not in {"the", "a", "an", "this", "my", "our", "your"}:
                return candidate
    return "repository"


def doc_filename(local_path: str | None) -> str:
    """Extract just the filename from a local path, or return empty string."""
    if not local_path:
        return ""
    return Path(local_path).name


@log_call(logger)
def handle_archetype_intent(
    agent: Any,
    intent: dict[str, Any],
    original_question: str,
    session_id: str,
    on_event: Callable[[dict[str, Any]], None] | None = None,
    generator_mode: str = "catalog",
) -> dict[str, Any]:
    """Execute the detected archetype tool and format the result as a chat response."""
    def emit(event: dict[str, Any]) -> None:
        if on_event:
            try:
                on_event(event)
            except Exception:
                pass

    tool = intent["tool"]
    answer: str
    tool_result: dict[str, Any] | list[dict[str, Any]] = {}
    steps: list[str] = []
    documents: list[dict[str, Any]] = []

    # Reset per-request token counters on agent
    if hasattr(agent, "_usage_prompt_tokens"):
        agent._usage_prompt_tokens = 0
    if hasattr(agent, "_usage_completion_tokens"):
        agent._usage_completion_tokens = 0

    try:
        if tool == "list_archetypes":
            steps.append("Listing available archetypes")
            emit({"type": "step", "step": "Listing available archetypes"})
            archetypes = list_archetypes()
            lines = ["Here are the available knowledge archetypes:\n"]
            for a in archetypes:
                lines.append(
                    f"- **{a['name']}** (`{a['id']}`)\n"
                    f"  Standard: {a['standard_norm']}\n"
                    f"  Sections: {a['sections_count']} ({a.get('mandatory_sections', a['sections_count'])} mandatory)\n"
                )
            lines.append(
                "\nTo generate one, say:\n"
                "> *Generate a BPMN process model for my-repo*\n\n"
                "To generate all:\n"
                "> *Generate all archetype documents for my-repo*"
            )
            answer = "\n".join(lines)
            tool_result = archetypes
            steps.append(f"Found {len(archetypes)} archetypes")
            emit({"type": "step", "step": f"Found {len(archetypes)} archetypes"})

        elif tool == "generate_single":
            arch_id = intent["archetype_id"]
            repo = intent.get("repository_name") or "repository"
            steps.append(f"Generating {arch_id} for {repo}")
            emit({"type": "step", "step": f"Generating {arch_id} for {repo}"})
            logger.info("Tool: generate_archetype_document arch_id=%s repo=%s", arch_id, repo)
            result = generate_archetype_document(
                agent=agent,
                archetype_id=arch_id,
                repository_name=repo,
                session_id=session_id,
                generator_mode=generator_mode,
                emit_event=emit,
            )
            tool_result = result
            if result["is_success"]:
                steps.append("Validation passed")
                steps.append("Saved to disk")
                emit({"type": "step", "step": "Validation passed"})
                emit({"type": "step", "step": "Saved to disk"})
                documents.append({
                    "title": result["title"],
                    "archetype_id": arch_id,
                    "filename": doc_filename(result.get("local_path")),
                    "composite_score": result["composite_score"],
                })
                answer = (
                    f"✅ **{result['title']}** generated successfully.\n\n"
                    f"- Composite score: `{result['composite_score']}`  "
                    f"(Relevancy: `{result['context_relevancy_score']}`, "
                    f"Completeness: `{result['completeness_score']}`, "
                    f"Domain: `{result['bfsi_domain_score']}`)\n"
                    f"- Retries used: {result['retries_used']}\n"
                )
            else:
                missing = ", ".join(result["missing_sections"]) or "none"
                steps.append("Validation failed — missing sections detected")
                emit({"type": "step", "step": "Validation failed — missing sections detected"})
                answer = (
                    f"⚠️ Document generation for **{result['title']}** did not pass validation.\n\n"
                    f"- Composite score: `{result['composite_score']}` (threshold: 0.75)\n"
                    f"- Missing sections: {missing}\n"
                    f"- Reason: {result['error_message']}\n\n"
                    "Try asking a few questions about the repository first to load evidence "
                    "into the knowledge graph, then retry."
                )

        elif tool == "generate_all":
            repo = intent.get("repository_name") or "repository"
            total = len(ARCHETYPES_CATALOG)
            steps.append(f"Generating {total} archetype documents for {repo}")
            emit({"type": "step", "step": f"Generating {total} archetype documents for {repo}"})
            logger.info("Tool: generate_all_archetype_documents repo=%s", repo)
            summary = generate_all_archetype_documents(
                agent=agent,
                repository_name=repo,
                session_id=session_id,
                generator_mode=generator_mode,
                emit_event=emit,
            )
            tool_result = summary
            steps.append(f"Completed: {summary['passed']} passed, {summary['failed']} failed")
            emit({"type": "step", "step": f"Completed: {summary['passed']} passed, {summary['failed']} failed"})
            for r in summary["results"]:
                if r["is_success"]:
                    documents.append({
                        "title": r["title"],
                        "archetype_id": r["archetype_id"],
                        "filename": doc_filename(r.get("local_path")),
                        "composite_score": r["composite_score"],
                    })
            lines = [
                f"**Batch archetype generation complete** for `{repo}`\n",
                f"- Total: {summary['total']}  ✅ Passed: {summary['passed']}  ❌ Failed: {summary['failed']}\n\n",
                "| Archetype | Score | Status | Download |",
                "|-----------|-------|--------|----------|",
            ]
            for r in summary["results"]:
                icon = "✅" if r["is_success"] else "❌"
                dl = f"[Download](/api/documents/{doc_filename(r.get('local_path'))})" if r["is_success"] else "—"
                lines.append(
                    f"| {r['archetype_id']} | `{r['composite_score']}` | {icon} | {dl} |"
                )
            answer = "\n".join(lines)

        else:
            answer = "Unknown archetype tool requested."

    except Exception as exc:
        logger.error("Archetype tool execution failed tool=%s error=%s", tool, exc)
        answer = f"❌ Archetype generation failed: {exc}"
        tool_result = {"error": str(exc)}
        steps.append(f"Error: {exc}")
        emit({"type": "step", "step": f"Error: {exc}"})

    usage_model = getattr(agent, "_usage_model", getattr(agent, "model", "default"))
    prompt_tokens = getattr(agent, "_usage_prompt_tokens", 0)
    completion_tokens = getattr(agent, "_usage_completion_tokens", 0)
    usage = {
        "model": usage_model,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
    }
    emit({"type": "usage", "usage": usage})

    agent.memory.add_history(session_id, "user", original_question)
    agent.memory.add_history(session_id, "assistant", answer)

    emit({"type": "answer", "answer": answer, "evidence": tool_result if isinstance(tool_result, list) else [], "documents": documents, "steps": steps, "usage": usage})
    emit({"type": "done"})

    return {
        "question": original_question,
        "resolved_question": original_question,
        "answer": answer,
        "evidence": tool_result if isinstance(tool_result, list) else [],
        "tool_result": tool_result,
        "usage": usage,
        "steps": steps,
        "documents": documents,
    }
