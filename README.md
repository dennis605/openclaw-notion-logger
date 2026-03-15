# OpenClaw Notion Logger

Kleiner Logger-Container für OpenClaw.
Er nimmt Rohdaten per HTTP entgegen und schreibt sie 1:1 in eine Notion-Datenbank.

## Endpunkte

### GET /health
Liefert:
```json
{"status":"ok"}

