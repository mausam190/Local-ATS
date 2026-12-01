import argparse
import logging
from datetime import UTC, datetime, timedelta
from getpass import getpass
from hashlib import sha256
from os import environ
from pathlib import Path
from time import monotonic, sleep
from uuid import UUID

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.accounts import Account, Role
from app.auth import log_event, normalize_email
from app.connectors import LocalFolderConnector, ResumeConnector, ResumeItem
from app.imports import ImportSource, approve_bulk, plan_sync, work_kind
from app.ingest import ingest
from app.llm import LLMProvider, build_provider
from app.onedrive import OneDriveConnector
from app.onedrive_auth import OneDriveCredentials
from app.passwords import verify_password
from app.queue import WorkItem, claim, finish
from app.resume_text import ExtractionError
from app.settings import database_url, make_sessions

logger = logging.getLogger(__name__)


def configured_source(client: httpx.Client) -> tuple[str, ResumeConnector]:
    kind = environ.get("RESUME_CONNECTOR", "local")
    if kind == "local":
        local = LocalFolderConnector(Path(environ.get("RESUME_LOCAL_ROOT", "data/resumes")))
        identity = str(local.root)
        connector: ResumeConnector = local
    elif kind == "onedrive":
        credential = OneDriveCredentials.configured()
        drive = environ["ONEDRIVE_DRIVE_ID"]
        folder = environ["ONEDRIVE_FOLDER_ID"]
        connector = OneDriveConnector(client, credential.access_token, drive, folder)
        identity = f"{drive}/{folder}"
    else:
        raise ValueError("Choose local or onedrive as RESUME_CONNECTOR")
    return sha256(f"{kind}:{identity}".encode()).hexdigest(), connector


def run_queue(
    sessions: sessionmaker[Session], key: str, connector: ResumeConnector,
    provider: LLMProvider | None = None,
) -> bool:
    with sessions.begin() as db:
        job = claim(db, work_kind(key), datetime.now(UTC), lease=timedelta(minutes=15))
        if job is None:
            return False
        job_id, token, payload = job.id, job.lease_token, job.payload
    if token is None:
        raise RuntimeError("Worker did not receive a lease")
    try:
        with sessions() as db:
            ingest(db, connector, UUID(payload["file_id"]), ResumeItem(
                payload["item_id"], payload["name"], payload["version"]
            ), provider)
            if finish(db, job_id, token, datetime.now(UTC)):
                db.commit()
    except Exception as exc:  # noqa: BLE001 - isolate document failures at the queue boundary
        logger.warning("Resume job %s failed with %s", job_id, type(exc).__name__)
        detail = f"Resume processing failed ({type(exc).__name__})"
        if isinstance(exc, OSError):
            detail = "Cannot read file. Check OneDrive sync, network connectivity and read access."
        elif isinstance(exc, ExtractionError):
            detail = str(exc)
        with sessions.begin() as db:
            finish(db, job_id, token, datetime.now(UTC),
                   error=detail, max_attempts=1 if isinstance(connector, LocalFolderConnector) else 5)
    return True


def confirm_bulk(sessions: sessionmaker[Session], key: str) -> None:
    email = normalize_email(input("Administrator email: "))
    password = getpass("Administrator password: ")
    with sessions.begin() as db:
        account = db.scalar(select(Account).where(Account.email == email))
        if (account is None or not account.active or account.role != Role.ADMIN
                or not verify_password(password, account.password_hash)):
            raise SystemExit("Administrator authorization required")
        source = db.get(ImportSource, key, with_for_update=True)
        if source is None:
            raise SystemExit("Run the pilot first")
        approve_bulk(db, source)
        log_event(db, "bulk_resume_import_approved", account.id)


def run_sync(sessions: sessionmaker[Session], key: str, connector: ResumeConnector) -> None:
    limit = int(environ.get("RESUME_PILOT_LIMIT", "100"))
    if not 1 <= limit <= 500:
        raise ValueError("Pilot limit must be between 1 and 500")
    with sessions.begin() as db:
        source = db.get(ImportSource, key, with_for_update=True)
        if source is None:
            source = ImportSource(key=key, pilot_limit=limit, bulk_approved=False, pilot_jobs=0)
            db.add(source)
        progress = plan_sync(db, source, connector, environ.get("RESUME_PILOT_FOLDER"))
    logger.info(
        "Resume scan queued %d, skipped %d unchanged and removed %d",
        progress.queued, progress.unchanged, progress.deleted,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("run", "once", "approve-bulk", "status"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    url = database_url()
    if url is None:
        raise SystemExit("Configure the database first")
    sessions = make_sessions(url)
    with httpx.Client(timeout=30, trust_env=False) as client:
        key, connector = configured_source(client)
        if args.operation == "approve-bulk":
            confirm_bulk(sessions, key)
            return
        if args.operation == "status":
            with sessions() as db:
                counts = db.execute(
                    select(WorkItem.status, func.count()).where(WorkItem.kind == work_kind(key))
                    .group_by(WorkItem.status)
                )
                for status, count in counts:
                    print(f"{status}: {count}")
            return
        provider = None if environ.get("LLM_PROVIDER") == "disabled" else build_provider(client)
        next_scan = 0.0
        interval = max(60, int(environ.get("RESUME_SYNC_INTERVAL", "900")))
        while True:
            if monotonic() >= next_scan:
                try:
                    run_sync(sessions, key, connector)
                except (OSError, RuntimeError, httpx.HTTPError) as exc:
                    logger.warning("Resume discovery failed (%s)", type(exc).__name__)
                    if args.operation == "once":
                        raise
                next_scan = monotonic() + interval
            if not run_queue(sessions, key, connector, provider):
                if args.operation == "once":
                    return
                sleep(2)


if __name__ == "__main__":
    main()
