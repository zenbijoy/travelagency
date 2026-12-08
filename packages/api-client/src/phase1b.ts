/**
 * Phase 1b API types & helpers (features 8-12, 13, 14, 17, 18, 20, 28, 36, 42, 45).
 * Money is integer paisa (1 BDT = 100 paisa) in every payload.
 */
import type { ShopnoJatraClient } from "./client";
import type { StandardResponse } from "./types";

export interface VirtualTourMediaItem {
  id: string;
  entity_type: string;
  entity_id: string | null;
  entity_name: string;
  media_type: "pano_360" | "photo" | "video" | "guided_tour";
  title_bn?: string | null;
  title_en?: string | null;
  cdn_url: string;
  thumbnail_url?: string | null;
  /** Sample media must be rendered with a "নমুনা" badge — never as real footage. */
  is_sample: boolean;
  sample_note_bn?: string | null;
  sample_note_en?: string | null;
  moderation_status: string;
}

export interface PublicReview {
  id: string;
  entity_type: string;
  entity_name: string;
  user_name: string;
  is_verified_booking: boolean;
  rating: number;
  title?: string | null;
  content: string;
  helpful_count: number;
  admin_reply?: string | null;
}

export interface EmergencyContact {
  country_code: string;
  service: string;
  number: string;
  notes_bn?: string | null;
  notes_en?: string | null;
  source_name: string;
  source_url?: string | null;
  verified_at: string;
}

export interface AccessibilityProfile {
  id: string;
  entity_type: string;
  entity_name: string;
  wheelchair_accessible: boolean;
  step_free_entry: boolean;
  accessible_bathroom: boolean;
  child_friendly: boolean;
  elderly_friendly: boolean;
  /** 'verified' = confirmed on site; 'unverified' = self-reported claim. Render differently. */
  verification_status: "verified" | "unverified" | "unknown";
}

export interface TravelBundle {
  id: string;
  name_bn: string;
  name_en?: string | null;
  components: Array<{ type: string; label: string; price_paisa: number }>;
  base_price_paisa: number;
  discount_paisa: number;
  final_price_paisa: number;
  bookable: boolean;
}

export interface FlashSale {
  id: string;
  name_bn: string;
  entity_name: string;
  original_price_paisa: number;
  sale_price_paisa: number;
  discount_pct: number;
  remaining: number | null;
  ends_at: string;
  is_live: boolean;
}

export interface VoiceSession {
  id: string;
  intent: string | null;
  intent_confidence: number | null;
  requires_approval: boolean;
  approval_status: string;
  response_text_bn?: string | null;
  response_text_en?: string | null;
}

export interface LocalExperience {
  id: string;
  host_name: string;
  title_bn: string;
  title_en?: string | null;
  category: string;
  location: string;
  price_paisa: number;
  is_verified_host: boolean;
}

const V1 = "api/v1";

export async function fetchVirtualTours(
  client: ShopnoJatraClient,
  entityType: string,
  entityId?: string,
): Promise<VirtualTourMediaItem[]> {
  const res = await client.request<StandardResponse<VirtualTourMediaItem[]>>(
    `${V1}/virtual-tours`,
    { params: { entity_type: entityType, entity_id: entityId } },
  );
  return res.data ?? [];
}

export async function fetchEmergencyContacts(
  client: ShopnoJatraClient,
  countryCode: string,
): Promise<{ verified: boolean; contacts: EmergencyContact[] }> {
  const res = await client.request<
    StandardResponse<{ verified: boolean; contacts: EmergencyContact[] }>
  >(`${V1}/emergency/contacts/${countryCode}`);
  return res.data ?? { verified: false, contacts: [] };
}

export async function fetchLiveFlashSales(
  client: ShopnoJatraClient,
): Promise<FlashSale[]> {
  const res = await client.request<StandardResponse<FlashSale[]>>(
    `${V1}/flash-sales/live`,
  );
  return res.data ?? [];
}

export async function fetchBundles(client: ShopnoJatraClient): Promise<TravelBundle[]> {
  const res = await client.request<StandardResponse<TravelBundle[]>>(`${V1}/bundles`);
  return res.data ?? [];
}

export async function fetchAccessibility(
  client: ShopnoJatraClient,
  params?: { entity_type?: string; wheelchair_only?: boolean; verified_only?: boolean },
): Promise<AccessibilityProfile[]> {
  const res = await client.request<StandardResponse<AccessibilityProfile[]>>(
    `${V1}/accessibility`,
    { params },
  );
  return res.data ?? [];
}

export async function sendVoiceCommand(
  client: ShopnoJatraClient,
  transcript: string,
  language: "bn" | "en" = "bn",
): Promise<VoiceSession> {
  const res = await client.request<StandardResponse<VoiceSession>>(`${V1}/voice/command`, {
    method: "POST",
    body: JSON.stringify({ transcript, language }),
  });
  if (!res.data) throw new Error("Empty voice response");
  return res.data;
}

export async function joinWaitlist(
  client: ShopnoJatraClient,
  payload: { entity_type: string; entity_id?: string; entity_name: string; email?: string; phone?: string; party_size?: number },
): Promise<{ id: string; status: string }> {
  const res = await client.request<StandardResponse<{ id: string; status: string }>>(
    `${V1}/waitlist`,
    { method: "POST", body: JSON.stringify(payload) },
  );
  if (!res.data) throw new Error("Empty waitlist response");
  return res.data;
}

/** Format integer paisa as BDT, e.g. 125000 -> "৳১,২৫০" (bn) / "BDT 1,250" (en). */
export function formatPaisa(paisa: number, locale: "bn" | "en" = "bn"): string {
  const bdt = paisa / 100;
  if (locale === "bn") {
    return `৳${bdt.toLocaleString("bn-BD", { maximumFractionDigits: 0 })}`;
  }
  return `BDT ${bdt.toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
}
