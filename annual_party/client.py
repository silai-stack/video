from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

from annual_party.settings import Settings

DONE = {"done", "completed"}
FAILED = {"failed", "cancelled", "canceled", "expired", "deleted", "interrupted", "recovery_required"}
PENDING = {"queued", "pending", "processing", "in_progress", "running", "submitted"}


class FactoryVideoClient:
    def __init__(self, settings: Settings) -> None:
        missing = settings.missing()
        if missing:
            raise ValueError("配置不完整: " + "; ".join(missing))
        self.settings = settings
        self.session = requests.Session()

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.settings.api_key}",
            "Content-Type": "application/json",
        }

    def request_json(self, method: str, path: str, payload: dict | None = None, timeout: tuple[int, int] = (10, 120)) -> dict:
        url = self.settings.base_url + path
        response = self.session.request(
            method,
            url,
            headers=self._headers(),
            json=payload,
            timeout=timeout,
            allow_redirects=False,
        )
        if 300 <= response.status_code < 400:
            raise RuntimeError("接口返回重定向，请核对 Base URL，勿向其他站点转发 Key")
        try:
            data = response.json()
        except ValueError:
            data = {"raw": response.text[:500]}
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code}: {data}")
        if not isinstance(data, dict):
            raise RuntimeError(f"响应不是 JSON 对象: {data}")
        return data

    def list_models(self) -> dict:
        return self.request_json("GET", "/v1/models", timeout=(10, 30))

    def submit(self, payload: dict[str, Any]) -> dict:
        try:
            return self.request_json("POST", "/v1/videos", payload)
        except requests.RequestException as exc:
            raise RuntimeError("创建结果未确认。请先在控制台核对原任务，勿直接重跑创建") from exc

    def get_task(self, task_id: str) -> dict:
        return self.request_json("GET", "/v1/videos/" + quote(task_id, safe=""), timeout=(10, 30))

    def wait(self, task_id: str, interval: int = 10, timeout: int = 1800, query_expires_at: str | None = None) -> dict:
        deadline = time.monotonic() + timeout
        if query_expires_at:
            expiry = datetime.fromisoformat(query_expires_at.replace("Z", "+00:00"))
            remaining = (expiry - datetime.now(timezone.utc)).total_seconds()
            deadline = min(deadline, time.monotonic() + remaining)
        delay = max(interval, 8)
        last: dict = {}
        while time.monotonic() < deadline:
            try:
                last = self.get_task(task_id)
            except RuntimeError as exc:
                message = str(exc)
                if "HTTP 410" in message:
                    raise RuntimeError(f"任务或文件已过期，停止查询 {task_id}") from exc
                if "HTTP 429" in message or "HTTP 5" in message:
                    time.sleep(min(delay, max(0, deadline - time.monotonic())))
                    delay = min(delay * 2, 40)
                    continue
                raise
            except (requests.Timeout, requests.ConnectionError):
                time.sleep(delay)
                delay = min(delay * 2, 40)
                continue
            if last.get("stop_polling"):
                raise RuntimeError(f"服务端要求停止查询 {task_id}")
            status = str(last.get("status", "")).lower()
            print(f"task {task_id} status={status}")
            if status in DONE or status in FAILED:
                return last
            if status and status not in PENDING:
                raise RuntimeError(f"未知状态 {status}，保留任务编号 {task_id}")
            time.sleep(interval)
            delay = interval
        raise TimeoutError(f"已到等待上限或查询截止时间: {task_id} last={last}")

    def download(self, url: str, dest: Path) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with requests.get(url, stream=True, timeout=300) as resp:
            resp.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in resp.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)


def from_env() -> FactoryVideoClient:
    return FactoryVideoClient(Settings.from_env())


def video_url_from(state: dict) -> str | None:
    video = state.get("video") or {}
    if isinstance(video, dict) and video.get("url"):
        return video["url"]
    return state.get("video_url") or state.get("url")


def map_status(state: dict) -> str:
    status = str(state.get("status", "")).lower()
    if status in DONE:
        return "SUCCEEDED"
    if status in FAILED:
        return "FAILED"
    if status in PENDING or not status:
        return "PENDING"
    return status.upper()
