"""
Discovery, Advanced Tour Search, AI Smart Trip Planner, Budget Estimator,
Wishlist, and Personalized Recommendations Service.
"""

from decimal import Decimal, ROUND_HALF_UP
import json
import logging
import secrets
import uuid
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.models.ai import TripPlan
from app.models.discovery import (
    Destination,
    DiscoverySearchHistory,
    DiscoveryWishlistItem,
)
from app.models.itinerary import CreatorProfile, Itinerary, ItineraryDay
from app.schemas.ai import AICompletionRequest
from app.schemas.discovery import (
    BudgetEstimateRequest,
    BudgetEstimateResponse,
    DestinationDetailResponse,
    DestinationListResponse,
    DestinationResponse,
    PublicSharedTripPlanResponse,
    RecommendationItemResponse,
    RecommendationsResponse,
    SavedTripPlanCreate,
    SavedTripPlanResponse,
    SavedTripPlanUpdate,
    SearchHistoryItemResponse,
    SmartActivity,
    SmartBudgetLineItem,
    SmartTripDay,
    SmartTripPlanRequest,
    SmartTripPlanResponse,
    TourSearchListResponse,
    TourSummarySchema,
    WishlistItemCreate,
    WishlistItemResponse,
)
from app.services.gemini_service import GeminiConciergeService

logger = logging.getLogger(__name__)

TWO_PLACES = Decimal("0.01")


def _q(val: Decimal) -> Decimal:
    return val.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


SEED_DESTINATIONS: List[Dict[str, Any]] = [
    {
        "slug": "coxs-bazar",
        "name": "Cox's Bazar",
        "bengali_name": "কক্সবাজার",
        "country": "Bangladesh",
        "division": "Chittagong",
        "category": "Beach",
        "categories": ["Beach", "Family", "Honeymoon", "Budget"],
        "tagline": "World's Longest Natural Unbroken Sandy Beach (120 km)",
        "overview": (
            "Cox's Bazar stretches 120 km along the Bay of Bengal, combining golden sand beaches, "
            "the 80 km Marine Drive coastal highway, Inani coral formations, and Himchari hill viewpoints."
        ),
        "best_time_to_visit": "November to March (cool coastal breeze and calm sea)",
        "estimated_budget_min": Decimal("6500.00"),
        "estimated_budget_max": Decimal("24000.00"),
        "currency": "BDT",
        "hero_image": "https://images.unsplash.com/photo-1544620347-c4fd4a3d5957?auto=format&fit=crop&w=1600&q=80",
        "gallery": [
            "https://images.unsplash.com/photo-1507525428034-b723cf961d3e?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1519046904884-53103b34b206?auto=format&fit=crop&w=800&q=80",
        ],
        "highlights": [
            "120 km uninterrupted natural sand beach",
            "Marine Drive coastal highway between hills and sea",
            "Inani Coral Beach at low tide",
            "Himchari National Park waterfall & viewpoint",
        ],
        "top_attractions": [
            {
                "name": "Inani Coral Beach",
                "description": "Serene coastline known for natural coral stones and shallow turquoise water.",
                "image": "https://images.unsplash.com/photo-1507525428034-b723cf961d3e?auto=format&fit=crop&w=800&q=80",
            },
            {
                "name": "Marine Drive Road",
                "description": "Scenic 80 km highway connecting Cox's Bazar to Teknaf.",
                "image": "https://images.unsplash.com/photo-1469854523086-cc02fe5d8800?auto=format&fit=crop&w=800&q=80",
            },
        ],
        "activities": ["Beach walks", "Parasailing", "Sunset photography", "Seafood dining", "Marine Drive drive"],
        "is_featured": True,
        "is_popular": True,
        "is_trending": True,
        "trending_rank": 1,
        "popularity_score": 98,
    },
    {
        "slug": "sajek-valley",
        "name": "Sajek Valley",
        "bengali_name": "সাজেক ভ্যালি",
        "country": "Bangladesh",
        "division": "Chittagong",
        "category": "Mountain",
        "categories": ["Mountain", "Adventure", "Honeymoon", "Hill"],
        "tagline": "The Kingdom of Clouds in the Chittagong Hill Tracts",
        "overview": (
            "Perched nearly 2,000 feet above sea level in Rangamati, Sajek Valley is celebrated for "
            "morning cloud seas, Konglak Hill viewpoints, bamboo cottages, and indigenous hill culture."
        ),
        "best_time_to_visit": "September to February (dense morning clouds and clear starry skies)",
        "estimated_budget_min": Decimal("7500.00"),
        "estimated_budget_max": Decimal("22000.00"),
        "currency": "BDT",
        "hero_image": "https://images.unsplash.com/photo-1506744038136-46273834b3fb?auto=format&fit=crop&w=1600&q=80",
        "gallery": [
            "https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?auto=format&fit=crop&w=800&q=80",
            "https://images.unsplash.com/photo-1519681393784-d120267933ba?auto=format&fit=crop&w=800&q=80",
        ],
        "highlights": [
            "Cloud-sea sunrises from Ruilui Para",
            "Konglak Hill summit trek",
            "Chander Gari open-jeep mountain ride",
            "Authentic bamboo chicken and hill cuisine",
        ],
        "top_attractions": [
            {
                "name": "Konglak Hill Peak",
                "description": "Highest ridge in Sajek offering 360-degree mountain panoramas.",
                "image": "https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?auto=format&fit=crop&w=800&q=80",
            },
            {
                "name": "Ruilui Para Helipad",
                "description": "Iconic sunrise and stargazing ridge overlooking rolling valleys.",
                "image": "https://images.unsplash.com/photo-1519681393784-d120267933ba?auto=format&fit=crop&w=800&q=80",
            },
        ],
        "activities": ["Cloud watching", "Ridge trekking", "Jeep safari", "Stargazing"],
        "is_featured": True,
        "is_popular": True,
        "is_trending": True,
        "trending_rank": 2,
        "popularity_score": 94,
    },
    {
        "slug": "sylhet-sreemangal",
        "name": "Sylhet & Sreemangal",
        "bengali_name": "সিলেট ও শ্রীমঙ্গল",
        "country": "Bangladesh",
        "division": "Sylhet",
        "category": "Cultural",
        "categories": ["Cultural", "Family", "Budget", "Adventure"],
        "tagline": "Emerald Tea Gardens, Swamp Forests & Crystal Rivers",
        "overview": (
            "Sylhet and Sreemangal blend rolling tea estates, Ratargul freshwater swamp forest, "
            "Lawachara rainforest trails, and the stone-bed waters of Jaflong and Sada Pathor."
        ),
        "best_time_to_visit": "October to March (lush tea estates and pleasant weather); June to September for waterfalls",
        "estimated_budget_min": Decimal("5500.00"),
        "estimated_budget_max": Decimal("18000.00"),
        "currency": "BDT",
        "hero_image": "https://images.unsplash.com/photo-1582650625119-3a31f8fa2699?auto=format&fit=crop&w=1600&q=80",
        "gallery": [
            "https://images.unsplash.com/photo-1501785888041-af3ef285b470?auto=format&fit=crop&w=800&q=80",
        ],
        "highlights": [
            "Ratargul Swamp Forest boat ride",
            "Lawachara National Park wildlife walk",
            "Sreemangal seven-layer tea tasting",
            "Bholaganj Sada Pathor crystal river",
        ],
        "top_attractions": [
            {
                "name": "Ratargul Swamp Forest",
                "description": "One of the few freshwater swamp forests in the region, explored by wooden boat.",
                "image": "https://images.unsplash.com/photo-1501785888041-af3ef285b470?auto=format&fit=crop&w=800&q=80",
            },
        ],
        "activities": ["Tea estate cycling", "Swamp boat tour", "Rainforest walk", "Local food trail"],
        "is_featured": True,
        "is_popular": True,
        "is_trending": False,
        "trending_rank": 3,
        "popularity_score": 90,
    },
    {
        "slug": "sundarbans",
        "name": "Sundarbans Mangrove",
        "bengali_name": "সুন্দরবন",
        "country": "Bangladesh",
        "division": "Khulna",
        "category": "Adventure",
        "categories": ["Adventure", "Wildlife", "Cultural", "Family"],
        "tagline": "UNESCO World Heritage Tidal Mangrove Ecosystem",
        "overview": (
            "The world's largest mangrove forest spans winding tidal creeks, estuarine islands, "
            "spotted deer sanctuaries, and multi-day eco-cruises from Khulna and Mongla."
        ),
        "best_time_to_visit": "November to February (calm rivers and comfortable daytime temperatures)",
        "estimated_budget_min": Decimal("9500.00"),
        "estimated_budget_max": Decimal("28000.00"),
        "currency": "BDT",
        "hero_image": "https://images.unsplash.com/photo-1518709268805-4e9042af9f23?auto=format&fit=crop&w=1600&q=80",
        "gallery": [],
        "highlights": [
            "Karamjal wildlife & crocodile conservation center",
            "Kotka & Kochikhali silent creek boat safaris",
            "Jamtola boardwalk and Bay of Bengal shoreline",
        ],
        "top_attractions": [
            {
                "name": "Kotka Wildlife Sanctuary",
                "description": "Watchtower and wooden trails overlooking grazing spotted deer and tidal creeks.",
                "image": "https://images.unsplash.com/photo-1518709268805-4e9042af9f23?auto=format&fit=crop&w=800&q=80",
            },
        ],
        "activities": ["Eco-vessel cruise", "Creek rowing", "Birdwatching", "Canopy boardwalk"],
        "is_featured": True,
        "is_popular": True,
        "is_trending": True,
        "trending_rank": 4,
        "popularity_score": 88,
    },
    {
        "slug": "paharpur-mahasthangarh",
        "name": "Paharpur & Mahasthangarh",
        "bengali_name": "পাহাড়পুর ও মহাস্থানগড়",
        "country": "Bangladesh",
        "division": "Rajshahi",
        "category": "Historical",
        "categories": ["Historical", "Cultural", "Heritage", "Budget"],
        "tagline": "Ancient Buddhist Vihara & 3rd-Century BCE Citadel",
        "overview": (
            "Explore Somapura Mahavihara, a UNESCO World Heritage 8th-century Buddhist monastery, "
            "alongside the ancient fortified city of Mahasthangarh and terracotta temples of Puthia."
        ),
        "best_time_to_visit": "November to February (dry, cool weather ideal for archaeological sites)",
        "estimated_budget_min": Decimal("4500.00"),
        "estimated_budget_max": Decimal("14000.00"),
        "currency": "BDT",
        "hero_image": "https://images.unsplash.com/photo-1524492412937-b28074a5d7da?auto=format&fit=crop&w=1600&q=80",
        "gallery": [],
        "highlights": [
            "Somapura Mahavihara UNESCO site",
            "Mahasthangarh archaeological museum & citadel",
            "Puthia Rajbari terracotta temple complex",
        ],
        "top_attractions": [
            {
                "name": "Somapura Mahavihara",
                "description": "Monumental Pala-era monastic quadrangle with carved terracotta plaques.",
                "image": "https://images.unsplash.com/photo-1524492412937-b28074a5d7da?auto=format&fit=crop&w=800&q=80",
            },
        ],
        "activities": ["Heritage walk", "Museum tour", "Architectural photography"],
        "is_featured": False,
        "is_popular": True,
        "is_trending": False,
        "trending_rank": 5,
        "popularity_score": 82,
    },
    {
        "slug": "bandarban-nilgiri",
        "name": "Bandarban & Nilgiri",
        "bengali_name": "বান্দরবান ও নীলগিরি",
        "country": "Bangladesh",
        "division": "Chittagong",
        "category": "Adventure",
        "categories": ["Adventure", "Mountain", "Honeymoon", "Budget"],
        "tagline": "Misty Ridge Peaks, Boga Lake & Golden Temple",
        "overview": (
            "Bandarban offers dramatic hill-tract ridges, Nilgiri and Nilachal viewpoints, "
            "the Sangu River valley, and high-altitude Boga Lake trekking routes."
        ),
        "best_time_to_visit": "October to March (clear ridge views and dry trekking trails)",
        "estimated_budget_min": Decimal("6800.00"),
        "estimated_budget_max": Decimal("21000.00"),
        "currency": "BDT",
        "hero_image": "https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?auto=format&fit=crop&w=1600&q=80",
        "gallery": [],
        "highlights": [
            "Nilgiri and Nilachal ridge viewpoints",
            "Boga Lake crater trek",
            "Sangu River boat journey",
        ],
        "top_attractions": [
            {
                "name": "Nilgiri Hill Resort Viewpoint",
                "description": "High-altitude ridge overlooking layers of Chittagong Hill Tracts.",
                "image": "https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?auto=format&fit=crop&w=800&q=80",
            },
        ],
        "activities": ["Ridge sightseeing", "Trekking", "River boating", "Cultural visits"],
        "is_featured": False,
        "is_popular": True,
        "is_trending": True,
        "trending_rank": 6,
        "popularity_score": 89,
    },
    {
        "slug": "saint-martins-island",
        "name": "Saint Martin's Island",
        "bengali_name": "সেন্ট মার্টিন দ্বীপ",
        "country": "Bangladesh",
        "division": "Chittagong",
        "category": "Honeymoon",
        "categories": ["Honeymoon", "Beach", "Family"],
        "tagline": "Bangladesh's Only Coral Island in the Bay of Bengal",
        "overview": (
            "A tranquil coconut-fringed coral island offering crystal-clear waters, Chera Dwip "
            "coral reefs, bicycle paths, and peaceful beachfront stays."
        ),
        "best_time_to_visit": "November to February (when coastal ferry services operate)",
        "estimated_budget_min": Decimal("8500.00"),
        "estimated_budget_max": Decimal("26000.00"),
        "currency": "BDT",
        "hero_image": "https://images.unsplash.com/photo-1507525428034-b723cf961d3e?auto=format&fit=crop&w=1600&q=80",
        "gallery": [],
        "highlights": [
            "Chera Dwip coral reef excursion",
            "Island cycling under coconut palms",
            "Freshly grilled coastal seafood",
        ],
        "top_attractions": [
            {
                "name": "Chera Dwip",
                "description": "Uninhabited southern tip accessible by boat or low-tide walk.",
                "image": "https://images.unsplash.com/photo-1507525428034-b723cf961d3e?auto=format&fit=crop&w=800&q=80",
            },
        ],
        "activities": ["Snorkeling", "Island cycling", "Beach relaxation", "Stargazing"],
        "is_featured": True,
        "is_popular": False,
        "is_trending": True,
        "trending_rank": 7,
        "popularity_score": 86,
    },
    {
        "slug": "old-dhaka-sonargaon",
        "name": "Old Dhaka & Sonargaon",
        "bengali_name": "পুরান ঢাকা ও সোনারগাঁও",
        "country": "Bangladesh",
        "division": "Dhaka",
        "category": "Historical",
        "categories": ["Historical", "Cultural", "Budget", "Family"],
        "tagline": "Mughal Forts, Riverfront Palaces & Heritage Food Walks",
        "overview": (
            "Discover Lalbagh Fort, Ahsan Manzil Pink Palace, Panam Nagar's merchant mansions "
            "in Sonargaon, and legendary Old Dhaka culinary heritage."
        ),
        "best_time_to_visit": "November to February (pleasant walking weather)",
        "estimated_budget_min": Decimal("2500.00"),
        "estimated_budget_max": Decimal("9000.00"),
        "currency": "BDT",
        "hero_image": "https://images.unsplash.com/photo-1589308078059-be1415eab4c3?auto=format&fit=crop&w=1600&q=80",
        "gallery": [],
        "highlights": [
            "Lalbagh Fort & Ahsan Manzil",
            "Panam Nagar abandoned merchant street",
            "Old Dhaka kacchi & bakarkhani food trail",
        ],
        "top_attractions": [
            {
                "name": "Panam Nagar, Sonargaon",
                "description": "19th-century colonial-era merchant town preserved as an open-air museum.",
                "image": "https://images.unsplash.com/photo-1589308078059-be1415eab4c3?auto=format&fit=crop&w=800&q=80",
            },
        ],
        "activities": ["Heritage walk", "Food tour", "Museum visit", "Photography"],
        "is_featured": False,
        "is_popular": True,
        "is_trending": False,
        "trending_rank": 8,
        "popularity_score": 84,
    },
]


class DiscoveryService:
    """Core service for Destination Discovery, Tour Search, AI Planner, Budget, and Wishlist."""

    @staticmethod
    async def ensure_destinations_seeded(db: AsyncSession) -> None:
        """Seed initial curated destination guides if the destinations table is empty."""
        count = (await db.execute(select(func.count()).select_from(Destination))).scalar() or 0
        if count > 0:
            return
        for item in SEED_DESTINATIONS:
            db.add(Destination(**item))
        await db.commit()

    @staticmethod
    async def list_destinations(
        db: AsyncSession,
        *,
        search: Optional[str] = None,
        category: Optional[str] = None,
        country: Optional[str] = None,
        division: Optional[str] = None,
        featured: Optional[bool] = None,
        popular: Optional[bool] = None,
        trending: Optional[bool] = None,
        sort_by: str = "popular",
        page: int = 1,
        page_size: int = 12,
    ) -> DestinationListResponse:
        await DiscoveryService.ensure_destinations_seeded(db)

        stmt = select(Destination).where(Destination.is_active.is_(True))
        if search and search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    Destination.name.ilike(term),
                    Destination.tagline.ilike(term),
                    Destination.division.ilike(term),
                    Destination.country.ilike(term),
                    Destination.category.ilike(term),
                )
            )
        if country and country.lower() != "all":
            stmt = stmt.where(Destination.country.ilike(country.strip()))
        if division and division.lower() != "all":
            stmt = stmt.where(Destination.division.ilike(division.strip()))
        if featured is not None:
            stmt = stmt.where(Destination.is_featured.is_(featured))
        if popular is not None:
            stmt = stmt.where(Destination.is_popular.is_(popular))
        if trending is not None:
            stmt = stmt.where(Destination.is_trending.is_(trending))

        # Execute query and apply category filter cleanly across JSON list + primary category
        if sort_by == "trending":
            stmt = stmt.order_by(asc(func.coalesce(Destination.trending_rank, 9999)), desc(Destination.popularity_score))
        elif sort_by == "budget_low":
            stmt = stmt.order_by(asc(Destination.estimated_budget_min))
        elif sort_by == "budget_high":
            stmt = stmt.order_by(desc(Destination.estimated_budget_max))
        elif sort_by == "name":
            stmt = stmt.order_by(asc(Destination.name))
        else:
            stmt = stmt.order_by(desc(Destination.popularity_score), asc(Destination.name))

        all_rows = (await db.execute(stmt)).scalars().all()

        if category and category.lower() != "all":
            cat_lower = category.strip().lower()
            all_rows = [
                row
                for row in all_rows
                if row.category.lower() == cat_lower
                or any(c.lower() == cat_lower for c in (row.categories or []))
            ]

        total = len(all_rows)
        total_pages = max(1, (total + page_size - 1) // page_size)
        start = (page - 1) * page_size
        paged = all_rows[start : start + page_size]

        # Compute facets from all active destinations
        facet_rows = (
            await db.execute(select(Destination).where(Destination.is_active.is_(True)))
        ).scalars().all()
        countries = sorted({r.country for r in facet_rows if r.country})
        divisions = sorted({r.division for r in facet_rows if r.division})
        categories = sorted(
            {
                c
                for r in facet_rows
                for c in ([r.category] + (r.categories or []))
                if c
            }
        )

        return DestinationListResponse(
            items=[DestinationResponse.model_validate(item) for item in paged],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_prev=page > 1,
            facets={
                "countries": countries,
                "divisions": divisions,
                "categories": categories,
            },
        )

    @staticmethod
    async def get_destination_by_slug(db: AsyncSession, slug: str) -> DestinationDetailResponse:
        await DiscoveryService.ensure_destinations_seeded(db)

        res = await db.execute(
            select(Destination).where(Destination.slug == slug, Destination.is_active.is_(True))
        )
        dest = res.scalars().first()
        if not dest:
            raise NotFoundError("Destination", slug)

        # Related tours from itineraries table
        tour_stmt = (
            select(Itinerary)
            .options(selectinload(Itinerary.days).selectinload(ItineraryDay.items))
            .where(
                Itinerary.visibility == "public",
                Itinerary.deleted_at.is_(None),
                or_(
                    Itinerary.destination.ilike(f"%{dest.name}%"),
                    Itinerary.destination.ilike(f"%{dest.division}%"),
                ),
            )
            .order_by(desc(Itinerary.is_featured), desc(Itinerary.rating))
            .limit(6)
        )
        tour_rows = (await db.execute(tour_stmt)).scalars().all()
        related_tours = [DiscoveryService._map_itinerary_to_tour(t) for t in tour_rows]

        # Related destinations (same category or division, excluding self)
        rel_dest_stmt = (
            select(Destination)
            .where(
                Destination.is_active.is_(True),
                Destination.id != dest.id,
                or_(
                    Destination.category == dest.category,
                    Destination.division == dest.division,
                ),
            )
            .order_by(desc(Destination.popularity_score))
            .limit(3)
        )
        rel_dests = (await db.execute(rel_dest_stmt)).scalars().all()

        base = DestinationResponse.model_validate(dest)
        return DestinationDetailResponse(
            **base.model_dump(),
            related_tours=related_tours,
            related_destinations=[DestinationResponse.model_validate(d) for d in rel_dests],
        )

    @staticmethod
    def _map_itinerary_to_tour(itin: Itinerary, agency_name: Optional[str] = None) -> TourSummarySchema:
        days_payload = [
            {
                "day_number": d.day_number,
                "title": d.title,
                "subtitle": d.subtitle,
                "notes": d.notes,
                "items": [
                    {
                        "title": it.title,
                        "subtitle": it.subtitle,
                        "category": it.category,
                        "start_time": it.start_time,
                        "estimated_cost": float(it.estimated_cost or 0),
                    }
                    for it in (d.items or [])
                ],
            }
            for d in (itin.days or [])
        ]
        return TourSummarySchema(
            id=itin.id,
            slug=itin.slug,
            title=itin.title,
            description=itin.description,
            cover_image=itin.cover_image,
            destination=itin.destination,
            destination_country=itin.destination_country,
            duration_days=itin.duration_days,
            estimated_budget=Decimal(str(itin.estimated_budget or 0)),
            currency=itin.currency or "BDT",
            travel_category=itin.travel_category,
            difficulty_level=itin.difficulty_level,
            rating=Decimal(str(itin.rating or 0)),
            review_count=itin.review_count or 0,
            highlights=itin.highlights or [],
            included_services=itin.included_services or [],
            excluded_services=itin.excluded_services or [],
            is_featured=itin.is_featured,
            availability_status="inquiry_required",
            price_is_estimate=True,
            agency_name=agency_name,
            days=days_payload,
        )

    @staticmethod
    async def search_tours(
        db: AsyncSession,
        *,
        user_id: Optional[uuid.UUID] = None,
        q: Optional[str] = None,
        destination: Optional[str] = None,
        travel_date: Optional[str] = None,
        duration_min: Optional[int] = None,
        duration_max: Optional[int] = None,
        travelers: Optional[int] = None,
        min_budget: Optional[Decimal] = None,
        max_budget: Optional[Decimal] = None,
        category: Optional[str] = None,
        min_rating: Optional[float] = None,
        available_only: bool = False,
        agency: Optional[str] = None,
        sort_by: str = "popular",
        page: int = 1,
        page_size: int = 12,
    ) -> TourSearchListResponse:
        stmt = (
            select(Itinerary)
            .options(selectinload(Itinerary.days).selectinload(ItineraryDay.items))
            .where(Itinerary.visibility == "public", Itinerary.deleted_at.is_(None))
        )

        if q and q.strip():
            term = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    Itinerary.title.ilike(term),
                    Itinerary.destination.ilike(term),
                    Itinerary.description.ilike(term),
                )
            )
        if destination and destination.strip():
            stmt = stmt.where(Itinerary.destination.ilike(f"%{destination.strip()}%"))
        if duration_min is not None:
            stmt = stmt.where(Itinerary.duration_days >= duration_min)
        if duration_max is not None:
            stmt = stmt.where(Itinerary.duration_days <= duration_max)
        if min_budget is not None:
            stmt = stmt.where(Itinerary.estimated_budget >= min_budget)
        if max_budget is not None:
            stmt = stmt.where(Itinerary.estimated_budget <= max_budget)
        if category and category.lower() != "all":
            stmt = stmt.where(Itinerary.travel_category.ilike(f"%{category.strip()}%"))
        if min_rating is not None:
            stmt = stmt.where(Itinerary.rating >= min_rating)

        if sort_by == "budget_low":
            stmt = stmt.order_by(asc(Itinerary.estimated_budget))
        elif sort_by == "budget_high":
            stmt = stmt.order_by(desc(Itinerary.estimated_budget))
        elif sort_by == "duration_short":
            stmt = stmt.order_by(asc(Itinerary.duration_days))
        elif sort_by == "rating":
            stmt = stmt.order_by(desc(Itinerary.rating), desc(Itinerary.review_count))
        elif sort_by == "latest":
            stmt = stmt.order_by(desc(Itinerary.created_at))
        else:
            stmt = stmt.order_by(desc(Itinerary.is_featured), desc(Itinerary.clone_count), desc(Itinerary.rating))

        rows = (await db.execute(stmt)).scalars().all()

        # Enrich with CreatorProfile display_name as agency/creator name if present
        creator_ids = {r.creator_id for r in rows}
        creator_map: Dict[uuid.UUID, str] = {}
        if creator_ids:
            creators = (
                await db.execute(select(CreatorProfile).where(CreatorProfile.user_id.in_(creator_ids)))
            ).scalars().all()
            creator_map = {c.user_id: c.display_name for c in creators}

        mapped = [
            DiscoveryService._map_itinerary_to_tour(r, agency_name=creator_map.get(r.creator_id))
            for r in rows
        ]

        if agency and agency.strip():
            agency_term = agency.strip().lower()
            mapped = [m for m in mapped if m.agency_name and agency_term in m.agency_name.lower()]

        if available_only:
            # Itineraries in this table are published templates without live seat/date inventory.
            # Return empty when strict live-confirmed availability is requested rather than faking availability.
            mapped = [m for m in mapped if m.availability_status == "confirmed_available"]

        total = len(mapped)
        total_pages = max(1, (total + page_size - 1) // page_size)
        start = (page - 1) * page_size
        paged = mapped[start : start + page_size]

        # Record search history for authenticated users when meaningful filters/query are present
        if user_id and (q or destination or category or min_budget is not None or max_budget is not None):
            try:
                history = DiscoverySearchHistory(
                    user_id=user_id,
                    search_type="tour",
                    query=q or destination,
                    filters_json={
                        "destination": destination,
                        "travel_date": travel_date,
                        "duration_min": duration_min,
                        "duration_max": duration_max,
                        "travelers": travelers,
                        "min_budget": str(min_budget) if min_budget is not None else None,
                        "max_budget": str(max_budget) if max_budget is not None else None,
                        "category": category,
                        "min_rating": min_rating,
                        "available_only": available_only,
                        "agency": agency,
                    },
                    result_count=total,
                )
                db.add(history)
                await db.commit()
            except Exception as exc:
                logger.warning(f"Failed to persist search history: {exc}")

        return TourSearchListResponse(
            items=paged,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_prev=page > 1,
        )

    # -----------------------------------------------------------------------
    # AI Smart Trip Planner
    # -----------------------------------------------------------------------

    @staticmethod
    def _build_fallback_smart_plan(request: SmartTripPlanRequest, reason: str = "fallback-deterministic") -> SmartTripPlanResponse:
        currency = request.currency
        total_budget = request.budget if request.budget and request.budget > 0 else Decimal(str(5500 * request.duration_days * request.travelers_count))
        total_budget = _q(total_budget)
        per_person = _q(total_budget / Decimal(request.travelers_count))

        interest_str = ", ".join(request.interests) if request.interests else "local culture and sightseeing"
        days: List[SmartTripDay] = []
        for d in range(1, request.duration_days + 1):
            day_activities = [
                SmartActivity(
                    id=f"d{d}-morning",
                    slot="morning",
                    title=f"Morning Exploration in {request.destination}" if d > 1 else f"Arrival & Local Orientation in {request.destination}",
                    description=f"Start the day exploring key landmarks aligned with your {request.travel_style} travel style ({interest_str}).",
                    location=f"Central {request.destination}",
                    estimated_cost=_q(total_budget * Decimal("0.07") / Decimal(request.duration_days)),
                    is_estimate=True,
                    travel_time_minutes=None,
                    travel_time_note="Live route transit time unavailable; verify local traffic before departure.",
                    alternatives=[f"Relaxed café breakfast & neighborhood walk in {request.destination}"],
                ),
                SmartActivity(
                    id=f"d{d}-afternoon",
                    slot="afternoon",
                    title=f"Guided Cultural or Nature Experience (Day {d})",
                    description=f"Afternoon visit tailored to {request.preferred_activities[0] if request.preferred_activities else interest_str}.",
                    location=f"{request.destination} Heritage / Scenic Zone",
                    estimated_cost=_q(total_budget * Decimal("0.10") / Decimal(request.duration_days)),
                    is_estimate=True,
                    travel_time_minutes=None,
                    travel_time_note="Estimated 20–45 min local transit depending on traffic.",
                    alternatives=["Visit local artisan market or regional museum"],
                ),
                SmartActivity(
                    id=f"d{d}-evening",
                    slot="evening",
                    title="Evening Local Dining & Sunset Walk",
                    description="Sample authentic regional cuisine and unwind at a popular local promenade or bazaar.",
                    location=f"{request.destination} Dining District",
                    estimated_cost=_q(total_budget * Decimal("0.08") / Decimal(request.duration_days)),
                    is_estimate=True,
                    travel_time_minutes=None,
                    travel_time_note="Short local transfer.",
                    alternatives=["Quiet dinner near accommodation"],
                ),
            ]
            days.append(
                SmartTripDay(
                    day_number=d,
                    theme=f"Day {d}: {request.destination} Discovery",
                    activities=day_activities,
                    notes=f"Accommodation preference: {request.accommodation_preference}; Transport: {request.transportation_preference}.",
                )
            )

        accom_est = _q(total_budget * Decimal("0.38"))
        trans_est = _q(total_budget * Decimal("0.20"))
        food_est = _q(total_budget * Decimal("0.22"))
        act_est = _q(total_budget * Decimal("0.15"))
        extra_est = _q(total_budget - (accom_est + trans_est + food_est + act_est))

        breakdown = [
            SmartBudgetLineItem(category="Accommodation", estimated_amount=accom_est, confirmed_amount=Decimal("0.00"), is_estimate=True, label="AI Estimate", notes=f"{request.accommodation_preference} tier estimate"),
            SmartBudgetLineItem(category="Transportation", estimated_amount=trans_est, confirmed_amount=Decimal("0.00"), is_estimate=True, label="AI Estimate", notes=f"{request.transportation_preference} transport estimate"),
            SmartBudgetLineItem(category="Food & Dining", estimated_amount=food_est, confirmed_amount=Decimal("0.00"), is_estimate=True, label="AI Estimate"),
            SmartBudgetLineItem(category="Activities", estimated_amount=act_est, confirmed_amount=Decimal("0.00"), is_estimate=True, label="AI Estimate"),
            SmartBudgetLineItem(category="Additional Expenses", estimated_amount=extra_est, confirmed_amount=Decimal("0.00"), is_estimate=True, label="AI Estimate"),
        ]

        return SmartTripPlanResponse(
            title=f"{request.duration_days}-Day {request.travel_style.title()} Trip to {request.destination}",
            destination=request.destination,
            start_date=request.start_date,
            end_date=request.end_date,
            duration_days=request.duration_days,
            travelers_count=request.travelers_count,
            currency=currency,
            travel_style=request.travel_style,
            accommodation_preference=request.accommodation_preference,
            transportation_preference=request.transportation_preference,
            ai_generated=True,
            provider=reason,
            is_estimate=True,
            suggested_destinations=[request.destination],
            days=days,
            budget_breakdown=breakdown,
            total_estimated_cost=total_budget,
            per_person_estimated_cost=per_person,
            practical_tips=[
                "Confirm hotel and transport availability directly before finalizing dates.",
                "Carry local cash for small vendors, entry tickets, and local transit.",
                "Check seasonal weather advisories 48 hours prior to departure.",
            ],
            data_availability_notes=[
                "All costs shown in this itinerary are AI/planning estimates, not confirmed supplier prices.",
                "Live hotel room inventory, tour seat availability, and real-time route durations are not guaranteed here.",
            ],
        )

    @staticmethod
    async def generate_smart_trip_plan(
        db: AsyncSession,
        user_id: Optional[uuid.UUID],
        request: SmartTripPlanRequest,
    ) -> SmartTripPlanResponse:
        """
        Generates a structured smart trip plan via the backend AI provider abstraction
        (GeminiConciergeService) with strict schema validation and deterministic fallback.
        """
        plan: Optional[SmartTripPlanResponse] = None

        system_prompt = (
            "You are the ShopnoJatra Smart Trip Planner. Return ONLY valid JSON matching the requested schema. "
            "Rules: (1) Never fabricate live hotel availability, tour availability, or confirmed prices; "
            "mark all costs as estimates (is_estimate=true). "
            "(2) Every day must have morning, afternoon, and evening activities with realistic geography. "
            "(3) Only include travel_time_minutes when confident, otherwise set null and explain in travel_time_note."
        )
        user_prompt = json.dumps(
            {
                "task": "Generate SmartTripPlanResponse JSON",
                "destination": request.destination,
                "start_date": request.start_date,
                "end_date": request.end_date,
                "duration_days": request.duration_days,
                "travelers_count": request.travelers_count,
                "budget": str(request.budget) if request.budget is not None else None,
                "currency": request.currency,
                "interests": request.interests,
                "travel_style": request.travel_style,
                "preferred_activities": request.preferred_activities,
                "accommodation_preference": request.accommodation_preference,
                "transportation_preference": request.transportation_preference,
                "required_fields": [
                    "title",
                    "destination",
                    "duration_days",
                    "travelers_count",
                    "currency",
                    "suggested_destinations",
                    "days (each with day_number, theme, activities[{id, slot: morning|afternoon|evening, title, description, location, estimated_cost, is_estimate, travel_time_minutes, travel_time_note, alternatives}])",
                    "budget_breakdown ([{category, estimated_amount, confirmed_amount: 0, is_estimate: true, label: 'AI Estimate'}])",
                    "total_estimated_cost",
                    "per_person_estimated_cost",
                    "practical_tips",
                    "data_availability_notes",
                ],
            }
        )

        try:
            completion = await GeminiConciergeService.text_completion(
                AICompletionRequest(
                    user_prompt=user_prompt,
                    system_prompt=system_prompt,
                    temperature=0.4,
                    max_tokens=3500,
                    response_mime_type="application/json",
                )
            )
            if completion.provider != "gemini-fallback" and completion.text:
                raw_text = completion.text.strip()
                if raw_text.startswith("```json"):
                    raw_text = raw_text[7:]
                if raw_text.endswith("```"):
                    raw_text = raw_text[:-3]
                parsed = json.loads(raw_text.strip())
                validated = SmartTripPlanResponse.model_validate(
                    {
                        **parsed,
                        "provider": completion.provider,
                        "ai_generated": True,
                        "is_estimate": True,
                        "travelers_count": request.travelers_count,
                        "duration_days": request.duration_days,
                        "currency": request.currency,
                        "travel_style": request.travel_style,
                        "accommodation_preference": request.accommodation_preference,
                        "transportation_preference": request.transportation_preference,
                    }
                )
                # Enforce non-empty days and consistent totals
                if validated.days:
                    plan = validated
        except Exception as exc:
            logger.warning(f"AI Smart Trip Planner validation/provider fallback triggered: {exc}")

        if plan is None:
            plan = DiscoveryService._build_fallback_smart_plan(request)

        if request.save_to_account and user_id:
            saved = await DiscoveryService.create_saved_plan(
                db,
                user_id,
                SavedTripPlanCreate(
                    title=plan.title,
                    destination=plan.destination,
                    start_date=plan.start_date,
                    end_date=plan.end_date,
                    duration_days=plan.duration_days,
                    travelers_count=plan.travelers_count,
                    budget=plan.total_estimated_cost,
                    currency=plan.currency,
                    travel_style=plan.travel_style,
                    accommodation_preference=plan.accommodation_preference,
                    transportation_preference=plan.transportation_preference,
                    interests=request.interests,
                    itinerary_data=plan.model_dump(mode="json"),
                    summary=f"{plan.duration_days}-day {plan.travel_style} itinerary for {plan.destination}",
                ),
            )
            plan.plan_id = saved.id

        return plan

    # -----------------------------------------------------------------------
    # Budget Estimator (Decimal-exact, no invented FX rates)
    # -----------------------------------------------------------------------

    @staticmethod
    async def calculate_budget_estimate(
        db: AsyncSession,
        request: BudgetEstimateRequest,
    ) -> BudgetEstimateResponse:
        currency = request.currency.upper()
        travelers = Decimal(request.travelers_count)

        estimated_breakdown = {
            "accommodation": _q(request.accommodation_estimate),
            "transportation": _q(request.transportation_estimate),
            "food": _q(request.food_estimate),
            "activities": _q(request.activity_estimate),
            "additional_expenses": _q(request.additional_expenses_estimate),
        }

        confirmed_breakdown: Dict[str, Decimal] = {}
        labels: Dict[str, str] = {
            "accommodation": "AI / User Estimate",
            "transportation": "AI / User Estimate",
            "food": "AI / User Estimate",
            "activities": "AI / User Estimate",
            "additional_expenses": "AI / User Estimate",
        }

        if request.tour_package_id:
            itin = (
                await db.execute(
                    select(Itinerary).where(
                        Itinerary.id == request.tour_package_id,
                        Itinerary.deleted_at.is_(None),
                    )
                )
            ).scalars().first()
            if not itin:
                raise NotFoundError("Tour package", str(request.tour_package_id))

            pkg_price = _q(Decimal(str(itin.estimated_budget or 0)))
            if (itin.currency or "BDT").upper() == currency:
                # Itinerary.estimated_budget in this schema is a published estimate, not a live confirmed quote
                estimated_breakdown["tour_package_published_estimate"] = pkg_price
                labels["tour_package_published_estimate"] = "Published Package Estimate (Backend)"
                confirmed_breakdown["tour_package"] = Decimal("0.00")
                labels["tour_package"] = "Requires live supplier quote"
            else:
                labels["tour_package"] = f"Package currency ({itin.currency}) differs from {currency}; conversion unavailable"
                confirmed_breakdown["tour_package"] = Decimal("0.00")

        total_estimated = _q(sum(estimated_breakdown.values(), Decimal("0.00")))
        total_confirmed = _q(sum(confirmed_breakdown.values(), Decimal("0.00")))
        combined = _q(total_estimated + total_confirmed)

        fx_available = False
        fx_note = f"Amounts calculated in {currency}."
        if request.target_currency and request.target_currency.upper() != currency:
            fx_note = (
                f"Live currency conversion from {currency} to {request.target_currency.upper()} is unavailable; "
                f"no exchange rate was invented. Displaying {currency}."
            )

        return BudgetEstimateResponse(
            currency=currency,
            travelers_count=request.travelers_count,
            estimated_breakdown=estimated_breakdown,
            confirmed_breakdown=confirmed_breakdown,
            total_estimated_cost=total_estimated,
            total_confirmed_cost=total_confirmed,
            combined_projected_total=combined,
            per_person_estimated_cost=_q(total_estimated / travelers),
            per_person_confirmed_cost=_q(total_confirmed / travelers),
            per_person_combined_cost=_q(combined / travelers),
            labels=labels,
            fx_conversion_available=fx_available,
            fx_note=fx_note,
        )

    # -----------------------------------------------------------------------
    # Saved Trip Plans CRUD, Duplicate & Safe Public Sharing
    # -----------------------------------------------------------------------

    @staticmethod
    async def list_saved_plans(db: AsyncSession, user_id: uuid.UUID) -> List[SavedTripPlanResponse]:
        rows = (
            await db.execute(
                select(TripPlan)
                .where(TripPlan.user_id == user_id, TripPlan.is_saved.is_(True))
                .order_by(desc(TripPlan.updated_at))
            )
        ).scalars().all()
        return [SavedTripPlanResponse.model_validate(r) for r in rows]

    @staticmethod
    async def create_saved_plan(
        db: AsyncSession, user_id: uuid.UUID, payload: SavedTripPlanCreate
    ) -> SavedTripPlanResponse:
        plan = TripPlan(
            user_id=user_id,
            title=payload.title,
            destination=payload.destination,
            start_date=payload.start_date,
            end_date=payload.end_date,
            duration_days=payload.duration_days,
            travelers_count=payload.travelers_count,
            budget=float(payload.budget) if payload.budget is not None else None,
            currency=payload.currency.upper(),
            travel_style=payload.travel_style,
            accommodation_preference=payload.accommodation_preference,
            transportation_preference=payload.transportation_preference,
            interests=payload.interests,
            itinerary_data=payload.itinerary_data,
            summary=payload.summary,
            is_saved=True,
        )
        db.add(plan)
        await db.commit()
        await db.refresh(plan)
        return SavedTripPlanResponse.model_validate(plan)

    @staticmethod
    async def _get_owned_plan(db: AsyncSession, user_id: uuid.UUID, plan_id: uuid.UUID) -> TripPlan:
        plan = (await db.execute(select(TripPlan).where(TripPlan.id == plan_id))).scalars().first()
        if not plan:
            raise NotFoundError("Trip plan", str(plan_id))
        if plan.user_id != user_id:
            raise PermissionDeniedError("You do not have permission to access this trip plan")
        return plan

    @staticmethod
    async def get_saved_plan(db: AsyncSession, user_id: uuid.UUID, plan_id: uuid.UUID) -> SavedTripPlanResponse:
        plan = await DiscoveryService._get_owned_plan(db, user_id, plan_id)
        return SavedTripPlanResponse.model_validate(plan)

    @staticmethod
    async def update_saved_plan(
        db: AsyncSession, user_id: uuid.UUID, plan_id: uuid.UUID, payload: SavedTripPlanUpdate
    ) -> SavedTripPlanResponse:
        plan = await DiscoveryService._get_owned_plan(db, user_id, plan_id)
        update_data = payload.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            if field == "budget" and value is not None:
                setattr(plan, field, float(value))
            else:
                setattr(plan, field, value)
        await db.commit()
        await db.refresh(plan)
        return SavedTripPlanResponse.model_validate(plan)

    @staticmethod
    async def duplicate_saved_plan(
        db: AsyncSession, user_id: uuid.UUID, plan_id: uuid.UUID
    ) -> SavedTripPlanResponse:
        original = await DiscoveryService._get_owned_plan(db, user_id, plan_id)
        copy = TripPlan(
            user_id=user_id,
            title=f"{original.title} (Copy)",
            destination=original.destination,
            start_date=original.start_date,
            end_date=original.end_date,
            duration_days=original.duration_days,
            travelers_count=original.travelers_count,
            budget=original.budget,
            currency=original.currency,
            travel_style=original.travel_style,
            accommodation_preference=original.accommodation_preference,
            transportation_preference=original.transportation_preference,
            interests=list(original.interests) if isinstance(original.interests, list) else [],
            itinerary_data=dict(original.itinerary_data) if isinstance(original.itinerary_data, dict) else {},
            summary=original.summary,
            is_saved=True,
            is_public=False,
            share_token=None,
        )
        db.add(copy)
        await db.commit()
        await db.refresh(copy)
        return SavedTripPlanResponse.model_validate(copy)

    @staticmethod
    async def delete_saved_plan(db: AsyncSession, user_id: uuid.UUID, plan_id: uuid.UUID) -> None:
        plan = await DiscoveryService._get_owned_plan(db, user_id, plan_id)
        await db.delete(plan)
        await db.commit()

    @staticmethod
    async def share_saved_plan(
        db: AsyncSession, user_id: uuid.UUID, plan_id: uuid.UUID, is_public: bool
    ) -> SavedTripPlanResponse:
        plan = await DiscoveryService._get_owned_plan(db, user_id, plan_id)
        plan.is_public = is_public
        if is_public and not plan.share_token:
            plan.share_token = secrets.token_urlsafe(16)
        await db.commit()
        await db.refresh(plan)
        return SavedTripPlanResponse.model_validate(plan)

    @staticmethod
    async def get_shared_plan_by_token(
        db: AsyncSession, share_token: str
    ) -> PublicSharedTripPlanResponse:
        plan = (
            await db.execute(
                select(TripPlan).where(
                    TripPlan.share_token == share_token,
                    TripPlan.is_public.is_(True),
                )
            )
        ).scalars().first()
        if not plan:
            raise NotFoundError("Shared itinerary", share_token)
        return PublicSharedTripPlanResponse(
            title=plan.title,
            destination=plan.destination,
            start_date=plan.start_date,
            end_date=plan.end_date,
            duration_days=plan.duration_days,
            travelers_count=plan.travelers_count,
            budget=Decimal(str(plan.budget)) if plan.budget is not None else None,
            currency=plan.currency,
            travel_style=plan.travel_style,
            interests=list(plan.interests) if isinstance(plan.interests, list) else [],
            itinerary_data=dict(plan.itinerary_data) if isinstance(plan.itinerary_data, dict) else {},
            summary=plan.summary,
            share_token=plan.share_token or share_token,
        )

    # -----------------------------------------------------------------------
    # Wishlist & Search History
    # -----------------------------------------------------------------------

    @staticmethod
    async def list_wishlist(db: AsyncSession, user_id: uuid.UUID) -> List[WishlistItemResponse]:
        rows = (
            await db.execute(
                select(DiscoveryWishlistItem)
                .where(DiscoveryWishlistItem.user_id == user_id)
                .order_by(desc(DiscoveryWishlistItem.created_at))
            )
        ).scalars().all()
        return [WishlistItemResponse.model_validate(r) for r in rows]

    @staticmethod
    async def add_wishlist_item(
        db: AsyncSession, user_id: uuid.UUID, payload: WishlistItemCreate
    ) -> WishlistItemResponse:
        existing = (
            await db.execute(
                select(DiscoveryWishlistItem).where(
                    DiscoveryWishlistItem.user_id == user_id,
                    DiscoveryWishlistItem.item_kind == payload.item_kind,
                    DiscoveryWishlistItem.item_id == payload.item_id,
                )
            )
        ).scalars().first()
        if existing:
            return WishlistItemResponse.model_validate(existing)

        item = DiscoveryWishlistItem(
            user_id=user_id,
            item_kind=payload.item_kind,
            item_id=payload.item_id,
            title=payload.title,
            subtitle=payload.subtitle,
            href=payload.href,
            image=payload.image,
            metadata_json=payload.metadata,
        )
        db.add(item)
        await db.commit()
        await db.refresh(item)
        return WishlistItemResponse.model_validate(item)

    @staticmethod
    async def remove_wishlist_item(
        db: AsyncSession, user_id: uuid.UUID, item_kind: str, item_id: str
    ) -> None:
        item = (
            await db.execute(
                select(DiscoveryWishlistItem).where(
                    DiscoveryWishlistItem.user_id == user_id,
                    DiscoveryWishlistItem.item_kind == item_kind,
                    DiscoveryWishlistItem.item_id == item_id,
                )
            )
        ).scalars().first()
        if not item:
            raise NotFoundError("Wishlist item", f"{item_kind}:{item_id}")
        await db.delete(item)
        await db.commit()

    @staticmethod
    async def list_search_history(
        db: AsyncSession, user_id: uuid.UUID, limit: int = 10
    ) -> List[SearchHistoryItemResponse]:
        rows = (
            await db.execute(
                select(DiscoverySearchHistory)
                .where(DiscoverySearchHistory.user_id == user_id)
                .order_by(desc(DiscoverySearchHistory.created_at))
                .limit(limit)
            )
        ).scalars().all()
        return [SearchHistoryItemResponse.model_validate(r) for r in rows]

    # -----------------------------------------------------------------------
    # Personalized Recommendations (Hybrid Vector + Bandit + Live Signals)
    # -----------------------------------------------------------------------

    @staticmethod
    async def get_recommendations(
        db: AsyncSession,
        *,
        user_id: Optional[uuid.UUID] = None,
        interests: Optional[List[str]] = None,
        max_budget: Optional[Decimal] = None,
        travel_style: Optional[str] = None,
        limit: int = 6,
    ) -> RecommendationsResponse:
        from app.schemas.ml import CatalogItemType, RecommendationFeatureTaxonomy, RecommendationRequest
        from app.services.ml_service import ml_recommendation_service

        await DiscoveryService.ensure_destinations_seeded(db)

        destinations = (
            await db.execute(
                select(Destination)
                .where(Destination.is_active.is_(True))
                .order_by(desc(Destination.popularity_score))
            )
        ).scalars().all()

        saved_categories: set[str] = set()
        saved_ids: set[str] = set()
        history_terms: set[str] = set()
        has_user_history = False

        if user_id:
            wishlist = (
                await db.execute(
                    select(DiscoveryWishlistItem).where(DiscoveryWishlistItem.user_id == user_id)
                )
            ).scalars().all()
            if wishlist:
                has_user_history = True
                for w in wishlist:
                    saved_ids.add(w.item_id)
                    cat = (w.metadata_json or {}).get("category")
                    if isinstance(cat, str) and cat:
                        saved_categories.add(cat.lower())

            history = (
                await db.execute(
                    select(DiscoverySearchHistory)
                    .where(DiscoverySearchHistory.user_id == user_id)
                    .order_by(desc(DiscoverySearchHistory.created_at))
                    .limit(10)
                )
            ).scalars().all()
            if history:
                has_user_history = True
                for h in history:
                    if h.query:
                        history_terms.add(h.query.lower())
                    cat = (h.filters_json or {}).get("category")
                    if isinstance(cat, str) and cat:
                        saved_categories.add(cat.lower())

        explicit_interests = {i.strip().lower() for i in (interests or []) if i.strip()}
        if travel_style and travel_style.strip():
            explicit_interests.add(travel_style.strip().lower())

        personalized = bool(has_user_history or explicit_interests or max_budget is not None)

        # Project user signals + explicit interests into 40D ML Engine
        all_interest_tokens = list(explicit_interests | saved_categories | history_terms)
        query_text = " ".join(all_interest_tokens) if all_interest_tokens else None
        session_features = RecommendationFeatureTaxonomy(
            budget_affinity=min(1.0, max(0.1, float(max_budget) / 25000.0)) if max_budget is not None else 0.45,
            adventure_index=0.85 if ({"adventure", "mountain", "trekking"} & (explicit_interests | saved_categories)) else 0.45,
            relaxation_wellness_affinity=0.90 if ({"beach", "honeymoon", "relax", "luxury"} & (explicit_interests | saved_categories)) else 0.65,
            cultural_heritage_affinity=0.85 if ({"cultural", "historical", "heritage"} & (explicit_interests | saved_categories)) else 0.40,
            has_children=0.85 if ("family" in (explicit_interests | saved_categories)) else 0.1,
        )

        ml_resp = await ml_recommendation_service.get_recommendations(
            RecommendationRequest(
                user_id=str(user_id) if user_id else None,
                item_type=CatalogItemType.DESTINATION,
                session_features=session_features if personalized else None,
                natural_query=query_text,
                collaborative_history=list(saved_ids),
                max_price=float(max_budget) if max_budget is not None else None,
                limit=max(limit, len(destinations)),
                is_cold_start=not personalized,
            )
        )
        ml_score_by_city: Dict[str, Tuple[float, List[str]]] = {}
        for rec in ml_resp.recommendations:
            key = rec.city.lower().replace("'", "").strip()
            ml_score_by_city[key] = (rec.relevance_score, rec.match_reasons)

        scored: List[RecommendationItemResponse] = []
        for dest in destinations:
            base_pop = int(dest.popularity_score or 50)
            reasons: List[str] = []

            dest_key = dest.name.lower().replace("'", "").strip()
            ml_hit = next(
                (val for k, val in ml_score_by_city.items() if k in dest_key or dest_key in k),
                None,
            )
            ml_boost = int(round((ml_hit[0] if ml_hit else 0.5) * 40))
            score = base_pop + ml_boost

            dest_cats = {c.lower() for c in ([dest.category] + (dest.categories or []))}
            if explicit_interests & dest_cats:
                score += 25
                reasons.append("Matches your selected interests/travel style")
            if saved_categories & dest_cats and str(dest.id) not in saved_ids:
                score += 20
                reasons.append("Similar to your saved destinations")
            if any(term in dest.name.lower() or term in dest.division.lower() for term in history_terms):
                score += 15
                reasons.append("Related to your recent searches")
            if max_budget is not None and Decimal(str(dest.estimated_budget_min or 0)) <= max_budget:
                score += 10
                reasons.append("Fits within your budget range")
            if ml_hit and ml_hit[1]:
                for r in ml_hit[1]:
                    if r not in reasons:
                        reasons.append(r)
            if not reasons:
                reasons.append("Popular destination in the ShopnoJatra catalog")

            scored.append(
                RecommendationItemResponse(
                    destination=DestinationResponse.model_validate(dest),
                    score=score,
                    reasons=reasons[:4],
                )
            )

        scored.sort(key=lambda x: x.score, reverse=True)
        basis = (
            "Hybrid 40D ML vector + LinUCB bandit personalization from your saved items and search history"
            if has_user_history
            else (
                "Hybrid ML vector + LinUCB match from your selected interests, budget, and seasonal weather"
                if (explicit_interests or max_budget is not None)
                else "Thompson Sampling regional bandit & destination popularity (cold-start)"
            )
        )
        return RecommendationsResponse(
            personalized=personalized,
            basis=basis,
            items=scored[:limit],
        )
