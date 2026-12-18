"""CLI for Code Knowledge Agent Document Generation & Context Relevancy Validation."""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4

from code_fabric.archetypes.catalog import ARCHETYPES_CATALOG, list_archetypes
from code_fabric.prompts.prompt_library import load_markdown_template
from code_fabric.storage.storage_manager import (
    MockCloudStorageProvider,
    S3CloudStorageProvider,
    StorageManager,
)
from code_fabric.validation.relevancy_harness import ContextRelevancyHarness
from code_fabric.wrapper.doc_generation_wrapper import CodeKnowledgeAgentWrapper
from code_fabric.wrapper.template_document_generator import TemplateDocumentGenerator

TEMPLATE_DIR = Path(__file__).resolve().parent / "prompts" / "archetype_templates"


def get_agent_instance(args: argparse.Namespace) -> Any:
    """Instantiate RepoBAChatbot or mock agent based on CLI arguments and environment."""
    if args.mock:
        from tests.test_document_wrapper import MockBFSICodeKnowledgeAgent
        return MockBFSICodeKnowledgeAgent(mode="grounded")

    try:
        from code_fabric.code_knowledge_agent import RepoBAChatbot
        return RepoBAChatbot(
            uri=args.neo4j_uri or os.getenv("NEO4J_URI"),
            username=args.neo4j_username or os.getenv("NEO4J_USERNAME"),
            password=args.neo4j_password or os.getenv("NEO4J_PASSWORD"),
            database=args.neo4j_database or os.getenv("NEO4J_DATABASE"),
            redis_url=args.redis_url or os.getenv("REDIS_URL"),
        )
    except Exception as e:
        print(f"Warning: Could not connect to live RepoBAChatbot ({e}). Falling back to BFSI mock agent.", file=sys.stderr)
        from code_fabric.tests.test_document_wrapper import MockBFSICodeKnowledgeAgent
        return MockBFSICodeKnowledgeAgent(mode="grounded")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="BFSI Knowledge Document Generation & Validation Wrapper for Code Knowledge Agent"
    )
    parser.add_argument("--list-archetypes", action="store_true", help="List all available BFSI knowledge archetypes")
    parser.add_argument("--archetype", help="Archetype template ID to generate")
    parser.add_argument("--template", type=Path, help="Markdown template path (overrides --archetype)")
    parser.add_argument("--all-archetypes", action="store_true", help="Generate all available Markdown archetype templates")
    parser.add_argument(
        "--compare-generators",
        action="store_true",
        help="Run both the template generator and catalog-backed wrapper, then compare validation results",
    )
    parser.add_argument("--repo-name", default="enterprise-financial-service", help="Target repository or system name")
    parser.add_argument("--session-id", help="Run/session ID used to group generated documents")
    parser.add_argument("--output-dir", default="./generated_documents", help="Local directory to save validated docs")
    parser.add_argument("--s3-bucket", help="Optional AWS S3 bucket name for cloud storage")
    parser.add_argument("--s3-prefix", default="bfsi-docs", help="S3 object prefix")
    parser.add_argument("--mock-cloud", action="store_true", help="Enable simulated cloud storage (mock)")
    parser.add_argument("--mock", action="store_true", help="Run with simulated BFSI payment code agent")
    parser.add_argument("--neo4j-uri", help="Neo4j connection URI")
    parser.add_argument("--neo4j-username", help="Neo4j username")
    parser.add_argument("--neo4j-password", help="Neo4j password")
    parser.add_argument("--neo4j-database", help="Neo4j database name")
    parser.add_argument("--redis-url", help="Redis URL for agent memory")
    parser.add_argument("--relevancy-threshold", type=float, default=0.70, help="Minimum context relevancy score (0-1)")
    parser.add_argument(
        "--retries",
        type=int,
        default=1,
        help="Max retries per failed template section (or per document for catalog-driven archetypes)",
    )

    args = parser.parse_args()

    if args.list_archetypes:
        print("\n=== BFSI Knowledge Archetypes Supported by Code ===")
        print(f"{'Archetype ID':<35} | {'Governing Standard':<40} | {'Mandatory Sections':<5}")
        print("-" * 88)
        for a in list_archetypes():
            print(f"{a['id']:<35} | {a['standard_norm'][:38]:<40} | {len(a['mandatory_sections']):<5}")
        print("\nRun with --archetype <id> to generate a specific document.\n")
        return

    if not args.template and not args.archetype and not args.all_archetypes:
        parser.print_help()
        sys.exit(1)

    cloud_provider = None
    if args.s3_bucket:
        cloud_provider = S3CloudStorageProvider(bucket_name=args.s3_bucket, prefix=args.s3_prefix)
    elif args.mock_cloud:
        cloud_provider = MockCloudStorageProvider(cloud_service="s3", container="enterprise-banking-docs")

    storage_manager = StorageManager(local_output_dir=args.output_dir, cloud_provider=cloud_provider)
    validator = ContextRelevancyHarness(relevancy_threshold=args.relevancy_threshold)
    agent = get_agent_instance(args)

    generator = TemplateDocumentGenerator(
        agent=agent,
        validation_harness=validator,
        storage_manager=storage_manager,
    )

    if args.template:
        targets = [args.template]
    elif args.all_archetypes:
        targets = sorted(TEMPLATE_DIR.glob("*.md"))
    else:
        targets = [TEMPLATE_DIR / f"{args.archetype}.md"]
    missing_templates = [path for path in targets if not path.is_file()]
    if missing_templates:
        parser.error("Markdown template not found: " + ", ".join(str(path) for path in missing_templates))
    if args.compare_generators:
        uncatalogued = [path.stem for path in targets if path.stem not in ARCHETYPES_CATALOG]
        if uncatalogued:
            parser.error("Cannot compare catalog-backed generation for template IDs: " + ", ".join(uncatalogued))
        catalog_wrapper = CodeKnowledgeAgentWrapper(
            agent=agent,
            validation_harness=validator,
            storage_manager=storage_manager,
        )
    else:
        catalog_wrapper = None

    print(f"\n--- Initiating Document Generation & Validation for: {', '.join(str(path) for path in targets)} ---")
    print(f"Target System: {args.repo_name}")
    print(f"Local Output Dir: {args.output_dir}")
    print(f"Cloud Destination: {cloud_provider.__class__.__name__ if cloud_provider else 'None'}\n")

    passed_count = 0
    failed_count = 0
    session_id = args.session_id or uuid4().hex[:12]
    print(f"Run Session ID: {session_id}")

    for template_path in targets:
        result = generator.generate_document(
            template_path=template_path,
            repository_name=args.repo_name,
            max_retries=args.retries,
            session_id=f"{session_id}-template" if catalog_wrapper else session_id,
            save_local=True,
            save_cloud=bool(cloud_provider),
        )

        rep = result.validation_report
        print(f"[{'PASSED' if result.passed else 'FAILED'}] {result.document_title}")
        print(
            f"  Composite Score: {rep.composite_score:.2f} | Relevancy: {rep.context_relevancy_score:.2f} | "
            f"Completeness: {rep.completeness_score:.2f} | Domain: {rep.bfsi_domain_score:.2f}"
        )
        metadata_path = getattr(result, "metadata_path", None)
        if metadata_path:
            print(f"  -> Metadata: {metadata_path}")

        if result.passed:
            if result.storage_result:
                print(f"  -> Local: {result.storage_result.local_path}")
                if result.storage_result.cloud_uri:
                    print(f"  -> Cloud: {result.storage_result.cloud_uri}")
        else:
            print(f"  -> Rejection Reason: {result.error_message}")
            if rep.missing_sections:
                print(f"  -> Missing Sections: {', '.join(rep.missing_sections)}")
            for section_failure in rep.details.get("section_failures", []):
                print(f"  -> Section RCA: {section_failure}")
            if rep.remediation_suggestions:
                print(f"  -> Remediation Hints: {rep.remediation_suggestions[0]}")

        if catalog_wrapper:
            catalog_result = catalog_wrapper.generate_document(
                archetype_id=template_path.stem,
                repository_name=args.repo_name,
                save_local=True,
                save_cloud=bool(cloud_provider),
                max_retries=args.retries,
                session_id=f"{session_id}-catalog",
            )
            catalog_report = catalog_result.validation_report
            print(f"  Catalog wrapper: {'PASSED' if catalog_result.is_success else 'FAILED'}")
            print(
                f"    Composite: {catalog_report.composite_score:.2f} | "
                f"Relevancy: {catalog_report.context_relevancy_score:.2f} | "
                f"Completeness: {catalog_report.completeness_score:.2f} | "
                f"Domain: {catalog_report.bfsi_domain_score:.2f}"
            )
            print(
                f"  Comparison: template={'PASS' if result.passed else 'FAIL'}, "
                f"catalog={'PASS' if catalog_result.is_success else 'FAIL'}, "
                f"composite_delta={result.validation_report.composite_score - catalog_report.composite_score:+.2f}"
            )
            catalog_metadata_path = getattr(catalog_result, "metadata_path", None)
            if catalog_metadata_path:
                print(f"    Metadata: {catalog_metadata_path}")
            if catalog_result.storage_result:
                print(f"    Local: {catalog_result.storage_result.local_path}")
            both_passed = result.passed and catalog_result.is_success
            passed_count += int(both_passed)
            failed_count += int(not both_passed)
        else:
            passed_count += int(result.passed)
            failed_count += int(not result.passed)
        print()

    print(f"=== Execution Summary: {passed_count} Passed, {failed_count} Rejected ===")


if __name__ == "__main__":
    main()