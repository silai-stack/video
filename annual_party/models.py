from __future__ import annotations

# 最短秒、最长秒、分辨率（首项默认）、画幅
LIMITS: dict[str, tuple[int, int, list[str], str]] = {
    "muse-video-2.0": (
        1,
        60,
        ["720p"],
        "16:9 9:16 21:9 1:1 4:3 3:4 3:2 2:3 4:5 5:4 16:10 1:2 9:21",
    ),
    "omni-1.2-flash": (3, 15, ["720p"], "16:9 9:16"),
    "seedance-2.5": (4, 30, ["480p", "720p"], "16:9 9:16 1:1 4:3 3:4 21:9 auto"),
    "wan3-t": (4, 20, ["720p", "480p"], "16:9 9:16 1:1 4:3 3:4"),
    "magi-2": (4, 12, ["1080p"], "16:9 9:16 1:1 4:3 3:4"),
}
LIMITS["muse-video"] = LIMITS["muse-video-2.0"]

MUSE_MODELS = {"muse-video-2.0", "muse-video"}
FIRST_LAST_MODELS = {"seedance-2.5", "wan3-t"}


def normalize_resolution(value: str) -> str:
    text = str(value).strip().lower()
    if text.endswith("p") and text[:-1].isdigit():
        return text
    if text.isdigit():
        return f"{text}p"
    return text


def validate_settings(model: str, duration: int, resolution: str, ratio: str) -> None:
    if model not in LIMITS:
        raise ValueError(f"不支持的模型: {model}")
    lo, hi, resolutions, ratios = LIMITS[model]
    resolution = normalize_resolution(resolution)
    if not lo <= duration <= hi:
        raise ValueError(f"{model} 时长须在 {lo}–{hi} 秒，当前 {duration}")
    if resolution not in resolutions:
        raise ValueError(f"{model} 分辨率须为 {resolutions}，当前 {resolution}")
    if ratio not in ratios.split():
        raise ValueError(f"{model} 不支持画幅 {ratio}")
    if model == "omni-1.2-flash" and duration > 10 and ratio != "9:16":
        raise ValueError("Omni 11–15 秒只支持 9:16")
