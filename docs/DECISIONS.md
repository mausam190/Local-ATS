# Decisions

- Use PostgreSQL for the durable queue as well as application data and search. This avoids a separate queue service on the single-host deployment.
- Use a same-origin reverse proxy for the frontend and API so browser requests can use cookie-based authentication without cross-origin configuration.
- Use the local folder connector and generated synthetic fixtures during development. Activate OneDrive through an organization-owned registration after data owner authorization.
