# Deployment and OneDrive

Run the Compose stack on a machine owned by the recruiting organization. The
frontend binds to loopback by default. Put it behind an organization-controlled
HTTPS reverse proxy or an approved private access gateway for team access. Set
ATS_ORIGIN to the externally used HTTPS origin and ATS_ENV=production. Keep
PostgreSQL, the backend, and Ollama on the private Compose network. Enable
full-disk encryption and restrict access to the host, backups, .env, and
credentials volume.

Configure an existing SMTP relay with SMTP_HOST, SMTP_PORT, SMTP_FROM and
optional SMTP_USER and SMTP_PASSWORD. The relay must support STARTTLS. Development
can write recovery links to backend logs via ATS_ENV=development.

## Local models

Use LLM_PROVIDER=ollama and LLM_BASE_URL=http://ollama:11434. Start the profile
and pull the configured models. Models take local disk space and memory.

```sh
docker compose --profile local-ai up -d ollama
docker compose --profile local-ai exec ollama ollama pull qwen2.5:7b-instruct
docker compose --profile local-ai exec ollama ollama pull nomic-embed-text
```

For an OpenAI-compatible endpoint, set LLM_PROVIDER=openai-compatible,
LLM_BASE_URL (typically ending in /v1), LLM_API_KEY, LLM_MODEL, and optionally
LLM_EMBEDDING_MODEL. Pick an endpoint with zero usage charges. The server
blocks external resume processing until an admin explicitly enables it.
External requests reconstruct input from allowlisted professional terms,
discarding free-form resume text, names, email, phone, and street addresses.
This also reduces context available to the external model. Confirm data-owner
permission before turning it on. Using a local endpoint or disabled mode
keeps processing on the host.

## Connect an authorized OneDrive folder

These steps require the organization's real Azure app registration and an account
with explicit authorization to index the folder.

1. Create an application registration for the intended Microsoft account type.
   For a personal account, enable public-client flows and select support for
   personal Microsoft accounts. Add delegated Files.Read permissions. Use
   Files.Read.All only when necessary for the approved folder.
2. Set ONEDRIVE_CLIENT_ID, ONEDRIVE_AUTHORITY, ONEDRIVE_SCOPE,
   ONEDRIVE_DRIVE_ID, and ONEDRIVE_FOLDER_ID. Obtain the drive and folder IDs
   for the granted or owned folder from the Microsoft setup administrator.
   The folder must be accessible directly to the delegated account.
3. Set ONEDRIVE_TOKEN_KEY to a generated Fernet key. Keep it separate from
   exported backups of the credentials volume.
4. Set RESUME_CONNECTOR=onedrive. Run
   `docker compose --profile import run --rm worker python -m app.onedrive_auth`
   and complete the reported Microsoft device flow using the approved account.
5. Run a limited pilot, review processing results, and approve this specific
   source only when the owner-authorized pilot has completed.

The connector attempts folder delta synchronization and reconciles a full
recursive folder snapshot when the delta endpoint is unavailable. The
real account, scope, shared-folder permissions, and reconnect behavior have
to be verified on the target tenant or personal account.
