/**
 * Group Wallet Service Tests
 * Verifies deposits, balance tracking, and booking deductions
 */

import { groupWalletService, CURATED_SERVICES } from "../groupWalletService";

describe("groupWalletService", () => {
  const testTripId = "test-trip-uuid-1234";

  it("dynamically generates services for any destination without hardcoding", () => {
    const sajekServices = groupWalletService.getServicesForDestination("সাজেক ভ্যালি");
    expect(sajekServices.length).toBeGreaterThan(0);
    sajekServices.forEach((s) => {
      expect(s.destination).toBe("সাজেক ভ্যালি");
    });

    const coxServices = groupWalletService.getServicesForDestination("কক্সবাজার");
    expect(coxServices.length).toBeGreaterThan(0);
    coxServices.forEach((s) => {
      expect(s.destination).toBe("কক্সবাজার");
    });

    const sylhetServices = groupWalletService.getServicesForDestination("সিলেট");
    expect(sylhetServices.length).toBeGreaterThan(0);
    sylhetServices.forEach((s) => {
      expect(s.destination).toBe("সিলেট");
    });
  });

  it("handles bKash and Nagad deposit simulation", async () => {
    const deposit1 = await groupWalletService.depositFunds({
      tripId: testTripId,
      amountBdt: 5000,
      paymentMethod: "bkash",
      phoneNumber: "01711223344",
      userName: "রাকিব",
    });

    expect(deposit1.newBalanceBdt).toBe("5000.00");
    expect(deposit1.trxId.startsWith("BK")).toBe(true);

    const deposit2 = await groupWalletService.depositFunds({
      tripId: testTripId,
      amountBdt: 3000,
      paymentMethod: "nagad",
      phoneNumber: "01811556677",
      userName: "তানভীর",
    });

    expect(deposit2.newBalanceBdt).toBe("8000.00");
    expect(deposit2.trxId.startsWith("NG")).toBe(true);

    const summary = await groupWalletService.getWalletSummary(testTripId);
    expect(summary.balanceBdt).toBe("8000.00");
    expect(summary.totalDepositedBdt).toBe("8000.00");
    expect(summary.depositsByMember.length).toBe(2);
  });

  it("books service from shared wallet and deducts funds", async () => {
    const booking = await groupWalletService.bookFromSharedWallet({
      tripId: testTripId,
      bookingType: "hotel",
      destination: "সাজেক ভ্যালি",
      title: "মেঘ মাচাং রিসোর্ট",
      providerName: "সাজেক ইকো লিমিটেড",
      costBdt: 4500,
      userName: "রাকিব",
    });

    expect(booking.status).toBe("confirmed");
    expect(booking.paidFromWallet).toBe(true);

    const summary = await groupWalletService.getWalletSummary(testTripId);
    expect(summary.balanceBdt).toBe("3500.00");
    expect(summary.totalSpentOnBookingsBdt).toBe("4500.00");
  });

  it("throws error when wallet balance is insufficient for booking", async () => {
    await expect(
      groupWalletService.bookFromSharedWallet({
        tripId: testTripId,
        bookingType: "vehicle",
        destination: "সাজেক ভ্যালি",
        title: "মহিন্দ্রা চাঁদের গাড়ি",
        providerName: "খাগড়াছড়ি জীপ সমিতি",
        costBdt: 9500,
        userName: "রাকিব",
      })
    ).rejects.toThrow("অপর্যাপ্ত ওয়ালেট ব্যালেন্স");
  });

  it("refunds remaining escrow balance", async () => {
    const refund = await groupWalletService.refundRemainingEscrow(testTripId);
    expect(refund.refundedTotalBdt).toBe("3500.00");
    expect(refund.membersCount).toBe(2);

    const summary = await groupWalletService.getWalletSummary(testTripId);
    expect(summary.balanceBdt).toBe("0.00");
  });
});
