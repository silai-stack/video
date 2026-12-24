from __future__ import annotations

from pathlib import Path
from typing import Any

import requests

MAX_FILE_BYTES = 40 * 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".heic", ".heif", ".tif", ".tiff"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".webm", ".3gp"}
AUDIO_SUFFIXES = {".wav", ".mp3"}


def _kind(item: dict) -> str:
    media_type = str(item.get("type", "")).lower()
    if "video" in media_type:
        return "video"
    if "audio" in media_type:
        return "audio"
    return "image"


def local_path(item: dict, base_dir: Path) -> Path | None:
    if not item.get("path"):
        return None
    return (base_dir / item["path"]).resolve()


def inspect_media(items: list[dict], base_dir: Path) -> list[dict[str, Any]]:
    inspected = []
    total = 0
    for item in items:
        kind = _kind(item)
        url = str(item.get("url") or "").strip()
        path = local_path(item, base_dir)
        size = None
        exists = None
        suffix = ""
        if path:
            exists = path.exists()
            if exists:
                size = path.stat().st_size
                total += size
                suffix = path.suffix.lower()
        inspected.append(
            {
                "type": item.get("type"),
                "role": item.get("role"),
                "path": item.get("path"),
                "kind": kind,
                "exists": exists,
                "size_bytes": size,
                "url": url or None,
                "public_https": url.startswith("https://"),
            }
        )
        if path and exists:
            allowed = {"image": IMAGE_SUFFIXES, "video": VIDEO_SUFFIXES, "audio": AUDIO_SUFFIXES}[kind]
            if suffix and suffix not in allowed:
                raise ValueError(f"不支持的{kind}格式: {path.name}")
            if size and size > MAX_FILE_BYTES:
                raise ValueError(f"{path.name} 超过 40 MiB")
    if total > MAX_TOTAL_BYTES:
        raise ValueError("参考文件合计超过 100 MiB")
    return inspected


def public_urls(items: list[dict], kind: str) -> list[str]:
    urls = []
    for item in items:
        if _kind(item) != kind:
            continue
        url = str(item.get("url") or "").strip()
        if url.startswith("https://"):
            urls.append(url)
        elif url:
            raise ValueError(f"素材必须是免登录 HTTPS 直链: {url[:80]}")
    return urls


def probe_https(url: str, timeout: int = 20) -> dict[str, Any]:
    try:
        resp = requests.head(url, timeout=timeout, allow_redirects=True)
        if resp.status_code >= 400 or resp.status_code == 405:
            resp = requests.get(url, timeout=timeout, stream=True, allow_redirects=True)
            resp.close()
        return {"url": url, "ok": resp.status_code < 400, "status": resp.status_code}
    except requests.RequestException as exc:
        return {"url": url, "ok": False, "error": str(exc)}
