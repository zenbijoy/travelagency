"""
API Version 1 Router Aggregation.
Combines all domain endpoint modules under /api/v1.
"""

from fastapi import APIRouter

from app.api.v1.endpoints.admin_agency_analytics import router as admin_agency_analytics_router
from app.api.v1.endpoints.admin_analytics import router as admin_analytics_router
from app.api.v1.endpoints.admin_corporate_groups import router as admin_corporate_groups_router
from app.api.v1.endpoints.admin_backups import router as admin_backups_router
from app.api.v1.endpoints.admin_bookings import router as admin_bookings_router
from app.api.v1.endpoints.admin_cms import router as admin_cms_router
from app.api.v1.endpoints.admin_commissions import router as admin_commissions_router
from app.api.v1.endpoints.admin_coupons import router as admin_coupons_router
from app.api.v1.endpoints.admin_fraud import router as admin_fraud_router
from app.api.v1.endpoints.admin_guides import router as admin_guides_router
from app.api.v1.endpoints.admin_flights import router as admin_flights_router
from app.api.v1.endpoints.admin_hotels import router as admin_hotels_router
from app.api.v1.endpoints.admin_payouts import router as admin_payouts_router
from app.api.v1.endpoints.admin_portal import router as admin_portal_router
from app.api.v1.endpoints.admin_reviews import router as admin_reviews_router
from app.api.v1.endpoints.admin_settings import router as admin_settings_router
from app.api.v1.endpoints.admin_support import router as admin_support_router
from app.api.v1.endpoints.admin_tours import router as admin_tours_router
from app.api.v1.endpoints.admin_users import router as admin_users_router
from app.api.v1.endpoints.admin_vehicles import (
    drivers_router as admin_drivers_router,
    router as admin_vehicles_router,
)
from app.api.v1.endpoints.agency_earnings import router as agency_earnings_router
from app.api.v1.endpoints.agency_portal import router as agency_portal_router
from app.api.v1.endpoints.ai import router as ai_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.bookings import router as bookings_router
from app.api.v1.endpoints.channel_manager import router as channel_manager_router
from app.api.v1.endpoints.discovery import router as discovery_router
from app.api.v1.endpoints.flight_gds import router as flight_gds_router
from app.api.v1.endpoints.flights import router as flights_router
from app.api.v1.endpoints.forecast import router as forecast_router
from app.api.v1.endpoints.group_trips import router as group_trips_router
from app.api.v1.endpoints.hotel_pms import router as hotel_pms_router
from app.api.v1.endpoints.hotels import router as hotels_router
from app.api.v1.endpoints.itineraries import router as itineraries_router
from app.api.v1.endpoints.kyc import router as kyc_router
from app.api.v1.endpoints.local_commerce import router as local_commerce_router
from app.api.v1.endpoints.marketplace import router as marketplace_router
from app.api.v1.endpoints.ml import router as ml_router
from app.api.v1.endpoints.monitoring import router as monitoring_router
from app.api.v1.endpoints.notifications import router as notifications_router
from app.api.v1.endpoints.otp import router as otp_router
from app.api.v1.endpoints.payments import router as payments_router
from app.api.v1.endpoints.personalization import router as personalization_router
from app.api.v1.endpoints.price_alerts import router as price_alerts_router
from app.api.v1.endpoints.pricing import router as pricing_router
from app.api.v1.endpoints.rides import router as rides_router
from app.api.v1.endpoints.storage import router as storage_router
from app.api.v1.endpoints.subscription_lifecycle import router as subscription_lifecycle_router
from app.api.v1.endpoints.subscriptions import router as subscriptions_router
from app.api.v1.endpoints.tickets import router as tickets_router
from app.api.v1.endpoints.tourism_images import router as tourism_images_router
from app.api.v1.endpoints.transit import router as transit_router
from app.api.v1.endpoints.travel_intelligence import router as travel_intelligence_router
from app.api.v1.endpoints.virtual_tours import router as virtual_tours_router
from app.api.v1.endpoints.public_reviews import router as public_reviews_router
from app.api.v1.endpoints.emergency import router as emergency_router
from app.api.v1.endpoints.voice_assistant import router as voice_assistant_router
from app.api.v1.endpoints.accessibility import router as accessibility_router
from app.api.v1.endpoints.bundles import router as bundles_router
from app.api.v1.endpoints.flash_sales import router as flash_sales_router
from app.api.v1.endpoints.demand_forecast import router as demand_forecast_router
from app.api.v1.endpoints.fraud_detection import router as fraud_detection_router
from app.api.v1.endpoints.support_center import router as support_center_router
from app.api.v1.endpoints.payment_gateways import router as payment_gateways_router
from app.api.v1.endpoints.localization import router as localization_router
from app.api.v1.endpoints.local_experiences import router as local_experiences_router
from app.api.v1.endpoints.waitlist import router as waitlist_router

from app.api.v1.endpoints.document_wallet import router as document_wallet_router
from app.api.v1.endpoints.live_trip_tracking import router as live_trip_tracking_router
from app.api.v1.endpoints.multi_city import router as multi_city_router
from app.api.v1.endpoints.offline_sync import router as offline_sync_router
from app.api.v1.endpoints.packing_lists import router as packing_lists_router
from app.api.v1.endpoints.price_watch import router as price_watch_router
from app.api.v1.endpoints.trip_expenses import router as trip_expenses_router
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
api_v1_router.include_router(admin_coupons_router)
api_v1_router.include_router(admin_portal_router)
api_v1_router.include_router(admin_backups_router)
api_v1_router.include_router(admin_bookings_router)
api_v1_router.include_router(admin_cms_router)
api_v1_router.include_router(admin_commissions_router)
api_v1_router.include_router(admin_settings_router)
api_v1_router.include_router(admin_hotels_router)
api_v1_router.include_router(admin_tours_router)
api_v1_router.include_router(admin_users_router)
api_v1_router.include_router(admin_vehicles_router)
api_v1_router.include_router(admin_drivers_router)
api_v1_router.include_router(admin_reviews_router)
api_v1_router.include_router(admin_support_router)
api_v1_router.include_router(admin_fraud_router)
api_v1_router.include_router(admin_guides_router)
api_v1_router.include_router(admin_flights_router)
api_v1_router.include_router(admin_analytics_router)
api_v1_router.include_router(admin_agency_analytics_router)
api_v1_router.include_router(admin_corporate_groups_router)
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
# Phase 1b: customer experience (features 8-12) + growth & commerce (13, 14, 17, 18, 20, 28, 36, 42, 45)
api_v1_router.include_router(virtual_tours_router)
api_v1_router.include_router(public_reviews_router)
api_v1_router.include_router(emergency_router)
api_v1_router.include_router(voice_assistant_router)
api_v1_router.include_router(accessibility_router)
api_v1_router.include_router(bundles_router)
api_v1_router.include_router(flash_sales_router)
api_v1_router.include_router(demand_forecast_router)
api_v1_router.include_router(fraud_detection_router)
api_v1_router.include_router(support_center_router)
api_v1_router.include_router(payment_gateways_router)
api_v1_router.include_router(localization_router)
api_v1_router.include_router(local_experiences_router)
api_v1_router.include_router(waitlist_router)
api_v1_router.include_router(price_watch_router)
api_v1_router.include_router(multi_city_router)
api_v1_router.include_router(live_trip_tracking_router)
api_v1_router.include_router(offline_sync_router)
api_v1_router.include_router(document_wallet_router)
api_v1_router.include_router(trip_expenses_router)
api_v1_router.include_router(packing_lists_router)
