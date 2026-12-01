# Decisions

- Use PostgreSQL for the durable queue as well as application data and search.
  This avoids a separate queue service on a single host.
- Use a same-origin proxy, database-backed sessions and signed HttpOnly cookies
  for the browser application. Keep recovery tokens hashed and single-use.
- Keep OneDrive delegation read-only. Accept approved drive/folder IDs so
  the connector can use a folder already authorized for the account. Use folder
  delta when available and full snapshot reconciliation for unsupported delta.
- Use local file extraction and deterministic spaCy/rule parsing first. Keep
  unresolved fields visible. Cache model responses by content and operation.
- Use allowlisted terms to reconstruct outbound resume input after admin
  opt-in. This prioritizes removing identifying data over rich external model
  context. The local path can use richer evidence.
- Use PostgreSQL in Compose. Use disposable SQLite for basic development
  integration tests and PGlite only to verify PostgreSQL SQL, indexes and
  vectors on this Windows workstation.
- Lazy-load the workspace and chart so account screens do not download
  interactive recruitment charts.
- Release the application source under MIT and use organization-owned
  deployment and Microsoft credentials.

The Windows local launcher uses SQLite, rule-based parsing and one loopback Uvicorn server for the compiled React UI and API. Compose remains available for PostgreSQL deployments.

Use the MIT-licensed legacy-doc decoder for binary Word documents and packaged RapidOCR ONNX models as the native Windows fallback when OCRmyPDF is unavailable. Local pilot parsing is rule-based; approval state and work leases remain in the database.
