"""RE0 签到协议核心的离线单元测试与可选在线冒烟测试。"""

from __future__ import annotations

import asyncio
import os
import sys
import unittest
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugins.v3" / "re0signin"
sys.path.insert(0, str(PLUGIN_DIR))

import core  # noqa: E402


class ParserTests(unittest.TestCase):
    """验证 RSC 响应解析不依赖真实账号。"""

    def test_find_server_reference(self) -> None:
        """可以从压缩后的 createServerReference 调用中找到 checkIn。"""
        javascript = (
            'let l=(0,r.createServerReference)("4035ea1f3d636dc87ddf10196c2103e4c8b9d442c2",'
            'r.callServer,void 0,r.findSourceMapURL,"checkIn")'
        )
        self.assertEqual(
            core.find_server_reference(javascript, "checkIn"),
            "4035ea1f3d636dc87ddf10196c2103e4c8b9d442c2",
        )

    def test_parse_new_signin(self) -> None:
        """有效签到应提取成功消息与积分。"""
        text = '1:{"response":{"success":true,"message":"签到成功，获得 5 积分","code":"200"}}\n'
        result = core.parse_checkin_response(text)
        self.assertEqual(result.status, "signed")
        self.assertEqual(result.points, 5)
        self.assertTrue(result.success and result.signed)
        self.assertFalse(result.already)

    def test_parse_already_signin(self) -> None:
        """重复签到返回外层 error 与空 data 时，应识别为今日已签到。"""
        text = (
            '17:{"error":{"success":false,"message":"签到失败",'
            '"description":"你已经签到过了，明天再来吧","code":"400"}}\n'
            '26:{"response":{"success":true,"data":null,"meta":null}}\n'
        )
        result = core.parse_checkin_response(text)
        self.assertEqual(result.status, "already")
        self.assertIn("已经签到", result.message)
        self.assertTrue(result.success and result.already)
        self.assertFalse(result.signed)

    def test_parse_failure(self) -> None:
        """真正的失败应抛出可读异常。"""
        text = '1:{"error":{"success":false,"message":"签到失败","description":"未登录","code":"401"}}\n'
        with self.assertRaisesRegex(core.Re0Error, "未登录"):
            core.parse_checkin_response(text)

    def test_login_result_extraction(self) -> None:
        """登录响应应能提取 bindSecret。"""
        text = '1:{"bindSecret":"test-secret","redirectUrl":"/"}\n2:{"ignored":true}\n'
        objects = core._extract_rsc_objects(text, ("bindSecret", "error", "redirectUrl"))
        self.assertEqual(objects[0]["bindSecret"], "test-secret")


@unittest.skipUnless(
    os.environ.get("RE0_USERNAME") and os.environ.get("RE0_PASSWORD"),
    "未设置 RE0_USERNAME / RE0_PASSWORD，跳过在线冒烟测试",
)
class LiveTests(unittest.IsolatedAsyncioTestCase):
    """可选的真实站点冒烟测试；重复执行不会重复发放积分。"""

    async def test_live_checkin(self) -> None:
        """使用真实账号走完整的登录、发现 action、签到流程。"""
        result = await core.checkin_once(
            os.environ["RE0_USERNAME"],
            os.environ["RE0_PASSWORD"],
            proxy=os.environ.get("RE0_PROXY") or None,
        )
        self.assertTrue(result.success)
        self.assertIn(result.status, {"signed", "already"})
        self.assertTrue(result.message)


if __name__ == "__main__":
    unittest.main()
