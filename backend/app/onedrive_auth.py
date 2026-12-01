from os import environ, replace
from pathlib import Path
from tempfile import NamedTemporaryFile

import msal  # type: ignore[import-untyped]
from cryptography.fernet import Fernet

from app.onedrive import GraphUnavailable


class OneDriveCredentials:
    def __init__(self, client_id: str, authority: str, cache_path: Path, key: str, scope: str):
        if scope not in {"Files.Read", "Files.Read.All"}:
            raise ValueError("Use a read-only Microsoft Graph scope")
        self.cache_path = cache_path
        self.cipher = Fernet(key.encode("ascii"))
        self.cache = msal.SerializableTokenCache()
        if cache_path.is_file():
            self.cache.deserialize(self.cipher.decrypt(cache_path.read_bytes()).decode("utf-8"))
        self.client = msal.PublicClientApplication(
            client_id, authority=authority, token_cache=self.cache
        )
        self.scopes = [scope]

    @classmethod
    def configured(cls) -> "OneDriveCredentials":
        return cls(
            environ["ONEDRIVE_CLIENT_ID"],
            environ.get("ONEDRIVE_AUTHORITY", "https://login.microsoftonline.com/consumers"),
            Path(environ.get("ONEDRIVE_TOKEN_CACHE", "data/onedrive-token.bin")),
            environ["ONEDRIVE_TOKEN_KEY"],
            environ.get("ONEDRIVE_SCOPE", "Files.Read"),
        )

    def save(self) -> None:
        if not self.cache.has_state_changed:
            return
        self.cache_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with NamedTemporaryFile(dir=self.cache_path.parent, delete=False) as output:
            temporary_path = Path(output.name)
            output.write(self.cipher.encrypt(self.cache.serialize().encode("utf-8")))
        try:
            replace(temporary_path, self.cache_path)
        finally:
            temporary_path.unlink(missing_ok=True)

    def access_token(self) -> str:
        accounts = self.client.get_accounts()
        if len(accounts) != 1:
            raise GraphUnavailable("Connect one authorized Microsoft account first")
        result = self.client.acquire_token_silent(self.scopes, account=accounts[0])
        self.save()
        token = result.get("access_token") if result else None
        if not isinstance(token, str):
            raise GraphUnavailable("Microsoft account must be reconnected")
        return token

    def connect(self) -> None:
        flow = self.client.initiate_device_flow(scopes=self.scopes)
        if "user_code" not in flow:
            raise GraphUnavailable("Microsoft device sign-in could not be initialized")
        print(flow["message"], flush=True)
        result = self.client.acquire_token_by_device_flow(flow)
        if "access_token" not in result:
            raise GraphUnavailable("Microsoft device sign-in failed")
        self.save()


if __name__ == "__main__":
    OneDriveCredentials.configured().connect()
