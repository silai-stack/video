from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from annual_party.client import from_env, map_status, video_url_from
from annual_party.cost import assert_within_cap, estimate_usd
from annual_party.jobs import find_inflight, find_success, fingerprint, save_job
from annual_party.media import inspect_media
from annual_party.payload import build_payload, media_ready_for_submit
from annual_party.settings import ENV_PATH, ROOT, Settings

TEST_SHOT = ROOT / "shots" / "test_5s.json"
CHAR_DIR = ROOT / "assets" / "characters"


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def build_request(shot_path: Path):
    config = load_yaml(ROOT / "config.yaml")
    shot = json.loads(shot_path.read_text(encoding="utf-8"))
    prompt = shot["prompt"]
    media_spec = shot.get("media") or []
    payload = build_payload(config, shot, prompt, media_spec)
    inspected = inspect_media(media_spec, ROOT)
    cost = estimate_usd(config, int(payload["duration"]))
    return config, shot, payload, prompt, media_spec, inspected, cost


def print_plan(config: dict, shot: dict, payload: dict, inspected: list, cost: dict) -> None:
    print("=== 即将提交的参数（尚未调用付费生成） ===")
    print(
        json.dumps(
            {
                "shot_id": shot["id"],
                "model": payload["model"],
                "endpoint": config.get("base_url"),
                "payload_keys": list(payload.keys()),
                "duration": payload["duration"],
                "resolution": payload["resolution"],
                "ratio": payload["ratio"],
                "reference_files": inspected,
                "cost": cost,
                "output_dir": str(ROOT / config.get("output_dir", "output/test")),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print("--- 提示词 ---")
    print(shot["prompt"])


def _model_ids(raw: dict) -> list[str]:
    ids = []
    if isinstance(raw, dict):
        data = raw.get("data") or raw.get("models") or raw.get("items") or []
        if isinstance(data, list):
            for item in data:
                if isinstance(item, str):
                    ids.append(item)
                elif isinstance(item, dict):
                    mid = item.get("id") or item.get("model") or item.get("name")
                    if mid:
                        ids.append(str(mid))
        elif isinstance(data, dict):
            ids.extend(str(k) for k in data.keys())
    return ids


def check() -> int:
    settings = Settings.from_env()
    config = load_yaml(ROOT / "config.yaml")
    print("=== 配置检查 ===")
    print(json.dumps(settings.public_dict(), ensure_ascii=False, indent=2))
    print(f"config.yaml model={config.get('model')} max_spend_usd={config.get('max_spend_usd')}")
    print(f"config.yaml {config.get('duration')}s {config.get('resolution')} {config.get('ratio')}")
    missing = settings.missing()
    if config.get("model") not in {"muse-video-2.0", "muse-video"}:
        missing.append(f"config.yaml model={config.get('model')}，当前要求 muse-video-2.0")
    if float(config.get("max_spend_usd", 0)) > 100:
        missing.append("max_spend_usd 不能超过 100")
    if not CHAR_DIR.exists():
        missing.append(f"缺少角色图目录 {CHAR_DIR}")
    else:
        names = sorted(p.name for p in CHAR_DIR.glob("*.png"))
        print(f"角色图目录: {CHAR_DIR}")
        print("角色图文件: " + (", ".join(names) if names else "(空)"))
        if "小李.png" not in names or "小李 三视图.png" not in names:
            missing.append("角色图目录缺少 小李.png 或 小李 三视图.png")
    if not TEST_SHOT.exists():
        missing.append(f"缺少测试分镜 {TEST_SHOT}")

    if TEST_SHOT.exists():
        config, shot, payload, prompt, media_spec, inspected, cost = build_request(TEST_SHOT)
        print_plan(config, shot, payload, inspected, cost)
        if not cost["within_cap"]:
            missing.append(f"测试任务预计 ${cost['estimated_usd']} 超过上限 ${cost['max_spend_usd']}")
        for item in inspected:
            if item.get("path") and not item.get("exists"):
                missing.append(f"缺少参考图 {ROOT / item['path']}")
        ready_problems = media_ready_for_submit(media_spec, payload)
        if ready_problems:
            print("素材提示（不影响本次连通性检查，但 --confirm 生成前必须解决）:")
            for item in ready_problems:
                print(f"  - {item}")

    if missing:
        print("检查未通过:")
        for item in missing:
            print(f"  - {item}")
        if not ENV_PATH.exists():
            print(f"请复制 {ROOT / '.env.example'} 为 {ENV_PATH} 并填写 TOKENFREE_API_KEY。")
        print("本次未提交付费任务。")
        return 1

    print("=== 接口连通性（GET /v1/models，不计费） ===")
    try:
        client = from_env()
        raw = client.list_models()
        ids = _model_ids(raw)
        print("models HTTP 成功")
        print("可用模型: " + (", ".join(ids) if ids else json.dumps(raw, ensure_ascii=False)[:800]))
        if ids and "muse-video-2.0" not in ids and "muse-video" not in ids:
            print("警告: 当前 Key 的模型列表里没有 muse-video-2.0")
    except Exception as exc:
        print(f"模型列表请求失败: {exc}")
        print("本次未提交付费任务。")
        return 1

    print("检查通过：密钥已读取，模型列表可访问。本次未提交付费任务。")
    print("确认生成后再运行:")
    print("  python -m annual_party.cli generate shots/test_5s.json --confirm")
    return 0


def generate(shot_path: Path, confirm: bool, force: bool) -> None:
    config, shot, payload, prompt, media_spec, inspected, cost = build_request(shot_path)
    print_plan(config, shot, payload, inspected, cost)
    assert_within_cap(cost)
    problems = media_ready_for_submit(media_spec, payload)
    if problems:
        print("还不能提交:")
        for item in problems:
            print(f"  - {item}")
        print("本次未提交付费任务。")
        return

    fp_payload = {"payload": payload, "media": inspected}
    fp = fingerprint(fp_payload)
    jobs_dir = ROOT / "jobs"
    existing = find_success(jobs_dir, fp)
    if existing and not force:
        print(f"已有相同成功任务，禁止自动重复提交: {existing.get('video_path')}")
        return
    inflight = find_inflight(jobs_dir, fp)
    if inflight and not force:
        print(f"已有进行中任务，禁止自动重复提交: task_id={inflight.get('task_id')} status={inflight.get('status')}")
        return
    if not confirm:
        print("未加 --confirm，不提交付费任务。")
        print(f"  python -m annual_party.cli generate {shot_path} --confirm")
        return

    client = from_env()
    record = {
        "shot_id": shot["id"],
        "fingerprint": fp,
        "status": "SUBMITTING",
        "payload": payload,
        "cost": cost,
        "prompt": prompt,
    }
    submitted = client.submit(payload)
    task_id = submitted.get("id") or submitted.get("task_id") or submitted.get("request_id")
    if not task_id:
        raise RuntimeError(f"创建响应没有任务编号，请先核对控制台，勿重复创建: {submitted}")
    record.update(
        {
            "status": "PENDING",
            "task_id": task_id,
            "submit_response": submitted,
            "query_expires_at": submitted.get("query_expires_at"),
        }
    )
    save_job(jobs_dir, record)
    result = client.wait(
        task_id,
        config["poll_interval_seconds"],
        config["poll_timeout_seconds"],
        submitted.get("query_expires_at"),
    )
    status = map_status(result)
    record["poll_response"] = result
    record["status"] = status
    save_job(jobs_dir, record)
    if status != "SUCCEEDED":
        raise RuntimeError(f"生成失败，未自动重试: {result}")
    video_url = video_url_from(result)
    if not video_url:
        raise RuntimeError(f"成功响应缺少成片地址: {result}")
    dest = ROOT / config.get("output_dir", "output/test") / f"{shot['id']}_{fp}.mp4"
    client.download(video_url, dest)
    record["video_url"] = video_url
    record["video_path"] = str(dest)
    save_job(jobs_dir, record)
    print(f"下载完成: {dest}")


def main() -> None:
    parser = argparse.ArgumentParser(description="年会短剧 造片工厂 Muse 2.0 生成")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="检查 .env、模型列表和测试任务参数，不提交生成")
    gen = sub.add_parser("generate", help="生成一个分镜")
    gen.add_argument("shot", type=Path, nargs="?", default=TEST_SHOT)
    gen.add_argument("--confirm", action="store_true", help="确认后才提交付费任务")
    gen.add_argument("--force", action="store_true", help="仅在你明确要求重跑时覆盖已有任务")
    args = parser.parse_args()
    if args.cmd == "check":
        raise SystemExit(check())
    if args.cmd == "generate":
        generate(args.shot, args.confirm, args.force)


if __name__ == "__main__":
    main()
