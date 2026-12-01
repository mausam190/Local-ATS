# Maintenance and recovery

- Check importer status and logs after scheduled scans. Failed documents
  receive bounded retries and do not block the rest of the queue. Review
  recurring failures for unreadable, encrypted, or unsupported source files.
- Update dependencies and base images on a test deployment first. Run
  `make check`, browser smoke, and migration/recovery tests before upgrading.
- Restrict access to the host, configuration, database volumes and backups.
  Rotate session credentials and OneDrive token encryption keys with the app
  offline. Rotating the session secret signs users out. Reconnect OneDrive
  when replacing its encrypted cache key.
- An administrative candidate deletion removes live candidate data and
  suppresses rediscovery of the same source IDs. OneDrive source deletions
  remove the linked text and vector entries. Apply the organization's
  retention schedule to candidate records and backups separately.

## Backups

Install the free age CLI. Run
`bash scripts/backup.sh AGE_PUBLIC_RECIPIENT /path/backup.dump.age`.
Store encrypted backups on a separate device and keep the recovery identity
in secure escrow. Keep a separate encrypted copy of configuration and any
necessary credentials.

Perform restoration in an isolated Compose test environment first. Stop
frontend traffic and the worker before restoring an existing instance.
Run `bash scripts/restore.sh /path/identity /path/backup.dump.age --confirm-restore`.
Verify write access, authentication, candidate counts and search before
reopening access. Reapply retention deletions that occurred after the backup.
