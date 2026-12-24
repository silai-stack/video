from __future__ import annotations

from typing import Any

from annual_party.media import public_urls
from annual_party.models import FIRST_LAST_MODELS, MUSE_MODELS, normalize_resolution, validate_settings


def build_payload(config: dict, shot: dict, prompt: str, media_spec: list[dict]) -> dict[str, Any]:
    model = shot.get("model") or config["model"]
    duration = int(shot.get("duration", config["duration"]))
    resolution = normalize_resolution(shot.get("resolution", config["resolution"]))
    ratio = shot.get("ratio", config["ratio"])
    validate_settings(model, duration, resolution, ratio)

    payload: dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "duration": duration,
        "resolution": resolution,
        "ratio": ratio,
    }

    images = public_urls(media_spec, "image")
    videos = public_urls(media_spec, "video")
    audios = public_urls(media_spec, "audio")
    first = shot.get("input_reference") or shot.get("first_image_url")
    last = shot.get("last_frame") or shot.get("last_image_url")
    previous = shot.get("previous_video") or shot.get("previousVideo")
    video_mode = shot.get("video_mode") or shot.get("videoMode")

    if first:
        payload["input_reference"] = first
    if last:
        if model not in FIRST_LAST_MODELS:
            raise ValueError("尾帧只支持 seedance-2.5 和 wan3-t")
        payload["last_frame"] = last
        if images or videos or audios:
            raise ValueError("首尾帧模式不能同时传普通参考素材")
        return payload
    if previous:
        if model not in MUSE_MODELS:
            raise ValueError("续写只支持 muse-video-2.0")
        payload["previous_video"] = previous
    if video_mode:
        if model not in MUSE_MODELS:
            raise ValueError("video_mode 只支持 muse-video-2.0")
        payload["video_mode"] = video_mode
    if images:
        payload["reference_images"] = images
    if videos:
        payload["reference_videos"] = videos
    if audios:
        payload["reference_audios"] = audios
    return payload


def media_ready_for_submit(media_spec: list[dict], payload: dict) -> list[str]:
    problems = []
    for item in media_spec:
        url = str(item.get("url") or "").strip()
        if item.get("path") and not url.startswith("https://"):
            problems.append(f"{item['path']} 只有本地路径，造片工厂需要免登录 HTTPS 直链")
    if media_spec and not any(
        payload.get(key)
        for key in (
            "reference_images",
            "reference_videos",
            "reference_audios",
            "input_reference",
            "previous_video",
        )
    ):
        problems.append("分镜绑定了角色图，但请求里还没有可提交的 HTTPS 地址")
    return problems
