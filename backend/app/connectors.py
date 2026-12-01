import os
import stat
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from os import walk
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO, Protocol

RESUME_EXTENSIONS = frozenset({".pdf", ".docx", ".doc", ".png", ".jpg", ".jpeg", ".tif", ".tiff"})
MAX_RESUME_BYTES = 50 * 1024 * 1024


@dataclass(frozen=True)
class ResumeItem:
    item_id: str
    name: str
    version: str
    web_url: str | None = None
    deleted: bool = False
    cloud_only: bool = False


@dataclass(frozen=True)
class Discovery:
    items: tuple[ResumeItem, ...]
    cursor: str | None
    complete_snapshot: bool


class ResumeConnector(Protocol):
    def discover(self, cursor: str | None = None) -> Discovery: ...

    def open(self, item: ResumeItem) -> AbstractContextManager[Iterator[bytes]]: ...


def supported(name: str) -> bool:
    return Path(name).suffix.lower() in RESUME_EXTENSIONS


class LocalFolderConnector:
    def __init__(self, root: Path):
        if os.name == "nt":
            absolute = str(root.absolute())
            if not absolute.startswith("\\\\?\\"):
                absolute = ("\\\\?\\UNC\\" + absolute[2:] if absolute.startswith("\\\\")
                            else "\\\\?\\" + absolute)
            root = Path(absolute)
        self.root = root.resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("Resume source must be a directory")

    def discover(self, cursor: str | None = None) -> Discovery:
        return self.discover_folder(self.root)

    def discover_folder(self, folder_root: Path) -> Discovery:
        folder_root = folder_root.resolve(strict=True)
        if not folder_root.is_relative_to(self.root):
            raise ValueError("Invalid pilot directory")
        discovered = []

        def raise_walk_error(error: OSError) -> None:
            raise error

        for folder, subfolders, filenames in walk(folder_root, onerror=raise_walk_error):
            subfolders[:] = sorted(
                name for name in subfolders if not name.startswith(".")
                and name.casefold() not in {"$recycle.bin", "recycler", "recycled", "recycle bin"}
                and not (Path(folder) / name).is_symlink()
                and not getattr(os.path, "isjunction", lambda _: False)(Path(folder) / name)
                and not (getattr((Path(folder) / name).stat(), "st_file_attributes", 0)
                         & stat.FILE_ATTRIBUTE_HIDDEN)
            )
            for name in sorted(filenames):
                path = Path(folder) / name
                if path.is_symlink() or name.startswith(("~$", ".")) or path.suffix.lower() not in {".pdf", ".doc", ".docx"}:
                    continue
                identity = path.relative_to(self.root).as_posix()
                try:
                    info = path.stat()
                    attributes = getattr(info, "st_file_attributes", 0)
                    cloud = bool(attributes & (0x1000 | 0x40000 | 0x400000))
                    version = f"{info.st_mtime_ns}:{info.st_size}"
                except OSError:
                    cloud, version = False, "unreadable"
                discovered.append(ResumeItem(identity, name, version, cloud_only=cloud))
        return Discovery(tuple(discovered), None, True)

    @contextmanager
    def open(self, item: ResumeItem) -> Iterator[Iterator[bytes]]:
        path = (self.root / item.item_id).resolve(strict=True)
        if not path.is_relative_to(self.root) or not path.is_file() or item.deleted:
            raise ValueError("Invalid resume source path")
        with path.open("rb") as source:
            yield read_chunks(source)


def read_chunks(source: BinaryIO) -> Iterator[bytes]:
    while chunk := source.read(65536):
        yield chunk


@contextmanager
def temporary_resume(
    connector: ResumeConnector, item: ResumeItem, limit: int = MAX_RESUME_BYTES
) -> Iterator[Path]:
    suffix = Path(item.name).suffix.lower()
    if suffix not in RESUME_EXTENSIONS or item.deleted:
        raise ValueError("Unsupported resume document")
    with TemporaryDirectory(prefix="ats-resume-") as directory:
        path = Path(directory) / f"resume{suffix}"
        with connector.open(item) as chunks, path.open("wb") as destination:
            total = 0
            for chunk in chunks:
                total += len(chunk)
                if total > limit:
                    raise ValueError("Resume exceeds the configured document size limit")
                destination.write(chunk)
        yield path
