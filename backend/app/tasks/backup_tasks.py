"""Encrypted PostgreSQL backups and integrity verification for Cloudflare R2."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
import subprocess
import tempfile
import time
import uuid
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable

import boto3
from botocore.config import Config
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.services.tourism_image_intelligence.r2_storage import load_r2_runtime_config
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)

_FORMAT_MAGIC = b"SJBACKUP1"
_NONCE_LENGTH = 12
_TAG_LENGTH = 16
_BACKUP_ID_PATTERN = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_CHUNK_SIZE = 1024 * 1024


def _backup_key() -> bytes:
    encoded = (settings.BACKUP_ENCRYPTION_KEY or "").strip()
    if not encoded:
        raise RuntimeError("BACKUP_ENCRYPTION_KEY must be configured before backups can run.")
    try:
        key = base64.b64decode(encoded.encode("ascii"), altchars=b"-_", validate=True)
    except (ValueError, UnicodeEncodeError) as exc:
        raise RuntimeError("BACKUP_ENCRYPTION_KEY must be a URL-safe base64 encoded 32-byte key.") from exc
    if len(key) != 32 or base64.urlsafe_b64encode(key).decode("ascii") != encoded:
        raise RuntimeError("BACKUP_ENCRYPTION_KEY must decode to exactly 32 bytes.")
    return key


def _backup_id(value: str) -> str:
    if not _BACKUP_ID_PATTERN.fullmatch(value):
        raise ValueError("Invalid backup id.")
    return value


def _object_prefix() -> str:
    prefix = (settings.BACKUP_R2_PREFIX or "").strip("/")
    if not prefix or ".." in prefix.split("/"):
        raise RuntimeError("BACKUP_R2_PREFIX must be a non-empty safe object prefix.")
    return prefix


def _storage() -> tuple[Any, str]:
    cfg = load_r2_runtime_config()
    if not cfg.is_configured:
        raise RuntimeError("Cloudflare R2 credentials are not configured.")
    client = boto3.client(
        "s3",
        endpoint_url=cfg.endpoint_url,
        aws_access_key_id=cfg.access_key_id,
        aws_secret_access_key=cfg.secret_access_key,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            retries={"max_attempts": 3, "mode": "standard"},
        ),
        region_name="auto",
    )
    return client, cfg.bucket_name


def _manifest_key(backup_id: str) -> str:
    return f"{_object_prefix()}/{backup_id}.json"


def _data_key(backup_id: str) -> str:
    return f"{_object_prefix()}/{backup_id}.dump.gz.enc"


def _write_manifest(client: Any, bucket: str, manifest: Dict[str, Any]) -> None:
    client.put_object(
        Bucket=bucket,
        Key=_manifest_key(manifest["id"]),
        Body=json.dumps(manifest, separators=(",", ":"), sort_keys=True).encode("utf-8"),
        ContentType="application/json",
    )


def _read_manifest(client: Any, bucket: str, backup_id: str) -> Dict[str, Any]:
    backup_id = _backup_id(backup_id)
    response = client.get_object(Bucket=bucket, Key=_manifest_key(backup_id))
    payload = response["Body"].read()
    manifest = json.loads(payload)
    if manifest.get("id") != backup_id:
        raise ValueError("Backup manifest id does not match the requested backup.")
    return manifest


def _database_dump_arguments() -> tuple[list[str], Dict[str, str]]:
    db_url = make_url(settings.DATABASE_URL)
    if db_url.get_backend_name() != "postgresql":
        raise RuntimeError("Encrypted backups require a PostgreSQL DATABASE_URL.")
    if not db_url.database:
        raise RuntimeError("DATABASE_URL must include a PostgreSQL database name.")

    args = [
        settings.PG_DUMP_BINARY,
        "--no-password",
        "--format=custom",
        "--compress=6",
        "--no-owner",
        "--no-privileges",
        f"--dbname={db_url.database}",
    ]
    env = os.environ.copy()
    for key, value in {
        "PGHOST": db_url.host,
        "PGPORT": str(db_url.port) if db_url.port else None,
        "PGUSER": db_url.username,
        "PGPASSWORD": db_url.password,
        "PGSSLMODE": db_url.query.get("sslmode") if db_url.query else None,
    }.items():
        if value:
            env[key] = value
    if db_url.host:
        args.append(f"--host={db_url.host}")
    if db_url.port:
        args.append(f"--port={db_url.port}")
    return args, env


def _encrypt_pg_dump(destination: Path, key: bytes) -> tuple[str, int]:
    arguments, env = _database_dump_arguments()
    nonce = os.urandom(_NONCE_LENGTH)
    encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    compressor = zlib.compressobj(level=6, wbits=16 + zlib.MAX_WBITS)
    checksum = hashlib.sha256()
    started = time.monotonic()

    with tempfile.TemporaryFile() as stderr_file, destination.open("wb") as output:
        process = subprocess.Popen(arguments, stdout=subprocess.PIPE, stderr=stderr_file, env=env)
        header = _FORMAT_MAGIC + nonce
        output.write(header)
        checksum.update(header)
        try:
            if process.stdout is None:
                raise RuntimeError("pg_dump did not provide an output stream.")
            while True:
                chunk = process.stdout.read(_CHUNK_SIZE)
                if not chunk:
                    break
                compressed = compressor.compress(chunk)
                if compressed:
                    encrypted = encryptor.update(compressed)
                    output.write(encrypted)
                    checksum.update(encrypted)

            compressed_tail = compressor.flush()
            if compressed_tail:
                encrypted = encryptor.update(compressed_tail)
                output.write(encrypted)
                checksum.update(encrypted)
            final_ciphertext = encryptor.finalize()
            if final_ciphertext:
                output.write(final_ciphertext)
                checksum.update(final_ciphertext)
            output.write(encryptor.tag)
            checksum.update(encryptor.tag)

            return_code = process.wait()
            if return_code != 0:
                stderr_file.seek(0)
                detail = stderr_file.read()[-8192:].decode("utf-8", errors="replace").strip()
                raise RuntimeError(f"pg_dump exited with status {return_code}: {detail or 'no diagnostic output'}")
            output.flush()
            os.fsync(output.fileno())
        except Exception:
            if process.poll() is None:
                process.kill()
            process.wait()
            raise

    return checksum.hexdigest(), round(time.monotonic() - started, 2)


def _iter_manifests(client: Any, bucket: str) -> Iterable[Dict[str, Any]]:
    prefix = f"{_object_prefix()}/"
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for item in page.get("Contents", []):
            key = item.get("Key", "")
            if not key.endswith(".json"):
                continue
            body = client.get_object(Bucket=bucket, Key=key)["Body"].read()
            manifest = json.loads(body)
            if isinstance(manifest, dict) and manifest.get("id"):
                yield manifest


def list_backups(limit: int = 50) -> list[Dict[str, Any]]:
    client, bucket = _storage()
    manifests = list(_iter_manifests(client, bucket))
    manifests.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return manifests[:limit]


def _apply_retention(client: Any, bucket: str, current_id: str) -> int:
    retention_days = max(1, settings.BACKUP_RETENTION_DAYS)
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    deleted = 0
    for manifest in _iter_manifests(client, bucket):
        backup_id = manifest.get("id")
        if backup_id == current_id or manifest.get("status") != "completed":
            continue
        created_at = datetime.fromisoformat(str(manifest["created_at"]).replace("Z", "+00:00"))
        if created_at < cutoff:
            client.delete_objects(
                Bucket=bucket,
                Delete={
                    "Objects": [
                        {"Key": _data_key(_backup_id(str(backup_id)))},
                        {"Key": _manifest_key(_backup_id(str(backup_id)))},
                    ],
                    "Quiet": True,
                },
            )
            deleted += 1
    return deleted


def _run_backup(backup_id: str, triggered_by: str, trigger: str) -> Dict[str, Any]:
    backup_id = _backup_id(backup_id)
    client, bucket = _storage()
    created_at = datetime.now(timezone.utc).isoformat()
    manifest: Dict[str, Any] = {
        "id": backup_id,
        "status": "in_progress",
        "created_at": created_at,
        "trigger": trigger,
        "triggered_by": triggered_by,
        "file_key": _data_key(backup_id),
        "encryption": "AES-256-GCM",
        "compression": "gzip",
        "retention_days": max(1, settings.BACKUP_RETENTION_DAYS),
        "verification": {"status": "not_verified"},
    }

    _write_manifest(client, bucket, manifest)
    try:
        key = _backup_key()
        with tempfile.TemporaryDirectory(prefix="sj-backup-") as directory:
            encrypted_path = Path(directory) / f"{backup_id}.dump.gz.enc"
            checksum, duration_seconds = _encrypt_pg_dump(encrypted_path, key)
            file_size = encrypted_path.stat().st_size
            client.upload_file(
                str(encrypted_path),
                bucket,
                _data_key(backup_id),
                ExtraArgs={"ContentType": "application/octet-stream"},
            )

        manifest.update(
            {
                "status": "completed",
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "size_bytes": file_size,
                "sha256": checksum,
                "duration_seconds": duration_seconds,
            }
        )
        _write_manifest(client, bucket, manifest)
        try:
            manifest["retention_deleted"] = _apply_retention(client, bucket, backup_id)
        except Exception as retention_error:
            manifest["retention_error"] = type(retention_error).__name__
            logger.exception("Backup %s completed but R2 retention cleanup failed.", backup_id)
        _write_manifest(client, bucket, manifest)
        logger.info("Encrypted PostgreSQL backup %s uploaded to R2 (%s bytes).", backup_id, file_size)
        return manifest
    except Exception as exc:
        manifest.update(
            {
                "status": "failed",
                "failed_at": datetime.now(timezone.utc).isoformat(),
                "error_type": type(exc).__name__,
            }
        )
        try:
            _write_manifest(client, bucket, manifest)
        except Exception:
            logger.exception("Could not persist failed backup manifest for %s.", backup_id)
        raise


def _verify_backup(backup_id: str) -> Dict[str, Any]:
    backup_id = _backup_id(backup_id)
    client, bucket = _storage()
    manifest = _read_manifest(client, bucket, backup_id)
    if manifest.get("status") != "completed":
        raise ValueError("Only completed backups can be verified.")
    manifest["verification"] = {
        "status": "in_progress",
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    _write_manifest(client, bucket, manifest)

    try:
        key = _backup_key()
        with tempfile.TemporaryDirectory(prefix="sj-verify-") as directory:
            encrypted_path = Path(directory) / f"{backup_id}.dump.gz.enc"
            client.download_file(bucket, _data_key(backup_id), str(encrypted_path))
            file_size = encrypted_path.stat().st_size
            minimum_size = len(_FORMAT_MAGIC) + _NONCE_LENGTH + _TAG_LENGTH
            if file_size < minimum_size:
                raise ValueError("Backup object is truncated.")

            with encrypted_path.open("rb") as encrypted_file:
                header = encrypted_file.read(len(_FORMAT_MAGIC) + _NONCE_LENGTH)
                if header[: len(_FORMAT_MAGIC)] != _FORMAT_MAGIC:
                    raise ValueError("Backup object has an unsupported encryption format.")
                nonce = header[len(_FORMAT_MAGIC):]
                encrypted_file.seek(-_TAG_LENGTH, os.SEEK_END)
                tag = encrypted_file.read(_TAG_LENGTH)
                encrypted_file.seek(len(header))

                remaining = file_size - len(header) - _TAG_LENGTH
                while remaining > 0:
                    chunk = encrypted_file.read(min(_CHUNK_SIZE, remaining))
                    if not chunk:
                        raise ValueError("Backup object ended before the authentication tag.")
                    remaining -= len(chunk)

                actual_checksum = hashlib.sha256()
                encrypted_file.seek(0)
                for chunk in iter(lambda: encrypted_file.read(_CHUNK_SIZE), b""):
                    actual_checksum.update(chunk)
                if actual_checksum.hexdigest() != manifest.get("sha256"):
                    raise ValueError("Backup SHA-256 checksum does not match its manifest.")

                decryptor = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
                decompressor = zlib.decompressobj(wbits=16 + zlib.MAX_WBITS)
                encrypted_file.seek(len(header))
                remaining = file_size - len(header) - _TAG_LENGTH
                dump_header = bytearray()
                while remaining > 0:
                    chunk = encrypted_file.read(min(_CHUNK_SIZE, remaining))
                    if not chunk:
                        raise ValueError("Backup object ended before the authentication tag.")
                    remaining -= len(chunk)
                    compressed = decryptor.update(chunk)
                    if compressed:
                        plain = decompressor.decompress(compressed, 8)
                        dump_header.extend(plain)
                        if len(dump_header) >= 5:
                            break
                if len(dump_header) < 5:
                    tail = decryptor.finalize()
                    dump_header.extend(decompressor.decompress(tail, 8))
                else:
                    # Continue consuming all encrypted chunks so GCM authentication is verified.
                    while remaining > 0:
                        chunk = encrypted_file.read(min(_CHUNK_SIZE, remaining))
                        if not chunk:
                            raise ValueError("Backup object ended before the authentication tag.")
                        remaining -= len(chunk)
                        decryptor.update(chunk)
                    decryptor.finalize()

                if not dump_header.startswith(b"PGDMP"):
                    raise ValueError("Decrypted backup is not a valid PostgreSQL custom-format dump.")

        manifest["verification"] = {
            "status": "verified",
            "verified_at": datetime.now(timezone.utc).isoformat(),
            "sha256": manifest["sha256"],
        }
        _write_manifest(client, bucket, manifest)
        return manifest["verification"]
    except Exception as exc:
        manifest["verification"] = {
            "status": "failed",
            "verified_at": datetime.now(timezone.utc).isoformat(),
            "error_type": type(exc).__name__,
        }
        _write_manifest(client, bucket, manifest)
        raise


@celery_app.task(
    bind=True,
    name="backup_database_task",
    time_limit=settings.BACKUP_TASK_TIME_LIMIT_SECONDS,
    soft_time_limit=max(1, settings.BACKUP_TASK_TIME_LIMIT_SECONDS - 60),
)
def backup_database_task(self: Any, triggered_by: str = "scheduler", trigger: str = "scheduled") -> Dict[str, Any]:
    """Create, encrypt, upload, and retain a compressed PostgreSQL backup."""
    backup_id = _backup_id(self.request.id or str(uuid.uuid4()))
    return _run_backup(backup_id, triggered_by, trigger)


@celery_app.task(name="verify_backup_task", time_limit=settings.BACKUP_TASK_TIME_LIMIT_SECONDS)
def verify_backup_task(backup_id: str) -> Dict[str, Any]:
    """Verify an R2 backup checksum, AES-GCM authentication tag, gzip stream, and pg_dump header."""
    return _verify_backup(backup_id)


def mark_backup_queued(backup_id: str, triggered_by: str) -> None:
    backup_id = _backup_id(backup_id)
    client, bucket = _storage()
    _write_manifest(
        client,
        bucket,
        {
            "id": backup_id,
            "status": "queued",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "trigger": "manual",
            "triggered_by": triggered_by,
            "file_key": _data_key(backup_id),
            "encryption": "AES-256-GCM",
            "compression": "gzip",
            "retention_days": max(1, settings.BACKUP_RETENTION_DAYS),
            "verification": {"status": "not_verified"},
        },
    )


def mark_backup_queue_failed(backup_id: str) -> None:
    client, bucket = _storage()
    manifest = _read_manifest(client, bucket, _backup_id(backup_id))
    manifest.update({"status": "failed", "failed_at": datetime.now(timezone.utc).isoformat()})
    manifest["error_type"] = "QueueUnavailable"
    _write_manifest(client, bucket, manifest)


def mark_verification_queued(backup_id: str) -> None:
    client, bucket = _storage()
    manifest = _read_manifest(client, bucket, _backup_id(backup_id))
    if manifest.get("status") != "completed":
        raise ValueError("Only completed backups can be verified.")
    manifest["verification"] = {
        "status": "queued",
        "requested_at": datetime.now(timezone.utc).isoformat(),
    }
    _write_manifest(client, bucket, manifest)


def mark_verification_queue_failed(backup_id: str) -> None:
    client, bucket = _storage()
    manifest = _read_manifest(client, bucket, _backup_id(backup_id))
    manifest["verification"] = {
        "status": "failed",
        "error_type": "QueueUnavailable",
        "failed_at": datetime.now(timezone.utc).isoformat(),
    }
    _write_manifest(client, bucket, manifest)
