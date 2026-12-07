import base64
import gzip
import hashlib
import io
from datetime import datetime, timezone
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from app.core.config import settings
from app.tasks import backup_tasks


class FakeProcess:
    def __init__(self, dump_bytes: bytes):
        self.stdout = io.BytesIO(dump_bytes)

    def wait(self):
        return 0

    def poll(self):
        return 0


class FakePaginator:
    def __init__(self, storage):
        self.storage = storage

    def paginate(self, **kwargs):
        keys = [key for key in self.storage if key.startswith(kwargs["Prefix"])]
        return [{"Contents": [{"Key": key} for key in keys]}]


class FakeR2:
    def __init__(self):
        self.objects = {}

    def put_object(self, *, Bucket, Key, Body, **kwargs):
        self.objects[Key] = Body if isinstance(Body, bytes) else Body.read()

    def get_object(self, *, Bucket, Key):
        return {"Body": io.BytesIO(self.objects[Key])}

    def upload_file(self, filename, bucket, key, **kwargs):
        self.objects[key] = Path(filename).read_bytes()

    def download_file(self, bucket, key, filename):
        Path(filename).write_bytes(self.objects[key])

    def get_paginator(self, operation):
        return FakePaginator(self.objects)

    def delete_objects(self, *, Bucket, Delete):
        for item in Delete["Objects"]:
            self.objects.pop(item["Key"], None)


def test_backup_dump_is_compressed_encrypted_and_checksummed(monkeypatch, tmp_path):
    encryption_key = base64.urlsafe_b64encode(b"k" * 32).decode()
    dump_bytes = b"PGDMP" + (b"example postgres archive " * 300)
    monkeypatch.setattr(settings, "BACKUP_ENCRYPTION_KEY", encryption_key)
    monkeypatch.setattr(
        settings,
        "DATABASE_URL",
        "postgresql+asyncpg://backup_user:private-password@db.example:5432/shopno?sslmode=require",
    )
    monkeypatch.setattr(backup_tasks.subprocess, "Popen", lambda *args, **kwargs: FakeProcess(dump_bytes))

    arguments, environment = backup_tasks._database_dump_arguments()
    assert "private-password" not in " ".join(arguments)
    assert environment["PGPASSWORD"] == "private-password"
    assert environment["PGSSLMODE"] == "require"

    encrypted_path = tmp_path / "test.dump.gz.enc"
    checksum, _ = backup_tasks._encrypt_pg_dump(encrypted_path, b"k" * 32)
    encrypted_file = encrypted_path.read_bytes()
    assert hashlib.sha256(encrypted_file).hexdigest() == checksum
    header_size = len(backup_tasks._FORMAT_MAGIC) + backup_tasks._NONCE_LENGTH
    nonce = encrypted_file[len(backup_tasks._FORMAT_MAGIC):header_size]
    ciphertext = encrypted_file[header_size:-backup_tasks._TAG_LENGTH]
    tag = encrypted_file[-backup_tasks._TAG_LENGTH:]
    decryptor = Cipher(algorithms.AES(b"k" * 32), modes.GCM(nonce, tag)).decryptor()
    assert gzip.decompress(decryptor.update(ciphertext) + decryptor.finalize()) == dump_bytes


def test_backup_manifest_and_verification_round_trip(monkeypatch):
    backup_id = "12345678-1234-4234-8234-123456789abc"
    key = base64.urlsafe_b64encode(b"z" * 32).decode()
    monkeypatch.setattr(settings, "BACKUP_ENCRYPTION_KEY", key)
    monkeypatch.setattr(
        settings,
        "DATABASE_URL",
        "postgresql+asyncpg://backup_user:private-password@db.example:5432/shopno",
    )
    monkeypatch.setattr(settings, "BACKUP_RETENTION_DAYS", 30)
    dump_bytes = b"PGDMP" + (b"test archive data " * 200)
    monkeypatch.setattr(backup_tasks.subprocess, "Popen", lambda *args, **kwargs: FakeProcess(dump_bytes))

    storage = FakeR2()
    monkeypatch.setattr(backup_tasks, "_storage", lambda: (storage, "backups"))

    manifest = backup_tasks._run_backup(backup_id, "admin-123", "manual")
    assert manifest["status"] == "completed"
    assert manifest["sha256"]
    assert 0 < manifest["size_bytes"] < len(dump_bytes)

    verified = backup_tasks._verify_backup(backup_id)
    assert verified["status"] == "verified"
    assert verified["sha256"] == manifest["sha256"]
    assert datetime.fromisoformat(verified["verified_at"]).tzinfo == timezone.utc
