/**
 * Document Wallet Service — Feature 5 (mobile client).
 * Metadata only: document numbers / file content are never sent to logs
 * and are stripped server-side. Files move through short-lived signed
 * URLs; shares are revocable and the raw share token is shown once.
 */
import { apiRequest } from "./apiClient";

export type DocType = "passport" | "visa" | "ticket" | "nid" | "other";

export interface DocumentItem {
  id: string;
  user_id: string;
  doc_type: DocType;
  title: string;
  file_key: string | null;
  mime_type: string | null;
  size_bytes: number | null;
  expires_on: string | null;
  created_at: string;
}

export interface DocumentShare {
  id: string;
  item_id: string;
  shared_with: string;
  expires_at: string;
  revoked: boolean;
  share_token?: string | null;
}

export interface DocumentAuditRow {
  id: string;
  item_id: string;
  action: string;
  detail: Record<string, unknown>;
  created_at: string;
}

export const documentWalletService = {
  async createItem(input: {
    doc_type: DocType;
    title: string;
    mime_type?: string;
    size_bytes?: number;
    expires_on?: string;
    metadata?: Record<string, unknown>;
  }): Promise<DocumentItem> {
    return apiRequest<DocumentItem>("/document-wallet/items", {
      method: "POST",
      body: JSON.stringify(input),
    });
  },

  async listItems(): Promise<DocumentItem[]> {
    return apiRequest<DocumentItem[]>("/document-wallet/items");
  },

  async deleteItem(itemId: string): Promise<void> {
    await apiRequest(`/document-wallet/items/${itemId}`, { method: "DELETE" });
  },

  async getUploadUrl(itemId: string) {
    return apiRequest(`/document-wallet/items/${itemId}/upload-url`, { method: "POST" });
  },

  async getDownloadUrl(itemId: string): Promise<{ item_id: string; download_url: string; expires_in_seconds: number }> {
    return apiRequest(`/document-wallet/items/${itemId}/download-url`, { method: "POST" });
  },

  async shareItem(itemId: string, sharedWith: string, expiresInHours = 24): Promise<DocumentShare> {
    return apiRequest<DocumentShare>(`/document-wallet/items/${itemId}/share`, {
      method: "POST",
      body: JSON.stringify({ shared_with: sharedWith, expires_in_hours: expiresInHours }),
    });
  },

  async revokeShare(shareId: string): Promise<DocumentShare> {
    return apiRequest<DocumentShare>(`/document-wallet/shares/${shareId}/revoke`, { method: "POST" });
  },

  async listAudit(itemId: string): Promise<DocumentAuditRow[]> {
    return apiRequest<DocumentAuditRow[]>(`/document-wallet/items/${itemId}/audit`);
  },
};
