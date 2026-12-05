"""
Upload staged external tourism & aviation datasets, images, and PDFs
from storage/external_sources/ to Cloudflare R2 (S3-compatible API).

Reads credentials from environment variables, backend/.env, .env, or .env.local:
  - R2_ACCOUNT_ID (or EXPO_PUBLIC_R2_ACCOUNT_ID)
  - R2_ACCESS_KEY_ID (or EXPO_PUBLIC_R2_ACCESS_KEY)
  - R2_SECRET_ACCESS_KEY (or EXPO_PUBLIC_R2_SECRET_KEY)
  - R2_BUCKET_NAME (default: travel-app)
  - R2_PUBLIC_DOMAIN (default: cdn.shopnojatra.com)
"""

import json
import mimetypes
import os
import sys
from pathlib import Path
import boto3
from botocore.config import Config

ROOT_DIR = Path(__file__).resolve().parent.parent
STAGING_DIR = ROOT_DIR / "storage" / "external_sources"
DEFAULT_PREFIX = "external-sources"

EXTRA_MIMES = {
    ".json": "application/json; charset=utf-8",
    ".xml": "application/xml; charset=utf-8",
    ".svg": "image/svg+xml",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".ico": "image/x-icon",
    ".md": "text/markdown; charset=utf-8",
}


def load_dotenv_files() -> dict[str, str]:
    merged: dict[str, str] = {}
    for env_path in [ROOT_DIR / ".env", ROOT_DIR / ".env.local", ROOT_DIR / "backend" / ".env"]:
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
    merged.update(os.environ)
    return merged


def guess_content_type(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in EXTRA_MIMES:
        return EXTRA_MIMES[ext]
    mime, _ = mimetypes.guess_type(str(path))
    return mime or "application/octet-stream"


def main() -> int:
    if not STAGING_DIR.exists():
        print(f"Staging directory not found: {STAGING_DIR}")
        return 1

    env = load_dotenv_files()
    account_id = env.get("R2_ACCOUNT_ID") or env.get("EXPO_PUBLIC_R2_ACCOUNT_ID") or ""
    access_key = env.get("R2_ACCESS_KEY_ID") or env.get("EXPO_PUBLIC_R2_ACCESS_KEY") or ""
    secret_key = env.get("R2_SECRET_ACCESS_KEY") or env.get("EXPO_PUBLIC_R2_SECRET_KEY") or ""
    bucket = env.get("R2_BUCKET_NAME") or env.get("EXPO_PUBLIC_R2_BUCKET_NAME") or "travel-app"
    public_domain = env.get("R2_PUBLIC_DOMAIN") or env.get("EXPO_PUBLIC_R2_CUSTOM_DOMAIN") or "cdn.shopnojatra.com"

    if not (account_id and access_key and secret_key) or access_key.startswith("mock-"):
        print(
            "Cloudflare R2 credentials are not configured.\n"
            "Set R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY (and optionally R2_BUCKET_NAME, R2_PUBLIC_DOMAIN)\n"
            "in backend/.env or environment variables, then re-run this script."
        )
        return 2

    endpoint_url = f"https://{account_id}.r2.cloudflarestorage.com"
    s3 = boto3.client(
        service_name="s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(signature_version="s3v4", retries={"max_attempts": 3, "mode": "standard"}),
        region_name="auto",
    )

    files = sorted(p for p in STAGING_DIR.rglob("*") if p.is_file() and p.name != "r2_upload_manifest.json")
    manifest = {
        "bucket": bucket,
        "endpoint": endpoint_url,
        "public_domain": public_domain,
        "uploaded_count": 0,
        "failed_count": 0,
        "objects": [],
    }

    for fpath in files:
        rel = fpath.relative_to(STAGING_DIR).as_posix()
        key = f"{DEFAULT_PREFIX}/{rel}"
        ct = guess_content_type(fpath)
        try:
            s3.upload_file(
                str(fpath),
                bucket,
                key,
                ExtraArgs={"ContentType": ct},
            )
            manifest["uploaded_count"] += 1
            manifest["objects"].append({
                "key": key,
                "content_type": ct,
                "bytes": fpath.stat().st_size,
                "public_url": f"https://{public_domain}/{key}" if public_domain else f"https://{bucket}.{account_id}.r2.cloudflarestorage.com/{key}",
            })
        except Exception as exc:
            manifest["failed_count"] += 1
            manifest["objects"].append({"key": key, "error": str(exc)})

    out_manifest = STAGING_DIR / "r2_upload_manifest.json"
    out_manifest.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"R2 upload finished: {manifest['uploaded_count']} uploaded, {manifest['failed_count']} failed.")
    return 0 if manifest["failed_count"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
