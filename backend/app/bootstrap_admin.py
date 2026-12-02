from getpass import getpass
from os import environ

from sqlalchemy import select

from app.accounts import Account, Role
from app.auth import log_event, normalize_email
from app.passwords import hash_password
from app.settings import database_url, make_sessions


def require_team_admin() -> None:
    url = database_url()
    if url is None:
        raise SystemExit("Configure the database first")
    with make_sessions(url)() as db:
        admin_id = db.scalar(select(Account.id).where(
            Account.role == Role.ADMIN, Account.active.is_(True), Account.email != "admin@example.test"
        ))
    if admin_id is None:
        raise SystemExit("Run start-team.ps1 -SetupAdmin before starting team mode")


def main() -> None:
    url = database_url()
    if url is None:
        raise SystemExit("Configure the database first")
    try:
        email = normalize_email(input("Admin email: "))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    team = environ.get("TEAM_MODE", "0").lower() in {"1", "true"}
    if team and email == "admin@example.test":
        raise SystemExit("Use your team administrator email")
    password = getpass("Admin password: ")
    if not 12 <= len(password) <= 256 or getpass("Confirm password: ") != password:
        raise SystemExit("Use a matching password between 12 and 256 characters")
    if team and (len(password.strip()) < 15 or len(set(password)) < 5):
        raise SystemExit("Use a passphrase with 15 characters and 5 distinct characters")
    with make_sessions(url)() as db:
        admins = select(Account.id).where(Account.role == Role.ADMIN, Account.active.is_(True))
        if team:
            admins = admins.where(Account.email != "admin@example.test")
        if db.scalar(admins) is not None:
            raise SystemExit("An administrator already exists")
        account = Account(email=email, password_hash=hash_password(password), role=Role.ADMIN)
        db.add(account)
        db.flush()
        log_event(db, "admin_bootstrapped", subject_id=account.id)
        db.commit()


if __name__ == "__main__":
    main()
