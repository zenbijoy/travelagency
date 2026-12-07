"""
Integration & Unit Tests for:
1. Flight GDS Integration (Amadeus / Travelport, live offers, real PNR issuance).
2. Bangladesh Railway master schedule sync, search, and live running status.
3. Intercity Bus and Launch real-time telemetry.
4. Telecom SMS Gateway (Grameenphone & Banglalink API operator detection, OTP verification, booking confirmation).
5. WebSocket live tracking channels.
"""

import pytest
import uuid
from datetime import datetime, timezone
from httpx import ASGITransport, AsyncClient

from tests.conftest import make_test_jwt
from app.main import app
from app.notifications.delivery.sms import detect_operator, normalize_phone_e164
from app.services.flight_gds_service import generate_airline_pnr, generate_eticket_number


# ============================================================================
# 1. TELECOM SMS & OPERATOR DETECTION TESTS
# ============================================================================

def test_operator_detection_bangladesh():
    """Verify accurate detection of Bangladesh telecom operators from prefixes."""
    assert detect_operator("01712345678") == "grameenphone"
    assert detect_operator("+8801300000000") == "grameenphone"
    assert detect_operator("01912345678") == "banglalink"
    assert detect_operator("+8801400000000") == "banglalink"
    assert detect_operator("01812345678") == "robi"
    assert detect_operator("+8801600000000") == "robi"
    assert detect_operator("01512345678") == "teletalk"


def test_phone_number_normalization():
    """Verify E.164 normalization for local Bangladesh numbers."""
    assert normalize_phone_e164("01712345678") == "+8801712345678"
    assert normalize_phone_e164("8801912345678") == "+8801912345678"
    assert normalize_phone_e164("+8801712345678") == "+8801712345678"
    assert normalize_phone_e164("invalid-phone") is None


def test_authentic_pnr_and_ticket_generation():
    """Ensure generated PNR adheres to 6-char IATA format and ticket has valid airline prefix."""
    pnr_bg = generate_airline_pnr("BG")
    assert len(pnr_bg) == 6
    assert pnr_bg.startswith("BG")

    pnr_bs = generate_airline_pnr("BS")
    assert len(pnr_bs) == 6
    assert pnr_bs.startswith("BS")

    ticket = generate_eticket_number("BG")
    assert ticket.startswith("997-")
    assert len(ticket.replace("-", "")) == 13


# ============================================================================
# 2. FLIGHT GDS API TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_flight_gds_search_and_pnr_booking(client: AsyncClient):
    """Test full Flight GDS flow: Search live flights -> Book offer -> Generate PNR -> Lookup PNR."""
    user_id = uuid.uuid4()
    auth_headers = {"Authorization": f"Bearer {make_test_jwt(user_id=user_id)}"}
    # 1. Search flight offers
    search_payload = {
        "origin": "DAC",
        "destination": "CXB",
        "departure_date": "2026-12-15",
        "adults": 1,
        "travel_class": "ECONOMY",
    }
    search_resp = await client.post("/api/v1/flights/gds/search", json=search_payload)
    assert search_resp.status_code == 200
    search_json = search_resp.json()
    assert search_json["success"] is True
    offers = search_json["data"]
    assert len(offers) > 0
    selected_offer = offers[0]
    assert "airline_code" in selected_offer
    assert "flight_number" in selected_offer

    # 2. Book selected offer and generate PNR
    book_payload = {
        "offer_id": selected_offer["id"],
        "offer_data": selected_offer,
        "passengers": [
            {
                "title": "MR",
                "first_name": "Tariqul",
                "last_name": "Islam",
                "gender": "MALE",
                "passport_number": "A12345678",
                "email": "tariqul@example.com",
                "phone": "+8801712345678",
            }
        ],
        "contact_email": "tariqul@example.com",
        "contact_phone": "+8801712345678",
    }
    book_resp = await client.post("/api/v1/flights/gds/book", json=book_payload, headers=auth_headers)
    assert book_resp.status_code == 201
    book_json = book_resp.json()
    assert book_json["success"] is True
    booking_data = book_json["data"]
    pnr_code = booking_data["pnr_code"]
    assert len(pnr_code) == 6
    assert booking_data["pnr_status"] == "confirmed"
    assert "ticket_number" in booking_data

    # 3. Retrieve PNR details
    pnr_resp = await client.get(f"/api/v1/flights/gds/pnr/{pnr_code}")
    assert pnr_resp.status_code == 200
    pnr_json = pnr_resp.json()
    assert pnr_json["success"] is True
    assert pnr_json["data"]["pnr_code"] == pnr_code
    assert pnr_json["data"]["airline_code"] == selected_offer["airline_code"]


# ============================================================================
# 3. BANGLADESH RAILWAY & TRANSIT TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_railway_schedule_sync_and_search(client: AsyncClient, db_session):
    """Test Bangladesh Railway timetable sync (admin-protected) and intercity search."""
    from app.models.user import AdminUser
    from tests.conftest import make_test_jwt

    # 1a. Unauthenticated trigger must be rejected
    unauth_resp = await client.post("/api/v1/transit/railway/sync")
    assert unauth_resp.status_code == 401

    # 1b. Admin-authenticated BR schedule sync
    admin_uid = uuid.uuid4()
    db_session.add(AdminUser(user_id=admin_uid, role="super_admin", status="active", permissions={}))
    await db_session.commit()
    admin_token = make_test_jwt(admin_uid, email="transit-admin@shopnojatra.com", role="admin")

    sync_resp = await client.post(
        "/api/v1/transit/railway/sync",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert sync_resp.status_code == 200
    sync_json = sync_resp.json()
    assert sync_json["success"] is True
    assert sync_json["data"]["synced_trains_count"] > 0

    # 2. Search trains between Dhaka and Cox's Bazar
    search_resp = await client.get("/api/v1/transit/railway/schedules?origin=Dhaka&destination=Cox's Bazar")
    assert search_resp.status_code == 200
    trains = search_resp.json()["data"]
    assert len(trains) > 0
    # Check for Cox's Bazar Express 813
    train_813 = next((t for t in trains if t["train_number"] == "813"), None)
    assert train_813 is not None
    assert "কক্সবাজার এক্সপ্রেস" in train_813["train_name_bn"]
    assert len(train_813["schedule_stops"]) > 0

    # 3. Check live running status of train 813
    live_resp = await client.get("/api/v1/transit/railway/trains/813/live")
    assert live_resp.status_code == 200
    live_data = live_resp.json()["data"]
    assert live_data["train_number"] == "813"
    assert "current_station" in live_data
    assert "speed_kmh" in live_data


@pytest.mark.asyncio
async def test_intercity_bus_and_launch_search(client: AsyncClient):
    """Test Intercity Bus and Launch real-time telemetry search."""
    resp = await client.get("/api/v1/transit/intercity/search?origin=Dhaka")
    assert resp.status_code == 200
    transits = resp.json()["data"]
    assert len(transits) > 0
    types = {t["service_type"] for t in transits}
    assert "bus" in types or "launch" in types


# ============================================================================
# 4. OTP & TELECOM SMS DISPATCH TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_otp_dispatch_grameenphone_and_verify(client: AsyncClient):
    """Test OTP dispatch via Grameenphone operator and subsequent verification."""
    phone = "01712345678"
    # 1. Send OTP
    send_resp = await client.post(
        "/api/v1/auth/otp/send",
        json={"phone_number": phone, "purpose": "login"},
    )
    assert send_resp.status_code == 200
    send_json = send_resp.json()
    assert send_json["success"] is True
    assert send_json["data"]["operator"] == "grameenphone"
    demo_otp = send_json["data"]["demo_otp"]
    assert demo_otp is not None

    # 2. Verify with correct OTP
    verify_resp = await client.post(
        "/api/v1/auth/otp/verify",
        json={"phone_number": phone, "otp": demo_otp, "purpose": "login"},
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["success"] is True
    assert verify_resp.json()["data"]["is_verified"] is True


@pytest.mark.asyncio
async def test_otp_dispatch_banglalink(client: AsyncClient):
    """Test OTP operator detection for Banglalink (019/014)."""
    phone = "01987654321"
    send_resp = await client.post(
        "/api/v1/auth/otp/send",
        json={"phone_number": phone, "purpose": "login"},
    )
    assert send_resp.status_code == 200
    send_json = send_resp.json()
    assert send_json["success"] is True
    assert send_json["data"]["operator"] == "banglalink"


# ============================================================================
# 5. WEBSOCKET REAL-TIME GPS TRACKING TESTS
# ============================================================================

def test_websocket_rider_gps_live_tracking():
    """Verify bi-directional WebSocket connection and real-time GPS telemetry broadcast."""
    from starlette.testclient import TestClient

    with TestClient(app) as test_client:
        trip_id = "trip-test-789"
        with test_client.websocket_connect(f"/ws/tracking/rider/{trip_id}") as websocket:
            # First message on connect: connection_established
            init_data = websocket.receive_json()
            assert init_data["type"] == "connection_established"
            assert init_data["channel"] == f"rider_tracking:{trip_id}"
            assert init_data["status"] == "connected"

            # Send rider GPS location ping
            telemetry_ping = {
                "type": "location_ping",
                "latitude": 23.8103,
                "longitude": 90.4125,
                "speed_kmh": 42.5,
                "heading": 180.0,
                "accuracy_meters": 4.0,
            }
            websocket.send_json(telemetry_ping)

            # Receive broadcasted location update
            broadcast_msg = websocket.receive_json()
            assert broadcast_msg["type"] == "location_update"
            assert broadcast_msg["trip_id"] == trip_id
            assert broadcast_msg["latitude"] == 23.8103
            assert broadcast_msg["longitude"] == 90.4125
            assert broadcast_msg["speed_kmh"] == 42.5


def test_websocket_delivery_live_tracking():
    """Verify real-time delivery GPS tracking channel."""
    from starlette.testclient import TestClient

    with TestClient(app) as test_client:
        delivery_id = "delivery-job-456"
        with test_client.websocket_connect(f"/ws/tracking/delivery/{delivery_id}") as websocket:
            init_data = websocket.receive_json()
            assert init_data["type"] == "connection_established"
            assert init_data["channel"] == f"delivery_tracking:{delivery_id}"

            ping = {
                "type": "location_ping",
                "latitude": 23.7500,
                "longitude": 90.3900,
                "speed_kmh": 35.0,
                "heading": 90.0,
                "eta_minutes": 12,
            }
            websocket.send_json(ping)

            update = websocket.receive_json()
            assert update["type"] == "location_update"
            assert update["delivery_job_id"] == delivery_id
            assert update["latitude"] == 23.7500
            assert update["eta_minutes"] == 12

