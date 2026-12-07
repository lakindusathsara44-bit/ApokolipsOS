/**
 * Browser-profile identity client for Apokolips OS.
 *
 * Keep this module on the same HTTPS origin as the control-plane API.
 * The IndexedDB bootstrap key is a bearer recovery credential: never log it,
 * expose it to analytics, put it in a URL, or render it into the DOM.
 */

const DB_NAME = "apokolips-os-device";
const DB_VERSION = 1;
const STORE_NAME = "identity";
const KEY_NAME = "bootstrap-key";
const RESET_PHRASE = "DELETE MY DESKTOP";

const API = Object.freeze({
  bootstrap: "/api/device/bootstrap",
  desktop: "/api/desktop",
  start: "/api/desktop/start",
  stop: "/api/desktop/stop",
  resetChallenge: "/api/desktop/reset-challenge",
  reset: "/api/desktop/reset",
});

function assertSecureSameOrigin() {
  if (typeof window === "undefined" || typeof indexedDB === "undefined") {
    throw new Error("A supported browser is required.");
  }
  if (window.location.protocol !== "https:" && window.location.hostname !== "localhost") {
    throw new Error("Apokolips OS requires a secure HTTPS connection.");
  }
}

function openIdentityDatabase() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, DB_VERSION);
    request.onupgradeneeded = () => {
      const database = request.result;
      if (!database.objectStoreNames.contains(STORE_NAME)) {
        database.createObjectStore(STORE_NAME);
      }
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(new Error("Browser identity storage is unavailable."));
    request.onblocked = () => reject(new Error("Close older Apokolips OS tabs and try again."));
  });
}

function encodeBase64Url(bytes) {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

function isValidBootstrapKey(value) {
  return typeof value === "string"
    && value.length >= 40
    && value.length <= 128
    && /^[A-Za-z0-9_-]+$/.test(value);
}

/**
 * A readwrite IndexedDB transaction serializes first-visit creation across
 * tabs. This avoids a localStorage/Web-Locks race and fails closed if storage
 * is unavailable; it never silently creates a second identity.
 */
async function getOrCreateBootstrapKey() {
  const database = await openIdentityDatabase();
  try {
    return await new Promise((resolve, reject) => {
      const transaction = database.transaction(STORE_NAME, "readwrite");
      const store = transaction.objectStore(STORE_NAME);
      const read = store.get(KEY_NAME);
      let selectedKey = null;

      read.onsuccess = () => {
        const existing = read.result;
        if (isValidBootstrapKey(existing)) {
          selectedKey = existing;
          return;
        }

        const randomBytes = new Uint8Array(32);
        crypto.getRandomValues(randomBytes);
        selectedKey = encodeBase64Url(randomBytes);
        store.put(selectedKey, KEY_NAME);
      };

      read.onerror = () => {
        try { transaction.abort(); } catch {}
        reject(new Error("Could not read browser identity storage."));
      };
      transaction.oncomplete = () => {
        if (isValidBootstrapKey(selectedKey)) resolve(selectedKey);
        else reject(new Error("Could not initialize browser identity."));
      };
      transaction.onerror = () => reject(new Error("Could not save browser identity."));
      transaction.onabort = () => reject(new Error("Browser identity initialization was cancelled."));
    });
  } finally {
    database.close();
  }
}

async function requestJson(path, { method = "GET", body, bootstrapKey } = {}) {
  assertSecureSameOrigin();
  if (!Object.values(API).includes(path)) {
    throw new Error("Unsupported Apokolips OS API operation.");
  }

  const headers = new Headers({
    Accept: "application/json",
    "X-Apokolips-Request": "1",
  });
  if (bootstrapKey) headers.set("X-Apokolips-Bootstrap-Key", bootstrapKey);
  if (body !== undefined) headers.set("Content-Type", "application/json");

  let response;
  try {
    response = await fetch(new URL(path, window.location.origin), {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: "same-origin",
      cache: "no-store",
      redirect: "error",
      referrerPolicy: "no-referrer",
    });
  } catch {
    throw new Error("Apokolips OS could not reach its secure control service.");
  }

  let payload = {};
  try {
    payload = await response.json();
  } catch {
    // Do not expose proxy or server response bodies to the visitor.
  }
  if (!response.ok) {
    const error = new Error(payload.detail || "The Apokolips OS request failed.");
    error.status = response.status;
    throw error;
  }
  return payload;
}

/**
 * Restores the HttpOnly cookie from the profile key when needed, then returns
 * this browser profile's desktop status. The key never leaves this module.
 */
export async function connectDevice() {
  const bootstrapKey = await getOrCreateBootstrapKey();
  await requestJson(API.bootstrap, {
    method: "POST",
    bootstrapKey,
  });
  return requestJson(API.desktop);
}

export function getDesktopStatus() {
  return requestJson(API.desktop);
}

export function startDesktop() {
  return requestJson(API.start, { method: "POST" });
}

export function stopDesktop() {
  return requestJson(API.stop, { method: "POST" });
}

export function requestDesktopResetChallenge() {
  return requestJson(API.resetChallenge, { method: "POST" });
}

/**
 * Call only after the UI has clearly explained permanent data loss, required
 * an explicit checkbox, and collected the exact confirmation phrase.
 */
export function resetDesktop(challenge, confirmation) {
  if (confirmation !== RESET_PHRASE) {
    throw new Error("Type DELETE MY DESKTOP exactly to confirm the reset.");
  }
  if (typeof challenge !== "string" || challenge.length < 40 || challenge.length > 200) {
    throw new Error("The reset confirmation expired. Request a new confirmation.");
  }
  return requestJson(API.reset, {
    method: "POST",
    body: { challenge, confirmation },
  });
}
