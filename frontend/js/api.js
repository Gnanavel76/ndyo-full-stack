/* ==========================================================================
   JSON API client
   ========================================================================== */

import { FIELD_LABELS, state } from "./config.js";
import { toast } from "./ui.js";

let onSessionExpired = null;

export function setSessionExpiredHandler(handler) {
  onSessionExpired = handler;
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.sessionHandled = false;
  }
}

export function extractErrorMessage(data, status) {
  if (data && typeof data.detail === "string") return data.detail;
  if (data && Array.isArray(data.detail) && data.detail.length > 0) {
    const first = data.detail[0] || {};
    const location = Array.isArray(first.loc) ? first.loc[first.loc.length - 1] : "";
    const label = FIELD_LABELS[location] || (location ? String(location) : "");
    const message = String(first.msg || "Invalid value").replace(/^Value error,\s*/i, "");
    return label ? `${label}: ${message}` : message;
  }
  return `Request failed (HTTP ${status}).`;
}

/**
 * Fetch wrapper around the JSON API.
 * Uses server-side HttpOnly session cookies via ``credentials: "same-origin"``.
 * Options:
 *   method, body    - request method and JSON body
 *   auth            - handle 401 session expiry globally
 *   raw             - resolve to { data, status } instead of just data
 *   skipAuthHandler - do not trigger the global session-expired flow (login/logout)
 */
export async function api(path, { method = "GET", body, auth = false, raw = false, skipAuthHandler = false } = {}) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";

  let response;
  try {
    response = await fetch(path, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      credentials: "same-origin",
      cache: "no-store",
    });
  } catch {
    throw new ApiError("Cannot reach the server. Check that the backend is running and try again.", 0);
  }

  let data = null;
  if (response.status !== 204) {
    const text = await response.text();
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = null;
      }
    }
  }

  if (!response.ok) {
    const message = extractErrorMessage(data, response.status);
    const error = new ApiError(message, response.status);
    if (auth && response.status === 401 && state.user && !skipAuthHandler) {
      error.sessionHandled = true;
      if (onSessionExpired) onSessionExpired(message);
    }
    throw error;
  }
  return raw ? { data, status: response.status } : data;
}

/** Show an error toast unless the global session-expired flow already did. */
export function notifyError(error, fallback = "Something went wrong.") {
  if (error && error.sessionHandled) return;
  toast((error && error.message) || fallback, "error");
}
