"""
WebSocket Endpoints for Real-Time Booking Updates, Live Seat Tracking,
and Real-Time Rider & Delivery GPS Live Tracking with Redis Backplane.
"""

import json
import logging
from datetime import datetime, timezone
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
import orjson

from app.websockets.connection_manager import ws_manager

ws_router = APIRouter(prefix="/ws", tags=["Real-Time WebSockets"])
logger = logging.getLogger(__name__)

# Bangladesh bounding box
BD_MIN_LAT, BD_MAX_LAT = 20.5, 26.7
BD_MIN_LNG, BD_MAX_LNG = 88.0, 92.7


def _is_valid_bd_coord(lat: float, lng: float) -> bool:
    return BD_MIN_LAT <= lat <= BD_MAX_LAT and BD_MIN_LNG <= lng <= BD_MAX_LNG


@ws_router.websocket("/bookings/{booking_id}")
async def booking_live_updates(websocket: WebSocket, booking_id: str):
    """
    Real-time push channel for booking updates and payment confirmations.
    Clients receive instant confirmation pushes when payment webhooks arrive.
    """
    channel = f"booking:{booking_id}"
    await ws_manager.connect(websocket, channel)
    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket, channel)



@ws_router.websocket("/flights/{flight_id}/seats")
async def flight_seat_live_tracker(websocket: WebSocket, flight_id: str):
    """
    Real-time seat reservation broadcast.
    Informs mobile users immediately when another passenger selects or reserves a seat.
    """
    channel = f"flight:{flight_id}:seats"
    await ws_manager.connect(websocket, channel)
    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket, channel)



@ws_router.websocket("/tracking/rider/{trip_id}")
async def rider_trip_live_tracking(websocket: WebSocket, trip_id: str):
    """
    Real-Time WebSocket GPS Live Tracking for Rider Trips.
    Both Rider (transmitting GPS pings) and Passenger/Admin (subscribing to live location)
    communicate over this bi-directional channel with Redis Pub/Sub multi-node scaling.
    """
    channel = f"rider_tracking:{trip_id}"
    await ws_manager.connect(websocket, channel)

    # Immediately push subscription confirmation
    init_msg = {
        "type": "connection_established",
        "channel": channel,
        "trip_id": trip_id,
        "status": "connected",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    await websocket.send_text(orjson.dumps(init_msg).decode("utf-8"))

    try:
        while True:
            message_text = await websocket.receive_text()
            if message_text == "ping":
                await websocket.send_text("pong")
                continue

            try:
                payload = json.loads(message_text)
            except Exception:
                continue

            msg_type = payload.get("type", "location_ping")

            if msg_type in ("location_ping", "telemetry"):
                lat = float(payload.get("latitude", 0.0))
                lng = float(payload.get("longitude", 0.0))
                speed = float(payload.get("speed_kmh", 0.0))
                heading = float(payload.get("heading", 0.0))
                accuracy = float(payload.get("accuracy_meters", 5.0))

                # Sanity validate coordinates in Bangladesh boundary
                if _is_valid_bd_coord(lat, lng):
                    broadcast_payload = {
                        "type": "location_update",
                        "trip_id": trip_id,
                        "latitude": lat,
                        "longitude": lng,
                        "speed_kmh": speed,
                        "heading": heading,
                        "accuracy_meters": accuracy,
                        "recorded_at": payload.get("recorded_at", datetime.now(timezone.utc).isoformat()),
                        "server_time": datetime.now(timezone.utc).isoformat(),
                    }
                    # Broadcast across all nodes in the cluster
                    await ws_manager.broadcast_to_channel(channel, broadcast_payload)
            elif msg_type == "rider_status":
                status_payload = {
                    "type": "status_update",
                    "trip_id": trip_id,
                    "status": payload.get("status", "en_route"),
                    "server_time": datetime.now(timezone.utc).isoformat(),
                }
                await ws_manager.broadcast_to_channel(channel, status_payload)
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket, channel)



@ws_router.websocket("/tracking/delivery/{delivery_job_id}")
async def delivery_job_live_tracking(websocket: WebSocket, delivery_job_id: str):
    """
    Real-Time WebSocket GPS Live Tracking for Courier / Parcel Delivery.
    Enables customers and dispatchers to watch delivery riders moving in real-time.
    """
    channel = f"delivery_tracking:{delivery_job_id}"
    await ws_manager.connect(websocket, channel)

    init_msg = {
        "type": "connection_established",
        "channel": channel,
        "delivery_job_id": delivery_job_id,
        "status": "connected",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    await websocket.send_text(orjson.dumps(init_msg).decode("utf-8"))

    try:
        while True:
            message_text = await websocket.receive_text()
            if message_text == "ping":
                await websocket.send_text("pong")
                continue

            try:
                payload = json.loads(message_text)
            except Exception:
                continue

            msg_type = payload.get("type", "location_ping")

            if msg_type in ("location_ping", "telemetry"):
                lat = float(payload.get("latitude", 0.0))
                lng = float(payload.get("longitude", 0.0))
                speed = float(payload.get("speed_kmh", 0.0))
                heading = float(payload.get("heading", 0.0))

                if _is_valid_bd_coord(lat, lng):
                    broadcast_payload = {
                        "type": "location_update",
                        "delivery_job_id": delivery_job_id,
                        "latitude": lat,
                        "longitude": lng,
                        "speed_kmh": speed,
                        "heading": heading,
                        "eta_minutes": payload.get("eta_minutes", 15),
                        "server_time": datetime.now(timezone.utc).isoformat(),
                    }
                    await ws_manager.broadcast_to_channel(channel, broadcast_payload)
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket, channel)


@ws_router.websocket("/support/{ticket_id}")
async def support_ticket_live_chat(websocket: WebSocket, ticket_id: str):
    """
    Real-Time Live Chat Workspace WebSocket for Support Tickets (/ws/support/{ticket_id}).
    Validates optional/bearer Supabase JWT if supplied, subscribes to `support_ticket:{ticket_id}`,
    and broadcasts chat messages, typing indicators, and ticket updates across nodes.
    """
    import uuid as uuid_lib
    from app.core.database import AsyncSessionLocal
    from app.core.security import decode_supabase_jwt
    from app.models.support import SupportTicket, TicketMessage

    token = websocket.query_params.get("token")
    if not token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()

    sender_user_id = None
    if token:
        try:
            payload = await decode_supabase_jwt(token)
            sender_user_id = uuid_lib.UUID(str(payload.get("sub")))
        except Exception:
            await websocket.close(code=4401)
            return

    channel = f"support_ticket:{ticket_id}"
    await ws_manager.connect(websocket, channel)
    await websocket.send_text(
        orjson.dumps(
            {
                "type": "connection_established",
                "channel": channel,
                "ticket_id": ticket_id,
                "status": "connected",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ).decode("utf-8")
    )

    try:
        while True:
            message_text = await websocket.receive_text()
            if message_text == "ping":
                await websocket.send_text("pong")
                continue

            try:
                payload = json.loads(message_text)
            except Exception:
                continue

            msg_type = payload.get("type", "chat_message")
            if msg_type == "typing":
                await ws_manager.broadcast_to_channel(
                    channel,
                    {
                        "type": "typing",
                        "ticket_id": ticket_id,
                        "sender_name": payload.get("sender_name", "Agent"),
                        "is_typing": bool(payload.get("is_typing", True)),
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                )
            elif msg_type in ("chat_message", "reply", "internal_note"):
                body_text = str(payload.get("message") or "").strip()
                if not body_text:
                    continue
                is_internal = msg_type == "internal_note" or bool(payload.get("is_internal", False))
                sender_name = str(payload.get("sender_name") or "Support Agent")
                sender_type = str(payload.get("sender_type") or "agent")
                attachments = payload.get("attachments") or []
                saved_data = {
                    "id": str(uuid_lib.uuid4()),
                    "ticket_id": ticket_id,
                    "user_id": str(sender_user_id) if sender_user_id else None,
                    "sender_name": sender_name,
                    "sender_type": sender_type,
                    "message": body_text,
                    "is_internal": is_internal,
                    "attachments": attachments,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
                # Persist message to database if ticket_id is a valid UUID
                try:
                    tid_uuid = uuid_lib.UUID(ticket_id)
                    async with AsyncSessionLocal() as db:
                        from sqlalchemy import select
                        t_row = (
                            await db.execute(select(SupportTicket).where(SupportTicket.id == tid_uuid))
                        ).scalar_one_or_none()
                        if t_row:
                            if sender_type == "agent" and not is_internal and t_row.first_responded_at is None:
                                t_row.first_responded_at = datetime.now(timezone.utc)
                            db_msg = TicketMessage(
                                ticket_id=tid_uuid,
                                user_id=sender_user_id,
                                sender_name=sender_name,
                                sender_type=sender_type,
                                message=body_text,
                                is_internal=is_internal,
                                attachments=attachments,
                            )
                            db.add(db_msg)
                            await db.commit()
                            saved_data["id"] = str(db_msg.id)
                            saved_data["created_at"] = db_msg.created_at.isoformat()
                except Exception as db_exc:
                    logger.debug(f"Support WS persistence skipped: {db_exc}")

                await ws_manager.broadcast_to_channel(
                    channel,
                    {
                        "type": "internal_note" if is_internal else "new_message",
                        "ticket_id": ticket_id,
                        "data": saved_data,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                )
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket, channel)



@ws_router.websocket("/tracking/transit/{transit_id}")
async def intercity_transit_live_tracking(websocket: WebSocket, transit_id: str):
    """
    Real-Time WebSocket Tracking for Intercity Buses, Trains, and Launches.
    Broadcasting live position on highway / waterway routes.
    """
    channel = f"transit_tracking:{transit_id}"
    await ws_manager.connect(websocket, channel)

    init_msg = {
        "type": "connection_established",
        "channel": channel,
        "transit_id": transit_id,
        "status": "connected",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    await websocket.send_text(orjson.dumps(init_msg).decode("utf-8"))

    try:
        while True:
            message_text = await websocket.receive_text()
            if message_text == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket, channel)



@ws_router.websocket("/superadmin/incidents")
async def superadmin_live_incidents(websocket: WebSocket):
    """
    Authenticated Real-Time Incident & Crash Telemetry Stream for SuperAdmins.
    Requires Bearer token via `token` query parameter or `Authorization` header.
    """
    import uuid as uuid_lib
    from app.core.database import AsyncSessionLocal
    from app.core.security import decode_supabase_jwt
    from app.repositories.user_repository import UserRepository

    token = websocket.query_params.get("token")
    if not token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()

    if not token:
        await websocket.close(code=4401)
        return

    try:
        payload = await decode_supabase_jwt(token)
        user_uuid = uuid_lib.UUID(str(payload.get("sub")))
        async with AsyncSessionLocal() as db:
            active_admin = await UserRepository(db).get_active_admin(user_uuid)
            if not active_admin:
                await websocket.close(code=4403)
                return
    except Exception:
        await websocket.close(code=4401)
        return

    channel = "superadmin:incidents"
    await ws_manager.connect(websocket, channel)
    await websocket.send_text(
        orjson.dumps(
            {
                "type": "connection_established",
                "channel": channel,
                "status": "listening_for_incidents",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ).decode("utf-8")
    )
    try:
        while True:
            message_text = await websocket.receive_text()
            if message_text == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket, channel)


@ws_router.websocket("/notifications")
async def user_live_notifications(websocket: WebSocket):
    """
    Authenticated Real-Time User Notification Stream.
    Requires Supabase Bearer JWT via `token` query parameter or `Authorization` header.
    Connects the user to `user:{user_id}` channel so InAppDeliveryAdapter broadcasts
    arrive instantaneously.
    """
    import uuid as uuid_lib
    from app.core.security import decode_supabase_jwt

    token = websocket.query_params.get("token")
    if not token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()

    if not token:
        await websocket.close(code=4401)
        return

    try:
        payload = await decode_supabase_jwt(token)
        user_uuid = uuid_lib.UUID(str(payload.get("sub")))
    except Exception:
        await websocket.close(code=4401)
        return

    channel = f"user:{user_uuid}"
    await ws_manager.connect(websocket, channel)
    await websocket.send_text(
        orjson.dumps(
            {
                "type": "connection_established",
                "channel": channel,
                "user_id": str(user_uuid),
                "status": "listening",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ).decode("utf-8")
    )
    try:
        while True:
            message_text = await websocket.receive_text()
            if message_text == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket, channel)


@ws_router.websocket("/fleet/live")
async def fleet_live_telemetry_stream(websocket: WebSocket):
    """
    Real-Time Spatial-Engine & Fleet Control Center WebSocket Stream.
    Streams live GPS coordinates, speed, heading, geofence alerts, and SOS beacons
    on channel `fleet:live` for Admin Fleet Map dashboards.
    """
    channel = "fleet:live"
    await ws_manager.connect(websocket, channel)
    await websocket.send_text(
        orjson.dumps(
            {
                "type": "connection_established",
                "channel": channel,
                "status": "listening_for_fleet_telemetry",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ).decode("utf-8")
    )
    try:
        while True:
            message_text = await websocket.receive_text()
            if message_text == "ping":
                await websocket.send_text("pong")
                continue
            try:
                payload = json.loads(message_text)
            except Exception:
                continue

            msg_type = payload.get("type", "fleet_ping")
            if msg_type in ("fleet_ping", "location_ping", "telemetry", "sos_alert", "geofence_alert"):
                lat = float(payload.get("latitude", 0.0))
                lng = float(payload.get("longitude", 0.0))
                if lat == 0.0 and lng == 0.0:
                    continue
                broadcast_payload = {
                    "type": msg_type,
                    "vehicle_id": payload.get("vehicle_id"),
                    "plate_number": payload.get("plate_number"),
                    "latitude": lat,
                    "longitude": lng,
                    "speed_kmh": float(payload.get("speed_kmh", 0.0)),
                    "heading": float(payload.get("heading", 0.0)),
                    "geofence_alert": bool(payload.get("geofence_alert", False)),
                    "sos_active": bool(payload.get("sos_active", False)),
                    "geofence_zone": payload.get("geofence_zone"),
                    "server_time": datetime.now(timezone.utc).isoformat(),
                }
                await ws_manager.broadcast_to_channel(channel, broadcast_payload)
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket, channel)


@ws_router.websocket("/support/{ticket_id}")
async def support_ticket_live_chat(websocket: WebSocket, ticket_id: str):
    """
    Real-Time Live Chat Workspace WebSocket for Support Tickets (/ws/support/{ticket_id}).
    Validates optional/bearer Supabase JWT if supplied, subscribes to `support_ticket:{ticket_id}`,
    and broadcasts chat messages, typing indicators, and ticket updates across nodes.
    """
    import uuid as uuid_lib
    from app.core.database import AsyncSessionLocal
    from app.core.security import decode_supabase_jwt
    from app.models.support import SupportTicket, TicketMessage

    token = websocket.query_params.get("token")
    if not token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()

    sender_user_id = None
    if token:
        try:
            payload = await decode_supabase_jwt(token)
            sender_user_id = uuid_lib.UUID(str(payload.get("sub")))
        except Exception:
            await websocket.close(code=4401)
            return

    channel = f"support_ticket:{ticket_id}"
    await ws_manager.connect(websocket, channel)
    await websocket.send_text(
        orjson.dumps(
            {
                "type": "connection_established",
                "channel": channel,
                "ticket_id": ticket_id,
                "status": "connected",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ).decode("utf-8")
    )

    try:
        while True:
            message_text = await websocket.receive_text()
            if message_text == "ping":
                await websocket.send_text("pong")
                continue

            try:
                payload = json.loads(message_text)
            except Exception:
                continue

            msg_type = payload.get("type", "chat_message")
            if msg_type == "typing":
                await ws_manager.broadcast_to_channel(
                    channel,
                    {
                        "type": "typing",
                        "ticket_id": ticket_id,
                        "sender_name": payload.get("sender_name", "Agent"),
                        "is_typing": bool(payload.get("is_typing", True)),
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                )
            elif msg_type in ("chat_message", "reply", "internal_note"):
                body_text = str(payload.get("message") or "").strip()
                if not body_text:
                    continue
                is_internal = msg_type == "internal_note" or bool(payload.get("is_internal", False))
                sender_name = str(payload.get("sender_name") or "Support Agent")
                sender_type = str(payload.get("sender_type") or "agent")
                attachments = payload.get("attachments") or []
                saved_data = {
                    "id": str(uuid_lib.uuid4()),
                    "ticket_id": ticket_id,
                    "user_id": str(sender_user_id) if sender_user_id else None,
                    "sender_name": sender_name,
                    "sender_type": sender_type,
                    "message": body_text,
                    "is_internal": is_internal,
                    "attachments": attachments,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
                # Persist message to database if ticket_id is a valid UUID
                try:
                    tid_uuid = uuid_lib.UUID(ticket_id)
                    async with AsyncSessionLocal() as db:
                        from sqlalchemy import select
                        t_row = (
                            await db.execute(select(SupportTicket).where(SupportTicket.id == tid_uuid))
                        ).scalar_one_or_none()
                        if t_row:
                            if sender_type == "agent" and not is_internal and t_row.first_responded_at is None:
                                t_row.first_responded_at = datetime.now(timezone.utc)
                            db_msg = TicketMessage(
                                ticket_id=tid_uuid,
                                user_id=sender_user_id,
                                sender_name=sender_name,
                                sender_type=sender_type,
                                message=body_text,
                                is_internal=is_internal,
                                attachments=attachments,
                            )
                            db.add(db_msg)
                            await db.commit()
                            saved_data["id"] = str(db_msg.id)
                            saved_data["created_at"] = db_msg.created_at.isoformat()
                except Exception as db_exc:
                    logger.debug(f"Support WS persistence skipped: {db_exc}")

                await ws_manager.broadcast_to_channel(
                    channel,
                    {
                        "type": "internal_note" if is_internal else "new_message",
                        "ticket_id": ticket_id,
                        "data": saved_data,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                )
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket, channel)

