"""
Strict License Verification & Attribution Rules Engine.

Enforces the core compliance policy:
- Never assume free-to-view means free-to-use.
- Verify licenses against commercial-use & modification permissions.
- Do not allow downloading copyrighted, non-commercial (NC), or unverified images.
- Generate accurate, source-compliant attribution strings.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class LicenseAssessment:
    normalized_license: str
    license_url: Optional[str]
    commercial_use_allowed: bool
    modification_allowed: bool
    license_verified: bool
    legally_downloadable: bool
    attribution_required: bool
    legal_notes: str


# Explicit allowlist / rule table for verified open licenses
_EXPLICIT_LICENSES: dict[str, tuple[str, bool, bool, bool, str]] = {
    # code -> (display_name, commercial, modification, attribution_required, url)
    "cc0": ("CC0 1.0", True, True, False, "https://creativecommons.org/publicdomain/zero/1.0/"),
    "cc0 1.0": ("CC0 1.0", True, True, False, "https://creativecommons.org/publicdomain/zero/1.0/"),
    "pdm": ("Public Domain Mark 1.0", True, True, False, "https://creativecommons.org/publicdomain/mark/1.0/"),
    "public domain": ("Public Domain", True, True, False, "https://creativecommons.org/publicdomain/mark/1.0/"),
    "pd": ("Public Domain", True, True, False, "https://creativecommons.org/publicdomain/mark/1.0/"),
    "cc by 4.0": ("CC BY 4.0", True, True, True, "https://creativecommons.org/licenses/by/4.0/"),
    "cc-by-4.0": ("CC BY 4.0", True, True, True, "https://creativecommons.org/licenses/by/4.0/"),
    "cc by 3.0": ("CC BY 3.0", True, True, True, "https://creativecommons.org/licenses/by/3.0/"),
    "cc-by-3.0": ("CC BY 3.0", True, True, True, "https://creativecommons.org/licenses/by/3.0/"),
    "cc by 2.5": ("CC BY 2.5", True, True, True, "https://creativecommons.org/licenses/by/2.5/"),
    "cc by 2.0": ("CC BY 2.0", True, True, True, "https://creativecommons.org/licenses/by/2.0/"),
    "cc-by-2.0": ("CC BY 2.0", True, True, True, "https://creativecommons.org/licenses/by/2.0/"),
    "cc by-sa 4.0": ("CC BY-SA 4.0", True, True, True, "https://creativecommons.org/licenses/by-sa/4.0/"),
    "cc-by-sa-4.0": ("CC BY-SA 4.0", True, True, True, "https://creativecommons.org/licenses/by-sa/4.0/"),
    "cc by-sa 3.0": ("CC BY-SA 3.0", True, True, True, "https://creativecommons.org/licenses/by-sa/3.0/"),
    "cc-by-sa-3.0": ("CC BY-SA 3.0", True, True, True, "https://creativecommons.org/licenses/by-sa/3.0/"),
    "cc by-sa 2.5": ("CC BY-SA 2.5", True, True, True, "https://creativecommons.org/licenses/by-sa/2.5/"),
    "cc by-sa 2.0": ("CC BY-SA 2.0", True, True, True, "https://creativecommons.org/licenses/by-sa/2.0/"),
    "cc-by-sa-2.0": ("CC BY-SA 2.0", True, True, True, "https://creativecommons.org/licenses/by-sa/2.0/"),
    "cc by-nd 4.0": ("CC BY-ND 4.0", True, False, True, "https://creativecommons.org/licenses/by-nd/4.0/"),
    "cc by-nd 3.0": ("CC BY-ND 3.0", True, False, True, "https://creativecommons.org/licenses/by-nd/3.0/"),
    "cc by-nd 2.0": ("CC BY-ND 2.0", True, False, True, "https://creativecommons.org/licenses/by-nd/2.0/"),
    "fal": ("Free Art License 1.3", True, True, True, "https://artlibre.org/licence/lal/en/"),
    "pexels license": ("Pexels License", True, True, False, "https://www.pexels.com/license/"),
    "pixabay license": ("Pixabay License", True, True, False, "https://pixabay.com/service/license-summary/"),
    "unsplash license": ("Unsplash License", True, True, False, "https://unsplash.com/license"),
}

_DISALLOWED_MARKERS = (
    "by-nc",
    "nc-sa",
    "nc-nd",
    "non-commercial",
    "noncommercial",
    "all rights reserved",
    "fair use",
    "copyrighted",
    "restricted",
    "permission required",
    "unknown",
)


def verify_license(
    raw_license: Optional[str],
    *,
    source_platform: str,
    license_url: Optional[str] = None,
    copyrighted_flag: Optional[str] = None,
) -> LicenseAssessment:
    """
    Strictly evaluate whether an image's license permits commercial use, modification, and download.
    """
    raw = (raw_license or "").strip()
    lower = re.sub(r"\s+", " ", raw.lower())
    url = (license_url or "").strip() or None

    if not lower:
        return LicenseAssessment(
            normalized_license="Unverified / No License Stated",
            license_url=url,
            commercial_use_allowed=False,
            modification_allowed=False,
            license_verified=False,
            legally_downloadable=False,
            attribution_required=True,
            legal_notes="Blocked: free-to-view does not mean free-to-use; no explicit license metadata.",
        )

    # Reject any Non-Commercial or All Rights Reserved license immediately
    if any(marker in lower for marker in _DISALLOWED_MARKERS):
        return LicenseAssessment(
            normalized_license=raw,
            license_url=url,
            commercial_use_allowed=False,
            modification_allowed=False,
            license_verified=True if ("nc" in lower or "all rights" in lower) else False,
            legally_downloadable=False,
            attribution_required=True,
            legal_notes="Blocked from download: license prohibits commercial use or requires explicit owner permission.",
        )

    # Check exact match first
    if lower in _EXPLICIT_LICENSES:
        disp, comm, mod, attr_req, default_url = _EXPLICIT_LICENSES[lower]
        notes = "Verified commercial-compatible license."
        if not mod:
            notes = "Verified commercial license (NoDerivatives: display original unmodified without cropping/editing)."
        if "sa" in disp.lower():
            notes += " ShareAlike: preserve license notice on adaptations."
        return LicenseAssessment(
            normalized_license=disp,
            license_url=url or default_url,
            commercial_use_allowed=comm,
            modification_allowed=mod,
            license_verified=True,
            legally_downloadable=comm,
            attribution_required=attr_req,
            legal_notes=notes,
        )

    # Handle Openverse compact codes like ("by", "4.0") or "cc by-sa 4.0 (self)" / Wikimedia variants
    cleaned = re.sub(r"\(.*?\)", "", lower).strip()
    cleaned = cleaned.replace("creative commons attribution-sharealike", "cc by-sa")
    cleaned = cleaned.replace("creative commons attribution", "cc by")
    cleaned = re.sub(r"\s+", " ", cleaned)

    if cleaned in _EXPLICIT_LICENSES:
        disp, comm, mod, attr_req, default_url = _EXPLICIT_LICENSES[cleaned]
        return LicenseAssessment(
            normalized_license=disp,
            license_url=url or default_url,
            commercial_use_allowed=comm,
            modification_allowed=mod,
            license_verified=True,
            legally_downloadable=comm,
            attribution_required=attr_req,
            legal_notes="Verified commercial-compatible license.",
        )

    # Pattern match CC BY / CC BY-SA / CC BY-ND / Public Domain
    if re.match(r"^(cc[\s-]?)?by[\s-]sa(\s+\d\.\d)?$", cleaned):
        ver = re.search(r"(\d\.\d)", cleaned)
        v = ver.group(1) if ver else "4.0"
        return LicenseAssessment(
            normalized_license=f"CC BY-SA {v}",
            license_url=url or f"https://creativecommons.org/licenses/by-sa/{v}/",
            commercial_use_allowed=True,
            modification_allowed=True,
            license_verified=True,
            legally_downloadable=True,
            attribution_required=True,
            legal_notes="Verified CC BY-SA license (attribution + ShareAlike required).",
        )

    if re.match(r"^(cc[\s-]?)?by(\s+\d\.\d)?$", cleaned):
        ver = re.search(r"(\d\.\d)", cleaned)
        v = ver.group(1) if ver else "4.0"
        return LicenseAssessment(
            normalized_license=f"CC BY {v}",
            license_url=url or f"https://creativecommons.org/licenses/by/{v}/",
            commercial_use_allowed=True,
            modification_allowed=True,
            license_verified=True,
            legally_downloadable=True,
            attribution_required=True,
            legal_notes="Verified CC BY license (attribution required).",
        )

    if re.match(r"^(cc[\s-]?)?by[\s-]nd(\s+\d\.\d)?$", cleaned):
        ver = re.search(r"(\d\.\d)", cleaned)
        v = ver.group(1) if ver else "4.0"
        return LicenseAssessment(
            normalized_license=f"CC BY-ND {v}",
            license_url=url or f"https://creativecommons.org/licenses/by-nd/{v}/",
            commercial_use_allowed=True,
            modification_allowed=False,
            license_verified=True,
            legally_downloadable=True,
            attribution_required=True,
            legal_notes="Verified CC BY-ND license (commercial OK, NO modifications/cropping allowed).",
        )

    if "public domain" in cleaned or cleaned.startswith("pd-") or cleaned == "cc-pd":
        return LicenseAssessment(
            normalized_license="Public Domain",
            license_url=url or "https://creativecommons.org/publicdomain/mark/1.0/",
            commercial_use_allowed=True,
            modification_allowed=True,
            license_verified=True,
            legally_downloadable=True,
            attribution_required=False,
            legal_notes="Verified Public Domain asset.",
        )

    if copyrighted_flag and copyrighted_flag.strip().lower() == "true":
        return LicenseAssessment(
            normalized_license=raw or "Copyrighted",
            license_url=url,
            commercial_use_allowed=False,
            modification_allowed=False,
            license_verified=False,
            legally_downloadable=False,
            attribution_required=True,
            legal_notes="Blocked: source explicitly indicates copyrighted / restricted status without open commercial license.",
        )

    # Default fail-closed: unknown licenses are NOT assumed free-to-use
    return LicenseAssessment(
        normalized_license=raw,
        license_url=url,
        commercial_use_allowed=False,
        modification_allowed=False,
        license_verified=False,
        legally_downloadable=False,
        attribution_required=True,
        legal_notes=f"Unverified license '{raw}' on {source_platform}; blocked pending manual legal review.",
    )


def build_attribution_text(
    *,
    title: str,
    photographer: str,
    source_platform: str,
    normalized_license: str,
    original_source_page: str,
    license_url: Optional[str] = None,
) -> str:
    """Build a standardized, legally compliant attribution credit line."""
    author = (photographer or "Unknown").strip()
    plat_label = {
        "wikimedia_commons": "Wikimedia Commons",
        "openverse": "Openverse",
        "pexels": "Pexels",
        "pixabay": "Pixabay",
        "unsplash": "Unsplash",
        "flickr": "Flickr",
        "official_tourism": "Official Bangladesh Tourism Portal",
    }.get(source_platform, source_platform)

    if source_platform == "unsplash":
        return f"Photo by {author} on Unsplash ({original_source_page})"
    if source_platform == "pexels":
        return f"Photo by {author} on Pexels ({original_source_page})"
    if source_platform == "pixabay":
        return f"Image by {author} from Pixabay ({original_source_page})"

    lic_part = f"{normalized_license}" + (f" ({license_url})" if license_url else "")
    clean_title = (title or "Untitled").strip()
    if len(clean_title) > 90:
        clean_title = clean_title[:87] + "..."
    return f'"{clean_title}" by {author}, via {plat_label} — {lic_part} — Source: {original_source_page}'
