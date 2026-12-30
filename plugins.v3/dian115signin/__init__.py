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

from .core import Dian115Client, Dian115Error

DEFAULT_CRON = "10 8 * * *"
ONCE_JOB_ID = "dian115signin_once"
HISTORY_LIMIT = 30
_STATUS_LABELS = {
    "signed": "签到成功",
    "already": "今日已签到",
    "failed": "签到失败",
}


class Dian115Signin(_PluginBase):
    """自动登录癫影并完成每日普通签到的插件。"""

    plugin_name = "癫影每日签到"
    plugin_desc = "自动登录癫影（m.dian115.com）完成每日签到，支持代理、定时计划、立即执行与结果通知。"
    plugin_icon = "https://m.dian115.com/icons/madreel-192.png"
    plugin_version = "1.0.0"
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
            {
                "component": "VForm",
                "content": [
                    {
                        "component": "VRow",
                        "content": [
                            {
                                "component": "VCol",
                                "props": {"cols": 12, "md": 3},
                                "content": [
                                    {
                                        "component": "VSwitch",
                                        "props": {"model": "enabled", "label": "启用插件"},
                                    }
                                ],
                            },
                            {
                                "component": "VCol",
                                "props": {"cols": 12, "md": 3},
                                "content": [
                                    {
                                        "component": "VSwitch",
                                        "props": {"model": "notify", "label": "发送执行结果通知"},
                                    }
                                ],
                            },
                            {
                                "component": "VCol",
                                "props": {"cols": 12, "md": 3},
                                "content": [
                                    {
                                        "component": "VSwitch",
                                        "props": {
                                            "model": "use_proxy",
                                            "label": "使用 MoviePilot 代理",
                                            "hint": "开启后使用 MoviePilot 系统设置中配置的代理；关闭则直连。",
                                            "persistent-hint": True,
                                        },
                                    }
                                ],
                            },
                            {
                                "component": "VCol",
                                "props": {"cols": 12, "md": 3},
                                "content": [
                                    {
                                        "component": "VSwitch",
                                        "props": {"model": "onlyonce", "label": "保存后立即执行一次"},
                                    }
                                ],
                            },
                            {
                                "component": "VCol",
                                "props": {"cols": 12, "md": 6},
                                "content": [
                                    {
                                        "component": "VTextField",
                                        "props": {
                                            "model": "email",
                                            "label": "癫影账号（邮箱）",
                                            "placeholder": "name@example.com",
                                            "autocomplete": "off",
                                            "clearable": True,
                                        },
                                    }
                                ],
                            },
                            {
                                "component": "VCol",
                                "props": {"cols": 12, "md": 6},
                                "content": [
                                    {
                                        "component": "VTextField",
                                        "props": {
                                            "model": "password",
                                            "label": "癫影密码",
                                            "type": "password",
                                            "autocomplete": "off",
                                        },
                                    }
                                ],
                            },
                            {
                                "component": "VCol",
                                "props": {"cols": 12, "md": 6},
                                "content": [
                                    {
                                        "component": "VTextField",
                                        "props": {
                                            "model": "cron",
                                            "label": "每日签到 Cron（五段）",
                                            "placeholder": DEFAULT_CRON,
                                            "hint": "默认每天 08:10；按 MoviePilot 主机时区执行。",
                                            "persistent-hint": True,
                                        },
                                    }
                                ],
                            },
                        ],
                    },
                    {
                        "component": "VAlert",
                        "props": {
                            "type": "info",
                            "variant": "tonal",
                            "text": "插件使用癫影网页端同一套登录与“每日签到”接口（普通模式），每次执行会自动完成浏览器 proof 与 P-256 请求签名，无需填写 OpenAPI Key。每次执行会重新登录，不保存 Cookie；签到结果与最近 30 条记录保存在插件数据中。开启“使用 MoviePilot 代理”时读取系统设置中的代理，无需在插件里重复填写。",
                        },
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
        """返回最近一次签到结果和近期执行记录页面。"""
        latest = self.get_data("last_result")
        if not isinstance(latest, dict):
            latest = {}
        raw_history = self.get_data("history")
        history = [item for item in raw_history if isinstance(item, dict)] if isinstance(raw_history, list) else []

        status = str(latest.get("status") or "")
        if status == "signed":
            alert_type = "success"
        elif status == "already":
            alert_type = "info"
        elif status == "failed":
            alert_type = "error"
        else:
            alert_type = "info"
        if latest:
            summary = f"{latest.get('time', '')} · {_STATUS_LABELS.get(status, status)} · {latest.get('message', '')}"
        else:
            summary = "尚未执行过签到，可在配置中开启“保存后立即执行一次”。"

        return [
            {
                "component": "VAlert",
                "props": {"type": alert_type, "variant": "tonal", "title": "癫影签到状态", "text": summary},
            },
            self._build_table(
                ["项目", "内容"],
                [
                    ("最近执行时间", latest.get("time") or "—"),
                    ("最近结果", _STATUS_LABELS.get(status, "尚无记录")),
                    ("结果说明", latest.get("message") or "—"),
                    ("本次积分变动", self._display_points(latest)),
                    ("当前积分余额", str(latest.get("balance")) if latest.get("balance") is not None else "—"),
                    ("连续签到天数", str(latest.get("streak")) if latest.get("streak") is not None else "—"),
                    ("定时计划", self._cron or "未配置"),
                    ("代理设置", "使用 MoviePilot 系统代理" if self._use_proxy else "不使用代理（直连）"),
                ],
            ),
            {"component": "h3", "props": {"class": "text-subtitle-1 mt-4"}, "text": "近期执行记录"},
            self._build_table(
                ["执行时间", "结果", "说明", "积分", "余额"],
                [
                    (
                        str(item.get("time") or ""),
                        _STATUS_LABELS.get(str(item.get("status") or ""), str(item.get("status") or "")),
                        str(item.get("message") or ""),
                        self._display_points(item),
                        str(item.get("balance")) if item.get("balance") is not None else "—",
                    )
                    for item in history[:HISTORY_LIMIT]
                ],
            ),
        ]

    @staticmethod
    def _display_points(item: Dict[str, Any]) -> str:
        """仅在实际执行签到的记录中显示本次积分变动。"""
        if item.get("status") == "signed" and item.get("points") is not None:
            return str(item.get("points"))
        return "—"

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
