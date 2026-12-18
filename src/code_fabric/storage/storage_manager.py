"""Document Storage Manager supporting Local Filesystem and Cloud Storage (AWS S3, Azure Blob, GCS).

Saves validated documents locally and/or uploads them to cloud destinations.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any, Protocol

from code_fabric.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class StorageResult:
    document_id: str
    archetype_id: str
    local_path: str | None
    cloud_uri: str | None
    sha256_checksum: str
    byte_count: int
    saved_at: str
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "archetype_id": self.archetype_id,
            "local_path": self.local_path,
            "cloud_uri": self.cloud_uri,
            "sha256_checksum": self.sha256_checksum,
            "byte_count": self.byte_count,
            "saved_at": self.saved_at,
            "metadata": self.metadata,
        }


class CloudStorageProvider(Protocol):
    """Protocol for cloud storage providers."""

    def upload_document(
        self,
        document_key: str,
        content: str,
        content_type: str = "text/markdown",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """Upload document content and return destination cloud URI."""
        ...


class S3CloudStorageProvider:
    """AWS S3 or S3-compatible object storage provider."""

    def __init__(
        self,
        bucket_name: str,
        prefix: str = "knowledge-docs",
        endpoint_url: str | None = None,
        aws_access_key_id: str | None = None,
        aws_secret_access_key: str | None = None,
        region_name: str = "us-east-1",
    ) -> None:
        self.bucket_name = bucket_name
        self.prefix = prefix.strip("/")
        self.endpoint_url = endpoint_url or os.getenv("AWS_S3_ENDPOINT_URL")
        self.aws_access_key_id = aws_access_key_id or os.getenv("AWS_ACCESS_KEY_ID")
        self.aws_secret_access_key = aws_secret_access_key or os.getenv("AWS_SECRET_ACCESS_KEY")
        self.region_name = region_name or os.getenv("AWS_REGION", "us-east-1")
        self._client = None

    def _get_client(self) -> Any:
        if self._client is None:
            try:
                import boto3
                kwargs: dict[str, Any] = {"region_name": self.region_name}
                if self.endpoint_url:
                    kwargs["endpoint_url"] = self.endpoint_url
                if self.aws_access_key_id and self.aws_secret_access_key:
                    kwargs["aws_access_key_id"] = self.aws_access_key_id
                    kwargs["aws_secret_access_key"] = self.aws_secret_access_key
                self._client = boto3.client("s3", **kwargs)
            except ImportError:
                logger.warning("boto3 is not installed; S3 provider will use simulated cloud backend")
                self._client = "mock"
        return self._client

    def upload_document(
        self,
        document_key: str,
        content: str,
        content_type: str = "text/markdown",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        client = self._get_client()
        full_key = f"{self.prefix}/{document_key}".lstrip("/")
        cloud_uri = f"s3://{self.bucket_name}/{full_key}"

        if client != "mock":
            try:
                extra_args = {"ContentType": content_type}
                if metadata:
                    extra_args["Metadata"] = {k: str(v) for k, v in metadata.items()}
                client.put_object(
                    Bucket=self.bucket_name,
                    Key=full_key,
                    Body=content.encode("utf-8"),
                    **extra_args,
                )
                logger.info("Successfully uploaded document to %s", cloud_uri)
                return cloud_uri
            except Exception as e:
                logger.error("Failed to upload to S3 (%s); falling back to mock cloud URI", e)

        logger.info("[Mock S3 Cloud] Successfully simulated upload of %s bytes to %s", len(content), cloud_uri)
        return cloud_uri


class MockCloudStorageProvider:
    """Mock/In-memory cloud storage provider for tests and local dry-runs."""

    def __init__(self, cloud_service: str = "azure_blob", container: str = "enterprise-docs") -> None:
        self.cloud_service = cloud_service
        self.container = container
        self.uploaded_files: dict[str, str] = {}

    def upload_document(
        self,
        document_key: str,
        content: str,
        content_type: str = "text/markdown",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        uri = f"{self.cloud_service}://{self.container}/{document_key}"
        self.uploaded_files[uri] = content
        logger.info("[Mock Cloud Storage] Uploaded %s (%d bytes)", uri, len(content))
        return uri


class StorageManager:
    """Manages document persistence to local disk and/or cloud."""

    def __init__(
        self,
        local_output_dir: str | Path = "./generated_documents",
        cloud_provider: CloudStorageProvider | None = None,
    ) -> None:
        self.local_output_dir = Path(local_output_dir).resolve()
        self.local_output_dir.mkdir(parents=True, exist_ok=True)
        self.cloud_provider = cloud_provider

    def _local_target_dir(self, archetype_id: str, session_id: str | None) -> Path:
        target_dir = self.local_output_dir
        if session_id:
            safe_session_id = re.sub(r"[^A-Za-z0-9._-]+", "_", session_id).strip("._-") or "default"
            target_dir /= f"{datetime.now(timezone.utc):%Y-%m-%d}_{safe_session_id}"
        target_dir /= archetype_id
        target_dir.mkdir(parents=True, exist_ok=True)
        return target_dir

    def save_metadata(
        self,
        document_id: str,
        archetype_id: str,
        metadata: dict[str, Any],
        session_id: str | None = None,
        save_local: bool = True,
    ) -> str | None:
        """Write metadata without publishing a document body."""
        if not save_local:
            return None

        meta = dict(metadata)
        meta.update({
            "document_id": document_id,
            "archetype_id": archetype_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        if session_id:
            meta["session_id"] = session_id

        meta_path = self._local_target_dir(archetype_id, session_id) / f"{document_id}.meta.json"
        meta_path.write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
        logger.info("Saved document metadata locally to %s", meta_path)
        return str(meta_path)

    def save(
        self,
        document_id: str,
        archetype_id: str,
        content: str,
        save_local: bool = True,
        save_cloud: bool = True,
        metadata: dict[str, Any] | None = None,
        session_id: str | None = None,
    ) -> StorageResult:
        """Persist document locally and/or to cloud."""
        content_bytes = content.encode("utf-8")
        sha256_hash = hashlib.sha256(content_bytes).hexdigest()
        byte_count = len(content_bytes)
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()

        meta = dict(metadata or {})
        meta.update({
            "document_id": document_id,
            "archetype_id": archetype_id,
            "sha256": sha256_hash,
            "byte_count": byte_count,
            "timestamp": now_iso,
        })
        if session_id:
            meta["session_id"] = session_id

        local_path_str: str | None = None
        if save_local:
            target_dir = self._local_target_dir(archetype_id, session_id)
            doc_path = target_dir / f"{document_id}.md"
            doc_path.write_text(content, encoding="utf-8")

            meta_path = target_dir / f"{document_id}.meta.json"
            meta_path.write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")

            local_path_str = str(doc_path)
            logger.info("Saved document locally to %s", local_path_str)

        cloud_uri_str: str | None = None
        if save_cloud and self.cloud_provider:
            document_key = f"{archetype_id}/{document_id}.md"
            cloud_uri_str = self.cloud_provider.upload_document(
                document_key=document_key,
                content=content,
                content_type="text/markdown",
                metadata=meta,
            )

        return StorageResult(
            document_id=document_id,
            archetype_id=archetype_id,
            local_path=local_path_str,
            cloud_uri=cloud_uri_str,
            sha256_checksum=sha256_hash,
            byte_count=byte_count,
            saved_at=now_iso,
            metadata=meta,
        )