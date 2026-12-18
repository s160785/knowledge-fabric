from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable
import warnings

# ---------------------------------------------------------------------------
# Prompt loader
# ---------------------------------------------------------------------------

_PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


@lru_cache(maxsize=None)
def _load_prompt(filename: str) -> str:
    """Load and cache a prompt template from the prompts directory."""
    path = _PROMPTS_DIR / filename
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"Prompt file not found: {path}. "
            "Ensure the 'prompts/' directory is present next to code_knowledge_agent.py."
        ) from exc

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Configure LiteLLM settings prior to importing
os.environ["LITELLM_TELEMETRY"] = "False"
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"

import litellm
from litellm import ModelResponse
import requests
from neo4j import GraphDatabase, Query
from neo4j.warnings import Neo4jWarning

from code_fabric.utils.logging import get_logger, log_call
from code_fabric.utils.redis import RedisMemory
from code_fabric.tools.archetype_tools import (
    detect_archetype_intent,
    generate_all_archetype_documents,
    generate_archetype_document,
    handle_archetype_intent,
    list_archetypes,
)

# Ignore all warnings including Neo4j DBMS notification warnings
warnings.filterwarnings("ignore")
warnings.filterwarnings("ignore", category=Neo4jWarning)

# Suppress verbose litellm debug logs
litellm.suppress_debug_info = True

logger = get_logger(__name__)
ARCHETYPE_DOCUMENT_GENERATOR = "template"


def _normalize_model_name(model: str, default_provider: str = "gemini") -> str:
    """Normalize model string to ensure LiteLLM provider prefix is present."""
    model = model.strip().strip('"').strip("'")
    if "/" in model:
        return model
    if model.startswith("gemini"):
        return f"gemini/{model}"
    if model.startswith(("gpt-", "o1", "o3", "text-embedding-")):
        return f"openai/{model}"
    if model.startswith("claude-"):
        return f"anthropic/{model}"
    return f"{default_provider}/{model}"


def _model_call_kwargs(model: str) -> dict[str, Any]:
    """Supply provider-specific arguments such as api_base or api_key."""
    kwargs: dict[str, Any] = {}
    if model.startswith("ollama/"):
        ollama_url = os.getenv("OLLAMA_URL") or os.getenv("OLLAMA_BASE_URL") or os.getenv("OLLAMA_HOST")
        if ollama_url:
            kwargs["api_base"] = ollama_url
    elif model.startswith("gemini/") or "gemini" in model:
        gemini_api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if gemini_api_key:
            kwargs["api_key"] = gemini_api_key
    return kwargs


def _compute_prompt_fingerprint() -> str:
    """Return a short hex digest of all .txt files in the prompts directory.

    Any change to a prompt file — content, addition, or deletion — will
    produce a different fingerprint, making all previously cached QA answers
    stale automatically.
    """
    h = hashlib.sha256()
    prompts_dir = Path(__file__).resolve().parent / "prompts"
    if prompts_dir.is_dir():
        for path in sorted(prompts_dir.glob("*.txt")):
            h.update(path.name.encode())
            h.update(path.read_bytes())
    return h.hexdigest()[:12]


def _fetch_graph_version(driver: Any, database: str | None) -> str:
    """Query Neo4j for a lightweight graph version signal.

    Uses the count of Symbol nodes as a cheap proxy for the graph state.
    When the graph is rebuilt the count changes, making old QA cache entries
    stale. Returns "0" if Neo4j is unreachable so the cache is still usable
    in offline/test scenarios but will not pollute the key.
    """
    try:
        with driver.session(database=database) as session:
            result = session.run("MATCH (s:Symbol) RETURN count(s) AS n")
            row = result.single()
            return str(row["n"]) if row else "0"
    except Exception:
        return "0"


class RepoBAChatbot:
    """Code Knowledge Agent utilizing Neo4j embeddings, Graph RAG, and Redis cache memory."""

    def __init__(
        self,
        uri: str | None = None,
        username: str | None = None,
        password: str | None = None,
        database: str | None = None,
        redis_url: str | None = None,
        ollama_url: str | None = None,
        model: str | None = None,
        fallback_model: str | None = None,
        embedding_model: str | None = None,
    ) -> None:
        self.uri = uri or os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.username = username or os.getenv("NEO4J_USERNAME", "neo4j")
        self.password = password if password is not None else os.getenv("NEO4J_PASSWORD", "")
        self.database = database or os.getenv("NEO4J_DATABASE") or None

        self.driver = GraphDatabase.driver(
            self.uri,
            auth=(self.username, self.password),
            notifications_min_severity="OFF",
        )

        self.ollama_url = (ollama_url or os.getenv("OLLAMA_URL", "http://localhost:11434")).rstrip("/")

        raw_primary = (
            model
            or os.getenv("CONTEXT_GEN_MODEL")
            or os.getenv("PRIMARY_LLM_MODEL")
            or os.getenv("CONTEXT_GEN_OLLAMA_MODEL")
            or "gemini/gemini-3.5-flash"
        )
        self.model = _normalize_model_name(raw_primary, default_provider="gemini")

        raw_fallback = (
            fallback_model
            or os.getenv("CONTEXT_GEN_FALLBACK_MODEL")
            or os.getenv("FALLBACK_LLM_MODEL")
            or os.getenv("CONTEXT_GEN_OLLAMA_MODEL")
            or "gemma3:4b"
        )
        self.fallback_model = _normalize_model_name(raw_fallback, default_provider="ollama")

        self.embedding_model = (
            embedding_model
            or os.getenv("PRIMARY_EMBEDDING_MODEL")
            or os.getenv("OLLAMA_EMBED_MODEL")
            or "nomic-embed-text:latest"
        )
        self.max_history = 12

        # ── QA cache fingerprint ────────────────────────────────────────
        # Computed once on construction so cache keys automatically change
        # whenever the model configuration or prompt files change.
        self._prompt_fingerprint = _compute_prompt_fingerprint()
        self._model_fingerprint = hashlib.sha256(
            f"{self.model}|{self.fallback_model}|{self.embedding_model}".encode()
        ).hexdigest()[:12]

        logger.info(
            "Initializing RepoBAChatbot (neo4j_uri=%s, database=%s, primary_model=%s, fallback_model=%s, embedding_model=%s)",
            self.uri,
            self.database or "default",
            self.model,
            self.fallback_model,
            self.embedding_model,
        )

        self.memory = RedisMemory(redis_url=redis_url)
        # Per-request token usage accumulators (reset in ask())
        self._usage_prompt_tokens: int = 0
        self._usage_completion_tokens: int = 0
        self._usage_model: str = self.model
        self._ensure_vector_index()

    @property
    def history(self) -> list[dict[str, str]]:
        return self.memory.get_history("default", limit=self.max_history)

    @history.setter
    def history(self, value: list[dict[str, str]]) -> None:
        self.memory.clear_history("default")
        for item in value:
            self.memory.add_history("default", item.get("role", "user"), item.get("content", ""))

    def close(self) -> None:
        logger.info("Closing Neo4j driver connection")
        self.driver.close()

    def _ensure_vector_index(self) -> None:
        """Create vector index in Neo4j if supported and not exists."""
        try:
            logger.info("Checking/creating vector index 'symbol_embeddings' in Neo4j")
            with self.driver.session(database=self.database) as session:
                session.run(
                    """
                    CREATE VECTOR INDEX symbol_embeddings IF NOT EXISTS
                    FOR (s:Symbol) ON (s.symbol_summary_embedding)
                    OPTIONS {indexConfig: {`vector.dimensions`: 768, `vector.similarity_function`: 'cosine'}}
                    """
                ).consume()
            logger.info("Vector index 'symbol_embeddings' verified/created")
        except Exception as exc:
            logger.debug("Vector index check skipped or unsupported: %s", exc)

    def _safe_rows(self, result: Any) -> list[dict[str, Any]]:
        """Normalize a Neo4j result into plain dictionaries."""
        try:
            data = result.data()
            if isinstance(data, list):
                return [dict(row) for row in data]
        except Exception:
            pass

        try:
            return [dict(record) for record in result]
        except Exception:
            return []

    # ---------------------------------------------------------
    # QA cache key construction
    # ---------------------------------------------------------

    def _graph_version(self) -> str:
        """Return a lightweight version string for the current Neo4j graph.

        Fetched once per ``ask()`` call and included in the QA cache key so
        that a new graph build automatically invalidates old answers.
        """
        return _fetch_graph_version(self.driver, self.database)

    def _make_cache_key(self, session_id: str, question: str, repository: str | None = None) -> str:
        """Build a stable, versioned QA cache key.

        The key encodes:
          - session_id      — isolates sessions from each other
          - question        — the actual question text
          - neo4j_uri       — repository/database identity
          - graph_version   — node count; changes after every graph build
          - prompt_version  — digest of all prompt .txt files
          - model_version   — primary model + fallback model + embedding model

        Any change to graph data, prompts, or model config produces a
        different key and forces a fresh answer.
        """
        graph_version = self._graph_version()
        raw = (
            f"{session_id}"
            f"|{question}"
            f"|repository={repository or ''}"
            f"|{self.uri}"
            f"|{self.database or 'default'}"
            f"|graph={graph_version}"
            f"|prompts={self._prompt_fingerprint}"
            f"|model={self._model_fingerprint}"
            f"|agent=dynamic-v2"
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    # ---------------------------------------------------------
    # Embeddings & LLM
    # ---------------------------------------------------------

    @log_call(logger)
    def _get_embedding(self, text: str) -> list[float] | None:
        """Generate text embedding using LiteLLM/Ollama, with Redis cache if available."""
        logger.info("Generating embedding for text: %r", text[:60] + ("..." if len(text) > 60 else ""))
        cached = self.memory.get_embedding(text)
        if cached:
            logger.info("Embedding cache HIT in Redis/memory (dimensions=%d)", len(cached))
            return cached

        logger.info("Embedding cache MISS; trying LiteLLM/Ollama for model=%s", self.embedding_model)
        embed_model = _normalize_model_name(self.embedding_model, default_provider="ollama")
        kwargs = _model_call_kwargs(embed_model)
        try:
            resp = litellm.embedding(
                model=embed_model,
                input=[text],
                **kwargs,
            )
            data = getattr(resp, "data", [])
            if data and isinstance(data, list):
                first_item = data[0]
                vec = first_item.get("embedding", []) if isinstance(first_item, dict) else getattr(first_item, "embedding", [])
                if vec:
                    logger.info("Generated embedding successfully from LiteLLM model=%s (dimensions=%d)", embed_model, len(vec))
                    self.memory.set_embedding(text, list(vec))
                    return list(vec)
        except Exception as exc:
            logger.debug("LiteLLM embedding failed (%s); trying direct Ollama endpoint", exc)

        raw_embed_name = self.embedding_model.replace("ollama/", "")
        for endpoint, payload in [
            ("/api/embeddings", {"model": raw_embed_name, "prompt": text}),
            ("/api/embed", {"model": raw_embed_name, "input": text}),
        ]:
            try:
                resp = requests.post(f"{self.ollama_url}{endpoint}", json=payload, timeout=30)
                if resp.ok:
                    data = resp.json()
                    emb = data.get("embedding")
                    if not emb and "embeddings" in data and data["embeddings"]:
                        emb = data["embeddings"][0]
                    if emb and isinstance(emb, list):
                        logger.info("Generated embedding successfully from endpoint %s (dimensions=%d)", endpoint, len(emb))
                        self.memory.set_embedding(text, emb)
                        return emb
            except Exception as exc:
                logger.debug("Ollama embedding endpoint %s failed: %s", endpoint, exc)
                continue

        logger.warning("Failed to generate embedding for text: %r", text[:60])
        return None

    @log_call(logger)
    def _llm(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.3,
    ) -> str:
        logger.info(
            "Calling LLM chat completion (primary=%s, fallback=%s, messages=%d, temperature=%.2f)",
            self.model,
            self.fallback_model,
            len(messages),
            temperature,
        )
        models_to_try = [self.model]
        if self.fallback_model and self.fallback_model != self.model:
            models_to_try.append(self.fallback_model)

        last_error: Exception | None = None
        for i, model_name in enumerate(models_to_try):
            kwargs = _model_call_kwargs(model_name)
            try:
                logger.info("Calling LiteLLM completion with model=%s", model_name)
                response = litellm.completion(
                    model=model_name,
                    messages=messages,
                    temperature=temperature,
                    **kwargs,
                )
                content = ""
                if isinstance(response, ModelResponse) and response.choices:
                    choice = response.choices[0]
                    if hasattr(choice, "message"):
                        content = choice.message.content or ""
                else:
                    choices = getattr(response, "choices", None)
                    if choices:
                        msg = getattr(choices[0], "message", None)
                        content = getattr(msg, "content", "") or ""

                content = content.strip()
                if content:
                    logger.info("Received LLM response from %s (length=%d characters)", model_name, len(content))
                    # Accumulate token usage on the instance
                    usage = getattr(response, "usage", None)
                    if usage:
                        prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
                        completion_tokens = getattr(usage, "completion_tokens", 0) or 0
                        self._usage_prompt_tokens += prompt_tokens
                        self._usage_completion_tokens += completion_tokens
                        self._usage_model = model_name
                        logger.info(
                            "Token usage this call: prompt=%d completion=%d total_session=%d",
                            prompt_tokens, completion_tokens,
                            self._usage_prompt_tokens + self._usage_completion_tokens,
                        )
                    return content
            except Exception as exc:
                last_error = exc
                is_primary = (i == 0 and len(models_to_try) > 1)
                if is_primary:
                    logger.warning(
                        "Primary LLM (%s) failed: %s; falling back to %s",
                        model_name,
                        exc,
                        models_to_try[1],
                    )
                else:
                    logger.warning("LLM (%s) failed: %s", model_name, exc)

        # Direct Ollama chat safety net
        try:
            logger.info("Attempting direct Ollama chat fallback via %s/api/chat", self.ollama_url)
            ollama_model = self.fallback_model.replace("ollama/", "")
            resp = requests.post(
                f"{self.ollama_url}/api/chat",
                json={
                    "model": ollama_model,
                    "messages": messages,
                    "stream": False,
                    "options": {"temperature": temperature},
                },
                timeout=120,
            )
            if resp.ok:
                content = resp.json()["message"]["content"].strip()
                logger.info("Direct Ollama fallback succeeded (length=%d characters)", len(content))
                return content
        except Exception as ollama_exc:
            logger.warning("Direct Ollama chat fallback failed: %s", ollama_exc)

        if last_error:
            raise last_error
        raise RuntimeError("All LLM providers failed to generate a response.")

    # ---------------------------------------------------------
    # Conversation understanding & intent
    # ---------------------------------------------------------

    def _is_general_conversation(self, text: str) -> bool:
        """Identify greetings, pleasantries, small talk, and assistant inquiries."""
        clean = text.lower().strip()
        # Direct small talk matches
        common_chit_chat = {
            "hi", "hello", "hey", "hiya", "howdy", "good morning", "good afternoon",
            "good evening", "how are you", "how are you doing", "what's up", "whats up",
            "thanks", "thank you", "thx", "appreciate it", "great", "awesome", "cool",
            "ok", "okay", "bye", "goodbye", "see you", "who are you", "what are you",
            "what can you do", "help", "help me", "what is your role", "what do you do"
        }
        if clean in common_chit_chat:
            return True

        # Matches phrases like "hello there", "thank you so much", etc.
        patterns = [
            r"^(hi|hello|hey)\b",
            r"^(thanks|thank you)\b",
            r"^(who|what) are you\b",
            r"^what can you (do|help)\b",
            r"^how are you\b",
            r"^(good morning|good afternoon|good evening)\b",
        ]
        return any(re.search(pat, clean) for pat in patterns)

    @log_call(logger)
    def _resolve_question(self, question: str, session_id: str = "default") -> str:
        """
        Resolve references such as 'it', 'that method', and
        'what about its dependencies' using conversation history.
        """
        if self._is_general_conversation(question):
            logger.info("General conversation detected; skipping question resolution")
            return question

        history = self.memory.get_history(session_id, limit=self.max_history)
        if not history:
            logger.info("No prior conversation history for session_id=%s; skipping rewrite", session_id)
            return question

        # If question has no pronouns / referential words, keep it as-is
        pronouns = {"it", "its", "that", "this", "they", "them", "these", "those", "previous", "earlier", "above"}
        words = set(re.findall(r"\b[a-z]+\b", question.lower()))
        if not (words & pronouns) and len(words) >= 3:
            logger.info("Question is already standalone (no pronouns); skipping rewrite")
            return question

        logger.info(
            "Resolving conversational references using %d history turns for session_id=%s",
            len(history),
            session_id,
        )
        messages = [
            {
                "role": "system",
                "content": _load_prompt("resolve_question_system.txt"),
            },
            *history[-4:],
            {
                "role": "user",
                "content": question,
            },
        ]
        try:
            resolved = self._llm(messages, temperature=0.0)
            if resolved and len(resolved.splitlines()) == 1 and len(resolved) < 200:
                logger.info("Rewrote question from %r to %r", question, resolved)
                return resolved
            logger.info("LLM rewrite output unusual; retaining original question %r", question)
            return question
        except Exception as exc:
            logger.warning("Conversation resolution rewrite failed (%s); using original question", exc)
            return question

    # ---------------------------------------------------------
    # LLM-led retrieval planning
    # ---------------------------------------------------------

    _RETRIEVAL_CAPABILITIES = {
        "entry_points", "scope", "architecture", "dependencies",
        "workflows", "data_model", "security", "general", "conceptual",
    }

    def _classify_question(self, question: str) -> str:
        """Ask the model which retrieval capability best serves the question.

        This is deliberately not preceded by keyword rules. The fixed labels only
        describe the retrieval capabilities implemented by this class; they do not
        constrain how a user may phrase a request.
        """
        return self._classify_question_llm(question)

    def _classify_question_llm(self, question: str) -> str:
        """Use the LLM to route a question; parse the answer defensively."""
        capabilities = sorted(self._RETRIEVAL_CAPABILITIES)
        messages = [
            {
                "role": "system",
                "content": (
                    "You are the retrieval planner for a code-repository assistant. "
                    "Choose the single best retrieval capability for the user's actual goal. "
                    "Do not classify by isolated keywords; interpret the whole question and "
                    "conversation context. Available capabilities: " + ", ".join(capabilities) + ". "
                    "Return only one exact capability label, with no explanation. "
                    "Use conceptual when the user explicitly asks to design, propose, or illustrate "
                    "a system that is not claimed to exist in this repository. Use general for "
                    "small talk or requests not requiring repository retrieval."
                ),
            },
            {"role": "user", "content": question},
        ]
        try:
            raw = self._llm(messages, temperature=0.1).strip().lower()
            normalized = re.sub(r"[\s-]+", "_", raw).strip("` .\n\t\"'")
            # Exact match only; avoid accidental matches such as 'scope' inside prose.
            if normalized in self._RETRIEVAL_CAPABILITIES:
                logger.info("LLM retrieval plan: %r -> %s", question, normalized)
                return normalized
            # Permit a single label wrapped in short explanatory output, but only
            # when exactly one supported label appears as a whole token.
            found = re.findall(r"\b(" + "|".join(map(re.escape, capabilities)) + r")\b", raw)
            if len(set(found)) == 1:
                return found[0]
            logger.warning("Unparseable retrieval plan %r; using general retrieval", raw)
        except Exception as exc:
            logger.warning("LLM retrieval planning failed (%s); using general retrieval", exc)
        return "general"

    def _retrieve_structural_evidence(self, question_type: str, terms: list[str]) -> list[dict[str, Any]]:
        """Run dedicated Cypher queries for structural question types.

        These queries traverse the graph directly instead of relying on
        vector similarity, which is the wrong tool for structural questions.
        """
        results: list[dict[str, Any]] = []

        if question_type == "entry_points":
            # Broaden the entry-point search: match by name AND by symbol kind/labels
            query = """
            MATCH (repo:Repository)-[:CONTAINS]->(file:File)-[:DEFINES]->(s:Symbol)
            WHERE NOT file.path CONTAINS 'test'
              AND NOT s.name STARTS WITH 'test_'
              AND (
                toLower(s.name) IN ['main', 'app', 'run', 'cli', 'index', 'server', 'start',
                                     'main__', '__main__', 'create_app', 'application', 'bootstrap',
                                     'init', 'launch', 'serve', 'execute', 'handler']
                OR toLower(coalesce(s.kind, '')) IN ['entry_point', 'main', 'endpoint', 'handler']
                OR any(label IN labels(s) WHERE toLower(label) IN ['entrypoint', 'main', 'endpoint'])
              )
            OPTIONAL MATCH (s)-[r:CODE_RELATION]-(other)
            OPTIONAL MATCH (file)-[:DEFINES]->(sibling:Symbol)
            WHERE sibling <> s AND NOT sibling.name STARTS WITH 'test_'
            WITH repo, file, s, r, other,
                 collect(DISTINCT sibling.name)[..5] AS sibling_symbols
            RETURN
                repo.path AS repository,
                file.path AS file,
                elementId(s) AS symbol_id,
                coalesce(properties(s)['name'], '') AS symbol,
                coalesce(properties(s)['name'], '') AS name,
                labels(s) AS symbol_labels,
                coalesce(properties(s)['kind'], 'Function') AS kind,
                coalesce(properties(s)['signature'], '') AS signature,
                coalesce(properties(s)['symbol_summary'], properties(s)['summary'], properties(s)['description'], '') AS symbol_summary,
                coalesce(properties(s)['evidence'], '') AS source_snippet,
                collect(DISTINCT CASE WHEN r IS NULL THEN null ELSE {
                    direction: CASE WHEN startNode(r) = s THEN 'outgoing' ELSE 'incoming' END,
                    kind: coalesce(properties(r)['kind'], type(r)),
                    summary: coalesce(properties(r)['summary'], properties(r)['relationship_summary'], ''),
                    target: coalesce(properties(other)['name'], properties(other)['path'], '')
                } END)[..10] AS relationships,
                sibling_symbols,
                1.0 AS score,
                'entry_point' AS retrieval_strategy
            ORDER BY s.name
            LIMIT 15
            """
            try:
                with self.driver.session(database=self.database) as session:
                    rows = self._safe_rows(session.run(query))
                    logger.info("Structural entry-point query returned %d results", len(rows))
                    results.extend(rows)
            except Exception as exc:
                logger.debug("Entry-point structural query failed: %s", exc)

        elif question_type == "scope":
            query = """
            MATCH (repo:Repository)-[:CONTAINS]->(file:File)
            OPTIONAL MATCH (file)-[:DEFINES]->(s:Symbol)
            WHERE NOT file.path CONTAINS 'test' AND NOT s.name STARTS WITH 'test_'
            WITH repo, file, count(s) as symbol_count, collect(s.name)[..5] as top_symbols,
                 collect(DISTINCT coalesce(s.kind, ''))[..8] as symbol_kinds
            RETURN
                repo.path AS repository,
                file.path AS file,
                'Module' AS kind,
                file.path AS symbol,
                file.path AS name,
                file.name AS symbol_id,
                'File' AS symbol_labels,
                '' AS signature,
                'Contains ' + toString(symbol_count) + ' symbols including: ' + apoc.text.join(top_symbols, ', ') AS symbol_summary,
                [] AS relationships,
                symbol_kinds,
                1.0 AS score,
                'scope' AS retrieval_strategy
            ORDER BY symbol_count DESC
            LIMIT 15
            """
            try:
                with self.driver.session(database=self.database) as session:
                    rows = self._safe_rows(session.run(query))
                    logger.info("Structural scope query returned %d results", len(rows))
                    results.extend(rows)
            except Exception as exc:
                logger.debug("Scope structural query failed: %s", exc)

        elif question_type in ("architecture", "dependencies"):
            # Traverse CODE_RELATION edges to show structure and dependencies
            query = """
            MATCH (repo:Repository)-[:CONTAINS]->(file:File)-[:DEFINES]->(s:Symbol)
            WHERE NOT file.path CONTAINS 'test' AND NOT s.name STARTS WITH 'test_'
            WITH repo, file, s, coalesce(s.kind, 'Function') AS kind
            MATCH (s)-[r:CODE_RELATION]-(other)
            WITH repo, file, s, kind, r, other,
                 CASE WHEN startNode(r) = s THEN 'outgoing' ELSE 'incoming' END AS direction
            RETURN
                repo.path AS repository,
                file.path AS file,
                elementId(s) AS symbol_id,
                coalesce(properties(s)['name'], '') AS symbol,
                coalesce(properties(s)['name'], '') AS name,
                labels(s) AS symbol_labels,
                kind,
                coalesce(properties(s)['signature'], '') AS signature,
                coalesce(properties(s)['symbol_summary'], properties(s)['summary'], '') AS symbol_summary,
                collect(DISTINCT {
                    direction: direction,
                    kind: coalesce(properties(r)['kind'], type(r)),
                    summary: coalesce(properties(r)['summary'], properties(r)['relationship_summary'], ''),
                    target: coalesce(properties(other)['name'], properties(other)['path'], ''),
                    target_file: coalesce(other.file, '')
                })[..12] AS relationships,
                1.0 AS score,
                'graph_traversal' AS retrieval_strategy
            ORDER BY size(relationships) DESC
            LIMIT 15
            """
            try:
                with self.driver.session(database=self.database) as session:
                    rows = self._safe_rows(session.run(query))
                    logger.info("Structural %s query returned %d results", question_type, len(rows))
                    results.extend(rows)
            except Exception as exc:
                logger.debug("Structural %s query failed: %s", question_type, exc)

        elif question_type == "workflows":
            # Find orchestrators, state machines, and sequences of calls
            query = """
            MATCH (repo:Repository)-[:CONTAINS]->(file:File)-[:DEFINES]->(s:Symbol)
            WHERE NOT file.path CONTAINS 'test' AND NOT s.name STARTS WITH 'test_'
              AND (
                coalesce(s.kind, '') IN ['Function', 'Method', 'Service']
                OR s.name CONTAINS 'handle' OR s.name CONTAINS 'process'
                OR s.name CONTAINS 'execute' OR s.name CONTAINS 'orchestrat'
              )
            OPTIONAL MATCH (s)-[r:CODE_RELATION]->(other)
            WITH repo, file, s, collect(DISTINCT r)[..15] AS outgoing_rels
            WHERE size(outgoing_rels) >= 1
            OPTIONAL MATCH (s)-[r2:CODE_RELATION]->(other2)
            RETURN
                repo.path AS repository,
                file.path AS file,
                elementId(s) AS symbol_id,
                coalesce(properties(s)['name'], '') AS symbol,
                coalesce(properties(s)['name'], '') AS name,
                labels(s) AS symbol_labels,
                coalesce(properties(s)['kind'], 'Function') AS kind,
                coalesce(properties(s)['signature'], '') AS signature,
                coalesce(properties(s)['symbol_summary'], properties(s)['summary'], '') AS symbol_summary,
                collect(DISTINCT CASE WHEN r2 IS NULL THEN null ELSE {
                    direction: 'outgoing',
                    kind: coalesce(properties(r2)['kind'], type(r2)),
                    summary: coalesce(properties(r2)['summary'], properties(r2)['relationship_summary'], ''),
                    target: coalesce(properties(other2)['name'], properties(other2)['path'], '')
                } END)[..15] AS relationships,
                0.9 AS score,
                'workflow_traversal' AS retrieval_strategy
            ORDER BY size(relationships) DESC
            LIMIT 15
            """
            try:
                with self.driver.session(database=self.database) as session:
                    rows = self._safe_rows(session.run(query))
                    logger.info("Workflow traversal query returned %d results", len(rows))
                    results.extend(rows)
            except Exception as exc:
                logger.debug("Workflow traversal query failed: %s", exc)

        return results

    def _retrieve_structural_fallback(
        self, question_type: str, terms: list[str]
    ) -> list[dict[str, Any]]:
        """Secondary discovery strategies when the primary structural query returns nothing.

        Each strategy broadens the search in a type-aware way while remaining
        anchored to structural graph traversal — never falling back to generic
        vector or keyword search.

        Returns a list of evidence rows, each tagged with
        ``retrieval_strategy = '<type>_fallback'`` so the quality validator
        can score confidence correctly.
        """
        results: list[dict[str, Any]] = []

        if question_type == "entry_points":
            # Secondary: scan file names and doc-comments for entry-point signals,
            # match __main__ guards and CLI-decorated symbols, and widen the name list.
            query = """
            MATCH (repo:Repository)-[:CONTAINS]->(file:File)-[:DEFINES]->(s:Symbol)
            WHERE NOT file.path CONTAINS 'test'
              AND NOT s.name STARTS WITH 'test_'
              AND (
                toLower(file.path) CONTAINS 'main'
                OR toLower(file.path) CONTAINS 'app'
                OR toLower(file.path) CONTAINS 'server'
                OR toLower(file.path) CONTAINS 'cli'
                OR toLower(file.path) CONTAINS '__main__'
                OR toLower(coalesce(s.symbol_summary, s.summary, '')) CONTAINS 'entry'
                OR toLower(coalesce(s.symbol_summary, s.summary, '')) CONTAINS 'start'
                OR toLower(coalesce(s.symbol_summary, s.summary, '')) CONTAINS 'bootstrap'
                OR toLower(coalesce(s.symbol_summary, s.summary, '')) CONTAINS 'command'
                OR toLower(coalesce(s.symbol_summary, s.summary, '')) CONTAINS 'entrypoint'
                OR toLower(coalesce(s.symbol_summary, s.summary, '')) CONTAINS 'script'
                OR toLower(coalesce(s.evidence, '')) CONTAINS '__name__'
                OR toLower(coalesce(s.evidence, '')) CONTAINS '@click'
                OR toLower(coalesce(s.evidence, '')) CONTAINS '@app.route'
                OR toLower(coalesce(s.evidence, '')) CONTAINS 'if __name__'
              )
            OPTIONAL MATCH (s)-[r:CODE_RELATION]-(other)
            RETURN
                repo.path AS repository,
                file.path AS file,
                elementId(s) AS symbol_id,
                coalesce(properties(s)['name'], '') AS symbol,
                coalesce(properties(s)['name'], '') AS name,
                labels(s) AS symbol_labels,
                coalesce(properties(s)['kind'], 'Function') AS kind,
                coalesce(properties(s)['signature'], '') AS signature,
                coalesce(properties(s)['symbol_summary'], properties(s)['summary'], properties(s)['description'], '') AS symbol_summary,
                coalesce(properties(s)['evidence'], '') AS source_snippet,
                collect(DISTINCT CASE WHEN r IS NULL THEN null ELSE {
                    direction: CASE WHEN startNode(r) = s THEN 'outgoing' ELSE 'incoming' END,
                    kind: coalesce(properties(r)['kind'], type(r)),
                    summary: coalesce(properties(r)['summary'], properties(r)['relationship_summary'], ''),
                    target: coalesce(properties(other)['name'], properties(other)['path'], '')
                } END)[..10] AS relationships,
                0.7 AS score,
                'entry_points_fallback' AS retrieval_strategy
            ORDER BY file.path, s.name
            LIMIT 15
            """
            try:
                with self.driver.session(database=self.database) as session:
                    rows = self._safe_rows(session.run(query))
                    logger.info("Entry-point fallback query returned %d results", len(rows))
                    results.extend(rows)
            except Exception as exc:
                logger.debug("Entry-point fallback query failed: %s", exc)

        elif question_type == "scope":
            # Secondary: fall back to the raw file list with counts — even if
            # APOC is unavailable (which would break the primary query's apoc.text.join).
            query = """
            MATCH (repo:Repository)-[:CONTAINS]->(file:File)
            WHERE NOT file.path CONTAINS 'test'
            OPTIONAL MATCH (file)-[:DEFINES]->(s:Symbol)
            WHERE NOT s.name STARTS WITH 'test_'
            WITH repo, file, count(s) AS symbol_count, collect(s.name)[..5] AS top_symbols
            RETURN
                repo.path AS repository,
                file.path AS file,
                'Module' AS kind,
                file.path AS symbol,
                file.path AS name,
                file.name AS symbol_id,
                'File' AS symbol_labels,
                '' AS signature,
                toString(symbol_count) + ' symbols' AS symbol_summary,
                [] AS relationships,
                1.0 AS score,
                'scope_fallback' AS retrieval_strategy
            ORDER BY symbol_count DESC
            LIMIT 15
            """
            try:
                with self.driver.session(database=self.database) as session:
                    rows = self._safe_rows(session.run(query))
                    logger.info("Scope fallback query returned %d results", len(rows))
                    results.extend(rows)
            except Exception as exc:
                logger.debug("Scope fallback query failed: %s", exc)

        elif question_type in ("architecture", "dependencies"):
            # Secondary: relax the MATCH on CODE_RELATION to an OPTIONAL MATCH so
            # isolated symbols with rich summaries are still returned.
            query = """
            MATCH (repo:Repository)-[:CONTAINS]->(file:File)-[:DEFINES]->(s:Symbol)
            WHERE NOT file.path CONTAINS 'test' AND NOT s.name STARTS WITH 'test_'
              AND coalesce(s.symbol_summary, s.summary, s.description, '') <> ''
            OPTIONAL MATCH (s)-[r:CODE_RELATION]-(other)
            WITH repo, file, s, r, other,
                 CASE WHEN r IS NOT NULL AND startNode(r) = s THEN 'outgoing'
                      WHEN r IS NOT NULL THEN 'incoming'
                      ELSE null END AS direction
            RETURN
                repo.path AS repository,
                file.path AS file,
                elementId(s) AS symbol_id,
                coalesce(properties(s)['name'], '') AS symbol,
                coalesce(properties(s)['name'], '') AS name,
                labels(s) AS symbol_labels,
                coalesce(properties(s)['kind'], 'Function') AS kind,
                coalesce(properties(s)['signature'], '') AS signature,
                coalesce(properties(s)['symbol_summary'], properties(s)['summary'], '') AS symbol_summary,
                collect(DISTINCT CASE WHEN direction IS NULL THEN null ELSE {
                    direction: direction,
                    kind: coalesce(properties(r)['kind'], type(r)),
                    summary: coalesce(properties(r)['summary'], ''),
                    target: coalesce(properties(other)['name'], properties(other)['path'], '')
                } END)[..12] AS relationships,
                0.6 AS score,
                'architecture_fallback' AS retrieval_strategy
            ORDER BY coalesce(properties(s)['symbol_summary'], properties(s)['summary'], '') DESC
            LIMIT 15
            """
            try:
                with self.driver.session(database=self.database) as session:
                    rows = self._safe_rows(session.run(query))
                    logger.info("%s fallback query returned %d results", question_type, len(rows))
                    results.extend(rows)
            except Exception as exc:
                logger.debug("%s fallback query failed: %s", question_type, exc)

        elif question_type == "workflows":
            # Secondary: match symbols whose names or summaries suggest process/flow
            # even if they have no outgoing edges stored in the graph.
            workflow_terms = ["process", "handle", "execute", "orchestrat", "workflow",
                              "pipeline", "run", "trigger", "dispatch", "manage"]
            query = """
            MATCH (repo:Repository)-[:CONTAINS]->(file:File)-[:DEFINES]->(s:Symbol)
            WHERE NOT file.path CONTAINS 'test' AND NOT s.name STARTS WITH 'test_'
              AND (
                any(term IN $wf_terms
                    WHERE toLower(s.name) CONTAINS term
                    OR toLower(coalesce(s.symbol_summary, s.summary, '')) CONTAINS term)
              )
            OPTIONAL MATCH (s)-[r:CODE_RELATION]->(other)
            RETURN
                repo.path AS repository,
                file.path AS file,
                elementId(s) AS symbol_id,
                coalesce(properties(s)['name'], '') AS symbol,
                coalesce(properties(s)['name'], '') AS name,
                labels(s) AS symbol_labels,
                coalesce(properties(s)['kind'], 'Function') AS kind,
                coalesce(properties(s)['signature'], '') AS signature,
                coalesce(properties(s)['symbol_summary'], properties(s)['summary'], '') AS symbol_summary,
                collect(DISTINCT CASE WHEN r IS NULL THEN null ELSE {
                    direction: 'outgoing',
                    kind: coalesce(properties(r)['kind'], type(r)),
                    summary: coalesce(properties(r)['summary'], ''),
                    target: coalesce(properties(other)['name'], properties(other)['path'], '')
                } END)[..12] AS relationships,
                0.65 AS score,
                'workflows_fallback' AS retrieval_strategy
            ORDER BY s.name
            LIMIT 15
            """
            try:
                with self.driver.session(database=self.database) as session:
                    rows = self._safe_rows(session.run(query, wf_terms=workflow_terms))
                    logger.info("Workflow fallback query returned %d results", len(rows))
                    results.extend(rows)
            except Exception as exc:
                logger.debug("Workflow fallback query failed: %s", exc)

        elif question_type == "data_model":
            # Secondary: match symbols by data-model indicator terms.
            data_terms = ["model", "entity", "schema", "dto", "table", "record",
                          "repository", "persist", "store", "database"]
            query = """
            MATCH (repo:Repository)-[:CONTAINS]->(file:File)-[:DEFINES]->(s:Symbol)
            WHERE NOT file.path CONTAINS 'test' AND NOT s.name STARTS WITH 'test_'
              AND any(term IN $data_terms
                      WHERE toLower(s.name) CONTAINS term
                      OR toLower(coalesce(s.symbol_summary, s.summary, '')) CONTAINS term)
            OPTIONAL MATCH (s)-[r:CODE_RELATION]-(other)
            RETURN
                repo.path AS repository,
                file.path AS file,
                elementId(s) AS symbol_id,
                coalesce(properties(s)['name'], '') AS symbol,
                coalesce(properties(s)['name'], '') AS name,
                labels(s) AS symbol_labels,
                coalesce(properties(s)['kind'], 'Class') AS kind,
                coalesce(properties(s)['signature'], '') AS signature,
                coalesce(properties(s)['symbol_summary'], properties(s)['summary'], '') AS symbol_summary,
                collect(DISTINCT CASE WHEN r IS NULL THEN null ELSE {
                    direction: CASE WHEN startNode(r) = s THEN 'outgoing' ELSE 'incoming' END,
                    kind: coalesce(properties(r)['kind'], type(r)),
                    summary: coalesce(properties(r)['summary'], ''),
                    target: coalesce(properties(other)['name'], '')
                } END)[..12] AS relationships,
                0.65 AS score,
                'data_model_fallback' AS retrieval_strategy
            ORDER BY s.name
            LIMIT 15
            """
            try:
                with self.driver.session(database=self.database) as session:
                    rows = self._safe_rows(session.run(query, data_terms=data_terms))
                    logger.info("Data model fallback query returned %d results", len(rows))
                    results.extend(rows)
            except Exception as exc:
                logger.debug("Data model fallback query failed: %s", exc)

        elif question_type == "security":
            # Secondary: match symbols by security indicator terms.
            sec_terms = ["auth", "login", "token", "jwt", "password", "session",
                         "encrypt", "decrypt", "crypto", "hash", "rbac", "role",
                         "permission", "access", "filter", "secure", "sanitize"]
            query = """
            MATCH (repo:Repository)-[:CONTAINS]->(file:File)-[:DEFINES]->(s:Symbol)
            WHERE NOT file.path CONTAINS 'test' AND NOT s.name STARTS WITH 'test_'
              AND any(term IN $sec_terms
                      WHERE toLower(s.name) CONTAINS term
                      OR toLower(coalesce(s.symbol_summary, s.summary, '')) CONTAINS term)
            OPTIONAL MATCH (s)-[r:CODE_RELATION]-(other)
            RETURN
                repo.path AS repository,
                file.path AS file,
                elementId(s) AS symbol_id,
                coalesce(properties(s)['name'], '') AS symbol,
                coalesce(properties(s)['name'], '') AS name,
                labels(s) AS symbol_labels,
                coalesce(properties(s)['kind'], 'Function') AS kind,
                coalesce(properties(s)['signature'], '') AS signature,
                coalesce(properties(s)['symbol_summary'], properties(s)['summary'], '') AS symbol_summary,
                collect(DISTINCT CASE WHEN r IS NULL THEN null ELSE {
                    direction: CASE WHEN startNode(r) = s THEN 'outgoing' ELSE 'incoming' END,
                    kind: coalesce(properties(r)['kind'], type(r)),
                    summary: coalesce(properties(r)['summary'], ''),
                    target: coalesce(properties(other)['name'], '')
                } END)[..12] AS relationships,
                0.65 AS score,
                'security_fallback' AS retrieval_strategy
            ORDER BY s.name
            LIMIT 15
            """
            try:
                with self.driver.session(database=self.database) as session:
                    rows = self._safe_rows(session.run(query, sec_terms=sec_terms))
                    logger.info("Security fallback query returned %d results", len(rows))
                    results.extend(rows)
            except Exception as exc:
                logger.debug("Security fallback query failed: %s", exc)

        return results

    def _check_retrieval_quality(
        self,
        question: str,
        evidence: list[dict[str, Any]],
        question_type: str,
    ) -> tuple[bool, str]:
        """Verify that the retrieved evidence is both present AND relevant to the
        specific question type.

        Returns ``(is_sufficient, reason)``. When not sufficient, *reason* is
        shown to the user so they know the information could not be verified.

        The check goes beyond "does evidence have content" — it validates that
        the content matches what the question is actually asking for:

        * entry_points  — symbols must match known entry-point names/kinds and
                          have a file path. Confirmed vs weak candidates are
                          distinguished.
        * scope         — file-level items with symbol counts.
        * architecture  / dependencies — items must contain real CODE_RELATION
                          edges, not just isolated symbols.
        * workflows     — symbols with outgoing call relationships.
        * data_model    — data/persistence-oriented symbols.
        * security      — auth/crypto-related symbols.
        * general       — any non-empty evidence is accepted.
        """

        # ── Empty-evidence fast path ────────────────────────────────────
        if not evidence:
            empty_reasons = {
                "entry_points":  "No entry-point symbols were found in the knowledge graph for this repository.",
                "scope":          "No repository scope or file information was found in the knowledge graph.",
                "architecture":   "No architecture or component information was found in the knowledge graph.",
                "dependencies":   "No code relationships or dependency information was found in the knowledge graph.",
                "workflows":      "No workflow or orchestration patterns were found in the knowledge graph.",
                "data_model":     "No data model or persistence information was found in the knowledge graph.",
                "security":       "No security-related symbols were found in the knowledge graph.",
                "general":        "No evidence was found in the knowledge graph for this question.",
            }
            return False, empty_reasons.get(question_type, empty_reasons["general"])

        # ── Question-type-specific relevance checks ─────────────────────
        if question_type == "entry_points":
            return self._validate_entry_point_evidence(evidence)

        if question_type == "scope":
            return self._validate_scope_evidence(evidence)

        if question_type in ("architecture", "dependencies"):
            return self._validate_relationship_evidence(evidence, question_type)

        if question_type == "workflows":
            return self._validate_workflow_evidence(evidence)

        if question_type == "data_model":
            return self._validate_data_model_evidence(evidence)

        if question_type == "security":
            return self._validate_security_evidence(evidence)

        # general — accept any non-empty evidence with at least one field
        for item in evidence:
            if item.get("symbol") or item.get("file") or item.get("symbol_summary") or item.get("name"):
                return True, ""
        return False, "Retrieved evidence items do not contain usable information."

    # ------------------------------------------------------------------
    # Per-type validators
    # ------------------------------------------------------------------

    # Names and kinds that indicate a genuine entry point
    _ENTRY_POINT_NAMES = {
        "main", "app", "run", "cli", "index", "server", "start",
        "__main__", "create_app", "application", "bootstrap",
        "init", "launch", "serve", "execute", "handler",
    }
    _ENTRY_POINT_KINDS = {"entry_point", "main", "endpoint", "handler"}

    def _validate_entry_point_evidence(
        self, evidence: list[dict[str, Any]]
    ) -> tuple[bool, str]:
        """For entry-point questions, require symbols that match known
        entry-point names or kinds, each with a file path.

        Distinguishes:
          * confirmed — symbol name or kind matches a known entry-point pattern
            AND a file path is present.
          * weak candidate — has a file path and summary but the symbol name
            does not match any known entry-point pattern.

        Reports uncertainty when only weak candidates are available.
        """
        confirmed: list[dict[str, Any]] = []
        weak: list[dict[str, Any]] = []

        for item in evidence:
            name = (item.get("symbol") or item.get("name") or "").lower()
            kind = (item.get("kind") or "").lower()
            file_path = item.get("file") or ""
            retrieval_strategy = item.get("retrieval_strategy", "")

            # If the retrieval came from the entry-point structural query,
            # it was already filtered — trust it as confirmed.
            if retrieval_strategy == "entry_point" and file_path:
                confirmed.append(item)
                continue

            name_match = name in self._ENTRY_POINT_NAMES
            kind_match = kind in self._ENTRY_POINT_KINDS

            has_source = bool(file_path)
            has_summary = bool(item.get("symbol_summary") or item.get("summary"))

            if (name_match or kind_match) and has_source:
                confirmed.append(item)
            elif has_source and has_summary:
                weak.append(item)

        if confirmed:
            logger.info(
                "Entry-point validation: %d confirmed, %d weak candidates",
                len(confirmed), len(weak),
            )
            return True, ""

        if weak:
            logger.info(
                "Entry-point validation: 0 confirmed, %d weak candidates — reporting uncertainty",
                len(weak),
            )
            return (
                True,
                "UNCERTAIN: Only weak entry-point candidates were found. "
                "No symbols matched known entry-point names (main, app, run, cli, "
                "server, etc.). The following symbols were found but could not be "
                "confirmed as entry points.",
            )

        return False, (
            "Retrieved evidence does not contain any symbols matching known "
            "entry-point patterns. No symbols named main, app, run, cli, server, "
            "start, or similar were found with file paths."
        )

    def _validate_scope_evidence(
        self, evidence: list[dict[str, Any]]
    ) -> tuple[bool, str]:
        """For scope questions, require file-level items with symbol information."""
        has_file_info = False
        for item in evidence:
            file_path = item.get("file") or ""
            summary = item.get("symbol_summary") or item.get("summary") or ""
            # Scope evidence should have file paths and either symbol counts or summaries
            if file_path and ("symbol" in summary.lower() or "contains" in summary.lower() or summary):
                has_file_info = True
                break

        if has_file_info:
            return True, ""
        return False, (
            "Retrieved evidence does not contain file-level scope information. "
            "No files with symbol counts or module descriptions were found."
        )

    def _validate_relationship_evidence(
        self, evidence: list[dict[str, Any]], question_type: str
    ) -> tuple[bool, str]:
        """For architecture/dependency questions, require items that contain
        actual CODE_RELATION edges — not just isolated symbols."""
        items_with_relationships = 0
        for item in evidence:
            relationships = item.get("relationships") or []
            # Filter out null entries (the Cypher collects null when no edge exists)
            real_rels = [r for r in relationships if r is not None]
            if real_rels:
                items_with_relationships += 1

        if items_with_relationships >= 1:
            logger.info(
                "%s validation: %d items have real relationships",
                question_type, items_with_relationships,
            )
            return True, ""

        label = "architecture" if question_type == "architecture" else "dependency"
        return False, (
            f"Retrieved evidence contains symbols but none have {label} "
            "relationships. The knowledge graph may not have CODE_RELATION "
            "edges for this repository."
        )

    def _validate_workflow_evidence(
        self, evidence: list[dict[str, Any]]
    ) -> tuple[bool, str]:
        """For workflow questions, require symbols with outgoing call
        relationships that indicate orchestration."""
        items_with_outgoing = 0
        for item in evidence:
            relationships = item.get("relationships") or []
            outgoing = [
                r for r in relationships
                if r and isinstance(r, dict) and r.get("direction") == "outgoing"
            ]
            if outgoing:
                items_with_outgoing += 1

        if items_with_outgoing >= 1:
            logger.info("Workflow validation: %d items with outgoing calls", items_with_outgoing)
            return True, ""

        return False, (
            "Retrieved evidence does not contain symbols with outgoing call "
            "relationships. No workflow or orchestration patterns were found."
        )

    def _validate_data_model_evidence(
        self, evidence: list[dict[str, Any]]
    ) -> tuple[bool, str]:
        """For data-model questions, require symbols that relate to data
        structures, persistence, or schemas."""
        data_indicators = {
            "model", "entity", "schema", "table", "column", "field",
            "persist", "database", "orm", "dto", "repository",
        }
        has_data_symbol = False
        for item in evidence:
            name = (item.get("symbol") or item.get("name") or "").lower()
            kind = (item.get("kind") or "").lower()
            summary = (item.get("symbol_summary") or item.get("summary") or "").lower()
            labels = " ".join(item.get("symbol_labels") or []).lower()

            text = f"{name} {kind} {summary} {labels}"
            if any(ind in text for ind in data_indicators):
                has_data_symbol = True
                break

        if has_data_symbol:
            return True, ""
        return False, (
            "Retrieved evidence does not contain data model or persistence "
            "symbols. No entities, schemas, or database-related symbols were found."
        )

    def _validate_security_evidence(
        self, evidence: list[dict[str, Any]]
    ) -> tuple[bool, str]:
        """For security questions, require symbols related to authentication,
        authorization, encryption, or security controls."""
        security_indicators = {
            "auth", "login", "password", "token", "jwt", "session",
            "encrypt", "decrypt", "cipher", "crypto", "hash",
            "rbac", "role", "permission", "access", "filter",
            "security", "vulnerability", "sanitize", "validate",
        }
        has_security_symbol = False
        for item in evidence:
            name = (item.get("symbol") or item.get("name") or "").lower()
            kind = (item.get("kind") or "").lower()
            summary = (item.get("symbol_summary") or item.get("summary") or "").lower()
            labels = " ".join(item.get("symbol_labels") or []).lower()

            text = f"{name} {kind} {summary} {labels}"
            if any(ind in text for ind in security_indicators):
                has_security_symbol = True
                break

        if has_security_symbol:
            return True, ""
        return False, (
            "Retrieved evidence does not contain security-related symbols. "
            "No authentication, authorization, encryption, or access control "
            "symbols were found."
        )

    # ---------------------------------------------------------
    # Neo4j Graph RAG retrieval
    # ---------------------------------------------------------

    @log_call(logger)
    def _retrieve_evidence(
        self, question: str, repository: str | None = None
    ) -> list[dict[str, Any]]:
        """
        Neo4j Graph RAG retrieval with structural routing:
        1. Classify the question to determine the right retrieval strategy.
        2. For structural questions (entry points, scope, architecture, workflows),
           run dedicated Cypher queries that traverse the graph directly.
        3. Only fall through to vector search for general/semantic questions.
        4. Keyword matching as a final fallback.
        """
        logger.info("Starting Neo4j evidence retrieval for query: %r", question)
        q_lower = question.lower()
        words = list(dict.fromkeys(
            re.findall(r"[a-zA-Z_][a-zA-Z0-9_]{2,}", q_lower)
        ))
        stopwords = {
            "what", "which", "where", "when", "does", "this",
            "that", "with", "from", "have", "about", "explain",
            "please", "show", "tell", "could", "would", "should",
            "repository", "function", "method", "class", "code",
        }
        terms = [word for word in words if word not in stopwords][:15]
        logger.info("Extracted %d search terms for graph querying: %s", len(terms), terms)

        evidence_by_id: dict[str, dict[str, Any]] = {}

        # ── Step 1: Classify the question ──────────────────────────────
        question_type = self._classify_question(question)
        logger.info("Question classified as: %s", question_type)
        if question_type == "conceptual":
            logger.info("Conceptual request detected; skipping repository retrieval")
            return []

        # ── Step 2: Structural retrieval ────────────────────────────────
        if question_type != "general":
            structural_results = self._retrieve_structural_evidence(question_type, terms)
            if structural_results:
                logger.info(
                    "Structural retrieval returned %d results; skipping vector/keyword search",
                    len(structural_results),
                )
                for row in structural_results:
                    sid = row.get("symbol_id") or row.get("symbol") or row.get("name") or row.get("file")
                    if sid:
                        evidence_by_id[str(sid)] = row
                # Keep structural evidence and continue with semantic/keyword retrieval.
                # Multiple retrieval modes often provide complementary context.

            # Primary structural query returned nothing.
            # Try a type-specific secondary discovery strategy before giving up.
            logger.info(
                "Structural retrieval returned no results for type=%s; "
                "attempting secondary discovery strategy",
                question_type,
            )
            secondary_results = self._retrieve_structural_fallback(question_type, terms)
            if secondary_results:
                logger.info(
                    "Secondary discovery returned %d results for type=%s",
                    len(secondary_results), question_type,
                )
                for row in secondary_results:
                    sid = row.get("symbol_id") or row.get("symbol") or row.get("name") or row.get("file")
                    if sid:
                        evidence_by_id[str(sid)] = row
                # Keep fallback evidence and continue with semantic/keyword retrieval.

            # Structural retrieval can miss a valid answer because the graph may be
            # incomplete or the user's wording may not match stored relationship types.
            # Continue to vector and keyword retrieval instead of terminating early.
            logger.info(
                "Structural retrieval returned no results for type=%s; "
                "continuing with semantic and keyword retrieval",
                question_type,
            )

        # ── Step 3: Vector RAG search (also used as a complementary retrieval mode) ──
        logger.info("Generating query embedding for Neo4j Vector RAG retrieval")
        embedding = self._get_embedding(question)
        if embedding:
            logger.info("Executing vector index similarity search in Neo4j (limit=8)")
            # Attempt 1: Neo4j Vector Index
            vector_index_query = """
            CALL db.index.vector.queryNodes('symbol_embeddings', $limit, $embedding)
            YIELD node AS s, score
            MATCH (repo:Repository)-[:CONTAINS]->(file:File)-[:DEFINES]->(s)
            WHERE NOT file.path CONTAINS 'test' AND NOT s.name STARTS WITH 'test_'
            OPTIONAL MATCH (s)-[r:CODE_RELATION]-(other)
            RETURN
                repo.path AS repository,
                file.path AS file,
                elementId(s) AS symbol_id,
                coalesce(properties(s)['name'], '') AS symbol,
                coalesce(properties(s)['name'], '') AS name,
                labels(s) AS symbol_labels,
                coalesce(properties(s)['kind'], '') AS kind,
                coalesce(properties(s)['signature'], '') AS signature,
                coalesce(properties(s)['symbol_summary'], properties(s)['summary'], properties(s)['description'], '') AS symbol_summary,
                collect(DISTINCT CASE WHEN r IS NULL THEN null ELSE {
                    direction: CASE WHEN startNode(r) = s THEN 'outgoing' ELSE 'incoming' END,
                    kind: coalesce(properties(r)['kind'], type(r)),
                    summary: coalesce(properties(r)['summary'], properties(r)['relationship_summary'], ''),
                    target: coalesce(properties(other)['name'], properties(other)['path'], ''),
                    target_summary: coalesce(properties(other)['summary'], properties(other)['symbol_summary'], properties(other)['description'], '')
                } END)[..15] AS relationships,
                score
            ORDER BY score DESC
            """
            try:
                with self.driver.session(database=self.database) as session:
                    rows = self._safe_rows(session.run(vector_index_query, limit=8, embedding=embedding))
                    logger.info("Vector index query returned %d matches", len(rows))
                    for row in rows:
                        sid = row.get("symbol_id") or row.get("symbol") or row.get("name")
                        if sid:
                            evidence_by_id[str(sid)] = row
            except Exception as exc:
                logger.info("Vector index search unavailable (%s); trying cosine similarity function fallback", exc)
                # Attempt 2: Cypher vector similarity function fallback
                vector_func_query = """
                MATCH (repo:Repository)-[:CONTAINS]->(file:File)-[:DEFINES]->(s:Symbol)
                WHERE properties(s)['symbol_summary_embedding'] IS NOT NULL
                  AND NOT file.path CONTAINS 'test' AND NOT s.name STARTS WITH 'test_'
                WITH repo, file, s,
                     vector.similarity.cosine(properties(s)['symbol_summary_embedding'], $embedding) AS score
                WHERE score > 0.2
                ORDER BY score DESC
                LIMIT $limit
                OPTIONAL MATCH (s)-[r:CODE_RELATION]-(other)
                RETURN
                    repo.path AS repository,
                    file.path AS file,
                    elementId(s) AS symbol_id,
                    coalesce(properties(s)['name'], '') AS symbol,
                    coalesce(properties(s)['name'], '') AS name,
                    labels(s) AS symbol_labels,
                    coalesce(properties(s)['kind'], '') AS kind,
                    coalesce(properties(s)['signature'], '') AS signature,
                    coalesce(properties(s)['symbol_summary'], properties(s)['summary'], properties(s)['description'], '') AS symbol_summary,
                    collect(DISTINCT CASE WHEN r IS NULL THEN null ELSE {
                        direction: CASE WHEN startNode(r) = s THEN 'outgoing' ELSE 'incoming' END,
                        kind: coalesce(properties(r)['kind'], type(r)),
                        summary: coalesce(properties(r)['summary'], properties(r)['relationship_summary'], ''),
                        target: coalesce(properties(other)['name'], properties(other)['path'], ''),
                        target_summary: coalesce(properties(other)['summary'], properties(other)['symbol_summary'], properties(other)['description'], '')
                    } END)[..15] AS relationships,
                    score
                ORDER BY score DESC
                """
                try:
                    with self.driver.session(database=self.database) as session:
                        rows = self._safe_rows(session.run(vector_func_query, limit=8, embedding=embedding))
                        logger.info("Cosine similarity query returned %d matches", len(rows))
                        for row in rows:
                            sid = row.get("symbol_id") or row.get("symbol") or row.get("name")
                            if sid:
                                evidence_by_id[str(sid)] = row
                except Exception as func_exc:
                    logger.debug("Cosine similarity query failed: %s", func_exc)
        else:
            logger.info("Skipping vector search as embedding is unavailable")

        # Keyword / Hybrid Graph search
        if terms or not evidence_by_id:
            logger.info("Executing keyword graph query in Neo4j with terms=%s", terms)
            keyword_query = """
            MATCH (repo:Repository)-[:CONTAINS]->(file:File)
                  -[:DEFINES]->(s:Symbol)
            WHERE NOT file.path CONTAINS 'test' AND NOT s.name STARTS WITH 'test_'

            WITH repo, file, s,
                 coalesce(properties(s)['name'], '') AS symbol_name,
                 coalesce(properties(s)['summary'], properties(s)['symbol_summary'],
                          properties(s)['description'], '') AS symbol_summary,
                 coalesce(properties(s)['signature'], '') AS signature

            WITH repo, file, s, symbol_name, symbol_summary, signature,
                 size([term IN $terms
                       WHERE toLower(symbol_name) CONTAINS term
                          OR toLower(symbol_summary) CONTAINS term
                          OR toLower(signature) CONTAINS term]) AS score

            WHERE score > 0 OR size($terms) = 0

            WITH repo, file, s, symbol_name, symbol_summary,
                 signature, score
            ORDER BY score DESC, symbol_name
            LIMIT 8

            OPTIONAL MATCH (s)-[r:CODE_RELATION]-(other)

            RETURN
                repo.path AS repository,
                file.path AS file,
                elementId(s) AS symbol_id,
                symbol_name AS symbol,
                symbol_name AS name,
                labels(s) AS symbol_labels,
                coalesce(s.kind, '') AS kind,
                signature AS signature,
                symbol_summary AS symbol_summary,
                collect(DISTINCT CASE WHEN r IS NULL THEN null ELSE {
                    direction: CASE
                        WHEN startNode(r) = s THEN 'outgoing'
                        ELSE 'incoming'
                    END,
                    kind: coalesce(properties(r)['kind'], type(r)),
                    summary: coalesce(
                        properties(r)['summary'], properties(r)['relationship_summary'], ''
                    ),
                    target: coalesce(properties(other)['name'], properties(other)['path'], ''),
                    target_summary: coalesce(
                        properties(other)['summary'],
                        properties(other)['symbol_summary'],
                        properties(other)['description'],
                        ''
                    )
                } END)[..15] AS relationships,
                score
            ORDER BY score DESC
            """
            try:
                with self.driver.session(database=self.database) as session:
                    rows = self._safe_rows(session.run(keyword_query, terms=terms))
                    logger.info("Keyword graph search returned %d candidate symbols", len(rows))
                    for row in rows:
                        sid = row.get("symbol_id") or row.get("symbol") or row.get("name")
                        if sid and str(sid) not in evidence_by_id:
                            evidence_by_id[str(sid)] = row
            except Exception as exc:
                logger.debug("Keyword graph query failed: %s", exc)

        results = list(evidence_by_id.values())
        if repository:
            results = [row for row in results if row.get("repository") == repository]
        results = sorted(results, key=lambda r: r.get("score", 0), reverse=True)
        logger.info("Retrieved %d unique evidence items from Neo4j (top %d retained)", len(evidence_by_id), min(len(results), 10))
        return results[:10]

    @log_call(logger)
    def _retrieve_repository_overview(self) -> list[dict[str, Any]]:
        logger.info("Querying repository overview fallback from Neo4j")
        query = """
        MATCH (repo:Repository)-[:CONTAINS]->(file:File)
        OPTIONAL MATCH (file)-[:DEFINES]->(symbol:Symbol)
        RETURN
            repo.path AS repository,
            count(DISTINCT file) AS file_count,
            count(DISTINCT symbol) AS symbol_count,
            collect(DISTINCT file.path)[..10] AS sample_files
        ORDER BY file_count DESC
        LIMIT 10
        """
        try:
            with self.driver.session(database=self.database) as session:
                rows = self._safe_rows(session.run(query))
                logger.info("Retrieved repository overview with %d entries", len(rows))
                return rows
        except Exception as exc:
            logger.warning("Repository overview query failed: %s", exc)
            return []

    # ---------------------------------------------------------
    # Answer generation
    # ---------------------------------------------------------

    @log_call(logger)
    def _summarize_evidence(self, question: str, evidence: list[dict[str, Any]]) -> str:
        """Fallback natural-language summary when LLM is unavailable."""
        logger.info("Generating fallback evidence summary for %d items", len(evidence))
        q = question.lower().strip()
        if q in {"hi", "hello", "hey", "greetings", "good morning", "good afternoon", "good evening"}:
            return _load_prompt("fallback_greeting.txt")

        if not evidence:
            return _load_prompt("fallback_no_evidence.txt")

        if any(token in q for token in ["entry point", "entrypoint", "main function", "startup", "main"]):
            names = [
                row.get("symbol") or row.get("name")
                for row in evidence
                if row.get("symbol") or row.get("name")
            ]
            verified = sorted(set(str(n) for n in names if n))[:8]
            if not verified:
                # Evidence was present but contained no extractable symbol names.
                # Do not substitute generic filler — tell the user what was found.
                return _load_prompt("fallback_no_evidence.txt")
            return _load_prompt("fallback_entry_points.txt").format(names=", ".join(verified))

        capabilities = []
        for row in evidence[:5]:
            sym = row.get("symbol") or row.get("name")
            summary = row.get("symbol_summary") or row.get("summary")
            if summary and len(summary) > 15:
                capabilities.append(f"{sym}: {summary}")
            elif sym:
                capabilities.append(f"{sym}")

        if capabilities:
            bullet_points = "\n".join(f"• {c}" for c in capabilities)
            return _load_prompt("fallback_capabilities.txt").format(bullet_points=bullet_points)

        return _load_prompt("fallback_generic.txt")

    @log_call(logger)
    def _answer(
        self,
        original_question: str,
        resolved_question: str,
        evidence: list[dict[str, Any]],
        session_id: str = "default",
    ) -> str:
        logger.info(
            "Generating answer (original_question=%r, resolved_question=%r, evidence_items=%d, session_id=%s)",
            original_question,
            resolved_question,
            len(evidence),
            session_id,
        )
        history = self.memory.get_history(session_id, limit=self.max_history)
        is_general = self._is_general_conversation(original_question)

        # ── Advisory evidence assessment ────────────────────────────────
        # Validation informs the model; it does not hard-stop the conversation.
        # This allows conceptual designs and useful partial answers while still
        # preventing unsupported claims about the actual repository.
        uncertainty_note = ""
        if not is_general and not evidence:
            logger.info("No repository evidence available; allowing a transparent or conceptual answer")
            uncertainty_note = (
                "\n\nEVIDENCE LIMITATION: No repository evidence was retrieved. "
                "For questions about the actual codebase, explicitly state that the behavior "
                "cannot be verified from current evidence. For conceptual requests, examples, "
                "or proposed diagrams, still provide a useful answer and label it as a proposal. "
                "Do not invent repository-specific facts."
            )

        # ── Build context ──────────────────────────────────────────────
        if evidence:
            logger.info("Formatting %d Neo4j evidence items as prompt context", len(evidence))
            context = json.dumps(evidence, indent=2, default=str)
            if uncertainty_note:
                context += uncertainty_note
        elif is_general:
            logger.info("General conversation query; omitting repository context")
            context = "General conversational query. No repository lookup needed."
        else:
            # No evidence and not general conversation — do NOT use a vague
            # repository overview as fallback. Tell the LLM the evidence is empty
            # so it cannot hallucinate.
            logger.info("No evidence items found; telling LLM that evidence is empty")
            context = (
                "No repository evidence was retrieved for this question. Do not claim that any "
                "component, function, workflow, or relationship exists in the actual repository. "
                "If the user asks what the repository currently does, explain this limitation and "
                "suggest what evidence would help. If the user asks for a conceptual design, "
                "example, flowchart, sequence diagram, or recommendation, answer helpfully as a "
                "proposed design and clearly label it as conceptual rather than repository-verified."
            )

        messages = [
            {
                "role": "system",
                "content": _load_prompt("answer_system.txt") + "\n\n" + (
                    "DYNAMIC RESPONSE GUIDANCE: Interpret the user's intent from the full request; "
                    "do not force every request into a fixed answer template. Select a useful format "
                    "for the task, such as concise prose, a table, a Mermaid flowchart, a sequence "
                    "diagram, an architecture sketch, a checklist, or code. Use retrieved evidence "
                    "for claims about the real repository. Distinguish verified facts, inferences, "
                    "and proposed designs. When evidence is missing, do not stop automatically: "
                    "answer conceptual requests as conceptual proposals, and be transparent about "
                    "unverified repository-specific requests. Never fabricate repository facts."
                ),
            },
            *history,
            {
                "role": "user",
                "content": _load_prompt("answer_user.txt").format(
                    original_question=original_question,
                    resolved_question=resolved_question,
                    context=context,
                ),
            },
        ]

        try:
            answer = self._llm(messages)
            logger.info("LLM successfully generated answer (%d characters)", len(answer))
            return answer
        except Exception as exc:
            logger.warning("LLM response generation failed (%s); returning grounded evidence summary", exc)
            return self._summarize_evidence(original_question, evidence)

    # ---------------------------------------------------------
    # Public chatbot interface
    # ---------------------------------------------------------

    @log_call(logger)
    def ask(
        self,
        question: str,
        session_id: str = "default",
        on_event: "Callable[[dict[str, Any]], None] | None" = None,
    ) -> dict[str, Any]:
        question = question.strip()
        logger.info("Chatbot received question [session_id=%s]: %r", session_id, question)
        if not question:
            logger.info("Empty question received; returning early prompt")
            return {"question": "", "resolved_question": "", "answer": "Please enter a question.", "evidence": [], "usage": {}, "steps": []}

        # Reset per-request token counters
        self._usage_prompt_tokens = 0
        self._usage_completion_tokens = 0
        self._usage_model = self.model
        steps: list[str] = []

        def emit(event: dict[str, Any]) -> None:
            """Send an event to the WebSocket callback if one is attached."""
            if on_event:
                try:
                    on_event(event)
                except Exception:
                    pass  # don't let callback errors break the pipeline

        def respond_early(answer: str) -> dict[str, Any]:
            result = {
                "question": question,
                "resolved_question": question,
                "answer": answer,
                "evidence": [],
                "usage": {},
                "steps": [],
            }
            self.memory.add_history(session_id, "user", question)
            self.memory.add_history(session_id, "assistant", answer)
            emit({"type": "answer", "answer": answer, "evidence": [], "documents": [], "steps": [], "usage": {}})
            emit({"type": "done"})
            return result

        def get_repository_names() -> list[str]:
            from code_fabric.neo4j_store import get_list_elements
            
            repositories = get_list_elements(
                self.uri,
                self.username,
                self.password,
                self.database,
                list_name="Repository",
            )
            return repositories or []

        def select_repository() -> dict[str, Any]:
            repositories = get_repository_names()
            if not repositories:
                answer = "No repositories are available in Neo4j yet. Build or import a repository graph, then try again."
                return respond_early(answer)

            pending = self.memory.get_session_value(session_id, "repository_selection_pending")
            if pending:
                choice = question.strip()
                selected_repository = None
                if choice.isdecimal() and 1 <= int(choice) <= len(repositories):
                    selected_repository = repositories[int(choice) - 1]
                elif choice in repositories:
                    selected_repository = choice

                if selected_repository:
                    self.memory.set_session_value(session_id, "repository", selected_repository)
                    self.memory.delete_session_value(session_id, "repository_selection_pending")
                    answer = f"Repository selected: `{selected_repository}`. What would you like to know about it?"
                    return respond_early(answer)

            choices = "\n".join(f"{index}. `{path}`" for index, path in enumerate(repositories, 1))
            answer = f"Select a repository by replying with its number or exact path:\n\n{choices}"
            self.memory.set_session_value(session_id, "repository_selection_pending", "1")
            return respond_early(answer)

        selected_repository = self.memory.get_session_value(session_id, "repository")
        if not selected_repository:
            # check if question has repo name in it
            repositories = get_repository_names()
            # for repo in repositories:
            #     # handle direct match or partial match (case-insensitive, half words match,substring match)
            #     if repo.lower() in question.lower() or any(word.lower() in repo.lower() for word in question.split()):
            #         selected_repository = repo
            #         self.memory.set_session_value(session_id, "repository", selected_repository)
            #         logger.info("Repository %s auto-selected from question for session_id=%s", selected_repository, session_id)
            #         break
            # else:
            logger.info("No repository selected for session_id=%s; prompting user to select one", session_id)
            return select_repository()
            

        # Check QA cache in Redis memory
        cache_key = self._make_cache_key(session_id, question, selected_repository)
        cached = self.memory.get_qa_cache(cache_key)
        if cached:
            logger.info("QA cache HIT in Redis/memory for question [session_id=%s]; returning cached result", session_id)
            return {**cached, "cached": True}

        logger.info("QA cache MISS for question [session_id=%s]", session_id)

        # ── Archetype tool dispatch ──────────────────────────────────────
        archetype_intent = detect_archetype_intent(question, repository_name=selected_repository)
        if archetype_intent:
            return handle_archetype_intent(
                self,
                archetype_intent,
                question,
                session_id,
                on_event=emit,
                generator_mode=ARCHETYPE_DOCUMENT_GENERATOR,
            )
        # ────────────────────────────────────────────────────────────────

        is_general = self._is_general_conversation(question)

        steps.append("Resolving question context")
        emit({"type": "step", "step": "Resolving question context"})
        logger.info("[Step 1/4] Resolving question conversational context")
        resolved = self._resolve_question(question, session_id=session_id)

        if is_general:
            logger.info("Skipping Neo4j retrieval for general conversational query")
            evidence: list[dict[str, Any]] = []
            steps.append("General conversation — skipping graph retrieval")
            emit({"type": "step", "step": "General conversation — skipping graph retrieval"})
        else:
            steps.append("Retrieving evidence from knowledge graph")
            emit({"type": "step", "step": "Retrieving evidence from knowledge graph"})
            logger.info("[Step 2/4] Retrieving graph evidence from Neo4j")
            evidence = self._retrieve_evidence(resolved, repository=selected_repository)
            steps.append(f"Found {len(evidence)} evidence item(s)")
            emit({"type": "step", "step": f"Found {len(evidence)} evidence item(s)"})

        steps.append("Generating answer")
        emit({"type": "step", "step": "Generating answer"})
        logger.info("[Step 3/4] Generating answer from retrieved evidence")
        answer = self._answer(question, resolved, evidence, session_id=session_id)

        steps.append("Saving to conversation history")
        emit({"type": "step", "step": "Saving to conversation history"})
        logger.info("[Step 4/4] Updating conversation history in Redis memory")
        self.memory.add_history(session_id, "user", question)
        self.memory.add_history(session_id, "assistant", answer)

        usage = {
            "model": self._usage_model,
            "prompt_tokens": self._usage_prompt_tokens,
            "completion_tokens": self._usage_completion_tokens,
            "total_tokens": self._usage_prompt_tokens + self._usage_completion_tokens,
        }
        emit({"type": "usage", "usage": usage})

        result = {
            "question": question,
            "resolved_question": resolved,
            "answer": answer,
            "evidence": evidence,
            "usage": usage,
            "steps": steps,
            # _repository is stored in the cache entry so invalidate_qa_for_repository
            # can scan Redis and delete only entries belonging to this repository.
            "_repository": str(self.uri),
        }

        logger.info("Caching answer in Redis memory [session_id=%s]", session_id)
        self.memory.set_qa_cache(cache_key, result)
        logger.info("ask() completed successfully for session_id=%s", session_id)

        emit({"type": "answer", "answer": answer, "evidence": evidence, "documents": [], "steps": steps, "usage": usage})
        emit({"type": "done"})

        return result

    @log_call(logger)
    def reset_conversation(self, session_id: str = "default") -> None:
        logger.info("Resetting conversation memory for session_id=%s", session_id)
        self.memory.clear_history(session_id)
        self.memory.delete_session_value(session_id, "repository")
        self.memory.delete_session_value(session_id, "repository_selection_pending")

    # ---------------------------------------------------------
    # Archetype generation tools
    # ---------------------------------------------------------

    @log_call(logger)
    def list_archetypes(self) -> list[dict[str, Any]]:
        """Return a summary list of all available knowledge archetypes."""
        return list_archetypes()

    @log_call(logger)
    def generate_archetype_document(
        self,
        archetype_id: str,
        repository_name: str,
        output_dir: str = "./generated_documents",
        relevancy_threshold: float = 0.70,
        max_retries: int = 1,
        session_id: str = "default",
    ) -> dict[str, Any]:
        """Generate, validate, and save a single knowledge archetype document."""
        return generate_archetype_document(
            agent=self,
            archetype_id=archetype_id,
            repository_name=repository_name,
            output_dir=output_dir,
            relevancy_threshold=relevancy_threshold,
            max_retries=max_retries,
            session_id=session_id,
            generator_mode=ARCHETYPE_DOCUMENT_GENERATOR,
        )

    @log_call(logger)
    def generate_all_archetype_documents(
        self,
        repository_name: str,
        output_dir: str = "./generated_documents",
        relevancy_threshold: float = 0.70,
        max_retries: int = 1,
        archetype_ids: list[str] | None = None,
        session_id: str = "default",
    ) -> dict[str, Any]:
        """Generate, validate, and save all (or a subset of) knowledge archetype documents."""
        return generate_all_archetype_documents(
            agent=self,
            repository_name=repository_name,
            output_dir=output_dir,
            relevancy_threshold=relevancy_threshold,
            max_retries=max_retries,
            archetype_ids=archetype_ids,
            session_id=session_id,
            generator_mode=ARCHETYPE_DOCUMENT_GENERATOR,
        )


RepoBAAgent = RepoBAChatbot


def main() -> None:
    parser = argparse.ArgumentParser(description="Code Knowledge Agent with Neo4j Graph RAG and Redis Memory")
    parser.add_argument("question", nargs="?", default=None, help="Question to ask (interactive if omitted)")
    parser.add_argument("--session-id", default="default", help="Session ID for Redis conversation memory")
    parser.add_argument("--uri", default=None, help="Neo4j URI")
    parser.add_argument("--username", default=None, help="Neo4j username")
    parser.add_argument("--password", default=None, help="Neo4j password")
    parser.add_argument("--database", default=None, help="Neo4j database")
    parser.add_argument("--redis-url", default=None, help="Redis URL")
    parser.add_argument("--model", default=None, help="Primary LLM model (e.g. gemini/gemini-3.5-flash)")
    parser.add_argument("--fallback-model", default=None, help="Fallback LLM model (e.g. ollama/gemma3:4b)")
    args = parser.parse_args()

    bot = RepoBAChatbot(
        uri=args.uri,
        username=args.username,
        password=args.password,
        database=args.database,
        redis_url=args.redis_url,
        model=args.model,
        fallback_model=args.fallback_model,
    )

    if args.question:
        try:
            result = bot.ask(args.question, session_id=args.session_id)
            print(f"\nAssistant: {result['answer']}")
        finally:
            bot.close()
        return

    print("Code Knowledge Agent (Neo4j Graph RAG + Redis Memory)")
    print("Ask repository questions. Commands: /reset, /exit")

    try:
        while True:
            try:
                question = input("\nYou: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nGoodbye.")
                break

            if question.lower() in {"/exit", "exit", "quit"}:
                break

            if question.lower() == "/reset":
                bot.reset_conversation(session_id=args.session_id)
                print("Conversation history cleared.")
                continue

            try:
                result = bot.ask(question, session_id=args.session_id)
                print(f"\nAssistant: {result['answer']}")
            except Exception as exc:
                print(f"Request failed: {exc}")
    finally:
        bot.close()


# if __name__ == "__main__":
#     main()

