"""
API Version 1 Router Aggregation.
Combines all domain endpoint modules under /api/v1.
"""

from fastapi import APIRouter

from app.api.v1.endpoints.admin_payouts import router as admin_payouts_router
from app.api.v1.endpoints.admin_portal import router as admin_portal_router
from app.api.v1.endpoints.agency_earnings import router as agency_earnings_router
from app.api.v1.endpoints.agency_portal import router as agency_portal_router
from app.api.v1.endpoints.ai import router as ai_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.otp import router as otp_router
from app.api.v1.endpoints.bookings import router as bookings_router
from app.api.v1.endpoints.flights import router as flights_router
from app.api.v1.endpoints.flight_gds import router as flight_gds_router
from app.api.v1.endpoints.transit import router as transit_router
from app.api.v1.endpoints.forecast import router as forecast_router
from app.api.v1.endpoints.group_trips import router as group_trips_router
from app.api.v1.endpoints.hotel_pms import router as hotel_pms_router
from app.api.v1.endpoints.channel_manager import router as channel_manager_router
from app.api.v1.endpoints.discovery import router as discovery_router
from app.api.v1.endpoints.hotels import router as hotels_router
from app.api.v1.endpoints.itineraries import router as itineraries_router
from app.api.v1.endpoints.kyc import router as kyc_router
from app.api.v1.endpoints.local_commerce import router as local_commerce_router
from app.api.v1.endpoints.marketplace import router as marketplace_router
from app.api.v1.endpoints.ml import router as ml_router
from app.api.v1.endpoints.monitoring import router as monitoring_router
from app.api.v1.endpoints.notifications import router as notifications_router
from app.api.v1.endpoints.payments import router as payments_router
from app.api.v1.endpoints.personalization import router as personalization_router
from app.api.v1.endpoints.price_alerts import router as price_alerts_router
from app.api.v1.endpoints.pricing import router as pricing_router
from app.api.v1.endpoints.rides import router as rides_router
from app.api.v1.endpoints.storage import router as storage_router
from app.api.v1.endpoints.subscriptions import router as subscriptions_router
from app.api.v1.endpoints.subscription_lifecycle import router as subscription_lifecycle_router
from app.api.v1.endpoints.tickets import router as tickets_router
from app.api.v1.endpoints.tourism_images import router as tourism_images_router
from app.api.v1.endpoints.travel_intelligence import router as travel_intelligence_router

api_v1_router = APIRouter()

api_v1_router.include_router(auth_router)
api_v1_router.include_router(otp_router)
api_v1_router.include_router(flights_router)
api_v1_router.include_router(flight_gds_router)
api_v1_router.include_router(transit_router)
api_v1_router.include_router(hotels_router)
api_v1_router.include_router(bookings_router)
api_v1_router.include_router(payments_router)
api_v1_router.include_router(storage_router)
api_v1_router.include_router(ai_router)
api_v1_router.include_router(pricing_router)
api_v1_router.include_router(forecast_router)
api_v1_router.include_router(ml_router)
api_v1_router.include_router(monitoring_router)
api_v1_router.include_router(price_alerts_router)
api_v1_router.include_router(admin_payouts_router)
api_v1_router.include_router(admin_portal_router)
api_v1_router.include_router(agency_earnings_router)
api_v1_router.include_router(agency_portal_router)
api_v1_router.include_router(kyc_router)
api_v1_router.include_router(marketplace_router)
api_v1_router.include_router(tickets_router)
api_v1_router.include_router(itineraries_router)
api_v1_router.include_router(travel_intelligence_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(personalization_router)
api_v1_router.include_router(rides_router)
api_v1_router.include_router(hotel_pms_router)
api_v1_router.include_router(channel_manager_router)
api_v1_router.include_router(local_commerce_router)
api_v1_router.include_router(subscriptions_router)
api_v1_router.include_router(subscription_lifecycle_router)
api_v1_router.include_router(group_trips_router)
api_v1_router.include_router(discovery_router)
api_v1_router.include_router(tourism_images_router)
