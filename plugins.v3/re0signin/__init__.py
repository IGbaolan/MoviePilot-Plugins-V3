"""MoviePilot V3 插件：RE0（re0.me）每日自动签到。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from apscheduler.triggers.cron import CronTrigger

from app.schemas.types import MessageType
from app.sdk import scheduler as scheduler_sdk
from app.sdk.config import settings
from app.sdk.logging import logger
from app.sdk.plugin import _PluginBase

from . import ui
from .core import Re0Client, Re0Error

DEFAULT_CRON = "5 8 * * *"
ONCE_JOB_ID = "re0signin_once"
HISTORY_LIMIT = 30
_STATUS_LABELS = {
    "signed": "签到成功",
    "already": "今日已签到",
    "failed": "签到失败",
}
_STATUS_META = {
    "signed": {
        "label": "签到成功",
        "color": "success",
        "icon": "mdi-check-decagram-outline",
        "title": "今日签到成功",
        "level": "success",
    },
    "already": {
        "label": "今日已签到",
        "color": "info",
        "icon": "mdi-calendar-check-outline",
        "title": "今天已经签到过了",
        "level": "already",
    },
    "failed": {
        "label": "签到失败",
        "color": "error",
        "icon": "mdi-alert-circle-outline",
        "title": "上次签到失败",
        "level": "failed",
    },
    "": {
        "label": "等待首次签到",
        "color": "primary",
        "icon": "mdi-clock-outline",
        "title": "等待首次签到",
        "level": "idle",
    },
}


class Re0Signin(_PluginBase):
    """自动登录 RE0 并完成每日普通签到的插件。"""

    plugin_name = "RE0 每日签到"
    plugin_desc = "自动登录 RE0（re0.me）完成每日签到，支持代理、定时计划、立即执行与结果通知。"
    plugin_icon = "https://re0.me/android-chrome-192x192.png"
    plugin_version = "1.2.0"
    plugin_author = "IGbaolan"
    author_url = "https://github.com/IGbaolan"
    plugin_config_prefix = "re0signin_"
    plugin_order = 100
    auth_level = 1

    _enabled: bool = False
    _username: str = ""
    _password: str = ""
    _cron: str = DEFAULT_CRON
    _use_proxy: bool = False
    _notify: bool = False
    _onlyonce: bool = False

    def init_plugin(self, config: Optional[Dict[str, Any]] = None) -> None:
        """读取配置、恢复运行状态，并按需注册保存后立即执行的一次性任务。"""
        self.stop_service()
        config = config or {}
        self._enabled = bool(config.get("enabled"))
        self._username = str(config.get("username") or "").strip()
        self._password = str(config.get("password") or "")
        self._cron = str(config.get("cron") or DEFAULT_CRON).strip()
        if "use_proxy" in config:
            self._use_proxy = bool(config.get("use_proxy"))
        else:
            # 兼容 1.0.x：旧版填写了自定义代理地址的配置迁移为使用 MoviePilot 系统代理。
            self._use_proxy = bool(str(config.get("proxy") or "").strip())
        self._notify = bool(config.get("notify"))
        self._onlyonce = bool(config.get("onlyonce"))

        if self._onlyonce:
            if self._username and self._password:
                add_once_job = getattr(scheduler_sdk, "add_plugin_once_job", None)
                if callable(add_once_job):
                    scheduled = add_once_job(
                        self.__class__.__name__,
                        ONCE_JOB_ID,
                        self.checkin,
                        "RE0 每日签到（立即执行）",
                        delay_seconds=3,
                    )
                else:
                    scheduled = False
                if scheduled is False:
                    logger.warning("RE0 签到：调度器未就绪，无法安排立即执行任务")
                else:
                    logger.info("RE0 签到：已安排 3 秒后立即执行一次")
            else:
                logger.warning("RE0 签到：账号或密码未填写，跳过立即执行任务")
            self._onlyonce = False
            self.update_config(self._build_config())

    def get_state(self) -> bool:
        """返回插件是否已启用。"""
        return self._enabled

    @staticmethod
    def get_command() -> List[Dict[str, Any]]:
        """该插件不注册远程命令。"""
        return []

    def get_api(self) -> List[Dict[str, Any]]:
        """该插件不注册额外 HTTP API。"""
        return []

    def get_service(self) -> List[Dict[str, Any]]:
        """启用后按配置的 Cron 表达式注册每日签到任务。"""
        if not self._enabled or not self._cron:
            return []
        try:
            trigger = CronTrigger.from_crontab(self._cron)
        except (TypeError, ValueError) as exc:
            logger.error(f"RE0 签到定时表达式错误（{self._cron}）：{exc}")
            return []
        return [
            {
                "id": f"{self.__class__.__name__}.Checkin",
                "name": "RE0 每日签到",
                "trigger": trigger,
                "func": self.checkin,
                "kwargs": {},
            }
        ]

    def get_form(self) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """返回 Vuetify JSON 配置表单和默认配置。"""
        return [
            ui.style_tag(ui.FORM_CSS),
            {
                "component": "VForm",
                "content": [
                    {
                        "component": "div",
                        "props": {"class": "signin-form"},
                        "content": [
                            ui.form_hero(
                                "RE0 每日签到",
                                "登录 RE0 网页端并执行同一个普通签到动作；所有配置仅保存在 MoviePilot 中。",
                                "mdi-calendar-check-outline",
                                chips=[
                                    ui.chip("普通签到", color="success", icon="mdi-check-decagram-outline"),
                                    ui.chip("自动发现 Action", color="info", icon="mdi-code-braces"),
                                    ui.chip("每次重新登录", color="primary", icon="mdi-login-variant"),
                                ],
                            ),
                            ui.form_section(
                                "mdi-tune-variant",
                                "基础设置",
                                "决定插件是否运行、是否发送通知以及网络访问方式。",
                                [
                                    {
                                        "component": "VRow",
                                        "content": [
                                            {
                                                "component": "VCol",
                                                "props": {"cols": 12, "md": 6, "class": "pa-1"},
                                                "content": [
                                                    ui.switch_tile(
                                                        "enabled",
                                                        "启用插件",
                                                        "保存后按下方 Cron 注册每日签到任务。",
                                                        "mdi-power",
                                                    )
                                                ],
                                            },
                                            {
                                                "component": "VCol",
                                                "props": {"cols": 12, "md": 6, "class": "pa-1"},
                                                "content": [
                                                    ui.switch_tile(
                                                        "notify",
                                                        "结果通知",
                                                        "通过 MoviePilot 通知渠道发送签到结果。",
                                                        "mdi-bell-ring-outline",
                                                    )
                                                ],
                                            },
                                            {
                                                "component": "VCol",
                                                "props": {"cols": 12, "md": 6, "class": "pa-1"},
                                                "content": [
                                                    ui.switch_tile(
                                                        "use_proxy",
                                                        "使用系统代理",
                                                        "读取 MoviePilot 全局代理；关闭后强制直连。",
                                                        "mdi-web",
                                                    )
                                                ],
                                            },
                                            {
                                                "component": "VCol",
                                                "props": {"cols": 12, "md": 6, "class": "pa-1"},
                                                "content": [
                                                    ui.switch_tile(
                                                        "onlyonce",
                                                        "保存后立即执行",
                                                        "延迟约 3 秒执行一次，随后自动复位。",
                                                        "mdi-flash-outline",
                                                    )
                                                ],
                                            },
                                        ],
                                    }
                                ],
                            ),
                            ui.form_section(
                                "mdi-account-key-outline",
                                "账号凭据",
                                "用于每次执行时重新登录，不会写入执行记录。",
                                [
                                    {
                                        "component": "VRow",
                                        "content": [
                                            {
                                                "component": "VCol",
                                                "props": {"cols": 12, "md": 6, "class": "pa-1"},
                                                "content": [
                                                    {
                                                        "component": "VTextField",
                                                        "props": {
                                                            "model": "username",
                                                            "label": "RE0 账号（邮箱）",
                                                            "placeholder": "name@example.com",
                                                            "variant": "outlined",
                                                            "density": "comfortable",
                                                            "rounded": "lg",
                                                            "prepend-inner-icon": "mdi-email-outline",
                                                            "autocomplete": "off",
                                                            "clearable": True,
                                                            "hint": "即登录 RE0 网页端使用的邮箱账号。",
                                                            "persistent-hint": True,
                                                        },
                                                    }
                                                ],
                                            },
                                            {
                                                "component": "VCol",
                                                "props": {"cols": 12, "md": 6, "class": "pa-1"},
                                                "content": [
                                                    {
                                                        "component": "VTextField",
                                                        "props": {
                                                            "model": "password",
                                                            "label": "RE0 密码",
                                                            "type": "password",
                                                            "variant": "outlined",
                                                            "density": "comfortable",
                                                            "rounded": "lg",
                                                            "prepend-inner-icon": "mdi-lock-outline",
                                                            "autocomplete": "off",
                                                            "hint": "仅保存在 MoviePilot 插件配置中，用于每次重新登录。",
                                                            "persistent-hint": True,
                                                        },
                                                    }
                                                ],
                                            },
                                        ],
                                    }
                                ],
                            ),
                            ui.form_section(
                                "mdi-clock-outline",
                                "执行计划",
                                "按 MoviePilot 主机时区运行每日签到。",
                                [
                                    {
                                        "component": "VCronField",
                                        "props": {
                                            "model": "cron",
                                            "label": "每日签到周期（Cron）",
                                            "placeholder": DEFAULT_CRON,
                                            "variant": "outlined",
                                            "density": "comfortable",
                                            "rounded": "lg",
                                            "prepend-inner-icon": "mdi-calendar-clock-outline",
                                            "hint": f"默认每天 08:05；留空时使用 {DEFAULT_CRON}。",
                                            "persistent-hint": True,
                                        },
                                    },
                                    ui.form_note(
                                        "签到动作等价于网页用户菜单中的“每日签到”，不启用高风险翻倍模式。",
                                        icon_name="mdi-shield-check-outline",
                                    ),
                                ],
                            ),
                            ui.form_section(
                                "mdi-lightning-bolt-outline",
                                "工作方式",
                                "每次执行都会重新登录并发现当前站点使用的动作，无需手工维护 Cookie。",
                                [
                                    {
                                        "component": "VRow",
                                        "content": [
                                            {
                                                "component": "VCol",
                                                "props": {"cols": 12, "sm": 6, "md": 3, "class": "pa-1"},
                                                "content": [
                                                    ui.feature_tile(
                                                        "mdi-login-variant",
                                                        "自动重新登录",
                                                        "每次执行使用账号密码重新登录，不保存旧 Cookie。",
                                                    )
                                                ],
                                            },
                                            {
                                                "component": "VCol",
                                                "props": {"cols": 12, "sm": 6, "md": 3, "class": "pa-1"},
                                                "content": [
                                                    ui.feature_tile(
                                                        "mdi-magnify-scan",
                                                        "运行时发现 Action",
                                                        "从当前页面引用的 JS 中重新发现 Server Action ID，站点重建后无需改插件。",
                                                    )
                                                ],
                                            },
                                            {
                                                "component": "VCol",
                                                "props": {"cols": 12, "sm": 6, "md": 3, "class": "pa-1"},
                                                "content": [
                                                    ui.feature_tile(
                                                        "mdi-refresh",
                                                        "令牌轮换",
                                                        "自动处理 428 action_token_required 安全令牌轮换。",
                                                    )
                                                ],
                                            },
                                            {
                                                "component": "VCol",
                                                "props": {"cols": 12, "sm": 6, "md": 3, "class": "pa-1"},
                                                "content": [
                                                    ui.feature_tile(
                                                        "mdi-check-decagram-outline",
                                                        "普通签到",
                                                        "调用网页端同一个普通签到动作，不补签往日。",
                                                    )
                                                ],
                                            },
                                        ],
                                    }
                                ],
                            ),
                            ui.form_note(
                                "插件使用 RE0 网页端同一登录与“每日签到”动作（普通模式）。每次执行会重新登录且不保存 Cookie；签到结果与最近 30 条记录保存在插件数据中。",
                                icon_name="mdi-information-outline",
                            ),
                        ],
                    },
                ],
            }
        ], {
            "enabled": False,
            "notify": False,
            "onlyonce": False,
            "use_proxy": True,
            "username": "",
            "password": "",
            "cron": DEFAULT_CRON,
        }

    def get_page(self) -> List[Dict[str, Any]]:
        """返回卡片式签到仪表盘与近期执行记录页面。"""
        latest = self.get_data("last_result")
        if not isinstance(latest, dict):
            latest = {}
        raw_history = self.get_data("history")
        history = [item for item in raw_history if isinstance(item, dict)] if isinstance(raw_history, list) else []
        history = history[:HISTORY_LIMIT]

        status = str(latest.get("status") or "")
        meta = _STATUS_META.get(status) or {
            "label": status or "未知状态",
            "color": "grey",
            "icon": "mdi-help-circle-outline",
            "title": status or "未知状态",
            "level": "idle",
        }
        total = len(history)
        signed_count = sum(1 for item in history if item.get("status") == "signed")
        already_count = sum(1 for item in history if item.get("status") == "already")
        failed_count = sum(1 for item in history if item.get("status") == "failed")
        success_rate = round((signed_count + already_count) * 100 / total) if total else 0

        latest_points = latest.get("points")
        if (
            status != "signed"
            or isinstance(latest_points, bool)
            or not isinstance(latest_points, int)
        ):
            latest_points = None
        latest_time = str(latest.get("time") or "")
        if latest:
            message = str(latest.get("message") or "暂无结果说明")
        else:
            message = "还没有执行记录，保存配置并开启“保存后立即执行”即可开始第一次签到。"
        meta_items = [
            ("mdi-clock-outline", f"计划：{self._cron or '未配置'}"),
            (
                "mdi-web" if self._use_proxy else "mdi-lan-connect",
                "代理：MoviePilot 系统代理" if self._use_proxy else "代理：直连",
            ),
            ("mdi-history", f"记录：{total} 条"),
        ]
        if latest_time:
            meta_items.append(("mdi-update", f"最近：{latest_time}"))

        stat_cards = [
            ui.stat_card(
                "最近结果",
                meta["label"],
                f"最近执行：{latest_time}" if latest_time else "等待首次执行",
                meta["icon"],
                meta["color"],
            ),
            ui.stat_card(
                "最近获得积分",
                str(latest_points) if latest_points is not None else "—",
                "仅首次签到发放" if latest_points is not None else "仅在实际签到时显示",
                "mdi-star-four-points-outline",
                "success" if latest_points is not None else "info",
            ),
            ui.stat_card(
                "签到成功",
                str(signed_count),
                f"已签到 {already_count} 次 · 共 {total} 条记录",
                "mdi-check-decagram-outline",
                "success" if signed_count else "info",
            ),
            ui.stat_card(
                "失败次数",
                str(failed_count),
                f"成功率 {success_rate}%（含今日已签到）",
                "mdi-alert-circle-outline",
                "error" if failed_count else "info",
            ),
        ]
        stats_row = {
            "component": "VRow",
            "content": [
                {
                    "component": "VCol",
                    "props": {"cols": 6, "md": 3, "class": "pa-1"},
                    "content": [card],
                }
                for card in stat_cards
            ],
        }

        config_card = ui.section_card(
            "mdi-tune-variant",
            "运行配置",
            "当前生效的插件参数与最近一次执行信息。",
            [
                ui.info_grid(
                    [
                        ("mdi-clock-outline", "定时计划", self._cron or "未配置"),
                        (
                            "mdi-web" if self._use_proxy else "mdi-lan-connect",
                            "代理模式",
                            "使用 MoviePilot 系统代理" if self._use_proxy else "直连（不使用代理）",
                        ),
                        ("mdi-bell-outline", "结果通知", "已开启" if self._notify else "未开启"),
                        ("mdi-account-outline", "登录账号", self._mask_account(self._username)),
                        ("mdi-calendar-check-outline", "签到模式", "普通模式（不翻倍）"),
                        ("mdi-update", "最近执行", latest_time or "—"),
                    ]
                )
            ],
        )

        rows = []
        for item in history:
            item_status = str(item.get("status") or "")
            item_meta = _STATUS_META.get(item_status) or {
                "label": item_status or "未知",
                "color": "grey",
                "icon": "mdi-help-circle-outline",
            }
            points = item.get("points")
            if item_status != "signed" or isinstance(points, bool) or not isinstance(points, int):
                points = None
            point_text = (
                f"+{points}" if points is not None and points > 0 else str(points) if points is not None else "—"
            )
            point_class = "signin-table__num"
            if points is not None and points > 0:
                point_class += " text-success"
            else:
                point_class += " text-medium-emphasis"
            rows.append(
                [
                    ui.td_text(str(item.get("time") or "—"), class_name="signin-table__time"),
                    ui.td_content(
                        [
                            ui.chip(
                                item_meta["label"],
                                color=item_meta["color"],
                                icon=item_meta["icon"],
                                variant="tonal",
                                size="x-small",
                            )
                        ]
                    ),
                    ui.td_text(str(item.get("message") or "—"), class_name="signin-table__message"),
                    ui.td_text(point_text, class_name=point_class),
                ]
            )
        history_body = (
            [ui.history_table(["执行时间", "结果", "说明", "积分"], rows)]
            if rows
            else [
                ui.empty_state(
                    "mdi-history",
                    "还没有执行记录",
                    "开启“保存后立即执行一次”，或等待每天的定时任务自动运行。",
                )
            ]
        )
        history_card = ui.section_card(
            "mdi-history",
            "最近执行记录",
            f"保留最近 {HISTORY_LIMIT} 条，共 {total} 条记录。",
            history_body,
            trailing=ui.chip(
                f"{total} 条",
                color="primary",
                icon="mdi-database-outline",
                variant="tonal",
                size="x-small",
            ),
        )

        hero = ui.hero(
            "RE0 · 每日签到",
            meta["title"],
            message,
            level=meta["level"],
            icon_name=meta["icon"],
            status=ui.chip(
                meta["label"],
                color=meta["color"],
                icon=meta["icon"],
                variant="tonal",
                size="small",
            ),
            meta=meta_items,
        )
        return [
            ui.style_tag(ui.PAGE_CSS),
            {
                "component": "div",
                "props": {"class": "signin-ui"},
                "content": [hero, stats_row, config_card, history_card],
            },
        ]

    @staticmethod
    def _mask_account(account: str) -> str:
        """对页面展示的登录账号做脱敏处理。"""
        text = (account or "").strip()
        if not text:
            return "未配置"
        name, separator, domain = text.partition("@")
        if separator:
            visible = name[:2] if len(name) > 2 else name[:1]
            return f"{visible}***@{domain}"
        return f"{text[:2]}***" if len(text) > 2 else f"{text}***"

    def stop_service(self) -> None:
        """停止插件并取消尚未执行的一次性任务。"""
        self._enabled = False
        try:
            remove_once_job = getattr(scheduler_sdk, "remove_plugin_once_job", None)
            if callable(remove_once_job):
                remove_once_job(self.__class__.__name__, ONCE_JOB_ID)
        except Exception as exc:  # 调度器尚未启动或旧版本不支持时不影响停用插件
            logger.debug(f"RE0 签到：清理一次性任务时忽略异常：{exc}")

    async def checkin(self) -> bool:
        """异步执行一次登录与签到，保存结果并按配置发送通知。"""
        if not self._username or not self._password:
            logger.warning("RE0 签到：账号或密码未配置")
            return False
        started_at = datetime.now().astimezone()
        try:
            proxy = self._resolve_proxy()
            if self._use_proxy and not proxy:
                logger.warning("RE0 签到：已开启代理，但 MoviePilot 未配置代理，将直连")
            async with Re0Client(proxy=proxy, trust_env=False) as client:
                result = await client.checkin(self._username, self._password)
            record = {
                "time": started_at.strftime("%Y-%m-%d %H:%M:%S %z"),
                "status": result.status,
                "message": result.message,
                "points": result.points,
            }
            self._save_record(record)
            logger.info(f"RE0 签到结果：{_STATUS_LABELS.get(result.status, result.status)} - {result.message}")
        except Re0Error as exc:
            message = str(exc)
            record = {
                "time": started_at.strftime("%Y-%m-%d %H:%M:%S %z"),
                "status": "failed",
                "message": message,
                "points": None,
            }
            self._save_record(record)
            logger.error(f"RE0 签到失败：{message}")
            self._notify_record(record)
            return False
        except Exception as exc:  # 插件调度线程不应因未预期异常退出
            message = f"未预期错误：{exc.__class__.__name__}: {exc}"
            record = {
                "time": started_at.strftime("%Y-%m-%d %H:%M:%S %z"),
                "status": "failed",
                "message": message,
                "points": None,
            }
            self._save_record(record)
            logger.error(f"RE0 签到失败：{message}")
            self._notify_record(record)
            return False
        self._notify_record(record)
        return True

    def _resolve_proxy(self) -> Optional[str]:
        """按开关解析 MoviePilot 系统代理；关闭代理时返回 None 以强制直连。"""
        if not self._use_proxy:
            return None
        try:
            proxy_config = settings.PROXY
        except Exception as exc:
            logger.warning(f"RE0 签到：读取 MoviePilot 代理配置失败：{exc}")
            return None
        if isinstance(proxy_config, str):
            return proxy_config.strip() or None
        if isinstance(proxy_config, dict):
            for key in ("https", "http"):
                value = proxy_config.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
        return None

    def _build_config(self) -> Dict[str, Any]:
        """构造用于持久化的当前配置快照。"""
        return {
            "enabled": self._enabled,
            "notify": self._notify,
            "onlyonce": self._onlyonce,
            "use_proxy": self._use_proxy,
            "username": self._username,
            "password": self._password,
            "cron": self._cron,
        }

    def _save_record(self, record: Dict[str, Any]) -> None:
        """保存最近一次结果和截断后的历史记录，不把账号密码写入记录。"""
        previous = self.get_data("history")
        history = [item for item in previous if isinstance(item, dict)] if isinstance(previous, list) else []
        history.insert(0, record)
        self.save_data("last_result", record)
        self.save_data("history", history[:HISTORY_LIMIT])

    def _notify_record(self, record: Dict[str, Any]) -> None:
        """按配置发送签到结果通知，通知异常不回滚签到结果。"""
        if not self._notify:
            return
        status = str(record.get("status") or "failed")
        label = _STATUS_LABELS.get(status, status)
        points = record.get("points")
        points_text = f"\n获得积分：{points}" if status == "signed" and points is not None else ""
        text = (
            f"账号：{self._username}\n"
            f"结果：{label}\n"
            f"说明：{record.get('message') or '—'}{points_text}\n"
            f"时间：{record.get('time') or '—'}"
        )
        try:
            self.post_message(
                mtype=MessageType.Plugin,
                title=f"【RE0 每日签到】{label}",
                text=text,
            )
        except Exception as exc:
            logger.warning(f"RE0 签到通知发送失败：{exc}")

    @staticmethod
    def _build_table(headers: List[str], rows: List[Tuple[str, ...]]) -> Dict[str, Any]:
        """使用 Vuetify JSON 构造简洁的只读表格。"""
        return {
            "component": "VTable",
            "props": {"density": "compact"},
            "content": [
                {
                    "component": "thead",
                    "content": [
                        {
                            "component": "tr",
                            "content": [{"component": "th", "text": header} for header in headers],
                        }
                    ],
                },
                {
                    "component": "tbody",
                    "content": [
                        {
                            "component": "tr",
                            "content": [{"component": "td", "text": str(value)} for value in row],
                        }
                        for row in rows
                    ],
                },
            ],
        }
