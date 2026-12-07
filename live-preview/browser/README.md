# Browser-profile device client

The browser module lives at `live-preview/browser/device-client.mjs`. It is deliberately separate from the preview page until the live preview and API share one HTTPS origin.

## Identity model

- One browser profile on one origin receives one random 256-bit bootstrap key.
- The key is stored in IndexedDB, not localStorage, cookies, URLs, analytics or the DOM.
- IndexedDB read/write transactions serialize first-visit key creation across tabs. If storage is unavailable, initialization fails closed instead of silently creating a second identity.
- The key is sent only in the same-origin `X-Apokolips-Bootstrap-Key` request header during bootstrap.
- The API derives the HttpOnly device cookie and stores only digests server-side. JavaScript never reads the cookie.
- A copied IndexedDB key is a bearer recovery credential. Protect the page against XSS: strict CSP, no untrusted inline scripts, pinned dependencies, output encoding and no third-party scripts on the OS session page.
- Clearing site data, losing IndexedDB, or changing browser profile loses the automatic desktop reference. There is no account-based recovery.

## Origin requirement

The client uses relative `/api/...` paths and `credentials: same-origin`. The page and API must be served from exactly the same HTTPS origin. Do not point this client at a different subdomain, use wildcard CORS, or add a configurable remote API URL.

The current API environment template uses `https://preview.apokolips.xyz`. The existing project information page is currently published under the main `apokolips.xyz` website. Do not integrate this module into that page until the preview page is actually served from `https://preview.apokolips.xyz`, or the operator deliberately moves the API reverse proxy and its allowed origin to the exact page origin. This is a security boundary, not a cosmetic setting.

## Example integration

After the preview origin and API reverse proxy are deployed and verified:

```html
<script type="module">
  import { connectDevice, startDesktop, stopDesktop } from "./device-client.mjs";

  const desktop = await connectDevice();
  // Render only the safe lifecycle state returned by the API.
  // Do not claim a desktop is ready until the host agent reports running.
</script>
```

The exported methods are `connectDevice()`, `getDesktopStatus()`, `startDesktop()`, `stopDesktop()`, `requestDesktopResetChallenge()` and `resetDesktop(challenge, confirmation)`.

For reset, the UI must explain permanent deletion, require an explicit checkbox and the exact phrase `DELETE MY DESKTOP`, then show “reset requested” until the host agent verifies deletion. Never interpret an HTTP success from the control plane as proof that storage has been erased.

## Manual browser acceptance checks

1. Open the preview in two tabs in the same browser profile; both must converge on one desktop.
2. Open a separate browser profile; it must receive a different identity.
3. Refresh and restart the browser; the original profile must reconnect to the same desktop.
4. Clear the site's storage; the next visit must create a new identity and must not claim the previous desktop.
5. Block IndexedDB; the client must stop with a clear error and must not fall back to a new identity.
6. Verify requests remain same-origin, use HTTPS, include the custom CSRF marker, and never expose the bootstrap key in URLs, logs or DOM.
7. Verify no reset completion is displayed until the host agent confirms that the old VM and all owned storage/backups are deleted.

This client is not a live desktop implementation. The host agent, VM/storage lifecycle, lease enforcement and authenticated VNC/WebSocket path are still required.
