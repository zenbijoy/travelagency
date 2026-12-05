"""
Download extracted competitor travel site images and sync JSON + media assets to Cloudflare R2.

Usage:
    backend/.venv/Scripts/python.exe scripts/sync_competitor_intel_to_r2.py
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import boto3
from botocore.config import Config
from dotenv import dotenv_values
import httpx


ROOT_DIR = Path(__file__).resolve().parent.parent
INTEL_DIR = ROOT_DIR / "storage" / "competitor_intel"
BACKEND_ENV_PATH = ROOT_DIR / "backend" / ".env"
R2_PREFIX = "competitor-intel"

MIME_EXT_MAP = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
    "image/svg+xml": ".svg",
    "image/gif": ".gif",
    "image/x-icon": ".ico",
    "image/vnd.microsoft.icon": ".ico",
}


def load_r2_config() -> dict[str, str]:
    """Load R2 settings from process environment first, then backend/.env."""
    env_file = dotenv_values(BACKEND_ENV_PATH) if BACKEND_ENV_PATH.exists() else {}

    def get_val(key: str, default: str = "") -> str:
        return (os.environ.get(key) or env_file.get(key) or default).strip()

    return {
        "account_id": get_val("R2_ACCOUNT_ID"),
        "access_key_id": get_val("R2_ACCESS_KEY_ID"),
        "secret_access_key": get_val("R2_SECRET_ACCESS_KEY"),
        "session_token": get_val("R2_SESSION_TOKEN"),
        "bucket_name": get_val("R2_BUCKET_NAME", "travel-app"),
        "public_domain": get_val("R2_PUBLIC_DOMAIN", "cdn.shopnojatra.com"),
    }


def has_live_r2_credentials(cfg: dict[str, str]) -> bool:
    """Return True only when real R2 credentials (not empty or mock placeholders) are set."""
    if not (cfg["account_id"] and cfg["access_key_id"] and cfg["secret_access_key"]):
        return False
    placeholder_values = {"mock-r2-access-key", "mock-key-id", "mock-secret-key"}
    return (
        cfg["access_key_id"] not in placeholder_values
        and cfg["secret_access_key"] not in placeholder_values
    )


def sanitize_filename(url: str, content_type: str | None = None) -> str:
    """Derive a safe local filename from a URL, appending an extension if missing."""
    parsed = urlparse(url)
    raw_name = Path(unquote(parsed.path)).name or "asset"
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_name).strip("_") or "asset"

    if not Path(safe_name).suffix and content_type:
        mime = content_type.split(";")[0].strip().lower()
        ext = MIME_EXT_MAP.get(mime) or mimetypes.guess_extension(mime) or ".bin"
        safe_name = f"{safe_name}{ext}"
    return safe_name


def create_r2_client(cfg: dict[str, str]):
    """Create a boto3 S3 client pointed at the Cloudflare R2 endpoint."""
    return boto3.client(
        service_name="s3",
        endpoint_url=f"https://{cfg['account_id']}.r2.cloudflarestorage.com",
        aws_access_key_id=cfg["access_key_id"],
        aws_secret_access_key=cfg["secret_access_key"],
        aws_session_token=cfg.get("session_token") or None,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "virtual"},
            retries={"max_attempts": 3, "mode": "standard"},
        ),
        region_name="auto",
    )


def download_image(client: httpx.Client, url: str, target_dir: Path) -> dict[str, Any]:
    """Download one image URL into target_dir and return metadata."""
    try:
        resp = client.get(url, follow_redirects=True)
        resp.raise_for_status()
        content_type = resp.headers.get("content-type", "application/octet-stream")
        filename = sanitize_filename(url, content_type)
        target_dir.mkdir(parents=True, exist_ok=True)
        local_path = target_dir / filename
        local_path.write_bytes(resp.content)
        return {
            "source_url": url,
            "status": "downloaded",
            "http_status": resp.status_code,
            "content_type": content_type.split(";")[0].strip(),
            "size_bytes": len(resp.content),
            "local_path": str(local_path.relative_to(ROOT_DIR)).replace("\\", "/"),
        }
    except Exception as exc:
        return {
            "source_url": url,
            "status": "failed",
            "error": str(exc),
        }


def build_r2_public_url(cfg: dict[str, str], key: str) -> str:
    """Return the public or R2 storage URL for an uploaded object key."""
    if cfg["public_domain"]:
        return f"https://{cfg['public_domain'].rstrip('/')}/{key}"
    return f"https://{cfg['bucket_name']}.{cfg['account_id']}.r2.cloudflarestorage.com/{key}"


def main() -> int:
    if not INTEL_DIR.exists():
        print(f"Intel directory not found: {INTEL_DIR}", file=sys.stderr)
        return 1

    site_files = sorted(p for p in INTEL_DIR.glob("*.json") if p.name != "manifest.json")
    cfg = load_r2_config()
    r2_ready = has_live_r2_credentials(cfg)
    s3_client = create_r2_client(cfg) if r2_ready else None

    manifest: dict[str, Any] = {
        "r2_configured": r2_ready,
        "r2_bucket": cfg["bucket_name"],
        "r2_prefix": R2_PREFIX,
        "sites": {},
        "totals": {
            "sites": len(site_files),
            "images_downloaded": 0,
            "images_failed": 0,
            "objects_uploaded_to_r2": 0,
        },
    }

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
    }

    manifest_path = INTEL_DIR / "manifest.json"
    upload_only = "--upload-only" in sys.argv
    cached_by_url: dict[str, dict[str, Any]] = {}
    if upload_only and manifest_path.exists():
        prev_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for site_info in prev_manifest.get("sites", {}).values():
            for asset in site_info.get("assets", []):
                if asset.get("status") == "downloaded" and (ROOT_DIR / asset["local_path"]).exists():
                    cached_by_url[asset["source_url"]] = {
                        k: v for k, v in asset.items() if k != "category"
                    }

    with httpx.Client(timeout=20.0, headers=headers) as http_client:
        for site_path in site_files:
            data = json.loads(site_path.read_text(encoding="utf-8"))
            site_name = data["site"]
            site_assets: list[dict[str, Any]] = []

            for category, urls in data.get("images", {}).items():
                target_dir = INTEL_DIR / site_name / "images" / category
                for url in urls:
                    result = (
                        dict(cached_by_url[url])
                        if url in cached_by_url
                        else download_image(http_client, url, target_dir)
                    )
                    if result["status"] == "downloaded":
                        manifest["totals"]["images_downloaded"] += 1
                        rel_under_intel = Path(result["local_path"]).relative_to(
                            Path("storage") / "competitor_intel"
                        )
                        r2_key = f"{R2_PREFIX}/{rel_under_intel.as_posix()}"
                        result["r2_key"] = r2_key
                        if s3_client is not None:
                            local_abs = ROOT_DIR / result["local_path"]
                            s3_client.upload_file(
                                str(local_abs),
                                cfg["bucket_name"],
                                r2_key,
                                ExtraArgs={"ContentType": result["content_type"]},
                            )
                            result["r2_uploaded"] = True
                            result["r2_url"] = build_r2_public_url(cfg, r2_key)
                            manifest["totals"]["objects_uploaded_to_r2"] += 1
                        else:
                            result["r2_uploaded"] = False
                    else:
                        manifest["totals"]["images_failed"] += 1
                    site_assets.append({"category": category, **result})

            json_r2_key = f"{R2_PREFIX}/{site_path.name}"
            json_uploaded = False
            json_r2_url = None
            if s3_client is not None:
                s3_client.upload_file(
                    str(site_path),
                    cfg["bucket_name"],
                    json_r2_key,
                    ExtraArgs={"ContentType": "application/json"},
                )
                json_uploaded = True
                json_r2_url = build_r2_public_url(cfg, json_r2_key)
                manifest["totals"]["objects_uploaded_to_r2"] += 1

            manifest["sites"][site_name] = {
                "url": data.get("url"),
                "status": data.get("status"),
                "json_local_path": str(site_path.relative_to(ROOT_DIR)).replace("\\", "/"),
                "json_r2_key": json_r2_key,
                "json_r2_uploaded": json_uploaded,
                "json_r2_url": json_r2_url,
                "api_endpoints_count": len(data.get("api_endpoints", [])),
                "assets": site_assets,
            }

    manifest_path = INTEL_DIR / "manifest.json"
    if s3_client is not None:
        manifest["totals"]["objects_uploaded_to_r2"] += 1
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    if s3_client is not None:
        manifest_key = f"{R2_PREFIX}/manifest.json"
        s3_client.upload_file(
            str(manifest_path),
            cfg["bucket_name"],
            manifest_key,
            ExtraArgs={"ContentType": "application/json"},
        )

    print(json.dumps(manifest["totals"], indent=2))
    if not r2_ready:
        print(
            "\nR2 credentials not configured. Staged JSON + images locally under "
            f"{INTEL_DIR.relative_to(ROOT_DIR)}.\n"
            "Set R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY (and optional "
            "R2_BUCKET_NAME / R2_PUBLIC_DOMAIN) in backend/.env or environment, then re-run this script."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
