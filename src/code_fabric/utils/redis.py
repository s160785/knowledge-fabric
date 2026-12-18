"""Redis memory and cache integration for conversation history, embeddings, and QA."""

from __future__ import annotations

import hashlib
import json
import os
from typing import Any

try:
    import redis
except ImportError:
    redis = None

from code_fabric.utils.logging import get_logger

logger = get_logger(__name__)


class RedisMemory:
    """Manages conversation history, query embeddings, and QA cache in Redis with in-memory fallback."""

    # NOTE: embeddings are content-addressed (hash of text) and safe to share
    # across instances — they contain no session-specific data.
    _shared_embeddings: dict[str, list[float]] = {}

    def __init__(self, redis_url: str | None = None, ttl: int = 86400) -> None:
        self.ttl = ttl
        self.redis_client = None

        # Per-instance in-memory stores so two browser tabs / requests
        # never bleed into each other when Redis is unavailable.
        self._local_history: dict[str, list[dict[str, str]]] = {}
        self._local_qa: dict[str, dict[str, Any]] = {}
        self._local_session_values: dict[tuple[str, str], str] = {}

        # Embeddings are keyed by content hash — safe to share across instances.
        self._local_embeddings = self._shared_embeddings

        url = redis_url or os.getenv("REDIS_URL", "redis://localhost:6379/0")
        if redis is not None and url:
            try:
                client = redis.from_url(url, decode_responses=True, socket_timeout=2)
                client.ping()
                self.redis_client = client
                logger.info("Connected to Redis cache at %s", url)
            except Exception as exc:
                logger.warning("Redis unavailable (%s); falling back to in-memory cache", exc)
                self.redis_client = None

    def get_history(self, session_id: str, limit: int = 12) -> list[dict[str, str]]:
        if self.redis_client:
            try:
                key = f"ba_chat:history:{session_id}"
                items = self.redis_client.lrange(key, -limit, -1)
                logger.debug("Redis memory get_history fetched %d items for session_id=%s", len(items), session_id)
                return [json.loads(item) for item in items]
            except Exception as exc:
                logger.debug("Redis get_history error: %s", exc)
        local_items = self._local_history.get(session_id, [])[-limit:]
        logger.debug("In-memory fallback get_history fetched %d items for session_id=%s", len(local_items), session_id)
        return local_items

    def add_history(self, session_id: str, role: str, content: str, max_items: int = 20) -> None:
        entry = {"role": role, "content": content}
        if self.redis_client:
            try:
                key = f"ba_chat:history:{session_id}"
                self.redis_client.rpush(key, json.dumps(entry))
                self.redis_client.ltrim(key, -max_items, -1)
                self.redis_client.expire(key, self.ttl)
                logger.info("Saved %s turn to Redis conversation memory [session_id=%s]", role, session_id)
                return
            except Exception as exc:
                logger.debug("Redis add_history error: %s", exc)
        hist = self._local_history.setdefault(session_id, [])
        hist.append(entry)
        if len(hist) > max_items:
            self._local_history[session_id] = hist[-max_items:]
        logger.info("Saved %s turn to in-memory conversation storage [session_id=%s]", role, session_id)

    def clear_history(self, session_id: str) -> None:
        logger.info("Clearing conversation memory for session_id=%s", session_id)
        if self.redis_client:
            try:
                self.redis_client.delete(f"ba_chat:history:{session_id}")
            except Exception as exc:
                logger.debug("Redis clear_history error: %s", exc)
        self._local_history.pop(session_id, None)

    def get_session_value(self, session_id: str, name: str) -> str | None:
        key = f"ba_chat:session:{session_id}:{name}"
        if self.redis_client:
            try:
                return self.redis_client.get(key)
            except Exception as exc:
                logger.debug("Redis get_session_value error: %s", exc)
        return self._local_session_values.get((session_id, name))

    def set_session_value(self, session_id: str, name: str, value: str) -> None:
        key = f"ba_chat:session:{session_id}:{name}"
        if self.redis_client:
            try:
                self.redis_client.set(key, value, ex=self.ttl)
                return
            except Exception as exc:
                logger.debug("Redis set_session_value error: %s", exc)
        self._local_session_values[(session_id, name)] = value

    def delete_session_value(self, session_id: str, name: str) -> None:
        key = f"ba_chat:session:{session_id}:{name}"
        if self.redis_client:
            try:
                self.redis_client.delete(key)
            except Exception as exc:
                logger.debug("Redis delete_session_value error: %s", exc)
        self._local_session_values.pop((session_id, name), None)

    def get_embedding(self, text: str) -> list[float] | None:
        h = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if self.redis_client:
            try:
                raw = self.redis_client.get(f"ba_chat:embed:{h}")
                if raw:
                    logger.debug("Redis embedding cache HIT for hash=%s", h[:8])
                    return json.loads(raw)
            except Exception as exc:
                logger.debug("Redis get_embedding error: %s", exc)
        cached = self._local_embeddings.get(h)
        if cached:
            logger.debug("In-memory embedding cache HIT for hash=%s", h[:8])
        return cached

    def set_embedding(self, text: str, embedding: list[float]) -> None:
        h = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if self.redis_client:
            try:
                self.redis_client.set(f"ba_chat:embed:{h}", json.dumps(embedding), ex=self.ttl)
                logger.info("Cached embedding in Redis for hash=%s (ttl=%ds)", h[:8], self.ttl)
                return
            except Exception as exc:
                logger.debug("Redis set_embedding error: %s", exc)
        self._local_embeddings[h] = embedding
        logger.info("Cached embedding in memory for hash=%s", h[:8])

    def get_qa_cache(self, query: str) -> dict[str, Any] | None:
        # query is already expected to be "{session_id}:{question}" — hash the
        # full string so different sessions with the same question never collide.
        h = hashlib.sha256(query.encode("utf-8")).hexdigest()
        if self.redis_client:
            try:
                raw = self.redis_client.get(f"ba_chat:qa:{h}")
                if raw:
                    logger.info("Redis QA cache HIT for query hash=%s", h[:8])
                    return json.loads(raw)
            except Exception as exc:
                logger.debug("Redis get_qa_cache error: %s", exc)
        cached = self._local_qa.get(h)
        if cached:
            logger.info("In-memory QA cache HIT for query hash=%s", h[:8])
        return cached

    def set_qa_cache(self, query: str, data: dict[str, Any], ttl: int = 3600) -> None:
        h = hashlib.sha256(query.encode("utf-8")).hexdigest()
        if self.redis_client:
            try:
                self.redis_client.set(f"ba_chat:qa:{h}", json.dumps(data, default=str), ex=ttl)
                logger.info("Cached QA response in Redis for query hash=%s (ttl=%ds)", h[:8], ttl)
                return
            except Exception as exc:
                logger.debug("Redis set_qa_cache error: %s", exc)
        self._local_qa[h] = data
        logger.info("Cached QA response in memory for query hash=%s", h[:8])

    def invalidate_qa_for_repository(self, repository_path: str) -> int:
        """Delete all QA cache entries whose stored ``repository`` field matches
        *repository_path*.

        Called by the graph pipeline after a successful build so stale answers
        derived from an older graph are not served to users.

        Returns the number of entries deleted.
        """
        deleted = 0
        repo_key = str(repository_path)

        if self.redis_client:
            try:
                # Scan only the ba_chat:qa:* namespace to avoid touching other keys.
                cursor = 0
                while True:
                    cursor, keys = self.redis_client.scan(
                        cursor=cursor, match="ba_chat:qa:*", count=200
                    )
                    for key in keys:
                        try:
                            raw = self.redis_client.get(key)
                            if not raw:
                                continue
                            entry = json.loads(raw)
                            if entry.get("_repository") == repo_key:
                                self.redis_client.delete(key)
                                deleted += 1
                        except Exception:
                            pass
                    if cursor == 0:
                        break
                logger.info(
                    "Invalidated %d Redis QA cache entries for repository=%s",
                    deleted, repo_key,
                )
                return deleted
            except Exception as exc:
                logger.warning("Redis QA invalidation failed: %s", exc)

        # In-memory fallback: remove entries whose stored _repository matches
        keys_to_delete = [
            k for k, v in self._local_qa.items()
            if isinstance(v, dict) and v.get("_repository") == repo_key
        ]
        for k in keys_to_delete:
            del self._local_qa[k]
        deleted = len(keys_to_delete)
        logger.info(
            "Invalidated %d in-memory QA cache entries for repository=%s",
            deleted, repo_key,
        )
        return deleted
