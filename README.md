# MoviePilot-Plugins-V3

MoviePilot V3 插件合集。所有插件统一放在本仓库的 `plugins.v3/` 下，每个插件拥有独立目录、独立配置、独立定时任务和独立 README，在 MoviePilot 插件市场中可以分别搜索、安装和升级。

仓库地址：https://github.com/IGbaolan/MoviePilot-Plugins-V3

## 插件列表

| 插件 ID | 名称 | 版本 | 简介 | 文档 |
| --- | --- | --- | --- | --- |
| `Re0Signin` | RE0 每日签到 | 1.2.0 | 自动登录 `https://re0.me` 完成每日普通签到 | [查看文档](plugins.v3/re0signin/README.md) |
| `Dian115Signin` | 癫影每日签到 | 1.1.0 | 自动登录 `https://m.dian115.com` 完成每日普通签到 | [查看文档](plugins.v3/dian115signin/README.md) |

两个插件均面向 MoviePilot V3，除宿主已有的 `httpx2` 外没有额外 Python 依赖。配置页与详情页使用 Vuetify JSON 搭配主题化样式实现，自动适配浅色、深色与透明主题，界面预览见各插件文档。

## 仓库结构

```text
MoviePilot-Plugins-V3/
├── README.md                    # 仓库总览与通用安装说明
├── package.v3.json              # MoviePilot V3 插件市场元数据
├── LICENSE                      # MIT + No Capture License (MITNC-1.1)
├── tests/
│   ├── test_core.py             # RE0 协议离线测试与可选在线测试
│   ├── test_dian115.py          # 癫影协议离线测试与可选在线测试
│   └── test_ui.py               # 两个插件 UI Schema、字段与脱敏测试
├── docs/
│   └── screenshots/             # 插件配置页与详情页界面预览
└── plugins.v3/
    ├── re0signin/
    │   ├── README.md            # RE0 插件文档
    │   ├── __init__.py          # MoviePilot 插件入口
    │   ├── core.py              # RE0 登录与签到协议核心
    │   └── ui.py                # Vuetify JSON 界面构件与主题样式
    └── dian115signin/
        ├── README.md            # 癫影插件文档
        ├── __init__.py          # MoviePilot 插件入口
        ├── core.py              # 癫影登录与签到协议核心
        └── ui.py                # Vuetify JSON 界面构件与主题样式
```

## 安装

### 方式一：作为 MoviePilot 本地插件仓库（推荐）

1. 将本仓库克隆或下载到 MoviePilot 能访问的位置：

   ```bash
   git clone https://github.com/IGbaolan/MoviePilot-Plugins-V3.git
   ```

2. 在 MoviePilot 系统设置中将仓库目录加入 `PLUGIN_LOCAL_REPO_PATHS`。
3. 到插件市场刷新，搜索 `Re0Signin` / “RE0 每日签到” 或 `Dian115Signin` / “癫影每日签到”，按需分别安装。
4. 安装后插件源码会被复制到 MoviePilot 的 `app/plugins/re0signin/` 或 `app/plugins/dian115signin/`，两个插件可同时启用。

### 方式二：手工复制

将需要的插件目录复制到 MoviePilot 的 `app/plugins/` 下，例如：

```text
app/plugins/re0signin/
app/plugins/dian115signin/
```

然后重启 MoviePilot 或使用插件重载。

## 通用配置说明

- 两个插件每次执行都会重新登录，不保存 Cookie；账号密码仅保存在 MoviePilot 插件配置中，不写入执行记录，也不保存在仓库里。
- 插件详情页展示最近一次结果和最近 30 条执行记录，支持五段 Cron、保存配置后立即执行一次、执行结果通知。
- 默认 Cron：RE0 为每天 `08:05`，癫影为每天 `08:10`（按 MoviePilot 主机时区）。
- 两个插件都提供“使用 MoviePilot 代理”开关：开启时读取 MoviePilot 系统设置中的代理（`settings.PROXY`，优先取全局代理 `PROXY_HOST`，未配置时回退到 `HTTP_PROXY` / `HTTPS_PROXY` 环境变量）；关闭时强制直连。
- 癫影站点需要海外网络，建议在 MoviePilot 系统设置中配置全局代理，例如本机 Clash Verge 混合端口 `http://127.0.0.1:7890`。MoviePilot 运行在 Docker 中时，容器内的 `127.0.0.1` 是容器自身，应使用 `http://host.docker.internal:7890` 或宿主机局域网 IP，并确认 Clash 允许局域网连接及防火墙已放行端口。
- 各插件的专属说明、配置字段和已知边界见对应目录下的 README。

## 开发与测试

两个插件的协议核心分别位于 `plugins.v3/re0signin/core.py` 和 `plugins.v3/dian115signin/core.py`，均不导入 MoviePilot 宿主模块，可独立运行。癫影的 P-256 请求签名由纯 Python 实现，不需要额外密码学库。

离线单元测试：

```powershell
python -m unittest discover -s tests -v
```

可选在线冒烟测试（会真实登录并调用普通签到；同一天重复调用不会重复发分）：

```powershell
# RE0
$env:RE0_USERNAME = "your@email"
$env:RE0_PASSWORD = "your-password"
$env:RE0_PROXY = "http://127.0.0.1:7890"
python -m unittest tests.test_core.LiveTests -v

# 癫影
$env:DIAN115_EMAIL = "your@email"
$env:DIAN115_PASSWORD = "your-password"
$env:DIAN115_PROXY = "http://127.0.0.1:7890"
python -m unittest tests.test_dian115.LiveTests -v
```

> 在线测试需要环境中能导入 `httpx2`（MoviePilot V3 自带）；在普通 Python 环境可先 `pip install httpx2`。

## 新增插件约定

1. 在 `plugins.v3/` 下新建小写插件目录，放入 `__init__.py`（MoviePilot 插件入口）和 `core.py`（可独立测试的协议核心）。
2. 在 `package.v3.json` 中增加对应插件 ID 的元数据（名称、描述、版本、图标、标签、历史记录等）。
3. 为新插件编写独立 `README.md`，并在根 README 的插件列表和仓库结构中登记。
4. 在 `tests/` 中补充离线测试；核心协议不要导入 MoviePilot 模块。

## License

本项目采用 [MIT + No Capture License (MITNC-1.1)](LICENSE) 授权，版权方为 `IGbaolan`。

MITNC 的 `NC` 指 **No Capture**（并非禁止商用），允许商用、修改与再分发，仅排除实施不对称 AI 研究限制或 VIP 门控的特定主体。协议原文来自 [the-shop/mitnc](https://github.com/the-shop/mitnc)。
