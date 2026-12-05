"""
Comprehensive Tests for the Bangladesh Tourism Image Intelligence System.

Covers:
- Strict license verification & attribution rules (no free-to-view assumption)
- Resolution & format quality validation
- Exact (URL, SHA-256) and perceptual (dHash) duplicate detection
- R2 storage gating (only legally permitted assets may be stored/uploaded)
- Isolated research DB (production Hotel inventory untouched)
- FastAPI search, scene filtering, approval dashboard, gallery, JSON/CSV exports
"""

from __future__ import annotations

import io
import json
import uuid
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.research_db import ResearchBase, get_research_db
from app.main import app
from app.models.hotel import Hotel
from app.models.user import AdminUser
from app.services.tourism_image_intelligence.license_verifier import (
    build_attribution_text,
    verify_license,
)
from app.services.tourism_image_intelligence.pipeline import (
    TourismImagePipeline,
    sync_verified_destinations,
)
from app.services.tourism_image_intelligence.quality_and_dedup import (
    assess_resolution,
    classify_scene,
    compute_dhash,
    compute_sha256,
    create_thumbnail_jpeg,
    hamming_distance_hex,
)
from app.services.tourism_image_intelligence.r2_storage import R2RuntimeConfig, TourismR2Storage
from tests.conftest import make_test_jwt


def _make_sample_jpeg(width: int = 1280, height: int = 850, color: tuple[int, int, int] = (30, 120, 180)) -> bytes:
    img = Image.new("RGB", (width, height), color=color)
    # Add diagonal gradient/stripes so dHash is non-trivial
    for x in range(0, width, 40):
        for y in range(0, height, 40):
            img.putpixel((x, y), ((x * 3) % 255, (y * 5) % 255, 200))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


@pytest_asyncio.fixture
async def research_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(ResearchBase.metadata.create_all)

    session_local = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    async with session_local() as session:
        yield session
        await session.rollback()

    await engine.dispose()


def test_license_verifier_blocks_unverified_and_nc_licenses():
    # Free-to-view with no license MUST be blocked
    unverified = verify_license("", source_platform="official_tourism")
    assert unverified.commercial_use_allowed is False
    assert unverified.legally_downloadable is False
    assert unverified.license_verified is False

    # CC BY-NC MUST be blocked from commercial use & download
    nc = verify_license("CC BY-NC-SA 4.0", source_platform="flickr")
    assert nc.commercial_use_allowed is False
    assert nc.legally_downloadable is False

    # All Rights Reserved MUST be blocked
    arr = verify_license("All Rights Reserved", source_platform="flickr")
    assert arr.commercial_use_allowed is False
    assert arr.legally_downloadable is False

    # CC BY-SA 4.0 MUST be permitted with attribution
    cc_bysa = verify_license("CC BY-SA 4.0", source_platform="wikimedia_commons")
    assert cc_bysa.commercial_use_allowed is True
    assert cc_bysa.modification_allowed is True
    assert cc_bysa.legally_downloadable is True
    assert cc_bysa.license_verified is True

    # Wikimedia Commons sets Copyrighted="True" on CC-licensed works (meaning non-PD, CC-licensed)
    wiki_cc = verify_license("CC BY-SA 4.0", source_platform="wikimedia_commons", copyrighted_flag="True")
    assert wiki_cc.commercial_use_allowed is True
    assert wiki_cc.legally_downloadable is True

    # Copyrighted="True" with an unverified/unknown license MUST be blocked
    wiki_unknown = verify_license("Some Custom License", source_platform="wikimedia_commons", copyrighted_flag="True")
    assert wiki_unknown.commercial_use_allowed is False
    assert wiki_unknown.legally_downloadable is False

    # CC BY-ND 4.0 permits commercial display but forbids modification
    cc_nd = verify_license("CC BY-ND 4.0", source_platform="openverse")
    assert cc_nd.commercial_use_allowed is True
    assert cc_nd.modification_allowed is False
    assert cc_nd.legally_downloadable is True


def test_resolution_scene_and_perceptual_dedup():
    res_high = assess_resolution(1600, 1000, "JPEG")
    assert res_high.passed is True
    assert res_high.tier == "high"

    res_low = assess_resolution(400, 300, "JPEG")
    assert res_low.passed is False
    assert res_low.tier == "low"

    res_svg = assess_resolution(1600, 1000, "SVG")
    assert res_svg.passed is False

    cat, tags = classify_scene(
        title="Sunset at Inani Coral Beach in Cox's Bazar",
        destination_primary_scene="beach",
    )
    assert cat == "beach"
    assert "beach" in tags

    jpg_a = _make_sample_jpeg(1280, 850, (20, 100, 180))
    jpg_b = _make_sample_jpeg(1024, 680, (20, 100, 180))
    h_a = compute_dhash(jpg_a)
    h_b = compute_dhash(jpg_b)
    assert h_a is not None and h_b is not None
    assert hamming_distance_hex(h_a, h_b) <= 6


def test_r2_storage_refuses_non_permitted_and_uploads_permitted(tmp_path, monkeypatch):
    cfg = R2RuntimeConfig(
        account_id="acct123",
        access_key_id="live-key-id",
        secret_access_key="live-secret-key",
        bucket_name="shopnojatra-research",
        public_domain="cdn.shopnojatra.com",
        prefix="tourism-images",
    )
    storage = TourismR2Storage(storage_root=tmp_path, r2_config=cfg)

    uploaded_calls = []

    class FakeS3Client:
        def put_object(self, **kwargs):
            uploaded_calls.append(kwargs["Key"])

    monkeypatch.setattr(storage, "_get_client", lambda: FakeS3Client())

    img_bytes = _make_sample_jpeg()
    thumb_bytes = create_thumbnail_jpeg(img_bytes)

    # 1. Must refuse non-permitted images
    with pytest.raises(PermissionError):
        storage.store_permitted_image_asset(
            destination_id="coxs-bazar",
            image_id="blocked-1",
            image_bytes=img_bytes,
            thumbnail_bytes=thumb_bytes,
            image_format="JPEG",
            legally_downloadable=False,
            commercial_use_allowed=False,
        )
    assert uploaded_calls == []

    # 2. Must store & upload legally permitted images + thumbnails
    stored = storage.store_permitted_image_asset(
        destination_id="coxs-bazar",
        image_id="wiki-123",
        image_bytes=img_bytes,
        thumbnail_bytes=thumb_bytes,
        image_format="JPEG",
        legally_downloadable=True,
        commercial_use_allowed=True,
    )
    assert stored["r2_uploaded"] is True
    assert stored["r2_key"] == "tourism-images/assets/coxs-bazar/wiki-123.jpg"
    assert stored["r2_thumbnail_key"] == "tourism-images/assets/coxs-bazar/thumbs/wiki-123_thumb.jpg"
    assert stored["r2_url"] == "https://cdn.shopnojatra.com/tourism-images/assets/coxs-bazar/wiki-123.jpg"
    assert len(uploaded_calls) == 2


@pytest.mark.asyncio
async def test_api_search_review_gallery_export_and_hotel_isolation(
    client,
    db_session: AsyncSession,
    research_session: AsyncSession,
    tmp_path,
):
    # Create a production Hotel record and verify it remains completely untouched
    hotel = Hotel(
        id=uuid.uuid4(),
        name="Production Sea Palace Hotel",
        slug="production-sea-palace",
        city="Cox's Bazar",
        country="Bangladesh",
        address="Kolatoli Road",
        star_rating=5,
        review_score=4.8,
    )
    db_session.add(hotel)

    # Create AdminUser in test DB for RBAC-protected review endpoints
    admin_id = uuid.uuid4()
    admin = AdminUser(
        user_id=admin_id,
        role="super_admin",
        status="active",
        permissions={"agencies.kyc_review": True},
    )
    db_session.add(admin)
    await db_session.commit()
    admin_token = make_test_jwt(admin_id, email="admin@shopnojatra.com", role="admin")

    async def override_research_db():
        yield research_session

    app.dependency_overrides[get_research_db] = override_research_db

    try:
        await sync_verified_destinations(research_session)
        from app.models.tourism_image_research import ResearchImage

        img_bytes = _make_sample_jpeg(1400, 900)
        sha = compute_sha256(img_bytes)
        dhash = compute_dhash(img_bytes)
        r2_storage = TourismR2Storage(
            storage_root=tmp_path,
            r2_config=R2RuntimeConfig("", "", "", "travel-app", "cdn.shopnojatra.com", "tourism-images"),
        )
        stored = r2_storage.store_permitted_image_asset(
            destination_id="coxs-bazar",
            image_id="wiki-cox-1",
            image_bytes=img_bytes,
            thumbnail_bytes=create_thumbnail_jpeg(img_bytes),
            image_format="JPEG",
            legally_downloadable=True,
            commercial_use_allowed=True,
        )

        # Legal beach image
        research_session.add(
            ResearchImage(
                image_id="wiki-cox-1",
                destination_id="coxs-bazar",
                title="Golden Sunset at Cox's Bazar Sea Beach",
                image_url="https://upload.wikimedia.org/example/cox1.jpg",
                thumbnail_url="https://upload.wikimedia.org/example/cox1_thumb.jpg",
                source_platform="wikimedia_commons",
                original_source_page="https://commons.wikimedia.org/wiki/File:Cox1.jpg",
                photographer="Rahim Photographer",
                attribution=build_attribution_text(
                    title="Golden Sunset at Cox's Bazar Sea Beach",
                    photographer="Rahim Photographer",
                    source_platform="wikimedia_commons",
                    normalized_license="CC BY-SA 4.0",
                    original_source_page="https://commons.wikimedia.org/wiki/File:Cox1.jpg",
                ),
                license="CC BY-SA 4.0",
                commercial_use_allowed=True,
                modification_allowed=True,
                image_width=1400,
                image_height=900,
                image_format="JPEG",
                scene_category="beach",
                scene_tags=["beach", "landscape"],
                resolution_tier="high",
                resolution_passed=True,
                license_verified=True,
                legally_downloadable=True,
                canonical_url_hash="urlhash1",
                sha256_hash=sha,
                perceptual_hash=dhash,
                is_duplicate=False,
                approval_status="pending",
                local_file_path=stored["local_file_path"],
                local_thumbnail_path=stored["local_thumbnail_path"],
                r2_bucket=stored["r2_bucket"],
                r2_key=stored["r2_key"],
                r2_thumbnail_key=stored["r2_thumbnail_key"],
            )
        )
        # Non-commercial copyrighted image (must NOT be approvable)
        research_session.add(
            ResearchImage(
                image_id="flickr-nc-1",
                destination_id="coxs-bazar",
                title="Restricted NC Photo",
                image_url="https://example.com/nc.jpg",
                thumbnail_url="https://example.com/nc_t.jpg",
                source_platform="flickr",
                original_source_page="https://flickr.com/photos/test/1",
                photographer="Restricted Author",
                attribution="Restricted",
                license="CC BY-NC 2.0",
                commercial_use_allowed=False,
                modification_allowed=False,
                image_width=1600,
                image_height=1000,
                image_format="JPEG",
                scene_category="beach",
                scene_tags=["beach"],
                resolution_tier="high",
                resolution_passed=True,
                license_verified=True,
                legally_downloadable=False,
                canonical_url_hash="urlhash2",
                is_duplicate=False,
                approval_status="rejected",
            )
        )
        await research_session.commit()

        # 1. Search by destination & scene category
        r_search = await client.get(
            "/api/v1/tourism-images/images",
            params={"destination_id": "coxs-bazar", "scene_category": "beach", "commercial_only": "true"},
        )
        assert r_search.status_code == 200
        items = r_search.json()["data"]["items"]
        assert len(items) == 1
        assert items[0]["image_id"] == "wiki-cox-1"

        # 2. Cannot approve NC image
        r_bad = await client.post(
            "/api/v1/tourism-images/images/flickr-nc-1/review",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"decision": "approved"},
        )
        assert r_bad.status_code == 422

        # 3. Approve legal image
        r_ok = await client.post(
            "/api/v1/tourism-images/images/wiki-cox-1/review",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"decision": "approved"},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["data"]["approval_status"] == "approved"

        # 4. Generate destination gallery
        r_gal = await client.get("/api/v1/tourism-images/galleries/coxs-bazar")
        assert r_gal.status_code == 200
        assert r_gal.json()["data"]["approved_count"] == 1

        # 5. Export JSON & CSV
        r_json = await client.get("/api/v1/tourism-images/export/json?legally_only=true")
        assert r_json.status_code == 200
        exported = json.loads(r_json.text)
        assert exported["total_images"] == 1
        assert exported["images"][0]["image_id"] == "wiki-cox-1"

        r_csv = await client.get("/api/v1/tourism-images/export/csv?legally_only=true")
        assert r_csv.status_code == 200
        assert "wiki-cox-1" in r_csv.text
        assert "flickr-nc-1" not in r_csv.text

        # 6. Verify production hotel inventory was not modified
        from sqlalchemy import select
        hotels = (await db_session.execute(select(Hotel))).scalars().all()
        assert len(hotels) == 1
        assert hotels[0].name == "Production Sea Palace Hotel"
    finally:
        app.dependency_overrides.pop(get_research_db, None)
