"""
End-to-End Tests for Friends Group Tour, Shared Escrow Wallet,
bKash/Nagad Deposits, Direct Hotel & Vehicle Bookings, and Split-Bill Settlements.
"""

import uuid
import pytest
from httpx import AsyncClient
from tests.conftest import make_test_jwt


@pytest.mark.asyncio
async def test_friends_group_tour_shared_escrow_lifecycle(client: AsyncClient):
    # 1. Setup two friends: Leader and Friend
    leader_id = uuid.uuid4()
    friend_id = uuid.uuid4()

    leader_token = make_test_jwt(leader_id, email="leader@shopnojatra.com")
    friend_token = make_test_jwt(friend_id, email="friend@shopnojatra.com")

    leader_headers = {"Authorization": f"Bearer {leader_token}"}
    friend_headers = {"Authorization": f"Bearer {friend_token}"}

    # 2. Trip Leader creates a Group Trip for Sajek Valley
    create_payload = {
        "title": "সাজেক ভ্যালি ফ্রেন্ডস ট্যুর",
        "destination": "সাজেক ভ্যালি",
        "start_date": "2026-12-10",
        "end_date": "2026-12-13",
        "target_budget_bdt": 20000.0,
        "currency": "BDT",
    }
    res = await client.post("/api/v1/group-trips", json=create_payload, headers=leader_headers)
    assert res.status_code == 201
    trip_data = res.json()
    trip_id = trip_data["id"]
    invite_code = trip_data["invite_code"]

    assert trip_data["title"] == "সাজেক ভ্যালি ফ্রেন্ডস ট্যুর"
    assert trip_data["destination"] == "সাজেক ভ্যালি"
    assert trip_data["wallet_balance_bdt"] == "0.00"
    assert invite_code.startswith("GRP-")

    # Dynamic Catalog check: verify services can be queried for any destination
    catalog_res = await client.get("/api/v1/group-trips/services/catalog?destination=সাজেক ভ্যালি")
    assert catalog_res.status_code == 200
    catalog_items = catalog_res.json()
    assert len(catalog_items) > 0
    assert any(i["type"] == "hotel" for i in catalog_items)
    assert any(i["type"] == "vehicle" for i in catalog_items)

    # Dynamic Catalog check for a completely different destination (Sylhet)
    sylhet_res = await client.get("/api/v1/group-trips/services/catalog?destination=সিলেট")
    assert sylhet_res.status_code == 200
    sylhet_items = sylhet_res.json()
    assert len(sylhet_items) > 0
    assert any("সিলেট" in i["destination"] or "সিলেট" in i["title"] for i in sylhet_items)

    # 3. Friend joins the trip using invite_code
    join_res = await client.post(
        "/api/v1/group-trips/join",
        json={"invite_code": invite_code, "display_name": "তানভীর"},
        headers=friend_headers,
    )
    assert join_res.status_code == 200
    assert join_res.json()["members_count"] == 2

    # 4. Trip Leader deposits ৳5,000 via bKash into Shared Escrow Wallet
    deposit_leader = {
        "amount_bdt": 5000.0,
        "payment_method": "bkash",
        "phone_number": "01711223344",
        "user_name": "রাকিব (ট্যুর লিডার)",
    }
    dep1_res = await client.post(
        f"/api/v1/group-trips/{trip_id}/wallet/deposit",
        json=deposit_leader,
        headers=leader_headers,
    )
    assert dep1_res.status_code == 200
    dep1_data = dep1_res.json()
    assert dep1_data["payment_method"] == "bkash"
    assert dep1_data["amount_bdt"] == "5000.00"
    assert dep1_data["new_balance_bdt"] == "5000.00"
    assert dep1_data["status"] == "completed"

    # 5. Friend deposits ৳3,000 via Nagad into Shared Escrow Wallet
    deposit_friend = {
        "amount_bdt": 3000.0,
        "payment_method": "nagad",
        "phone_number": "01811556677",
        "user_name": "তানভীর",
    }
    dep2_res = await client.post(
        f"/api/v1/group-trips/{trip_id}/wallet/deposit",
        json=deposit_friend,
        headers=friend_headers,
    )
    assert dep2_res.status_code == 200
    dep2_data = dep2_res.json()
    assert dep2_data["payment_method"] == "nagad"
    assert dep2_data["amount_bdt"] == "3000.00"
    assert dep2_data["new_balance_bdt"] == "8000.00"

    # 6. Check Wallet Summary
    summary_res = await client.get(
        f"/api/v1/group-trips/{trip_id}/wallet",
        headers=leader_headers,
    )
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert summary["balance_bdt"] == "8000.00"
    assert summary["total_deposited_bdt"] == "8000.00"
    assert len(summary["deposits_by_member"]) == 2
    assert len(summary["recent_transactions"]) == 2

    # 7. Book "মেঘ মাচাং রিসোর্ট" for ৳4,500 directly from Shared Escrow Wallet
    hotel_booking_payload = {
        "booking_type": "hotel",
        "destination": "সাজেক ভ্যালি",
        "title": "মেঘ মাচাং রিসোর্ট",
        "provider_name": "সাজেক ইকো রিসোর্ট লিমিটেড",
        "cost_bdt": 4500.0,
        "details": {"room_type": "ব্যালকনি কটেজ", "nights": 2, "check_in": "2026-12-10"},
    }
    book1_res = await client.post(
        f"/api/v1/group-trips/{trip_id}/wallet/book",
        json=hotel_booking_payload,
        headers=leader_headers,
    )
    assert book1_res.status_code == 200
    book1_data = book1_res.json()
    assert book1_data["status"] == "confirmed"
    assert book1_data["paid_from_wallet"] is True
    assert book1_data["cost_bdt"] == "4500.00"
    assert book1_data["new_wallet_balance_bdt"] == "3500.00"
    assert book1_data["booking_reference"].startswith("SJ-HOT-")

    # 8. Attempt to book vehicle for ৳5,000 when wallet only has ৳3,500 -> Insufficient Balance error
    vehicle_booking_payload = {
        "booking_type": "vehicle",
        "destination": "সাজেক ভ্যালি",
        "title": "মহিন্দ্রা চাঁদের গাড়ি",
        "provider_name": "খাগড়াছড়ি জীপ সমিতি",
        "cost_bdt": 5000.0,
        "details": {"vehicle_type": "4x4 Mahindra Jeep", "route": "খাগড়াছড়ি - সাজেক রাউন্ড ট্রিপ"},
    }
    book_fail_res = await client.post(
        f"/api/v1/group-trips/{trip_id}/wallet/book",
        json=vehicle_booking_payload,
        headers=leader_headers,
    )
    assert book_fail_res.status_code == 400
    assert "অপর্যাপ্ত ওয়ালেট ব্যালেন্স" in book_fail_res.json()["detail"]

    # 9. Friend tops up ৳3,000 via bKash to cover vehicle booking
    topup_res = await client.post(
        f"/api/v1/group-trips/{trip_id}/wallet/deposit",
        json={
            "amount_bdt": 3000.0,
            "payment_method": "bkash",
            "phone_number": "01811556677",
            "user_name": "তানভীর",
        },
        headers=friend_headers,
    )
    assert topup_res.status_code == 200
    assert topup_res.json()["new_balance_bdt"] == "6500.00"

    # 10. Retry vehicle booking -> Succeeds now!
    vehicle_booking_payload["cost_bdt"] = 4000.0
    book2_res = await client.post(
        f"/api/v1/group-trips/{trip_id}/wallet/book",
        json=vehicle_booking_payload,
        headers=leader_headers,
    )
    assert book2_res.status_code == 200
    book2_data = book2_res.json()
    assert book2_data["status"] == "confirmed"
    assert book2_data["new_wallet_balance_bdt"] == "2500.00"

    # 11. Verify list of bookings
    bookings_res = await client.get(
        f"/api/v1/group-trips/{trip_id}/bookings",
        headers=leader_headers,
    )
    assert bookings_res.status_code == 200
    assert len(bookings_res.json()) == 2

    # 12. Add on-the-spot group expense (BBQ dinner) paid out-of-pocket by Friend
    expense_payload = {
        "description": "হ্যালিপ্যাডে রাতের বারবিকিউ পার্টি",
        "amount_bdt": 1200.0,
        "paid_by_user_id": str(friend_id),
        "paid_by_name": "তানভীর",
        "paid_from_wallet": False,
        "split_type": "equal",
        "participant_ids": [str(leader_id), str(friend_id)],
    }
    exp_res = await client.post(
        f"/api/v1/group-trips/{trip_id}/expenses",
        json=expense_payload,
        headers=friend_headers,
    )
    assert exp_res.status_code == 200
    assert exp_res.json()["amount_bdt"] == "1200.00"

    # 13. Settlement Report: Friend paid ৳1,200 so Friend is creditor (+600), Leader is debtor (-600)
    settlement_res = await client.get(
        f"/api/v1/group-trips/{trip_id}/settlement",
        headers=leader_headers,
    )
    assert settlement_res.status_code == 200
    settlement = settlement_res.json()
    assert settlement["total_expenses_bdt"] == "1200.00"
    assert settlement["shared_wallet_balance_bdt"] == "2500.00"
    assert len(settlement["suggested_transfers"]) == 1
    transfer = settlement["suggested_transfers"][0]
    assert transfer["amount_bdt"] == "600.00"
    assert transfer["to_user_id"] == str(friend_id)

    # 14. Trip Leader ends tour and refunds remaining ৳2,500 escrow balance back to friends
    refund_res = await client.post(
        f"/api/v1/group-trips/{trip_id}/wallet/refund",
        headers=leader_headers,
    )
    assert refund_res.status_code == 200
    refund_data = refund_res.json()
    assert refund_data["refunded_total_bdt"] == "2500.00"
    assert refund_data["refund_per_member_bdt"] == "1250.00"
    assert refund_data["members_count"] == 2
    assert refund_data["status"] == "settled"

    # Verify wallet balance is now 0.00
    final_wallet_res = await client.get(
        f"/api/v1/group-trips/{trip_id}/wallet",
        headers=leader_headers,
    )
    assert final_wallet_res.json()["balance_bdt"] == "0.00"
