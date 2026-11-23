# clinic-wa WhatsApp sidecar

> **Unofficial channel — Terms of Service and ban risk.** This sidecar drives
> the real WhatsApp Web client with `whatsapp-web.js`. WhatsApp does not allow
> bots or unofficial clients on its platform; linking a number can get it
> **banned**, and automating messages may violate the WhatsApp Terms of Service.
> It is optional, off by default, and must only be used with a number you own
> and understand you can lose. The simulator channel is the safe default. This
> warning is also shown in the UI dialog and required before `clinic-wa whatsapp
> link`.

The sidecar owns the WhatsApp session, normalises library messages into the
shared `clinic.webjs.inbound/v1` contract and talks to the Python application
over signed loopback HTTP. `src/wa-adapter.js` is the only module that imports
`whatsapp-web.js`, so Baileys or the official Cloud API can replace it without
touching the rest.

## Requirements

- Node.js >= 22.12 (CI uses Node 24).
- Chromium for Puppeteer (downloaded by `npm ci` unless
  `PUPPETEER_SKIP_DOWNLOAD=1` is set) or a system Chromium through
  `PUPPETEER_EXECUTABLE_PATH`.
- The Python app reachable at `PYTHON_BASE_URL` (default
  `http://127.0.0.1:21000`) with the same HMAC secret.

## Environment

| Variable | Default | Meaning |
|---|---|---|
| `SIDECAR_PORT` | `21010` | Loopback HTTP port. |
| `SIDECAR_HOST` | `127.0.0.1` | Bind address; keep loopback. |
| `SIDECAR_SECRET` / `SIDECAR_SECRET_FILE` | — | Shared HMAC secret (one is required). |
| `PYTHON_BASE_URL` | `http://127.0.0.1:21000` | Python API base URL. |
| `SIDECAR_DATA_DIR` | `./data` | Session and local state directory. |
| `PUPPETEER_EXECUTABLE_PATH` | Puppeteer's Chromium | System browser path. |
| `SIDECAR_NO_SANDBOX` | `false` | Docker only: adds the Chromium sandbox flags. |
| `SIDECAR_FAKE_WA` | `false` | Deterministic fake client (no browser, no network). |
| `SIDECAR_LOG_LEVEL` | `info` | Pino log level. |

## HTTP API

Everything except `GET /v1/health` requires the HMAC signature described below.
The body of `POST /v1/messages` is `{"chat_id","text"}` with a required
`Idempotency-Key` header.

| Method | Path | Result |
|---|---|---|
| GET | `/v1/health` | `{"ok":true}` (unsigned liveness). |
| GET | `/v1/status` | state, QR data URL, account, since, reconnect attempts, versions. |
| POST | `/v1/link` | Start the client; idempotent. |
| POST | `/v1/unlink` | Log out, destroy the client and delete the session directory. |
| POST | `/v1/messages` | `200 {message_id,sent_at,duplicate}`, `409 not_ready`, `429 rate_limited`, `502 send_failed`. |
| GET | `/v1/_debug/sent` | Fake mode only: recorded outbound messages. |

## Sidecar → Python contract

- `POST {PYTHON_BASE_URL}/api/v1/channels/webjs/inbound` with a
  `clinic.webjs.inbound/v1` body and `Idempotency-Key = event_id`.
- `POST {PYTHON_BASE_URL}/api/v1/channels/webjs/status-events` with
  `{"state","detail","qr"?}`.
- Both are retried on `1, 2, 4, 8, 16, 32 s`, then dropped with a warning; the
  Python persistent dedupe makes redelivery safe.

## Signing (v1)

Headers: `X-Clinic-Timestamp` (unix seconds) and
`X-Clinic-Signature: v1=<hex>`. The canonical string is:

```text
v1\n{timestamp}\n{METHOD}\n{path_with_query}\n{sha256_hex(raw_body)}
```

The signature is `HMAC-SHA256(secret, canonical)` in hex; verification is
constant-time and rejects timestamps outside ±300 s. The shared vectors live in
`../contracts/webjs/signing-vectors.json` and are asserted by both the Python
and Node suites.

## Run and test

```bash
PUPPETEER_SKIP_DOWNLOAD=1 npm ci
npm run typecheck
npm test
SIDECAR_FAKE_WA=1 SIDECAR_SECRET=test-secret node src/main.js
npm run audit:prod
```

Docker: `docker build -t clinic-wa-sidecar:test sidecar`; the image uses
`node:24-bookworm-slim` with system Chromium and a non-root `node` user, and
exposes `/data` for the session.
