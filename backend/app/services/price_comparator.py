"""
Price Comparison Across GDS Adapters (Amadeus, Travelport, Sabre, Duffel).
Ranks offers from multiple GDS providers and returns the lowest-fare option with savings metrics.
"""

from dataclasses import dataclass
from datetime import date
from enum import Enum
import logging
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.flight_gds import FlightGdsOffer, FlightGdsSearchRequest

logger = logging.getLogger(__name__)


class GdsProvider(str, Enum):
    """GDS Provider priority enum."""

    AMADEUS = "amadeus"
    TRAVELPORT = "travelport"
    SABRE = "sabre"
    DUFFEL = "duffel"


class PriceComparisonResult(BaseModel):
    """Result of price comparison across adapters."""

    model_config = ConfigDict(from_attributes=True)

    best_offer: Optional[FlightGdsOffer] = None
    rank: List[Tuple[GdsProvider, float]] = Field(default_factory=list)
    price_difference: float = 0.0
    savings_vs_average: float = 0.0
    metadata: Dict[str, Any] = Field(default_factory=dict)


@dataclass
class AdapterConfig:
    """Configuration for a GDS adapter."""

    name: str
    priority: int
    enabled: bool = True
    rate_limit_rps: float = 1.0
    retry_attempts: int = 3
    retry_backoff_factor: float = 2.0


ADAPTER_CONFIGS: Dict[GdsProvider, AdapterConfig] = {
    GdsProvider.AMADEUS: AdapterConfig(name="Amadeus", priority=1, rate_limit_rps=2.0),
    GdsProvider.TRAVELPORT: AdapterConfig(name="Travelport", priority=2, rate_limit_rps=1.0),
    GdsProvider.SABRE: AdapterConfig(name="Sabre", priority=3, rate_limit_rps=0.5),
    GdsProvider.DUFFEL: AdapterConfig(name="Duffel", priority=4, rate_limit_rps=0.5),
}


async def compare_prices_across_adapters(
    origin: str,
    destination: str,
    departure_date: date,
    return_date: Optional[date] = None,
    travelers: Optional[Dict[str, int]] = None,
    cabin_class: str = "ECONOMY",
    db: Optional[AsyncSession] = None,
) -> PriceComparisonResult:
    """
    Search flights across enabled GDS adapters and return the lowest-priced option
    together with ranking and savings comparison metrics.
    """
    from app.services.flight_gds_service import FlightGdsService

    pax = travelers or {}
    service = FlightGdsService(db=db)
    req = FlightGdsSearchRequest(
        origin=origin,
        destination=destination,
        departure_date=departure_date,
        return_date=return_date,
        adults=pax.get("adults", 1),
        children=pax.get("children", 0),
        infants=pax.get("infants", 0),
        travel_class=cabin_class,
    )

    all_results: List[Tuple[GdsProvider, List[FlightGdsOffer]]] = []
    for provider in sorted(GdsProvider, key=lambda p: ADAPTER_CONFIGS[p].priority):
        config = ADAPTER_CONFIGS[provider]
        if not config.enabled:
            continue
        try:
            offers = await service.search_flights_with_provider(req, provider, db=db)
            if offers:
                all_results.append((provider, offers))
        except Exception as exc:
            logger.warning(f"GDS {provider.value} search failed: {exc}")

    priced_offers: List[Tuple[GdsProvider, float, FlightGdsOffer]] = []
    for provider, offers in all_results:
        for offer in offers:
            priced_offers.append((provider, float(offer.total_fare_bdt), offer))

    if not priced_offers:
        return PriceComparisonResult(
            best_offer=None,
            rank=[],
            price_difference=0.0,
            savings_vs_average=0.0,
            metadata={"source": "no_results"},
        )

    priced_offers.sort(key=lambda x: x[1])
    best_provider, best_price, best_offer = priced_offers[0]
    second_price = priced_offers[1][1] if len(priced_offers) > 1 else best_price
    avg_price = sum(p for _, p, _ in priced_offers) / len(priced_offers)

    return PriceComparisonResult(
        best_offer=best_offer,
        rank=[(provider, price) for provider, price, _ in priced_offers],
        price_difference=round(second_price - best_price, 2),
        savings_vs_average=round(avg_price - best_price, 2),
        metadata={
            "best_provider": best_provider.value,
            "total_adapters_searched": len(all_results),
            "offers_per_adapter": [len(o) for _, o in all_results],
            "price_range": {
                "min": round(priced_offers[0][1], 2),
                "max": round(priced_offers[-1][1], 2),
            },
        },
    )
