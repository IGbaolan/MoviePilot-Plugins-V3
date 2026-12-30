"""癫影（m.dian115.com）网页端登录与每日签到的协议实现。

站点为普通 JSON API（``/api/portal/...``），但要求浏览器端用 P-256 密钥对
对每个受保护请求签名。本模块复现了网页端的流程：

1. GET  /api/portal/auth/browser-challenge 获取浏览器 proof；
2. POST /api/portal/auth/browser-session 提交 ECDSA P-256 公钥，换取签名会话；
3. 之后的请求附带 proof 与 ECDSA 签名头（v2 使用换行分隔的签名原文）；
4. POST /api/portal/auth/login 邮箱密码登录（服务端通过 Cookie 维持登录态）；
5. POST /api/portal/signin  ``{"mode": "normal"}`` 完成普通签到。

ECDSA 使用纯 Python 实现，因此除 MoviePilot 自带的 ``httpx2`` 外没有额外依赖。
该模块不依赖 MoviePilot 宿主，便于单独测试。
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import urljoin

import httpx2

DEFAULT_BASE_URL = "https://m.dian115.com"
DEFAULT_TIMEOUT = 25.0
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
)

_BASE_HEADERS = {
    "User-Agent": DEFAULT_USER_AGENT,
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7",
    "sec-ch-ua": '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "X-Requested-With": "XMLHttpRequest",
}


class Dian115Error(Exception):
    """癫影协议或业务错误。"""


class Dian115NetworkError(Dian115Error):
    """访问癫影时的网络、HTTP 或被 Cloudflare 拦截错误。"""


class Dian115AuthError(Dian115Error):
    """登录失败或登录态失效。"""


class Dian115ProtocolError(Dian115Error):
    """站点页面或响应格式与预期不一致。"""


@dataclass(frozen=True)
class CheckinResult:
    """一次签到调用的结果。"""

    status: str
    message: str
    points: Optional[int] = None
    balance: Optional[int] = None
    streak: Optional[int] = None

    @property
    def success(self) -> bool:
        """签到请求成功完成（包括今日已签到）。"""
        return self.status in {"signed", "already"}

    @property
    def signed(self) -> bool:
        """本次调用是否实际执行了签到（即使本次积分为 0 或为负）。"""
        return self.status == "signed"

    @property
    def already(self) -> bool:
        """今日是否已经签到过。"""
        return self.status == "already"


# ---------------------------------------------------------------------------
# ECDSA P-256（纯 Python，签名输出与浏览器 WebCrypto 一致的 raw r||s）
# ---------------------------------------------------------------------------

_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_A = _P - 3
_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_GX = 0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296
_GY = 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5
_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_G = (_GX, _GY)

_Point = Optional[tuple[int, int]]


def _point_add(left: _Point, right: _Point) -> _Point:
    """椭圆曲线点加法（仿射坐标）。"""
    if left is None:
        return right
    if right is None:
        return left
    x1, y1 = left
    x2, y2 = right
    if x1 == x2:
        if (y1 + y2) % _P == 0:
            return None
        slope = (3 * x1 * x1 + _A) * pow(2 * y1, -1, _P) % _P
    else:
        slope = (y2 - y1) * pow(x2 - x1, -1, _P) % _P
    x3 = (slope * slope - x1 - x2) % _P
    y3 = (slope * (x1 - x3) - y1) % _P
    return x3, y3


def _scalar_mult(scalar: int, point: _Point = _G) -> _Point:
    """椭圆曲线标量乘法（double-and-add）。"""
    result: _Point = None
    addend = point
    while scalar > 0:
        if scalar & 1:
            result = _point_add(result, addend)
        addend = _point_add(addend, addend)
        scalar >>= 1
    return result


def _b64url(data: bytes) -> str:
    """无填充的 base64url 编码。"""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _int_to_b32(value: int) -> bytes:
    """把整数编码为固定 32 字节大端。"""
    return value.to_bytes(32, "big")


class _P256Key:
    """一对 P-256 签名密钥；私钥只在内存中保存，用于当前执行会话。"""

    __slots__ = ("_private", "x", "y")

    def __init__(self, private: int) -> None:
        if not 1 <= private < _N:
            raise ValueError("invalid P-256 private key")
        public = _scalar_mult(private)
        if public is None:
            raise ValueError("invalid P-256 public key")
        self._private = private
        self.x, self.y = public

    @classmethod
    def generate(cls) -> "_P256Key":
        """生成一个新的 P-256 密钥对。"""
        return cls(1 + secrets.randbelow(_N - 1))

    def public_jwk(self) -> dict[str, str]:
        """返回浏览器 ``browser-session`` 接口要求的公钥 JWK。"""
        return {
            "kty": "EC",
            "crv": "P-256",
            "x": _b64url(_int_to_b32(self.x)),
            "y": _b64url(_int_to_b32(self.y)),
        }

    def sign(self, message: bytes) -> bytes:
        """对消息做 ECDSA-SHA256 签名，返回 64 字节 raw r||s。"""
        digest = hashlib.sha256(message).digest()
        z = int.from_bytes(digest, "big")
        while True:
            k = 1 + secrets.randbelow(_N - 1)
            point = _scalar_mult(k)
            if point is None:
                continue
            r = point[0] % _N
            if r == 0:
                continue
            s = (pow(k, -1, _N) * (z + r * self._private)) % _N
            if s == 0:
                continue
            if s > _N // 2:
                # 规范化为低 S；标准 ECDSA 验证同时接受高 S 与低 S。
                s = _N - s
            return _int_to_b32(r) + _int_to_b32(s)


def build_signature_message(
    version: Any,
    method: str,
    path: str,
    timestamp: str,
    nonce: str,
    session_id: str = "",
) -> str:
    """构造网页端实际签名的原文（各字段用换行分隔）。"""
    method = (method or "GET").strip().upper()
    path = path or "/"
    is_v2 = version in (2, "2", "v2", "V2") and bool(session_id)
    if is_v2:
        return "\n".join(
            ["portal-browser-request/v2", session_id, method, path, str(timestamp), nonce]
        )
    return "\n".join(
        ["portal-browser-request/v1", method, path, str(timestamp), nonce]
    )


def _now_ms() -> int:
    """当前 Unix 毫秒时间戳。"""
    return int(round(time.time() * 1000))


def _as_int(value: Any) -> Optional[int]:
    """尽力把 JSON 字段转换为整数，失败返回 None。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        try:
            return int(text)
        except ValueError:
            return None
    return None


def _as_positive_float(value: Any, default: float) -> float:
    """把 TTL 等字段转换为正浮点数。"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if number > 0 else default


def _error_text(data: Any, status_code: Optional[int] = None) -> str:
    """从站点 JSON 错误中提取可读信息。"""
    if isinstance(data, dict):
        message = str(data.get("msg") or data.get("message") or "").strip()
        code = str(data.get("code") or "").strip()
        description = str(data.get("description") or "").strip()
        if message and description and description != message:
            text = f"{message}：{description}"
        else:
            text = message or description
        if not text:
            text = code
        if code and code != "ok" and text and code not in text:
            text = f"{text}（{code}）"
        if text:
            return text
    if isinstance(data, str) and data.strip():
        return data.strip()[:300]
    if status_code is not None:
        return f"HTTP {status_code}"
    return "未知错误"


def _parse_json(response: httpx2.Response) -> Any:
    """解析响应 JSON；对 Cloudflare 拦截页给出可读错误。"""
    try:
        return response.json()
    except ValueError:
        body = (response.text or "").strip()
        if (
            "Attention Required" in body
            or "Sorry, you have been blocked" in body
            or "Cloudflare" in body
            and "cf-error" in body
        ):
            raise Dian115NetworkError(
                f"HTTP {response.status_code}：站点被 Cloudflare 拦截，请检查代理设置或更换代理节点"
            ) from None
        snippet = " ".join(body[:160].split())
        raise Dian115ProtocolError(
            f"HTTP {response.status_code}：站点返回非 JSON 数据：{snippet or '空响应'}"
        ) from None


def _format_signed_message(
    award: Optional[int],
    balance: Optional[int],
    streak: Optional[int],
) -> str:
    """构造成功签到的说明文本。"""
    if award is None:
        head = "签到成功"
    elif award > 0:
        head = f"签到成功，获得 {award} 积分"
    elif award == 0:
        head = "签到成功，本次获得 0 积分（空签）"
    else:
        head = f"签到完成，本次扣除 {-award} 积分"
    extras: list[str] = []
    if balance is not None:
        extras.append(f"当前余额 {balance} 积分")
    if streak is not None:
        extras.append(f"连续签到 {streak} 天")
    return head + (f"（{'，'.join(extras)}）" if extras else "")


def parse_signin_response(status_code: int, data: Any) -> CheckinResult:
    """解析 ``POST /api/portal/signin`` 的响应，区分新签到、今日已签到和失败。"""
    if not isinstance(data, dict):
        raise Dian115ProtocolError(f"无法解析癫影签到响应：{str(data)[:200]}")
    code = str(data.get("code") or "").strip()
    message = str(data.get("msg") or data.get("message") or "").strip()

    if status_code == 200 and code == "ok":
        award = _as_int(data.get("award"))
        if award is None:
            award = _as_int(data.get("points"))
        balance = _as_int(data.get("new_balance"))
        if balance is None:
            balance = _as_int(data.get("balance"))
        streak = _as_int(data.get("streak"))
        return CheckinResult(
            status="signed",
            message=message or _format_signed_message(award, balance, streak),
            points=award,
            balance=balance,
            streak=streak,
        )

    if code == "already_signed" or "已签到" in message:
        return CheckinResult(
            status="already",
            message=message or "今日已签到",
            points=0,
        )

    if status_code in {401, 403} or code in {
        "invalid_token",
        "token_revoked",
        "no_token",
        "unauthorized",
    }:
        raise Dian115AuthError(f"癫影签到失败：{_error_text(data, status_code)}")

    raise Dian115Error(f"癫影签到失败：{_error_text(data, status_code)}")


class Dian115Client:
    """带 Cookie 会话与浏览器请求签名的癫影异步客户端。

    通常通过 ``async with Dian115Client(proxy=...) as client:`` 使用。每次签到
    新建一个实例即可，无需持久化旧 Cookie、旧 proof 或旧签名会话。
    """

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BASE_URL,
        proxy: Optional[str] = None,
        timeout: float = DEFAULT_TIMEOUT,
        user_agent: str = DEFAULT_USER_AGENT,
        trust_env: bool = True,
    ) -> None:
        """创建客户端；显式代理优先，未指定代理时可通过 trust_env 决定是否读取环境代理。"""
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        proxy_url = (proxy or "").strip() or None
        if proxy_url and "://" not in proxy_url:
            proxy_url = f"http://{proxy_url}"
        headers = dict(_BASE_HEADERS)
        headers["User-Agent"] = user_agent or DEFAULT_USER_AGENT
        self._client = httpx2.AsyncClient(
            headers=headers,
            proxy=proxy_url,
            timeout=timeout,
            follow_redirects=True,
            trust_env=False if proxy_url else trust_env,
        )
        self._key: Optional[_P256Key] = None
        self._security_active = False
        self._proof = ""
        self._proof_expires_at = 0.0
        self._session_id = ""
        self._signature_version = 1
        self._clock_offset_ms = 0
        self._session_expires_at = 0.0

    async def __aenter__(self) -> "Dian115Client":
        """进入异步上下文。"""
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        """关闭底层 HTTP 客户端。"""
        await self.aclose()

    async def aclose(self) -> None:
        """关闭底层 HTTP 客户端。"""
        await self._client.aclose()

    @property
    def cookies(self) -> Any:
        """当前客户端的 CookieJar（便于测试与诊断）。"""
        return self._client.cookies

    def _request_headers(self, *, referer: str, json_body: bool = False) -> dict[str, str]:
        """构造单次请求的浏览器风格请求头。"""
        headers = {
            "Referer": f"{self.base_url}{referer}",
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
            "X-Requested-With": "XMLHttpRequest",
        }
        if json_body:
            headers["Content-Type"] = "application/json"
            headers["Origin"] = self.base_url
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        headers: Optional[dict[str, str]] = None,
        json_body: Any = None,
    ) -> httpx2.Response:
        """发送请求并把网络异常转换为统一的插件错误。"""
        absolute = urljoin(f"{self.base_url}/", path.lstrip("/"))
        kwargs: dict[str, Any] = {}
        if headers:
            kwargs["headers"] = headers
        if json_body is not None:
            kwargs["json"] = json_body
        try:
            return await self._client.request(method, absolute, **kwargs)
        except httpx2.TimeoutException as exc:
            raise Dian115NetworkError(f"访问癫影超时：{exc}") from exc
        except httpx2.RequestError as exc:
            raise Dian115NetworkError(f"访问癫影网络失败（请检查代理设置）：{exc}") from exc

    async def _bootstrap_security(self) -> None:
        """获取浏览器 proof 并用当前公钥注册签名会话。"""
        self._security_active = False
        self._proof = ""
        self._session_id = ""
        self._signature_version = 1
        self._proof_expires_at = 0.0
        self._session_expires_at = 0.0
        self._clock_offset_ms = 0

        response = await self._request(
            "GET",
            "/api/portal/auth/browser-challenge",
            headers=self._request_headers(referer="/login"),
        )
        data = _parse_json(response)
        if response.status_code != 200:
            raise Dian115NetworkError(
                f"获取癫影浏览器校验失败（HTTP {response.status_code}）：{_error_text(data)}"
            )
        if not isinstance(data, dict):
            raise Dian115ProtocolError("癫影浏览器校验响应格式异常")
        if data.get("enabled") is False:
            self._security_active = False
            return
        proof = str(data.get("proof") or "").strip()
        if not proof:
            raise Dian115ProtocolError("癫影未返回浏览器校验 proof")
        proof_ttl = max(_as_positive_float(data.get("ttl"), 600.0), 60.0)
        self._proof = proof
        self._proof_expires_at = time.time() + proof_ttl

        if self._key is None:
            self._key = _P256Key.generate()
        headers = self._request_headers(referer="/login", json_body=True)
        headers["X-Portal-Browser-Proof"] = proof
        response = await self._request(
            "POST",
            "/api/portal/auth/browser-session",
            headers=headers,
            json_body={
                "public_jwk": self._key.public_jwk(),
                "signature_version": 2,
            },
        )
        data = _parse_json(response)
        if response.status_code != 200:
            raise Dian115NetworkError(
                f"注册癫影浏览器签名会话失败（HTTP {response.status_code}）：{_error_text(data)}"
            )
        if not isinstance(data, dict):
            raise Dian115ProtocolError("癫影浏览器签名会话响应格式异常")
        if data.get("enabled") is False:
            self._security_active = False
            return
        session_id = str(data.get("session_id") or "").strip()
        if not session_id:
            raise Dian115ProtocolError("癫影未返回浏览器签名会话 ID")
        self._session_id = session_id
        self._signature_version = (
            2 if _as_int(data.get("signature_version")) == 2 and session_id else 1
        )
        server_time_ms = _as_int(data.get("server_time_ms"))
        self._clock_offset_ms = (
            server_time_ms - _now_ms() if server_time_ms is not None else 0
        )
        session_ttl = max(_as_positive_float(data.get("ttl"), 1800.0), 60.0)
        self._session_expires_at = time.time() + session_ttl
        self._security_active = True

    async def _secured_request(
        self,
        method: str,
        path: str,
        *,
        referer: str,
        json_body: Any = None,
    ) -> tuple[httpx2.Response, Any]:
        """发送带浏览器 proof 与请求签名的受保护请求；proof 失效时自动重建并重试一次。"""
        method = method.upper()
        last_response: Optional[httpx2.Response] = None
        last_data: Any = None
        for attempt in range(2):
            if self._security_active and (
                time.time() >= self._proof_expires_at - 30
                or time.time() >= self._session_expires_at - 30
            ):
                await self._bootstrap_security()
            headers = self._request_headers(referer=referer, json_body=json_body is not None)
            if self._security_active and self._key is not None:
                headers["X-Portal-Browser-Proof"] = self._proof
                timestamp = str(_now_ms() + self._clock_offset_ms)
                nonce = _b64url(os.urandom(24))
                message = build_signature_message(
                    self._signature_version,
                    method,
                    path,
                    timestamp,
                    nonce,
                    self._session_id,
                )
                signature = self._key.sign(message.encode("utf-8"))
                headers["X-Portal-Browser-TS"] = timestamp
                headers["X-Portal-Browser-Nonce"] = nonce
                headers["X-Portal-Browser-Sig"] = _b64url(signature)
                if self._signature_version == 2:
                    headers["X-Portal-Browser-Session"] = self._session_id
                    headers["X-Portal-Browser-Version"] = "2"
            last_response = await self._request(
                method, path, headers=headers, json_body=json_body
            )
            last_data = _parse_json(last_response)
            code = str(last_data.get("code") or "") if isinstance(last_data, dict) else ""
            if (
                code in {"browser_proof_required", "browser_proof_invalid"}
                and attempt == 0
            ):
                await self._bootstrap_security()
                continue
            return last_response, last_data
        assert last_response is not None
        return last_response, last_data

    async def login(self, email: str, password: str) -> dict[str, Any]:
        """使用邮箱和密码登录，返回站点返回的用户对象。

        Cookie 保存在当前客户端实例中；登录失败会抛出 ``Dian115AuthError``，
        不会在异常中暴露密码。
        """
        email = (email or "").strip()
        if not email or not password:
            raise Dian115AuthError("癫影账号或密码为空")
        self._client.cookies.clear()
        await self._bootstrap_security()
        response, data = await self._secured_request(
            "POST",
            "/api/portal/auth/login",
            referer="/login",
            json_body={"email": email, "password": password},
        )
        code = str(data.get("code") or "") if isinstance(data, dict) else ""
        if response.status_code == 200 and code == "ok":
            user = data.get("user") if isinstance(data, dict) else None
            return user if isinstance(user, dict) else {}
        raise Dian115AuthError(
            f"癫影登录失败：{_error_text(data, response.status_code)}"
        )

    async def checkin(self, email: str, password: str) -> CheckinResult:
        """登录后执行普通每日签到（不启用高风险翻倍模式）。"""
        await self.login(email, password)
        response, data = await self._secured_request(
            "POST",
            "/api/portal/signin",
            referer="/me/signin",
            json_body={"mode": "normal"},
        )
        result = parse_signin_response(response.status_code, data)
        if result.already:
            result = await self._enrich_already(result)
        return result

    async def _enrich_already(self, result: CheckinResult) -> CheckinResult:
        """今日已签到时读取当前积分余额与连续签到天数，失败则保留原结果。"""
        try:
            response, data = await self._secured_request(
                "GET", "/api/portal/me", referer="/me/signin"
            )
        except Dian115Error:
            return result
        if response.status_code != 200 or not isinstance(data, dict):
            return result
        user = data.get("user")
        if not isinstance(user, dict):
            return result
        balance = _as_int(user.get("points"))
        streak = _as_int(user.get("consecutive_signin"))
        extras: list[str] = []
        if balance is not None:
            extras.append(f"当前积分 {balance}")
        if streak is not None:
            extras.append(f"连续签到 {streak} 天")
        message = result.message or "今日已签到"
        if extras:
            message = f"{message}（{'，'.join(extras)}）"
        return CheckinResult(
            status="already",
            message=message,
            points=0,
            balance=balance,
            streak=streak,
        )


async def checkin_once(
    email: str,
    password: str,
    *,
    proxy: Optional[str] = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> CheckinResult:
    """便捷函数：新建客户端、登录并签到一次。"""
    async with Dian115Client(proxy=proxy, timeout=timeout) as client:
        return await client.checkin(email, password)
