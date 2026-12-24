from __future__ import annotations


def estimate_usd(config: dict, duration: int) -> dict:
    model = config["model"]
    prices = config["pricing"][model]
    unit = prices.get("unit", "second")
    if unit == "request":
        usd = float(prices["usd_per_request"])
        per_second = None
    else:
        per_second = float(prices["usd_per_second"])
        usd = duration * per_second
    cap = float(config.get("max_spend_usd", 100))
    return {
        "model": model,
        "resolution": config.get("resolution"),
        "duration_seconds": duration,
        "unit": unit,
        "price_usd_per_second": per_second,
        "estimated_usd": round(usd, 4),
        "max_spend_usd": cap,
        "within_cap": usd <= cap,
        "note": "刊例价估算，美元；实际以造片工厂账单为准。未加 --confirm 不会提交。",
    }


def assert_within_cap(cost: dict) -> None:
    if not cost.get("within_cap"):
        raise ValueError(
            f"预计费用 ${cost['estimated_usd']} 超过上限 ${cost['max_spend_usd']}，已拒绝提交"
        )
