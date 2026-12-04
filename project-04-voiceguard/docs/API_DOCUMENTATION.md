# VoiceGuard AI — API Documentation

Start the local FastAPI server (no external API keys required):

```bash
python -m src.main api --host 127.0.0.1 --port 8004
```

## Endpoints

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Service status, policy version, LLM toggle (`false` default), and SQLite summary counts |
| `GET` | `/policies` | Lists active immutable synthetic policy bundles with SHA-256 checksums |
| `POST` | `/audit?policy_version=v1.0.0` | Audits a single call JSON payload idempotently and returns `AuditResult` |
| `POST` | `/audit/batch?policy_version=v1.0.0` | Streams and audits uploaded `.json`, `.jsonl`, or `.csv` file (10 MB limit) |
| `GET` | `/calls?limit=100&offset=0&decision=VIOLATION` | Lists paginated redacted audit records |
| `GET` | `/calls/{call_id}?policy_version=v1.0.0` | Retrieves call-level redacted transcript and finding details |
| `GET` | `/metrics` | Returns latest `reports/metrics.json` snapshot |
| `GET` | `/report/export?fmt=json|csv` | Exports redacted audit report in JSON or CSV |
