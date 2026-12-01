from getpass import getpass

from sqlalchemy import select

from app.accounts import Account, Role
from app.auth import log_event, normalize_email
from app.passwords import hash_password
from app.settings import database_url, make_sessions


def main() -> None:
    url = database_url()
    if url is None:
        raise SystemExit("Configure the database first")
    try:
        email = normalize_email(input("Admin email: "))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    password = getpass("Admin password: ")
    if not 12 <= len(password) <= 256 or getpass("Confirm password: ") != password:
        raise SystemExit("Use a matching password between 12 and 256 characters")
    with make_sessions(url)() as db:
        if db.scalar(select(Account.id).where(Account.role == Role.ADMIN)) is not None:
            raise SystemExit("An administrator already exists")
        account = Account(email=email, password_hash=hash_password(password), role=Role.ADMIN)
        db.add(account)
        db.flush()
        log_event(db, "admin_bootstrapped", subject_id=account.id)
        db.commit()


if __name__ == "__main__":
    main()
