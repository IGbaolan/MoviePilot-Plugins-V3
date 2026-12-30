"""癫影签到协议核心的离线单元测试与可选在线冒烟测试。"""

from __future__ import annotations

import hashlib
import importlib.util
import os
import sys
import unittest
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugins.v3" / "dian115signin"
_SPEC = importlib.util.spec_from_file_location("dian115_core", PLUGIN_DIR / "core.py")
assert _SPEC is not None and _SPEC.loader is not None
core = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = core
_SPEC.loader.exec_module(core)


def _verify(pub_x: int, pub_y: int, message: bytes, signature: bytes) -> bool:
    """独立的 ECDSA P-256 验证，用于检查签名实现。"""
    if len(signature) != 64:
        return False
    r = int.from_bytes(signature[:32], "big")
    s = int.from_bytes(signature[32:], "big")
    if not (1 <= r < core._N and 1 <= s < core._N):
        return False
    z = int.from_bytes(hashlib.sha256(message).digest(), "big")
    w = pow(s, -1, core._N)
    u1 = z * w % core._N
    u2 = r * w % core._N
    point = core._point_add(
        core._scalar_mult(u1),
        core._scalar_mult(u2, (pub_x, pub_y)),
    )
    return point is not None and point[0] % core._N == r


class CryptoTests(unittest.TestCase):
    """验证纯 Python P-256 实现与浏览器请求签名原文格式。"""

    def test_generator_point(self) -> None:
        """标量 1 应得到标准 P-256 基点。"""
        self.assertEqual(core._scalar_mult(1), (core._GX, core._GY))

    def test_public_jwk(self) -> None:
        """公钥 JWK 应为无填充 base64url 的 P-256 坐标。"""
        key = core._P256Key(1)
        jwk = key.public_jwk()
        self.assertEqual(jwk["kty"], "EC")
        self.assertEqual(jwk["crv"], "P-256")
        self.assertEqual(jwk["x"], core._b64url(core._GX.to_bytes(32, "big")))
        self.assertEqual(jwk["y"], core._b64url(core._GY.to_bytes(32, "big")))
        self.assertEqual(len(jwk["x"]), 43)
        self.assertEqual(len(jwk["y"]), 43)

    def test_sign_and_verify(self) -> None:
        """签名应为 64 字节 raw r||s 且能通过独立验证。"""
        key = core._P256Key.generate()
        message = "portal-browser-request/v2\nsession\nPOST\n/api/portal/signin\n123\nnonce".encode()
        signature = key.sign(message)
        self.assertEqual(len(signature), 64)
        self.assertLessEqual(int.from_bytes(signature[32:], "big"), core._N // 2)
        self.assertTrue(_verify(key.x, key.y, message, signature))
        self.assertFalse(_verify(key.x, key.y, message + b"!", signature))
        other = core._P256Key.generate()
        self.assertFalse(_verify(other.x, other.y, message, signature))

    def test_signature_message_v2(self) -> None:
        """v2 签名原文应包含会话 ID 并使用换行分隔。"""
        message = core.build_signature_message(
            2, "post", "/api/portal/auth/login", "1798609625031", "nonce", "session-id"
        )
        self.assertEqual(
            message,
            "portal-browser-request/v2\nsession-id\nPOST\n/api/portal/auth/login\n1798609625031\nnonce",
        )

    def test_signature_message_v1(self) -> None:
        """v1 签名原文不包含会话 ID。"""
        message = core.build_signature_message(
            1, "get", "/api/portal/me", "123", "nonce", "ignored"
        )
        self.assertEqual(
            message,
            "portal-browser-request/v1\nGET\n/api/portal/me\n123\nnonce",
        )


class ParserTests(unittest.TestCase):
    """验证签到响应解析不依赖真实账号。"""

    def test_parse_signed(self) -> None:
        """有效签到应提取积分变动、余额和连续天数。"""
        result = core.parse_signin_response(
            200,
            {"award": 4, "base": 4, "code": "ok", "mode": "normal", "new_balance": 150, "streak": 1},
        )
        self.assertEqual(result.status, "signed")
        self.assertEqual(result.points, 4)
        self.assertEqual(result.balance, 150)
        self.assertEqual(result.streak, 1)
        self.assertTrue(result.success and result.signed)
        self.assertFalse(result.already)
        self.assertIn("4", result.message)

    def test_parse_signed_zero(self) -> None:
        """普通签到获得 0 积分（空签）仍算签到成功。"""
        result = core.parse_signin_response(
            200, {"code": "ok", "award": 0, "new_balance": 100, "streak": 2}
        )
        self.assertEqual(result.status, "signed")
        self.assertEqual(result.points, 0)
        self.assertIn("0 积分", result.message)

    def test_parse_signed_negative(self) -> None:
        """普通签到扣除积分时仍算已执行签到，并保留负积分变动。"""
        result = core.parse_signin_response(
            200, {"code": "ok", "award": -1, "new_balance": 99, "streak": 2}
        )
        self.assertEqual(result.status, "signed")
        self.assertEqual(result.points, -1)
        self.assertIn("扣除 1 积分", result.message)

    def test_parse_already_signed(self) -> None:
        """409 already_signed 应识别为今日已签到，不算失败。"""
        result = core.parse_signin_response(409, {"code": "already_signed", "msg": "今日已签到"})
        self.assertEqual(result.status, "already")
        self.assertEqual(result.points, 0)
        self.assertEqual(result.message, "今日已签到")
        self.assertTrue(result.success and result.already)
        self.assertFalse(result.signed)

    def test_parse_failure(self) -> None:
        """真正的失败应抛出可读异常。"""
        with self.assertRaisesRegex(core.Dian115Error, "服务繁忙"):
            core.parse_signin_response(500, {"code": "server_error", "msg": "服务繁忙"})

    def test_parse_auth_failure(self) -> None:
        """401 登录态失效应抛出认证异常。"""
        with self.assertRaisesRegex(core.Dian115AuthError, "登录失效"):
            core.parse_signin_response(401, {"code": "invalid_token", "msg": "登录失效"})


@unittest.skipUnless(
    os.environ.get("DIAN115_EMAIL") and os.environ.get("DIAN115_PASSWORD"),
    "未设置 DIAN115_EMAIL / DIAN115_PASSWORD，跳过在线冒烟测试",
)
class LiveTests(unittest.IsolatedAsyncioTestCase):
    """可选的真实站点冒烟测试；重复执行不会重复发放积分。"""

    async def test_live_checkin(self) -> None:
        """使用真实账号走完整的浏览器校验、登录、签名与签到流程。"""
        result = await core.checkin_once(
            os.environ["DIAN115_EMAIL"],
            os.environ["DIAN115_PASSWORD"],
            proxy=os.environ.get("DIAN115_PROXY") or None,
        )
        self.assertTrue(result.success)
        self.assertIn(result.status, {"signed", "already"})
        self.assertTrue(result.message)


if __name__ == "__main__":
    unittest.main()
