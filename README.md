# 年会短剧 · 造片工厂 Muse 2.0

用造片工厂统一视频接口，默认模型 `muse-video-2.0`。密钥只放在 `.env`。

## 配置

```powershell
copy .env.example .env
```

填写 `TOKENFREE_API_KEY`。

接口：`https://creative.tokenfree.dev`  
创建：`POST /v1/videos`  
查询：`GET /v1/videos/{id}`  
参考素材必须是免登录 HTTPS 直链。本地 `assets/characters/` 只用于核对角色图，不能直接上传。

单次任务刊例价上限 **$100**（`config.yaml` 的 `max_spend_usd`）。5 秒 Muse 约 **$0.15**。

## 检查（不扣费）

```powershell
python -m pip install -r requirements.txt
python -m annual_party.cli check
```

会请求 `GET /v1/models`，并打印测试任务参数。不加 `--confirm` 不会创建视频。

## 测试任务（等你确认后再生成）

```powershell
python -m annual_party.cli generate shots/test_5s.json
python -m annual_party.cli generate shots/test_5s.json --confirm
```

成功视频保存到 `output/test/`。相同任务不会自动重复提交。
