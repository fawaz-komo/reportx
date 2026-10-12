"""Secure evidence file storage.

* Files live under STORAGE_DIR (outside any publicly served directory).
* On-disk names are server-generated (`<assessment_id>/<random hex>`); user input never reaches a path.
* The extension must be on an allow-list AND the content must match (magic bytes for binary formats,
  strict UTF-8 without NUL bytes for text/code/log formats). Client-supplied content types are ignored.
* Active content formats (HTML is stored as inert text, SVG is not accepted at all).
"""

from __future__ import annotations

import codecs
import hashlib
import logging
import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import UploadFile

from app.core.config import Settings
from app.core.errors import PayloadTooLarge, ValidationFailed

logger = logging.getLogger("reportx.storage")

CHUNK = 1024 * 1024

BINARY_TYPES: dict[str, tuple[str, bytes]] = {
    "png": ("image/png", b"\x89PNG\r\n\x1a\n"),
    "jpg": ("image/jpeg", b"\xff\xd8\xff"),
    "jpeg": ("image/jpeg", b"\xff\xd8\xff"),
    "pdf": ("application/pdf", b"%PDF-"),
}

TEXT_EXTENSIONS = {
    "txt", "log", "md", "csv", "tsv", "json", "xml", "yaml", "yml", "ini", "conf", "cfg", "toml", "out", "nmap",
    "gnmap", "html", "htm", "http", "req", "resp", "sql", "sh", "bash", "ps1", "bat", "py", "js", "ts", "php",
    "rb", "go", "rs", "java", "c", "h", "cpp", "cs", "pl", "lua", "diff", "patch",
}

ALLOWED_EXTENSIONS = sorted(set(BINARY_TYPES) | TEXT_EXTENSIONS)
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


@dataclass
class StoredFile:
    storage_key: str
    filename: str
    content_type: str
    size_bytes: int
    sha256: str


def sanitize_filename(name: str | None) -> str:
    """Return a safe display filename (no path components, control characters or leading dots)."""
    name = (name or "").replace("\\", "/").split("/")[-1]
    name = _CONTROL.sub("", name).strip().strip(".")
    name = re.sub(r"\s+", " ", name)
    if not name:
        return "evidence"
    if len(name) > 255:
        stem, dot, ext = name.rpartition(".")
        ext = ext[:20]
        name = (stem[: 255 - len(ext) - 1] + "." + ext) if dot else name[:255]
    return name


def extension_of(filename: str) -> str:
    return filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


def preview_kind(content_type: str) -> str:
    if content_type.startswith("image/"):
        return "image"
    if content_type == "text/plain":
        return "text"
    return "none"


def storage_root(settings: Settings) -> Path:
    root = settings.storage_dir.resolve()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    return root


def path_for_key(settings: Settings, key: str) -> Path:
    root = storage_root(settings)
    path = (root / key).resolve()
    if root != path and root not in path.parents:  # defence in depth against a corrupted key
        raise ValidationFailed("Invalid storage location.")
    return path


async def store_upload(settings: Settings, upload: UploadFile, assessment_id: str) -> StoredFile:
    filename = sanitize_filename(upload.filename)
    ext = extension_of(filename)
    if ext not in BINARY_TYPES and ext not in TEXT_EXTENSIONS:
        raise ValidationFailed(
            f"Files of type '.{ext or '?'}' are not accepted. Allowed: {', '.join(ALLOWED_EXTENSIONS)}.", field="file"
        )

    root = storage_root(settings)
    incoming = root / ".incoming"
    incoming.mkdir(exist_ok=True, mode=0o700)
    tmp_path = incoming / uuid.uuid4().hex
    digest = hashlib.sha256()
    size = 0
    head = b""
    decoder = codecs.getincrementaldecoder("utf-8")() if ext in TEXT_EXTENSIONS else None

    try:
        with open(tmp_path, "wb") as out:
            while True:
                chunk = await upload.read(CHUNK)
                if not chunk:
                    break
                size += len(chunk)
                if size > settings.max_upload_bytes:
                    raise PayloadTooLarge(f"File exceeds the maximum size of {settings.max_upload_mb} MB.")
                if len(head) < 16:
                    head = (head + chunk)[:16]
                if decoder is not None:
                    if b"\x00" in chunk:
                        raise ValidationFailed("Text evidence must not contain binary (NUL) bytes.", field="file")
                    try:
                        decoder.decode(chunk, final=False)
                    except UnicodeDecodeError:
                        raise ValidationFailed("Text evidence must be valid UTF-8.", field="file")
                digest.update(chunk)
                out.write(chunk)
        if size == 0:
            raise ValidationFailed("The file is empty.", field="file")
        if decoder is not None:
            try:
                decoder.decode(b"", final=True)
            except UnicodeDecodeError:
                raise ValidationFailed("Text evidence must be valid UTF-8.", field="file")
            content_type = "text/plain"
        else:
            content_type, magic = BINARY_TYPES[ext]
            if not head.startswith(magic):
                raise ValidationFailed(f"The file content does not look like a real .{ext} file.", field="file")

        key = f"{assessment_id}/{uuid.uuid4().hex}"
        final_path = path_for_key(settings, key)
        final_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, final_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()

    return StoredFile(
        storage_key=key, filename=filename, content_type=content_type, size_bytes=size, sha256=digest.hexdigest()
    )


def delete_files(settings: Settings, keys: list[str]) -> None:
    for key in keys:
        try:
            path = path_for_key(settings, key)
            path.unlink(missing_ok=True)
            parent = path.parent
            if parent != storage_root(settings) and not any(parent.iterdir()):
                parent.rmdir()
        except Exception:  # pragma: no cover - best effort; never leak paths to the client
            logger.warning("Could not remove stored evidence file", extra={"storage_key": key})
