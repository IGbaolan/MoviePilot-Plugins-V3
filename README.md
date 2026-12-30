# RE0 每日签到（MoviePilot V3 插件）

仓库：https://github.com/IGbaolan/re0-signin-plugin

插件 ID：`Re0Signin`  
目录：`plugins.v3/re0signin/`  
源码：`MoviePilot V3`，无额外 Python 依赖（使用宿主已有的 `httpx2`）。

## 功能

- 使用 RE0 账号（邮箱）和密码登录 `https://re0.me`，每次执行自动重新登录，不保存旧 Cookie。
- 调用 RE0 网页用户菜单里同一个“每日签到”动作（Next.js Server Action，普通模式，不启用高风险翻倍）。
- action id 在运行时从当前页面引用的 JS 中重新发现，站点重新构建后不需要改插件。
- 自动处理 Server Action 的 `428 action_token_required` 安全令牌轮换。
- 插件内提供“使用 MoviePilot 代理”开关：开启时直接使用 MoviePilot 系统设置中配置好的全局代理，无需重复填写代理地址；关闭时强制直连。
- 支持五段 Cron 定时、保存配置后立即执行一次、执行结果通知。
- 插件详情页展示最近一次结果和最近 30 条执行记录；不记录账号密码。

## 实测结论

2026-12-30 使用提供的账号通过本机 Clash 代理（`http://127.0.0.1:7890`）实际验证：

1. `GET /login` → 读取前端 chunk → 发现 `login` action id。
2. `POST /login`（Next-Action，密码 base64 传输）首次可能返回 `428`，用响应下发的新 `hdh_sa_token` 重试后登录成功并拿到 `bindSecret` 与 `token` 等 Cookie。
3. 登录后 `GET /` → 从 `app/(app)/layout-*.js` 发现 `checkIn` action id。
4. `POST /`（`Next-Action: <checkIn id>`，请求体 `[false]`）调用签到。

HAR 中当日首次签到成功返回“签到成功，获得 5 积分”；当天再次调用返回外层 `error`：

```json
{"success":false,"message":"签到失败","description":"你已经签到过了，明天再来吧","code":"400"}
```

插件将这种情况识别为“今日已签到”（正常结果），不会当成失败；只有站点返回其它错误时才标记失败。

## 配置项

| 字段 | 说明 |
| --- | --- |
| `enabled` | 启用插件并注册每日定时任务 |
| `username` | RE0 登录账号（邮箱） |
| `password` | RE0 登录密码。仅保存在 MoviePilot 插件配置中，用于每次执行时重新登录 |
| `cron` | 五段 Cron，默认 `5 8 * * *`（每天 08:05，按 MoviePilot 主机时区） |
| `use_proxy` | 是否使用 MoviePilot 系统代理，默认开启。开启时读取 MoviePilot 的 `settings.PROXY`（优先取系统设置里的全局代理 `PROXY_HOST`，未配置时回退到 `HTTP_PROXY` / `HTTPS_PROXY` 环境变量）；关闭时强制直连，不读取任何环境代理 |
| `notify` | 是否通过 MoviePilot 通知渠道发送执行结果 |
| `onlyonce` | 保存配置后延迟 3 秒执行一次（执行后自动关掉该开关） |

### 代理注意事项

- 先在 MoviePilot 系统设置中配置全局代理（`PROXY_HOST`），例如本机 Clash Verge 混合端口 `http://127.0.0.1:7890`，然后在插件里开启“使用 MoviePilot 代理”即可。
- MoviePilot 跑在 Docker 里时，容器内的 `127.0.0.1` 是容器自身，**不能**直连宿主机 Clash。MoviePilot 全局代理应填例如 `http://host.docker.internal:7890`（Windows/macOS Docker Desktop），或 `http://宿主机局域网IP:7890`，并确认 Clash 允许局域网连接 / 宿主机防火墙放行该端口。
- 插件开启开关但 MoviePilot 未配置任何可用代理时，会记录警告并直连；关闭开关时即使 MoviePilot 或系统环境配了代理也不会使用。
- 代理只用于访问 RE0；插件不读取或修改 Clash 配置，只读取 MoviePilot 的代理设置。

## 安装（MoviePilot V3）

本目录本身就是一个 V3 本地插件仓库：

```text
MoviePilot-Plugins-re0/
├── package.v3.json
├── README.md
├── tests/
└── plugins.v3/
    └── re0signin/
        ├── __init__.py
        └── core.py
```

任选一种方式：

1. **本地插件仓库（推荐）**：把本目录放到 MoviePilot 能访问的位置，在 MoviePilot 系统设置中将该目录加入 `PLUGIN_LOCAL_REPO_PATHS`，然后到插件市场刷新/搜索 `Re0Signin` 或“RE0 每日签到”并安装。安装后源码会被复制到 MoviePilot 的 `app/plugins/re0signin/`。
2. **手工复制**：把 `plugins.v3/re0signin/` 整个目录复制到 MoviePilot 的 `app/plugins/re0signin/`，重启 MoviePilot（或使用插件重载）。

启用后填写账号、密码，按需打开“使用 MoviePilot 代理”并保存；可先打开“保存后立即执行一次”验证。之后每天按 Cron 自动签到。由于验证当天账号已经签到，手动执行会显示“今日已签到”，这是预期结果。

## 开发与测试

核心协议在 `plugins.v3/re0signin/core.py`，不导入 MoviePilot 的任何模块，可独立运行。

离线单元测试：

```powershell
python -m unittest discover -s tests -v
```

可选在线冒烟测试（会真实登录并调用普通签到；同一天重复调用不会重复发分）：

```powershell
$env:RE0_USERNAME = "your@email"
$env:RE0_PASSWORD = "your-password"
$env:RE0_PROXY = "http://127.0.0.1:7890"
python -m unittest tests.test_core.LiveTests -v
```

> 在线测试需要环境中能导入 `httpx2`（MoviePilot V3 自带）；在普通 Python 环境可先 `pip install httpx2`。

## 已知边界

- 站点若启用 Cloudflare 人机验证/登录验证码，纯 HTTP 登录可能需要人工处理；当前实测流程无验证码。
- 站点若调整 Server Action 名称、登录字段或签到语义，需要同步更新 `core.py` 的解析逻辑。
- 插件不执行“翻倍/高风险签到”，也不补签往日。

## License

本项目采用 [MIT + No Capture License (MITNC-1.1)](LICENSE) 授权，版权方为 `IGbaolan`。

MITNC 的 `NC` 指 **No Capture**（并非禁止商用），允许商用、修改与再分发，仅排除实施不对称 AI 研究限制或 VIP 门控的特定主体。协议原文来自 [the-shop/mitnc](https://github.com/the-shop/mitnc)。
