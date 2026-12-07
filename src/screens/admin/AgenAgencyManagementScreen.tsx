/**
 * Unified Agency Operations View
 * Delegates directly to AgencyManagementScreen (operations mode) so all agency
 * governance, activity logs, wallets, payouts, and admin notes share one RBAC-enforced workflow.
 */

import React from "react";
import { AdminUser } from "@/types/admin";
import { AgencyManagementScreen } from "./AgencyManagementScreen";

export default function AgenAgencyManagementScreen({
  admin,
}: {
  admin?: AdminUser | null;
}) {
  return <AgencyManagementScreen admin={admin} mode="operations" />;
}
