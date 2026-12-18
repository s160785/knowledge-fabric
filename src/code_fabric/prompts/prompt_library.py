"""Prompt Library for BFSI Knowledge Archetype Document Generation.

Engineered prompt sets for generating standard-compliant documents and sections
(BPMN 2.0, TOGAF 10, MADR, IEEE 29148 / 830, PCI-DSS, BCBS 239, ISO 20022, Runbook).
"""

import re
from pathlib import Path
from typing import Any
from code_fabric.archetypes.catalog import ArchetypeSection, KnowledgeArchetype


_ARCHETYPE_TEMPLATES_DIR = Path(__file__).parent / "archetype_templates"


def load_archetype_template(archetype_id: str) -> str:
    for suffix in (".md", ".txt"):
        path = _ARCHETYPE_TEMPLATES_DIR / f"{archetype_id}{suffix}"
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    return ""


def load_markdown_template(archetype_id: str) -> str:
    path = _ARCHETYPE_TEMPLATES_DIR / f"{archetype_id}.md"
    return path.read_text(encoding="utf-8").strip() if path.is_file() else ""


def _load_system_prompt(archetype_id: str) -> str:
    path = _ARCHETYPE_TEMPLATES_DIR / f"{archetype_id}.txt"
    return path.read_text(encoding="utf-8").strip() if path.is_file() else ""


def get_template_section_blocks(template: str, logging: Any) -> list[tuple[str, str]]:
    """Split Markdown at numbered top-level section headings."""
    lines = template.splitlines()
    sections: list[tuple[str, str]] = []
    start: int | None = None
    title = ""
    for index, line in enumerate(lines):
        match = re.match(r"^#{1,9}\s+(\d+)(?:\.)?\s+(.+?)\s*$", line)
        if not match:
            continue
        if start is not None:
            sections.append((title, "\n".join(lines[start:index]).strip()))
        title = f"{match.group(1)}. {match.group(2)}"
        start = index + 1
    if start is not None:
        sections.append((title, "\n".join(lines[start:]).strip()))
    logging.info(f"Template split into {len(sections)} sections: {[s[0] for s in sections]}")
    return sections


def get_template_numbered_headings(template: str, logging: Any) -> list[str]:
    """Return every numbered Markdown heading in a template."""
    headings = []
    for line in template.splitlines():
        match = re.match(r"^#{1,9}\s+(\d+(?:\.\d+)*)(?:\.)?\s+(.+?)\s*$", line)
        if match:
            headings.append(f"{match.group(1)}. {match.group(2)}")
    logging.info(f"Template contains {len(headings)} numbered headings: {headings}")
    return headings


MASTER_SYSTEM_PROMPTS: dict[str, str] = {
    archetype_id: _load_system_prompt(archetype_id)
    for archetype_id in (
        "bpmn_process_model",
        "togaf_architecture_doc",
        "madr_architecture_decision",
        "ieee_srs_document",
        "bfsi_compliance_security_matrix",
        "bcbs239_data_dictionary_lineage",
        "financial_api_specification",
        "operational_runbook_dr",
    )
}


SECTION_PROMPT_TEMPLATE = """Document Type: {archetype_name}
Governing Standard: {standard_norm}
Target Section: {section_title}
Section Objective: {section_description}
BFSI Domain Focus: {bfsi_domain_focus}

----------------------------------------------------------------------
REPOSITORY & GRAPH CODE EVIDENCE (Ground Truth):
{code_evidence}
----------------------------------------------------------------------

REPOSITORY OVERVIEW:
{repository_overview}

MANDATORY BFSI & ARCHITECTURAL INSTRUCTIONS FOR THIS SECTION:
{mandatory_instructions}

PREVIOUS DOCUMENT SECTIONS SUMMARY (For Continuity):
{previous_context}

TEMPLATE SECTION GUIDANCE (Structure and requirements; examples are not repository facts):
{template_guidance}

When template guidance is provided, preserve every numbered subsection heading and its nesting. Treat instructions, rules, and format notes as authoring guidance, not document text. Treat business-model examples as illustrative only; never copy their claims or values as repository facts. Return only the target section body, without repeating its primary heading.

Repository names and paths are identifying metadata, not evidence of the system's language, framework, architecture, interfaces, or behavior. State a repository-specific fact only when it is supported by the code evidence above. If structured evidence is absent or insufficient, document the gap instead of inferring a likely implementation.

OUTPUT FORMAT REQUIREMENTS:
1. Deliver comprehensive, production-quality technical documentation in standard GitHub-flavored Markdown.
2. Use precise tables, code signature references, and Mermaid diagrams where applicable.
3. Explicitly cite source code symbols and paths for every technical claim.
4. Do NOT use placeholder text like '[Insert here]'. Derive all values from the evidence or explicitly disclose the gap.
5. Return ONLY the markdown content for this section without conversational pleasantries.
"""


def build_system_prompt(archetype_id: str) -> str:
    """Return the specialized system prompt for an archetype, or fallback."""
    return MASTER_SYSTEM_PROMPTS.get(
        archetype_id,
        "You are a senior software architect generating evidence-grounded technical documentation for an enterprise codebase."
    ) or "You are a senior software architect generating evidence-grounded technical documentation for an enterprise codebase."


def build_section_prompt(
    archetype: KnowledgeArchetype,
    section: ArchetypeSection,
    code_evidence: str,
    repository_overview: str = "",
    previous_context: str = "None (first section)",
    template_guidance: str = "",
) -> str:
    """Format the section generation prompt with domain rules and code evidence."""
    mandatory_rules_text = "\n".join(f"- {rule}" for rule in archetype.mandatory_bfsi_rules)
    if section.validation_keywords:
        mandatory_rules_text += f"\n- Ensure this section covers key concepts: {', '.join(section.validation_keywords)}."

    return SECTION_PROMPT_TEMPLATE.format(
        archetype_name=archetype.name,
        standard_norm=archetype.standard_norm,
        section_title=section.title,
        section_description=section.description,
        bfsi_domain_focus=section.bfsi_domain_focus,
        code_evidence=code_evidence if code_evidence.strip() else "No structured repository evidence was returned. Treat implementation details as unknown and disclose the evidence gap.",
        repository_overview=repository_overview or "Standard repository context.",
        mandatory_instructions=mandatory_rules_text,
        previous_context=previous_context,
        template_guidance=template_guidance or "Follow the target section title and objective.",
    )


def build_agent_query_for_section(archetype: KnowledgeArchetype, section: ArchetypeSection) -> str:
    """Formulate an evidence retrieval query for the Code Knowledge Agent."""
    targets = ", ".join(section.code_evidence_targets)
    keywords = ", ".join(section.validation_keywords[:5])
    return (
        f"Retrieve code evidence, symbols, data schemas, and relationships for {archetype.name} - "
        f"Section '{section.title}'. Focus targets: {targets}. Keywords: {keywords}. "
        f"Domain focus: {section.bfsi_domain_focus}."
    )