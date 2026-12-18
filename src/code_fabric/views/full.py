"""Build comprehensive knowledge responses for batch consumers."""

from code_fabric.models import KnowledgeGraph
from code_fabric.serenity import serialize


def build(graph: KnowledgeGraph) -> dict[str, object]:
	return serialize(graph, "full")