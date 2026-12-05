"""
Image Quality Assessment, Scene Classification, and Exact/Perceptual Duplicate Detection.
"""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass
from typing import List, Optional, Tuple
from urllib.parse import urlparse, urlunparse

import numpy as np
from PIL import Image, ImageOps


SCENE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "beach": (
        "beach", "sea", "coast", "coastal", "shore", "shoreline", "coral", "island",
        "ocean", "bay of bengal", "waves", "sand", "sunset beach", "cox", "inani", "kuakata", "saint martin",
    ),
    "mountain": (
        "mountain", "hill", "hills", "valley", "peak", "ridge", "cliff", "cloud",
        "clouds", "sajek", "bandarban", "nilgiri", "nilachal", "keokradong", "chimbuk", "khagrachari",
    ),
    "forest": (
        "forest", "mangrove", "swamp", "jungle", "rainforest", "woodland", "canopy",
        "trees", "sundarbans", "ratargul", "lawachara", "wildlife", "deer",
    ),
    "river": (
        "river", "lake", "haor", "wetland", "waterfall", "cascade", "stream", "creek",
        "boat", "canal", "kaptai", "jaflong", "bisnakandi", "lalakhal", "tanguar", "madhabkunda", "sada pathor",
    ),
    "heritage": (
        "heritage", "ancient", "ruins", "archaeological", "vihara", "monastery", "citadel",
        "fort", "unesco", "terracotta", "historical", "monument", "paharpur", "mahasthangarh", "sonargaon", "panam",
    ),
    "architecture": (
        "mosque", "temple", "palace", "building", "bridge", "architecture", "dome",
        "shrine", "pagoda", "shat gombuj", "kantajew", "lalbagh", "hanging bridge", "keane",
    ),
    "landscape": (
        "landscape", "panorama", "scenic", "viewpoint", "tea garden", "tea estate",
        "sunrise", "sunset", "skyline", "nature", "countryside", "sylhet", "sreemangal",
    ),
}

ALLOWED_RASTER_FORMATS = {"JPEG", "JPG", "PNG", "WEBP"}


@dataclass(frozen=True)
class ResolutionAssessment:
    passed: bool
    tier: str  # high, medium, low, rejected
    aspect_ratio: Optional[float]
    megapixels: Optional[float]
    reason: str


def canonicalize_url(url: str) -> str:
    """Normalize a URL for deterministic duplicate comparison."""
    parsed = urlparse(url.strip())
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    path = re.sub(r"/+", "/", parsed.path).rstrip("/")
    return urlunparse((scheme, netloc, path, "", "", ""))


def hash_canonical_url(url: str) -> str:
    return hashlib.sha256(canonicalize_url(url).encode("utf-8")).hexdigest()


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_dhash(image_bytes: bytes, hash_size: int = 8) -> Optional[str]:
    """
    Compute a 64-bit difference perceptual hash (dHash) using Pillow + NumPy.
    Resizes to (hash_size + 1) x hash_size grayscale and compares adjacent horizontal pixels.
    """
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            gray = ImageOps.exif_transpose(img).convert("L").resize(
                (hash_size + 1, hash_size), Image.Resampling.LANCZOS
            )
            pixels = np.asarray(gray, dtype=np.int16)
            diff = pixels[:, 1:] > pixels[:, :-1]
            bits = diff.flatten()
            value = 0
            for bit in bits:
                value = (value << 1) | int(bit)
            width = (hash_size * hash_size) // 4
            return f"{value:0{width}x}"
    except Exception:
        return None


def hamming_distance_hex(hash_a: str, hash_b: str) -> int:
    """Return Hamming distance between two equal-length hex dHash strings."""
    if not hash_a or not hash_b or len(hash_a) != len(hash_b):
        return 999
    xor_val = int(hash_a, 16) ^ int(hash_b, 16)
    return xor_val.bit_count()


def inspect_image_bytes(image_bytes: bytes) -> Tuple[int, int, str]:
    """Extract true width, height, and format from downloaded image bytes via Pillow."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        w, h = img.size
        fmt = (img.format or "UNKNOWN").upper()
        if fmt == "JPG":
            fmt = "JPEG"
        return int(w), int(h), fmt


def create_thumbnail_jpeg(image_bytes: bytes, max_width: int = 480) -> bytes:
    """Generate a clean RGB JPEG thumbnail for dashboard & gallery previews."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        elif img.mode == "L":
            img = img.convert("RGB")
        w, h = img.size
        if w > max_width:
            new_h = max(1, int(h * (max_width / float(w))))
            img = img.resize((max_width, new_h), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=82, optimize=True)
        return buf.getvalue()


def assess_resolution(
    width: int,
    height: int,
    image_format: str,
    *,
    min_width: int = 800,
    min_height: int = 500,
    high_width: int = 1200,
    high_height: int = 800,
) -> ResolutionAssessment:
    """Validate image format and resolution suitability for destination galleries."""
    fmt = (image_format or "UNKNOWN").upper()
    if fmt not in ALLOWED_RASTER_FORMATS and fmt != "UNKNOWN":
        return ResolutionAssessment(
            passed=False,
            tier="rejected",
            aspect_ratio=None,
            megapixels=None,
            reason=f"Unsupported non-photo format '{fmt}' (SVG/GIF/PDF excluded).",
        )

    if width <= 0 or height <= 0:
        return ResolutionAssessment(
            passed=False,
            tier="rejected",
            aspect_ratio=None,
            megapixels=None,
            reason="Missing image dimensions.",
        )

    ar = round(width / float(height), 3)
    mp = round((width * height) / 1_000_000.0, 2)

    # Reject extreme banners or thin strips
    if ar < 0.45 or ar > 3.5:
        return ResolutionAssessment(
            passed=False,
            tier="rejected",
            aspect_ratio=ar,
            megapixels=mp,
            reason=f"Extreme aspect ratio ({ar}) unsuitable for tourism gallery cards.",
        )

    if width < min_width or height < min_height:
        return ResolutionAssessment(
            passed=False,
            tier="low",
            aspect_ratio=ar,
            megapixels=mp,
            reason=f"Resolution {width}x{height} below minimum {min_width}x{min_height}.",
        )

    if width >= high_width and height >= high_height:
        return ResolutionAssessment(
            passed=True,
            tier="high",
            aspect_ratio=ar,
            megapixels=mp,
            reason=f"High-resolution {width}x{height} ({mp} MP).",
        )

    return ResolutionAssessment(
        passed=True,
        tier="medium",
        aspect_ratio=ar,
        megapixels=mp,
        reason=f"Standard web resolution {width}x{height} ({mp} MP).",
    )


def classify_scene(
    *,
    title: str,
    description: str = "",
    tags: Optional[List[str]] = None,
    destination_primary_scene: str = "landscape",
    destination_scene_tags: Optional[List[str]] = None,
) -> Tuple[str, List[str]]:
    """
    Classify an image into one primary scene category among:
    landscape, architecture, beach, mountain, forest, river, heritage
    plus matching secondary scene tags.
    """
    haystack = " ".join([title or "", description or "", " ".join(tags or [])]).lower()
    scores: dict[str, int] = {k: 0 for k in SCENE_KEYWORDS}

    for cat, words in SCENE_KEYWORDS.items():
        for w in words:
            if w in haystack:
                scores[cat] += 2 if len(w) > 5 else 1

    # Mild prior towards the destination's primary scene when keywords are sparse
    if destination_primary_scene in scores:
        scores[destination_primary_scene] += 1

    matched_tags = [cat for cat, sc in sorted(scores.items(), key=lambda x: (-x[1], x[0])) if sc > 0]
    if not matched_tags:
        matched_tags = list(destination_scene_tags or [destination_primary_scene])

    primary = matched_tags[0] if matched_tags else destination_primary_scene
    return primary, matched_tags[:4]


def is_likely_non_photo_asset(title: str, description: str = "") -> Optional[str]:
    """Filter out locator maps, charts, flags, coats of arms, UI icons, and non-tourism documents."""
    text = f"{title} {description}".lower()
    bad_terms = (
        "location map",
        "locator map",
        "administrative map",
        "district map",
        "relief map",
        "map of ",
        "flag of ",
        "coat of arms",
        "emblem of",
        "seal of",
        "official logo",
        "commons-logo",
        "wiki-logo",
        "ambox",
        "edit-clear",
        "question book",
        "oojs ui",
        "svg",
        "diagram",
        "chart",
        "infographic",
        "menu of a restaurant",
        "restaurant menu",
        "price list",
        "invoice",
        "receipt",
        "newspaper",
        "oil spill",
        "signature of",
        "stamp of",
        "postage stamp",
        "symbol_",
        "icon_",
    )
    for term in bad_terms:
        if term in text:
            return f"Excluded non-photographic asset ({term.strip()})."
    return None
