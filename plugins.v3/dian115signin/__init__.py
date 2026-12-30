"""MoviePilot V3 插件：癫影（m.dian115.com）每日自动签到。"""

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
from .core import Dian115Client, Dian115Error

DEFAULT_CRON = "10 8 * * *"
ONCE_JOB_ID = "dian115signin_once"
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


class Dian115Signin(_PluginBase):
    """自动登录癫影并完成每日普通签到的插件。"""

    plugin_name = "癫影每日签到"
    plugin_desc = "自动登录癫影（m.dian115.com）完成每日签到，支持代理、定时计划、立即执行与结果通知。"
    plugin_icon = "https://m.dian115.com/icons/madreel-192.png"
    plugin_version = "1.1.0"
    plugin_author = "IGbaolan"
    author_url = "https://github.com/IGbaolan"
    plugin_config_prefix = "dian115signin_"
    plugin_order = 101
    auth_level = 1

    _enabled: bool = False
    _email: str = ""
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
        self._email = str(config.get("email") or "").strip()
        self._password = str(config.get("password") or "")
        self._cron = str(config.get("cron") or DEFAULT_CRON).strip()
        self._use_proxy = bool(config.get("use_proxy"))
        self._notify = bool(config.get("notify"))
        self._onlyonce = bool(config.get("onlyonce"))

        if self._onlyonce:
            if self._email and self._password:
                add_once_job = getattr(scheduler_sdk, "add_plugin_once_job", None)
                if callable(add_once_job):
                    scheduled = add_once_job(
                        self.__class__.__name__,
                        ONCE_JOB_ID,
                        self.checkin,
                        "癫影每日签到（立即执行）",
                        delay_seconds=3,
                    )
                else:
                    scheduled = False
                if scheduled is False:
                    logger.warning("癫影签到：调度器未就绪，无法安排立即执行任务")
                else:
                    logger.info("癫影签到：已安排 3 秒后立即执行一次")
            else:
                logger.warning("癫影签到：账号或密码未填写，跳过立即执行任务")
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
            logger.error(f"癫影签到定时表达式错误（{self._cron}）：{exc}")
            return []
        return [
            {
                "id": f"{self.__class__.__name__}.Checkin",
                "name": "癫影每日签到",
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
                                "癫影每日签到",
                                "登录癫影网页端，自动完成浏览器校验与普通签到；所有配置仅保存在 MoviePilot 中。",
                                "mdi-calendar-check-outline",
                                chips=[
                                    ui.chip("普通签到", color="success", icon="mdi-check-decagram-outline"),
                                    ui.chip("P-256 请求签名", color="info", icon="mdi-shield-key-outline"),
                                    ui.chip("无需 OpenAPI Key", color="primary", icon="mdi-key-outline"),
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
                                                            "model": "email",
                                                            "label": "癫影账号（邮箱）",
                                                            "placeholder": "name@example.com",
                                                            "variant": "outlined",
                                                            "density": "comfortable",
                                                            "rounded": "lg",
                                                            "prepend-inner-icon": "mdi-email-outline",
                                                            "autocomplete": "off",
                                                            "clearable": True,
                                                            "hint": "即登录癫影网页端使用的邮箱账号。",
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
                                                            "label": "癫影密码",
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
                                            "hint": f"默认每天 08:10；留空时使用 {DEFAULT_CRON}。",
                                            "persistent-hint": True,
                                        },
                                    },
                                    ui.form_note(
                                        "癫影站点位于 Cloudflare 之后，建议在系统设置中配置可用代理，并保持“使用系统代理”开启。",
                                        icon_name="mdi-shield-check-outline",
                                    ),
                                ],
                            ),
                            ui.form_section(
                                "mdi-lightning-bolt-outline",
                                "工作方式",
                                "每次执行都会自动完成以下步骤，无需手工维护 Cookie。",
                                [
                                    {
                                        "component": "VRow",
                                        "content": [
                                            {
                                                "component": "VCol",
                                                "props": {"cols": 12, "sm": 6, "md": 3, "class": "pa-1"},
                                                "content": [
                                                    ui.feature_tile(
                                                        "mdi-shield-check-outline",
                                                        "浏览器 Proof",
                                                        "自动获取 browser-challenge 证明，临近过期时重新获取。",
                                                    )
                                                ],
                                            },
                                            {
                                                "component": "VCol",
                                                "props": {"cols": 12, "sm": 6, "md": 3, "class": "pa-1"},
                                                "content": [
                                                    ui.feature_tile(
                                                        "mdi-key-chain-variant",
                                                        "P-256 请求签名",
                                                        "内存中生成临时密钥，对每个受保护请求进行 ECDSA 签名。",
                                                    )
                                                ],
                                            },
                                            {
                                                "component": "VCol",
                                                "props": {"cols": 12, "sm": 6, "md": 3, "class": "pa-1"},
                                                "content": [
                                                    ui.feature_tile(
                                                        "mdi-refresh",
                                                        "自动重建会话",
                                                        "proof 或签名会话失效时自动重建，并重试当前请求一次。",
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
                                                        "调用站点的 normal 模式，不启用高风险翻倍。",
                                                    )
                                                ],
                                            },
                                        ],
                                    }
                                ],
                            ),
                            ui.form_note(
                                "插件使用癫影网页端同一套登录与“每日签到”接口，无需填写 OpenAPI Key。每次执行会重新登录且不保存 Cookie；签到结果与最近 30 条记录保存在插件数据中。",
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
            "email": "",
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

        balance = latest.get("balance")
        if isinstance(balance, bool) or not isinstance(balance, int):
            balance = None
        streak = latest.get("streak")
        if isinstance(streak, bool) or not isinstance(streak, int):
            streak = None
        delta = latest.get("points")
        if status != "signed" or isinstance(delta, bool) or not isinstance(delta, int):
            delta = None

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

        if delta is None:
            delta_color = "info"
            delta_icon = "mdi-star-four-points-outline"
            delta_meta = "仅在实际签到时显示"
        elif delta > 0:
            delta_color = "success"
            delta_icon = "mdi-trending-up"
            delta_meta = "本次获得积分"
        elif delta == 0:
            delta_color = "warning"
            delta_icon = "mdi-minus-circle-outline"
            delta_meta = "本次为空签"
        else:
            delta_color = "error"
            delta_icon = "mdi-trending-down"
            delta_meta = "本次扣除积分"

        if not total:
            health_color = "info"
        elif failed_count == 0:
            health_color = "success"
        elif success_rate >= 60:
            health_color = "warning"
        else:
            health_color = "error"

        stat_cards = [
            ui.stat_card(
                "当前积分余额",
                str(balance) if balance is not None else "—",
                "来自站点最近一次返回" if balance is not None else "尚无积分数据",
                "mdi-wallet-outline",
                "primary",
            ),
            ui.stat_card(
                "连续签到",
                f"{streak} 天" if streak is not None else "—",
                "按站点规则计算" if streak is not None else "尚无连续签到数据",
                "mdi-fire",
                "warning" if streak else "info",
            ),
            ui.stat_card(
                "本次积分变动",
                self._format_delta(delta),
                delta_meta,
                delta_icon,
                delta_color,
            ),
            ui.stat_card(
                "执行健康度",
                f"{success_rate}%",
                f"成功 {signed_count} · 已签到 {already_count} · 失败 {failed_count}",
                "mdi-heart-pulse",
                health_color,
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
                        ("mdi-account-outline", "登录账号", self._mask_account(self._email)),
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
            point_class = "signin-table__num"
            if points is not None and points > 0:
                point_class += " text-success"
            elif points is not None and points < 0:
                point_class += " text-error"
            else:
                point_class += " text-medium-emphasis"
            item_balance = item.get("balance")
            if isinstance(item_balance, bool) or not isinstance(item_balance, int):
                item_balance = None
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
                    ui.td_text(self._format_delta(points), class_name=point_class),
                    ui.td_text(
                        str(item_balance) if item_balance is not None else "—",
                        class_name="signin-table__num",
                    ),
                ]
            )
        history_body = (
            [ui.history_table(["执行时间", "结果", "说明", "积分", "余额"], rows)]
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
            "癫影 · 每日签到",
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
    def _display_points(item: Dict[str, Any]) -> str:
        """仅在实际执行签到的记录中显示本次积分变动。"""
        points = item.get("points")
        if (
            item.get("status") == "signed"
            and isinstance(points, int)
            and not isinstance(points, bool)
        ):
            return Dian115Signin._format_delta(points)
        return "—"

    @staticmethod
    def _format_delta(value: Optional[int]) -> str:
        """把积分变动格式化为带正负号的文本。"""
        if value is None:
            return "—"
        return f"+{value}" if value > 0 else str(value)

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
            logger.debug(f"癫影签到：清理一次性任务时忽略异常：{exc}")

    async def checkin(self) -> bool:
        """异步执行一次登录与签到，保存结果并按配置发送通知。"""
        if not self._email or not self._password:
            logger.warning("癫影签到：账号或密码未配置")
            return False
        started_at = datetime.now().astimezone()
        time_text = started_at.strftime("%Y-%m-%d %H:%M:%S %z")
        try:
            proxy = self._resolve_proxy()
            if self._use_proxy and not proxy:
                logger.warning("癫影签到：已开启代理，但 MoviePilot 未配置代理，将直连")
            async with Dian115Client(proxy=proxy, trust_env=False) as client:
                result = await client.checkin(self._email, self._password)
            record = {
                "time": time_text,
                "status": result.status,
                "message": result.message,
                "points": result.points,
                "balance": result.balance,
                "streak": result.streak,
            }
            self._save_record(record)
            logger.info(
                f"癫影签到结果：{_STATUS_LABELS.get(result.status, result.status)} - {result.message}"
            )
        except Dian115Error as exc:
            message = str(exc)
            record = {
                "time": time_text,
                "status": "failed",
                "message": message,
                "points": None,
                "balance": None,
                "streak": None,
            }
            self._save_record(record)
            logger.error(f"癫影签到失败：{message}")
            self._notify_record(record)
            return False
        except Exception as exc:  # 插件调度线程不应因未预期异常退出
            message = f"未预期错误：{exc.__class__.__name__}: {exc}"
            record = {
                "time": time_text,
                "status": "failed",
                "message": message,
                "points": None,
                "balance": None,
                "streak": None,
            }
            self._save_record(record)
            logger.error(f"癫影签到失败：{message}")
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
            logger.warning(f"癫影签到：读取 MoviePilot 代理配置失败：{exc}")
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
            "email": self._email,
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
        balance = record.get("balance")
        streak = record.get("streak")
        points_text = f"\n本次积分变动：{points}" if status == "signed" and points is not None else ""
        balance_text = f"\n当前积分余额：{balance}" if balance is not None else ""
        streak_text = f"\n连续签到天数：{streak}" if streak is not None else ""
        text = (
            f"账号：{self._email}\n"
            f"结果：{label}\n"
            f"说明：{record.get('message') or '—'}{points_text}{balance_text}{streak_text}\n"
            f"时间：{record.get('time') or '—'}"
        )
        try:
            self.post_message(
                mtype=MessageType.Plugin,
                title=f"【癫影每日签到】{label}",
                text=text,
            )
        except Exception as exc:
            logger.warning(f"癫影签到通知发送失败：{exc}")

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
