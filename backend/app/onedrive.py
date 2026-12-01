from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any
from urllib.parse import quote, urlsplit

import httpx

from app.connectors import Discovery, ResumeItem, supported

GRAPH = "https://graph.microsoft.com/v1.0"


class GraphUnavailable(RuntimeError):
    """Resume source could not be accessed."""


class OneDriveConnector:
    def __init__(
        self, client: httpx.Client, access_token: Callable[[], str], drive_id: str, folder_id: str
    ):
        self.client = client
        self.access_token = access_token
        self.drive = f"{GRAPH}/drives/{quote(drive_id, safe='')}"
        self.folder_id = folder_id

    def item_url(self, item_id: str) -> str:
        return f"{self.drive}/items/{quote(item_id, safe='')}"

    def headers(self, url: str) -> dict[str, str]:
        location = urlsplit(url)
        if location.scheme != "https" or location.netloc != "graph.microsoft.com":
            raise GraphUnavailable("Unexpected Microsoft Graph pagination URL")
        return {"Authorization": f"Bearer {self.access_token()}"}

    def get(self, url: str) -> httpx.Response:
        return self.client.get(url, headers=self.headers(url), follow_redirects=False)

    @staticmethod
    def require_success(response: httpx.Response) -> None:
        if not response.is_success:
            raise GraphUnavailable(f"Microsoft Graph request failed ({response.status_code})")

    def discover(self, cursor: str | None = None) -> Discovery:
        fresh_url = f"{self.item_url(self.folder_id)}/delta"
        url: str | None = cursor or fresh_url
        known: dict[str, ResumeItem] = {}
        final_cursor = None
        snapshot = cursor is None
        while url:
            response = self.get(url)
            if response.status_code == 410 and url == cursor:
                return self.discover()
            if response.status_code in {400, 403, 404, 405, 501} and url == fresh_url:
                return self.walk()
            self.require_success(response)
            payload = response.json()
            for raw in payload["value"]:
                item = self.resume_item(raw, track_renames=not snapshot)
                if item is not None:
                    known[item.item_id] = item
                else:
                    known.pop(str(raw["id"]), None)
            final_cursor = payload.get("@odata.deltaLink")
            url = payload.get("@odata.nextLink")
        if not final_cursor:
            raise GraphUnavailable("Microsoft Graph did not return a synchronization cursor")
        return Discovery(tuple(known.values()), final_cursor, snapshot)

    def walk(self) -> Discovery:
        pending = [self.folder_id]
        discovered = []
        while pending:
            folder_id = pending.pop()
            url: str | None = f"{self.item_url(folder_id)}/children"
            while url:
                response = self.get(url)
                self.require_success(response)
                payload = response.json()
                for raw in payload["value"]:
                    if "folder" in raw:
                        pending.append(raw["id"])
                    elif item := self.resume_item(raw):
                        discovered.append(item)
                url = payload.get("@odata.nextLink")
        return Discovery(tuple(discovered), None, True)

    @staticmethod
    def resume_item(raw: dict[str, Any], *, track_renames: bool = False) -> ResumeItem | None:
        item_id = str(raw["id"])
        name = str(raw.get("name", ""))
        version = str(raw.get("cTag") or raw.get("eTag") or raw.get("lastModifiedDateTime") or "")
        deleted = "deleted" in raw
        if not deleted:
            if "file" not in raw:
                return None
            if not supported(name):
                if not track_renames:
                    return None
                deleted = True
        url = raw.get("webUrl")
        return ResumeItem(item_id, name, version, url if isinstance(url, str) else None, deleted)

    @contextmanager
    def open(self, item: ResumeItem) -> Iterator[Iterator[bytes]]:
        if item.deleted:
            raise ValueError("Cannot download a deleted resume")
        url = f"{self.item_url(item.item_id)}/content"
        with self.client.stream(
            "GET", url, headers=self.headers(url), follow_redirects=False
        ) as response:
            if response.status_code == 302:
                destination = response.headers.get("location", "")
                if urlsplit(destination).scheme != "https":
                    raise GraphUnavailable("Unexpected Microsoft Graph download URL")
                with self.client.stream("GET", destination, follow_redirects=False) as download:
                    self.require_success(download)
                    yield download.iter_bytes()
            else:
                self.require_success(response)
                yield response.iter_bytes()
