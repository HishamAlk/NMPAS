# Local API

All endpoints use the same loopback origin as the dashboard. GET /api/status supplies a process-specific write token. POST requests require X-NMPAS-Token, a matching Host, and matching Origin when supplied. JSON request bodies are bounded to 25 MB.

| Method and path | Input | Output |
|---|---|---|
| GET /api/status | none | version, model availability, session token |
| GET /api/history | dataset, optional device, limit | latest records and total count |
| GET /api/evaluation | dataset | completed experiment JSON |
| GET /api/export | dataset | latest history CSV, maximum 20,000 records |
| POST /api/demo | dataset | inference count, anomaly count, processing time |
| POST /api/predict | dataset plus csv string or records array | saved inference summary |
| POST /api/ack | id | confirmation |

Dataset values: custom, cicids2017, nsl_kdd. Missing models and invalid inputs return errors; uploads never train a model. No API endpoint executes user code or loads uploaded model binaries.

## Live Network (PWA live edition)

- `GET /api/live`: latest and recent **laptop-side ICMP** samples from fixed public destinations; no database writes and no user-provided target address. In guest exhibit mode the header `X-NMPAS-Invite` is required.
- `GET /api/echo`: returns `{ "ok": true }` with `Cache-Control: no-store` for measuring per-browser **HTTP(S) round-trip response** with `performance.now()`. Also requires the exhibit invitation. This is not an internet throughput test.
- Live probes are intentionally not passed to the model's 9-field input schema and are not stored as ML prediction history. The OS ICMP ping command is required; no SNMP daemon or credentials are needed.

## Live ICMP Monitoring (10s)
- `GET /api/live`: snapshot of laptop ICMP, collected every ~10 seconds (slower when ICMP blocks/timeouts) and not mixed with model classification.
- `POST /api/live/run` with JSON `{}`: **admin only (local port 8765)**. Runs a new fixed-target ICMP batch from the laptop after checking admin token and same-origin. The exhibition server (port 8766) **always returns 403**, even with a valid invitation; mobile viewers cannot trigger Ping. A 5-second server-wide manual click cooldown remains in admin mode. Only fixed 1.1.1.1 and 8.8.8.8 destinations.
- Both modes still perform automatic sampling on the host about every 10 seconds, depending on the time needed for ICMP requests. Both expose read-only `GET /api/live` to their authorized viewers. `Test My Connection` still uses browser-side GET `/api/echo` in both modes.
