"""
CLI Runner for the Bangladesh Tourism Image Intelligence Pipeline.

Supports deep one-by-one extraction across all 24 verified destinations or a targeted subset:
    backend/.venv/Scripts/python.exe scripts/run_tourism_image_pipeline.py --all --per-source-limit 15
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Dict

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.research_db import ResearchSessionLocal, dispose_research_engine, init_research_db  # noqa: E402
from app.services.tourism_image_intelligence.destinations_catalog import VERIFIED_DESTINATIONS  # noqa: E402
from app.services.tourism_image_intelligence.pipeline import (  # noqa: E402
    TourismImagePipeline,
    backfill_missing_downloads,
)


def _print_dest_progress(idx: int, total: int, stats: Dict[str, Any]) -> None:
    print(
        f"[{idx:02d}/{total:02d}] {stats['destination_id']} ({stats['name']}): "
        f"new_discovered={stats['discovered']}, legal={stats['legal_permitted']}, "
        f"downloaded={stats['downloaded']}, rejected_lic={stats['rejected_license']}, "
        f"rejected_res={stats['rejected_resolution']}, dup={stats['duplicates']}, "
        f"gallery_total={stats['gallery_image_count']}",
        flush=True,
    )


async def _run_cli(args: argparse.Namespace) -> dict:
    await init_research_db()
    dest_ids = None if args.all else args.destinations
    async with ResearchSessionLocal() as db:
        if args.backfill_downloads:
            result = await backfill_missing_downloads(db, destination_ids=dest_ids)
        else:
            pipeline = TourismImagePipeline(per_source_limit=args.per_source_limit)
            result = await pipeline.run(
                db,
                destination_ids=dest_ids,
                sources=args.sources,
                per_source_limit=args.per_source_limit,
                download_permitted_assets=not args.no_download,
                progress_callback=_print_dest_progress,
            )
    await dispose_research_engine()
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="ShopnoJatra Bangladesh Tourism Image Intelligence Pipeline")
    parser.add_argument(
        "--all",
        action="store_true",
        help=f"Process all {len(VERIFIED_DESTINATIONS)} verified Bangladesh destinations one by one.",
    )
    parser.add_argument(
        "--destinations",
        nargs="*",
        default=None,
        help="Destination IDs or names to process. Omit (or pass --all) to process all verified destinations.",
    )
    parser.add_argument(
        "--sources",
        nargs="*",
        default=None,
        help="Optional subset of source platforms.",
    )
    parser.add_argument("--per-source-limit", type=int, default=15)
    parser.add_argument("--no-download", action="store_true", help="Discover metadata only without downloading bytes.")
    parser.add_argument(
        "--backfill-downloads",
        action="store_true",
        help="Retry downloading legally permitted images whose binary fetch previously timed out.",
    )
    args = parser.parse_args()

    if args.destinations is None:
        args.all = True

    result = asyncio.run(_run_cli(args))
    print("\n=== FINAL PIPELINE SUMMARY ===")
    print(json.dumps({k: v for k, v in result.items() if k != "destinations"}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
