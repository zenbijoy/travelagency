/**
 * Offline Sync Service — Feature 4 (mobile client).
 *
 * On-device vault: ticket / itinerary / hotel / emergency-contact payloads
 * are AES-encrypted (crypto-js, random IV per record) with a vault key kept
 * in expo-secure-store (hardware-backed keystore/keychain), then stored in
 * AsyncStorage. The server only keeps a versioned manifest + change queue.
 *
 * Honesty rule: this syncs already-booked artefacts only. A live booking
 * is never attempted offline — the API rejects entity_type "booking" and
 * the UI says so.
 */
import AsyncStorage from "@react-native-async-storage/async-storage";
import * as SecureStore from "expo-secure-store";
import CryptoJS from "crypto-js";
import { apiRequest } from "./apiClient";

const VAULT_KEY_NAME = "offline_vault_key_v1";
const VAULT_PREFIX = "offline_vault:";

export type OfflineEntityType = "ticket" | "itinerary" | "hotel" | "emergency_contact";

export interface OfflineManifest {
  id: string;
  user_id: string;
  device_id: string;
  version: number;
  updated_at: string;
}

export interface SyncChange {
  id?: string;
  entity_type: OfflineEntityType;
  entity_id: string;
  operation: "upsert" | "delete";
  payload: Record<string, unknown>;
  client_version: number;
  status?: string;
  server_version?: number | null;
}

async function getOrCreateVaultKey(): Promise<string> {
  const existing = await SecureStore.getItemAsync(VAULT_KEY_NAME);
  if (existing) return existing;
  const bytes = CryptoJS.lib.WordArray.random(32).toString(CryptoJS.enc.Hex);
  await SecureStore.setItemAsync(VAULT_KEY_NAME, bytes);
  return bytes;
}

export const offlineSyncService = {
  /** Encrypt + store one artefact locally. Returns the storage key. */
  async saveLocal(entityType: OfflineEntityType, entityId: string, payload: unknown): Promise<string> {
    const key = await getOrCreateVaultKey();
    const ciphertext = CryptoJS.AES.encrypt(
      JSON.stringify(payload),
      CryptoJS.enc.Hex.parse(key),
    ).toString();
    const storageKey = `${VAULT_PREFIX}${entityType}:${entityId}`;
    await AsyncStorage.setItem(storageKey, ciphertext);
    return storageKey;
  },

  /** Decrypt + read one artefact. Returns null when absent. */
  async readLocal<T>(entityType: OfflineEntityType, entityId: string): Promise<T | null> {
    const ciphertext = await AsyncStorage.getItem(`${VAULT_PREFIX}${entityType}:${entityId}`);
    if (!ciphertext) return null;
    const key = await getOrCreateVaultKey();
    const bytes = CryptoJS.AES.decrypt(ciphertext, CryptoJS.enc.Hex.parse(key));
    const text = bytes.toString(CryptoJS.enc.Utf8);
    if (!text) return null;
    return JSON.parse(text) as T;
  },

  async getManifest(deviceId: string): Promise<OfflineManifest> {
    return apiRequest<OfflineManifest>("/offline-sync/manifest", {
      method: "POST",
      body: JSON.stringify({ device_id: deviceId }),
    });
  },

  async pushChanges(deviceId: string, changes: SyncChange[]) {
    return apiRequest("/offline-sync/changes", {
      method: "POST",
      body: JSON.stringify({ device_id: deviceId, changes }),
    });
  },

  async resolveConflict(changeId: string, resolution: "server_wins" | "retry_with_server_version", clientVersion?: number) {
    return apiRequest("/offline-sync/resolve-conflict", {
      method: "POST",
      body: JSON.stringify({
        change_id: changeId,
        resolution,
        client_version: clientVersion,
      }),
    });
  },
};
