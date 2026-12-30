"""验证两个签到插件的 Vuetify JSON 表单与详情页结构。"""

from __future__ import annotations

import json
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ROOT = ROOT / "plugins.v3"
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))


def _install_host_stubs() -> None:
    """为脱离 MoviePilot 宿主的 UI 单元测试安装最小 SDK 桩。"""
    if "app.sdk.plugin" in sys.modules:
        return

    app = types.ModuleType("app")
    sys.modules["app"] = app
    schemas = types.ModuleType("app.schemas")
    sys.modules["app.schemas"] = schemas
    app.schemas = schemas

    types_module = types.ModuleType("app.schemas.types")

    class MessageType:
        """消息类型桩。"""

        Plugin = "Plugin"

    types_module.MessageType = MessageType
    sys.modules["app.schemas.types"] = types_module

    sdk = types.ModuleType("app.sdk")
    sys.modules["app.sdk"] = sdk
    app.sdk = sdk

    scheduler = types.ModuleType("app.sdk.scheduler")
    scheduler.add_plugin_once_job = lambda *args, **kwargs: True
    scheduler.remove_plugin_once_job = lambda *args, **kwargs: None
    sys.modules["app.sdk.scheduler"] = scheduler
    sdk.scheduler = scheduler

    config = types.ModuleType("app.sdk.config")
    config.settings = SimpleNamespace(PROXY={"https": "http://127.0.0.1:7890"})
    sys.modules["app.sdk.config"] = config
    sdk.config = config

    logging_module = types.ModuleType("app.sdk.logging")

    class Logger:
        """日志器桩。"""

        def info(self, message: str) -> None:
            pass

        def warning(self, message: str) -> None:
            pass

        def error(self, message: str) -> None:
            pass

        def debug(self, message: str) -> None:
            pass

    logging_module.logger = Logger()
    sys.modules["app.sdk.logging"] = logging_module
    sdk.logging = logging_module

    plugin_module = types.ModuleType("app.sdk.plugin")

    class _PluginBase:
        """插件基类桩，提供插件数据与通知的最小实现。"""

        def __init__(self) -> None:
            self.data: dict = {}
            self.messages: list = []
            self.saved_config = None

        def get_data(self, key: str):
            return self.data.get(key)

        def save_data(self, key: str, value) -> None:
            self.data[key] = value

        def update_config(self, config) -> None:
            self.saved_config = config

        def post_message(self, **kwargs) -> None:
            self.messages.append(kwargs)

    plugin_module._PluginBase = _PluginBase
    sys.modules["app.sdk.plugin"] = plugin_module
    sdk.plugin = plugin_module

    apscheduler = types.ModuleType("apscheduler")
    sys.modules["apscheduler"] = apscheduler
    triggers = types.ModuleType("apscheduler.triggers")
    sys.modules["apscheduler.triggers"] = triggers
    cron = types.ModuleType("apscheduler.triggers.cron")

    class CronTrigger:
        """Cron 触发器桩。"""

        @staticmethod
        def from_crontab(expression: str):
            if len(expression.split()) != 5:
                raise ValueError("bad cron")
            return ("cron", expression)

    cron.CronTrigger = CronTrigger
    sys.modules["apscheduler.triggers.cron"] = cron
    triggers.cron = cron


_install_host_stubs()

import dian115signin  # noqa: E402
import re0signin  # noqa: E402

_ALLOWED_COMPONENTS = {
    "style",
    "VForm",
    "VCard",
    "VCardText",
    "VRow",
    "VCol",
    "VSwitch",
    "VTextField",
    "VCronField",
    "VAlert",
    "VChip",
    "VIcon",
    "VSpacer",
    "VTable",
    "div",
    "span",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
}
_FORM_PLUGINS = (
    ("Re0Signin", re0signin.Re0Signin, {"username"}),
    ("Dian115Signin", dian115signin.Dian115Signin, {"email"}),
)


class UISchemaTests(unittest.TestCase):
    """检查渲染节点合法、配置字段完整以及页面脱敏。"""

    def _validate_node(self, node, models: set, *, in_content: bool = False) -> None:
        """递归检查 Vuetify JSON 节点结构并收集 v-model 字段。"""
        if isinstance(node, list):
            for child in node:
                self._validate_node(child, models, in_content=in_content)
            return
        if not isinstance(node, dict):
            return
        self.assertIn("component", node)
        component = node["component"]
        self.assertIn(component, _ALLOWED_COMPONENTS)
        props = node.get("props") or {}
        self.assertIsInstance(props, dict)
        if component in {"VSwitch", "VTextField", "VCronField"}:
            self.assertIn("model", props)
            models.add(props["model"])
        if "content" in node and node["content"] is not None:
            self.assertIsInstance(node["content"], list)
            for child in node["content"]:
                self.assertIsInstance(child, dict)
                self._validate_node(child, models, in_content=True)

    def test_form_schema_and_fields(self) -> None:
        """配置表单应为合法的 Vuetify JSON，并保留所有配置字段。"""
        for plugin_id, plugin_cls, account_fields in _FORM_PLUGINS:
            with self.subTest(plugin=plugin_id):
                plugin = plugin_cls()
                config, defaults = plugin.get_form()
                json.dumps(config, ensure_ascii=False)
                self.assertEqual(config[0]["component"], "style")
                self.assertIn(".signin-form-hero", config[0]["text"])
                self.assertEqual(config[1]["component"], "VForm")
                self.assertEqual(set(defaults), {"enabled", "notify", "onlyonce", "use_proxy", "password", "cron"} | account_fields)
                models: set = set()
                self._validate_node(config, models)
                self.assertEqual(models, set(defaults))

    def test_page_empty_state(self) -> None:
        """没有历史记录时应展示 Hero、指标卡、运行配置和空状态。"""
        for plugin_id, plugin_cls, account_fields in _FORM_PLUGINS:
            with self.subTest(plugin=plugin_id):
                plugin = plugin_cls()
                config = {
                    "enabled": True,
                    "notify": True,
                    "onlyonce": False,
                    "use_proxy": True,
                    "password": "secret",
                    "cron": "10 8 * * *",
                }
                config[next(iter(account_fields))] = "someone@example.com"
                plugin.init_plugin(config)
                page = plugin.get_page()
                json.dumps(page, ensure_ascii=False)
                self.assertEqual(page[0]["component"], "style")
                self.assertIn(".signin-hero", page[0]["text"])
                self.assertEqual(page[1]["component"], "div")
                self.assertEqual(page[1]["props"]["class"], "signin-ui")
                models: set = set()
                self._validate_node(page, models)
                serialized = json.dumps(page, ensure_ascii=False)
                self.assertIn("还没有执行记录", serialized)
                self.assertIn("运行配置", serialized)
                self.assertIn("so***@example.com", serialized)
                self.assertNotIn("someone@example.com", serialized)
                self.assertNotIn("secret", serialized)

    def test_page_with_history_and_stats(self) -> None:
        """有历史数据时应渲染状态徽章、统计指标和历史表格。"""
        for plugin_id, plugin_cls, account_fields in _FORM_PLUGINS:
            with self.subTest(plugin=plugin_id):
                plugin = plugin_cls()
                config = {
                    "enabled": True,
                    "notify": False,
                    "onlyonce": False,
                    "use_proxy": False,
                    "password": "secret",
                    "cron": "5 8 * * *",
                }
                config[next(iter(account_fields))] = "tester@example.com"
                plugin.init_plugin(config)
                if plugin_id == "Re0Signin":
                    last = {
                        "time": "2026-12-30 08:05:00 +0800",
                        "status": "signed",
                        "message": "签到成功，获得 5 积分",
                        "points": 5,
                    }
                    history = [
                        last,
                        {"time": "2026-12-29 08:05:00 +0800", "status": "already", "message": "今日已签到", "points": 0},
                        {"time": "2026-12-28 08:05:00 +0800", "status": "failed", "message": "网络超时", "points": None},
                    ]
                else:
                    last = {
                        "time": "2026-12-30 08:10:00 +0800",
                        "status": "signed",
                        "message": "签到成功，获得 4 积分（当前余额 150 积分，连续签到 2 天）",
                        "points": 4,
                        "balance": 150,
                        "streak": 2,
                    }
                    history = [
                        last,
                        {"time": "2026-12-29 08:10:00 +0800", "status": "already", "message": "今日已签到", "points": 0, "balance": 150, "streak": 2},
                        {"time": "2026-12-28 08:10:00 +0800", "status": "failed", "message": "被 Cloudflare 拦截", "points": None, "balance": None, "streak": None},
                    ]
                plugin.save_data("last_result", last)
                plugin.save_data("history", history)
                page = plugin.get_page()
                json.dumps(page, ensure_ascii=False)
                models: set = set()
                self._validate_node(page, models)
                serialized = json.dumps(page, ensure_ascii=False)
                self.assertIn("最近执行记录", serialized)
                self.assertIn("VTable", serialized)
                self.assertIn("签到成功", serialized)
                self.assertIn("te***@example.com", serialized)
                self.assertIn("直连（不使用代理）", serialized)
                if plugin_id == "Dian115Signin":
                    self.assertIn("当前积分余额", serialized)
                    self.assertIn("执行健康度", serialized)
                    self.assertIn("+4", serialized)
                else:
                    self.assertIn("最近获得积分", serialized)
                    self.assertIn("签到成功", serialized)

    def test_versions_match_package_metadata(self) -> None:
        """插件版本需与 package.v3.json 及更新历史保持同步。"""
        package = json.loads((ROOT / "package.v3.json").read_text(encoding="utf-8"))
        for plugin_id, plugin_cls, _ in _FORM_PLUGINS:
            with self.subTest(plugin=plugin_id):
                self.assertEqual(package[plugin_id]["version"], plugin_cls.plugin_version)
                self.assertIn(f"v{plugin_cls.plugin_version}", package[plugin_id]["history"])


if __name__ == "__main__":
    unittest.main()
