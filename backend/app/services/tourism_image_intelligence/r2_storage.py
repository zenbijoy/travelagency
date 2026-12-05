"""
Cloudflare R2 Storage Manager for the Bangladesh Tourism Image Intelligence System.

Strict Compliance Rule:
- Only legally permitted downloaded assets (`legally_downloadable=True` and `commercial_use_allowed=True`)
  may be stored locally or uploaded to Cloudflare R2.
- Preserves exact R2 object key layout under `tourism-images/...` in both live R2 and local staging.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

import boto3
from botocore.config import Config

from app.core.config import settings

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[4]
_PLACEHOLDER_KEYS = {"", "mock-r2-access-key", "mock-key-id", "mock-secret-key", "change_me"}


@dataclass(frozen=True)
class R2RuntimeConfig:
    account_id: str
    access_key_id: str
    secret_access_key: str
    bucket_name: str
    public_domain: str
    prefix: str

    @property
    def is_configured(self) -> bool:
        return (
            bool(self.account_id and self.access_key_id and self.secret_access_key)
            and self.access_key_id.lower() not in _PLACEHOLDER_KEYS
            and self.secret_access_key.lower() not in _PLACEHOLDER_KEYS
            and not self.account_id.lower().startswith("change_me")
        )

    @property
    def endpoint_url(self) -> str:
        return f"https://{self.account_id}.r2.cloudflarestorage.com"

    def build_public_url(self, key: str) -> str:
        clean_key = key.lstrip("/")
        if self.public_domain:
            return f"https://{self.public_domain.rstrip('/')}/{clean_key}"
        return f"https://{self.bucket_name}.{self.account_id}.r2.cloudflarestorage.com/{clean_key}"


def _read_dotenv_vars() -> Dict[str, str]:
    merged: Dict[str, str] = {}
    for env_path in [_REPO_ROOT / ".env", _REPO_ROOT / ".env.local", _REPO_ROOT / "backend" / ".env"]:
        if not env_path.exists():
            continue
        for raw in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k and v:
                merged[k] = v
    return merged


def load_r2_runtime_config() -> R2RuntimeConfig:
    dotenv_vals = _read_dotenv_vars()

    def pick(*keys: str, default: str = "") -> str:
        for k in keys:
            val = os.environ.get(k) or getattr(settings, k, "") or dotenv_vals.get(k, "")
            if isinstance(val, str) and val.strip():
                return val.strip()
        return default

    return R2RuntimeConfig(
        account_id=pick("R2_ACCOUNT_ID", "EXPO_PUBLIC_R2_ACCOUNT_ID"),
        access_key_id=pick("R2_ACCESS_KEY_ID", "EXPO_PUBLIC_R2_ACCESS_KEY"),
        secret_access_key=pick("R2_SECRET_ACCESS_KEY", "EXPO_PUBLIC_R2_SECRET_KEY"),
        bucket_name=pick("R2_BUCKET_NAME", "EXPO_PUBLIC_R2_BUCKET_NAME", default="travel-app"),
        public_domain=pick("R2_PUBLIC_DOMAIN", "EXPO_PUBLIC_R2_CUSTOM_DOMAIN", default="cdn.shopnojatra.com"),
        prefix=(settings.TOURISM_IMAGE_R2_PREFIX or "tourism-images").strip("/"),
    )


class TourismR2Storage:
    """Handles local staging and Cloudflare R2 uploads for legally permitted tourism assets."""

    def __init__(self, storage_root: Path | None = None, r2_config: R2RuntimeConfig | None = None) -> None:
        self.storage_root = storage_root or Path(settings.TOURISM_RESEARCH_STORAGE_DIR)
        self.staging_root = self.storage_root / "r2_staging"
        self.staging_root.mkdir(parents=True, exist_ok=True)
        self.cfg = r2_config or load_r2_runtime_config()
        self._client = None

    def _get_client(self):
        if not self.cfg.is_configured:
            return None
        if self._client is None:
            self._client = boto3.client(
                service_name="s3",
                endpoint_url=self.cfg.endpoint_url,
                aws_access_key_id=self.cfg.access_key_id,
                aws_secret_access_key=self.cfg.secret_access_key,
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "virtual"},
                    retries={"max_attempts": 3, "mode": "standard"},
                ),
                region_name="auto",
            )
        return self._client

    @staticmethod
    def _ext_for_format(image_format: str) -> str:
        fmt = (image_format or "JPEG").upper()
        if fmt in ("JPEG", "JPG"):
            return "jpg"
        if fmt == "PNG":
            return "png"
        if fmt == "WEBP":
            return "webp"
        return "jpg"

    @staticmethod
    def _content_type_for_ext(ext: str) -> str:
        return {
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "png": "image/png",
            "webp": "image/webp",
            "json": "application/json; charset=utf-8",
            "csv": "text/csv; charset=utf-8",
        }.get(ext.lower().lstrip("."), "application/octet-stream")

    def store_permitted_image_asset(
        self,
        *,
        destination_id: str,
        image_id: str,
        image_bytes: bytes,
        thumbnail_bytes: bytes,
        image_format: str,
        legally_downloadable: bool,
        commercial_use_allowed: bool,
    ) -> Dict[str, Any]:
        """
        Stage and upload a legally permitted image + thumbnail to R2.
        Refuses to store or upload if compliance flags are False.
        """
        if not (legally_downloadable and commercial_use_allowed):
            raise PermissionError(
                f"Refused R2/local storage for image '{image_id}': asset is not legally permitted for download/commercial use."
            )

        ext = self._ext_for_format(image_format)
        image_key = f"{self.cfg.prefix}/assets/{destination_id}/{image_id}.{ext}"
        thumb_key = f"{self.cfg.prefix}/assets/{destination_id}/thumbs/{image_id}_thumb.jpg"

        local_image_path = self.staging_root / image_key
        local_thumb_path = self.staging_root / thumb_key
        local_image_path.parent.mkdir(parents=True, exist_ok=True)
        local_thumb_path.parent.mkdir(parents=True, exist_ok=True)

        local_image_path.write_bytes(image_bytes)
        local_thumb_path.write_bytes(thumbnail_bytes)

        r2_uploaded = False
        r2_url: Optional[str] = None
        r2_thumb_url: Optional[str] = None
        upload_error: Optional[str] = None

        client = self._get_client()
        if client is not None:
            try:
                client.put_object(
                    Bucket=self.cfg.bucket_name,
                    Key=image_key,
                    Body=image_bytes,
                    ContentType=self._content_type_for_ext(ext),
                )
                client.put_object(
                    Bucket=self.cfg.bucket_name,
                    Key=thumb_key,
                    Body=thumbnail_bytes,
                    ContentType="image/jpeg",
                )
                r2_uploaded = True
                r2_url = self.cfg.build_public_url(image_key)
                r2_thumb_url = self.cfg.build_public_url(thumb_key)
            except Exception as exc:
                upload_error = str(exc)
                logger.warning(f"R2 upload failed for {image_key}: {exc}")

        return {
            "local_file_path": local_image_path.as_posix(),
            "local_thumbnail_path": local_thumb_path.as_posix(),
            "r2_bucket": self.cfg.bucket_name,
            "r2_key": image_key,
            "r2_thumbnail_key": thumb_key,
            "r2_url": r2_url,
            "r2_thumbnail_url": r2_thumb_url,
            "r2_uploaded": r2_uploaded,
            "upload_error": upload_error,
        }

    def store_artifact_bytes(
        self,
        *,
        relative_key: str,
        payload: bytes,
        content_type: str,
    ) -> Dict[str, Any]:
        """Stage and optionally upload a gallery manifest or JSON/CSV export to R2."""
        key = f"{self.cfg.prefix}/{relative_key.lstrip('/')}"
        local_path = self.staging_root / key
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(payload)

        r2_uploaded = False
        r2_url: Optional[str] = None
        upload_error: Optional[str] = None

        client = self._get_client()
        if client is not None:
            try:
                client.put_object(
                    Bucket=self.cfg.bucket_name,
                    Key=key,
                    Body=payload,
                    ContentType=content_type,
                )
                r2_uploaded = True
                r2_url = self.cfg.build_public_url(key)
            except Exception as exc:
                upload_error = str(exc)
                logger.warning(f"R2 artifact upload failed for {key}: {exc}")

        return {
            "local_path": local_path.as_posix(),
            "r2_bucket": self.cfg.bucket_name,
            "r2_key": key,
            "r2_url": r2_url,
            "r2_uploaded": r2_uploaded,
            "upload_error": upload_error,
        }
