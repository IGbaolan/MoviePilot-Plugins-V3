# 癫影每日签到（`Dian115Signin`）

MoviePilot V3 插件：自动登录 [癫影](https://m.dian115.com) 并完成每日普通签到。

- 插件 ID：`Dian115Signin`
- 版本：`1.1.0`
- 目录：`plugins.v3/dian115signin/`
- 依赖：仅使用 MoviePilot V3 宿主已有的 `httpx2`；P-256 请求签名为纯 Python 实现

## 功能

- 使用癫影账号（邮箱）和密码登录 `https://m.dian115.com`，每次执行自动重新登录，不保存旧 Cookie。
- 复现网页端的浏览器安全流程：
  1. `GET /api/portal/auth/browser-challenge` 获取浏览器 proof；
  2. 在内存中生成 ECDSA P-256 密钥对，`POST /api/portal/auth/browser-session` 提交公钥换取签名会话；
  3. 对受保护请求附带 proof 以及 `X-Portal-Browser-TS / Nonce / Sig / Session / Version` 请求头（v2 签名原文由换行分隔，与网页端一致）；
  4. `POST /api/portal/auth/login` 登录，服务端通过 Cookie 保持登录态；
  5. `POST /api/portal/signin` 提交 `{"mode": "normal"}` 完成普通签到，不启用高风险翻倍模式。
- proof 或签名会话临近过期、以及站点返回 `browser_proof_required` / `browser_proof_invalid` 时会自动重建会话并重试一次。
- 正确识别签到成功、今日已签到（HTTP 409 `already_signed`）和真实失败；今日已签到时还会读取当前积分余额与连续签到天数。
- 普通签到本次积分可能为 0（空签）甚至为负数（站点规则），只要签到接口成功都记为“签到成功”，并记录本次积分变动、当前余额和连续天数。
- 与 RE0 插件一致的“使用 MoviePilot 代理”开关、五段 Cron、保存后立即执行一次、结果通知，以及最近 30 条执行记录页面。
- 配置页采用引导卡、分区设置与开关卡片；详情页采用状态 Hero、积分/连续签到/健康度指标卡、运行配置概览、状态徽章和历史记录表格，自动适配浅色、深色与透明主题。

## 界面预览

详情页：

![癫影每日签到详情页](../../docs/screenshots/dian115-page-dark.png)

配置页：

![癫影每日签到配置页](../../docs/screenshots/dian115-config-dark.png)

## 关于 OpenAPI Key

- 网页端 `https://m.dian115.com/openapiv2` 的文档说明：OpenAPI v2 的调用必须同时具备用户 OpenAPI Key **和已审批开发者应用 SDK**，业务 JSON 要经过 SDK 的 AES-GCM 封装并附带 HMAC proof；仅有一个 `dys_...` Key 不能直接调用 OpenAPI 的签到接口。
- 本插件走的是网页端自己的登录与 `/api/portal/signin` 接口，会自动完成浏览器 proof / P-256 请求签名，**不需要填写 OpenAPI Key**，也不需要开发者 SDK。插件配置里只填癫影账号和密码即可。

## 验证情况

- 已用真实账号登录成功，浏览器 proof、P-256 会话注册、请求签名均被站点接受。
- 当天已在网页端签到时，签到接口返回 HTTP 409 `{"code":"already_signed","msg":"今日已签到"}`，插件识别为“今日已签到”，并通过 `/api/portal/me` 获取当前积分与连续签到天数。
- 首次签到成功响应（`{"code":"ok","award":...,"base":...,"mode":"normal","new_balance":...,"streak":...}`）按站点实际返回结构解析，并有离线单元测试覆盖正积分、0 积分、负积分与失败场景。

## 配置项

| 字段 | 说明 |
| --- | --- |
| `enabled` | 启用插件并注册每日定时任务 |
| `email` | 癫影登录账号（邮箱） |
| `password` | 癫影登录密码。仅保存在 MoviePilot 插件配置中，用于每次执行时重新登录 |
| `cron` | 五段 Cron，默认 `10 8 * * *`（每天 08:10，按 MoviePilot 主机时区） |
| `use_proxy` | 是否使用 MoviePilot 系统代理，默认开启；关闭时强制直连 |
| `notify` | 是否通过 MoviePilot 通知渠道发送执行结果 |
| `onlyonce` | 保存配置后延迟 3 秒执行一次（执行后自动关掉该开关） |

## 代理注意事项

- 癫影站点需要海外网络访问；请先在 MoviePilot 系统设置中配置全局代理（`PROXY_HOST`），例如本机 Clash Verge 混合端口 `http://127.0.0.1:7890`，然后在插件里开启“使用 MoviePilot 代理”即可。
- MoviePilot 跑在 Docker 里时，容器内的 `127.0.0.1` 是容器自身，**不能**直连宿主机代理。MoviePilot 全局代理应填例如 `http://host.docker.internal:7890`（Windows/macOS Docker Desktop），或 `http://宿主机局域网IP:7890`，并确认代理允许局域网连接 / 宿主机防火墙放行该端口。
- 插件开启开关但 MoviePilot 未配置任何可用代理时，会记录警告并直连；关闭开关时即使 MoviePilot 或系统环境配了代理也不会使用。
- 癫影站点前面有 Cloudflare：若代理节点被拦截，页面 HTML 会返回 `Attention Required!`，插件会记录“被 Cloudflare 拦截”，此时请更换可用的代理节点后重试。

## 安装

本插件位于仓库 `plugins.v3/dian115signin/`。可通过 MoviePilot 的本地插件仓库功能安装（将仓库根目录加入 `PLUGIN_LOCAL_REPO_PATHS`，在插件市场搜索 `Dian115Signin` 或“癫影每日签到”），也可以把本目录手工复制到 MoviePilot 的 `app/plugins/dian115signin/` 后重启或重载插件。

启用后填写账号、密码，按需打开“使用 MoviePilot 代理”并保存；可先打开“保存后立即执行一次”验证。之后每天按 Cron 自动签到。如果当天已经签到，手动执行会显示“今日已签到”，这是正常结果。

## 开发与测试

核心协议在 `core.py`，不导入 MoviePilot 的任何模块，可独立运行。

离线单元测试（在仓库根目录执行）：

```powershell
python -m unittest tests.test_dian115 -v
```

可选在线冒烟测试（会真实登录并调用普通签到；同一天重复调用不会重复发分）：

```powershell
$env:DIAN115_EMAIL = "your@email"
$env:DIAN115_PASSWORD = "your-password"
$env:DIAN115_PROXY = "http://127.0.0.1:7890"
python -m unittest tests.test_dian115.LiveTests -v
```

> 在线测试需要环境中能导入 `httpx2`（MoviePilot V3 自带）；在普通 Python 环境可先 `pip install httpx2`。

## 已知边界

- 站点若调整浏览器 proof 的获取方式、P-256 签名原文格式、请求头名称或登录/签到字段，需要同步更新 `core.py`。
- 当前实测流程无额外验证码；不执行 `lucky`（高风险翻倍）签到，也不补签往日。
- 每次执行都会重新生成临时密钥并重新登录，不保存 Cookie；账号密码只保存在 MoviePilot 插件配置中，不写入执行记录。
