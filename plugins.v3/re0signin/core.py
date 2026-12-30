"""RE0（re0.me）网页端登录与每日签到的协议实现。

该模块不依赖 MoviePilot 宿主，便于单独测试。签到走网站前端实际使用的
Next.js Server Action，并在运行时分发现阶段的 action id，避免站点重新构建后失效。
"""

from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass
from typing import Any, Iterable, Optional
from urllib.parse import quote, urljoin

import httpx2

DEFAULT_BASE_URL = "https://re0.me"
DEFAULT_TIMEOUT = 25.0
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
)

# 与网站登录页、首页相同的路由状态树；Next.js 用它来定位对应的服务端组件。
LOGIN_ROUTER_STATE_TREE = (
    '["",{"children":["(auth)",{"children":["login",{"children":'
    '["__PAGE__",{}]},null,null]},null,null]},null,null,true]'
)
HOME_ROUTER_STATE_TREE = (
    '["",{"children":["(app)",{"children":["__PAGE__",{}]},null,null]},null,null,true]'
)

_BASE_HEADERS = {
    "User-Agent": DEFAULT_USER_AGENT,
    "Accept-Language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7",
    "sec-ch-ua": '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
}
_SCRIPT_URL_RE = re.compile(r"/_next/static/chunks/[^\"'\\<>\s]+?\.js(?:\?[^\"'\\<>\s]*)?")
_SERVER_REFERENCE_RE = re.compile(
    r"createServerReference\)?\([\"']([0-9a-fA-F]{32,})[\"'][^)]{0,300}?[\"']"
    r"(?P<name>[A-Za-z_$][\w$]*)[\"']\)"
)


class Re0Error(Exception):
    """RE0 协议或业务错误。"""


class Re0NetworkError(Re0Error):
    """访问 RE0 时的网络或 HTTP 错误。"""


class Re0AuthError(Re0Error):
    """登录失败或登录态失效。"""


class Re0ProtocolError(Re0Error):
    """站点页面或响应格式与预期不一致。"""


@dataclass(frozen=True)
class CheckinResult:
    """一次签到调用的结果。"""

    status: str
    message: str
    points: Optional[int] = None

    @property
    def success(self) -> bool:
        """签到请求成功完成（包括今日已签到）。"""
        return self.status in {"signed", "already"}

    @property
    def signed(self) -> bool:
        """本次调用是否实际获得了签到积分。"""
        return self.status == "signed"

    @property
    def already(self) -> bool:
        """今日是否已经签到过。"""
        return self.status == "already"


def _stable_script_urls(html: str) -> list[str]:
    """从 Next.js 页面 HTML 中提取稳定的 JS chunk 地址，保持首次出现顺序。"""
    urls: list[str] = []
    seen: set[str] = set()
    for raw in _SCRIPT_URL_RE.findall(html or ""):
        url = raw.replace("&amp;", "&")
        if url not in seen:
            seen.add(url)
            urls.append(url)
    return urls


def find_server_reference(javascript: str, name: str) -> Optional[str]:
    """在打包后的 JS 中查找指定名称的 Server Action ID。"""
    for match in _SERVER_REFERENCE_RE.finditer(javascript or ""):
        if match.group("name") == name:
            return match.group(1)
    return None


def _extract_rsc_objects(text: str, keys: Iterable[str], max_line_length: int = 20000) -> list[dict[str, Any]]:
    """从 React Server Component 文本流中解析包含指定键的 JSON 对象行。"""
    wanted = set(keys)
    objects: list[dict[str, Any]] = []
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line or len(line) > max_line_length:
            continue
        separator = line.find(":")
        if separator <= 0 or separator > 16:
            continue
        row_id = line[:separator]
        if not re.fullmatch(r"[0-9a-zA-Z]+", row_id):
            continue
        candidate = line[separator + 1 :].strip()
        if not candidate.startswith("{") or not any(key in candidate for key in wanted):
            continue
        try:
            value = json.loads(candidate)
        except (TypeError, ValueError):
            continue
        if isinstance(value, dict) and any(key in value for key in wanted):
            objects.append(value)
    return objects


def _error_message(value: Any) -> str:
    """把站点返回的错误对象或错误文本转换成可读消息。"""
    if isinstance(value, dict):
        message = str(value.get("message") or "").strip()
        description = str(value.get("description") or "").strip()
        if message and description and description != message:
            return f"{message}：{description}"
        if message or description:
            return message or description
        for key in ("error", "detail", "code"):
            detail = value.get(key)
            if isinstance(detail, str) and detail.strip():
                return detail.strip()
        return json.dumps(value, ensure_ascii=False)[:300]
    if isinstance(value, str) and value.strip():
        return value.strip()[:300]
    return "未知错误"


def _is_already_text(text: str) -> bool:
    """判断提示文本是否表示今日已经完成签到。"""
    return any(word in text for word in ("已签到", "已经签到", "重复签到", "明天再来", "已签"))


def _looks_like_action_missing(response: httpx2.Response) -> bool:
    """判断 Server Action 是否因站点重新构建而找不到。"""
    if response.status_code in {404, 410}:
        return True
    if response.headers.get("x-nextjs-action-not-found") == "1":
        return True
    body = (response.text or "")[:2000]
    return "Failed to find Server Action" in body or "action_not_found" in body


def _looks_like_action_token_required(response: httpx2.Response) -> bool:
    """判断是否需要在拿到新安全 Cookie 后重试 Server Action。"""
    if response.status_code == 428:
        return True
    body = (response.text or "")[:1000]
    return "action_token_required" in body


class Re0Client:
    """带 Cookie 会话的 RE0 异步客户端。

    通常通过 ``async with Re0Client(proxy=...) as client:`` 使用，每次签到新建
    一个实例即可，无需持久化旧 Cookie 或过期的 action id。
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

    async def __aenter__(self) -> "Re0Client":
        """进入异步上下文。"""
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        """关闭底层 HTTP 客户端。"""
        await self.aclose()

    async def aclose(self) -> None:
        """关闭底层 HTTP 客户端。"""
        await self._client.aclose()

    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx2.Response:
        """发送请求并把网络异常转换为统一的插件错误。"""
        absolute = urljoin(f"{self.base_url}/", url)
        try:
            return await self._client.request(method, absolute, **kwargs)
        except httpx2.TimeoutException as exc:
            raise Re0NetworkError(f"访问 RE0 超时：{exc}") from exc
        except httpx2.RequestError as exc:
            raise Re0NetworkError(f"访问 RE0 网络失败（请检查代理设置）：{exc}") from exc

    async def _get_text(
        self,
        url: str,
        *,
        required: bool = True,
        accept: str = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    ) -> str:
        """GET 一个页面或静态资源并返回文本。"""
        response = await self._request(
            "GET",
            url,
            headers={
                "Accept": accept,
                "Sec-Fetch-Dest": "document" if "text/html" in accept else "script",
                "Sec-Fetch-Mode": "navigate" if "text/html" in accept else "no-cors",
                "Sec-Fetch-Site": "same-origin",
            },
        )
        if response.status_code != 200:
            if not required:
                return ""
            raise Re0NetworkError(f"GET {url} 返回 HTTP {response.status_code}")
        return response.text

    async def _discover_action(
        self,
        html: str,
        name: str,
        preferred_pattern: str,
    ) -> str:
        """从页面引用的 JS chunk 中运行时发现 Server Action ID。"""
        scripts = _stable_script_urls(html)
        if not scripts:
            raise Re0ProtocolError("页面中没有找到前端脚本，无法发现 Server Action")
        preferred = [url for url in scripts if re.search(preferred_pattern, url)]
        ordered = preferred + [url for url in scripts if url not in preferred]
        # 正常情况下第一个或前几个候选即可命中；限制总数避免异常页面放大请求。
        for url in ordered[:60]:
            javascript = await self._get_text(url, required=False, accept="*/*")
            if not javascript:
                continue
            action_id = find_server_reference(javascript, name)
            if action_id:
                return action_id
        raise Re0ProtocolError(f"未能在前端脚本中找到 Server Action：{name}")

    async def _post_action(
        self,
        path: str,
        action_id: str,
        payload: Any,
        *,
        referer_path: str,
        router_state_tree: str,
    ) -> httpx2.Response:
        """调用 Next.js Server Action；自动处理 428 安全令牌轮换。"""
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        headers = {
            "Accept": "text/x-component",
            "Content-Type": "text/plain;charset=UTF-8",
            "Origin": self.base_url,
            "Referer": f"{self.base_url}{referer_path}",
            "Next-Action": action_id,
            "Next-Router-State-Tree": quote(router_state_tree, safe=""),
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
        }
        last_response: Optional[httpx2.Response] = None
        for _ in range(3):
            last_response = await self._request("POST", path, content=body, headers=headers)
            if _looks_like_action_token_required(last_response):
                # 站点会在 428 响应中下发新的 hdh_sa_token，CookieJar 已自动保存。
                continue
            return last_response
        assert last_response is not None
        raise Re0ProtocolError(
            f"RE0 安全校验未通过（HTTP {last_response.status_code}）："
            f"{_error_message(last_response.text)}"
        )

    async def login(self, username: str, password: str) -> str:
        """使用账号密码登录并返回站点绑定的 bindSecret。

        登录一次只用于本次签到；Cookie 保存在当前客户端实例中。登录失败会抛出
        ``Re0AuthError``，不会在异常中暴露密码。
        """
        username = (username or "").strip()
        if not username or not password:
            raise Re0AuthError("RE0 账号或密码为空")
        self._client.cookies.clear()
        login_html = await self._get_text("login")
        action_id = await self._discover_action(
            login_html, "login", r"/app/\(auth\)/login/page-"
        )
        encoded_password = base64.b64encode(password.encode("utf-8")).decode("ascii")
        payload = [
            {
                "username": username,
                "password": encoded_password,
                "password_transport": "base64",
            },
            "/",
        ]
        response = await self._post_action(
            "login",
            action_id,
            payload,
            referer_path="/login",
            router_state_tree=LOGIN_ROUTER_STATE_TREE,
        )
        if _looks_like_action_missing(response):
            # action id 理论上取自当前页面不会过期；若刚好遇到发布重建则再取一次。
            refreshed_html = await self._get_text("login")
            action_id = await self._discover_action(
                refreshed_html, "login", r"/app/\(auth\)/login/page-"
            )
            response = await self._post_action(
                "login",
                action_id,
                payload,
                referer_path="/login",
                router_state_tree=LOGIN_ROUTER_STATE_TREE,
            )
        if response.status_code != 200:
            raise Re0AuthError(
                f"RE0 登录失败（HTTP {response.status_code}）：{_error_message(response.text)}"
            )
        objects = _extract_rsc_objects(response.text, ("bindSecret", "error", "redirectUrl"))
        for value in objects:
            if value.get("error"):
                raise Re0AuthError(f"RE0 登录失败：{_error_message(value['error'])}")
            bind_secret = value.get("bindSecret")
            if isinstance(bind_secret, str) and bind_secret:
                return bind_secret
        # 少数错误会直接以 JSON 返回，而不是 RSC 对象行。
        try:
            body = json.loads(response.text)
        except (TypeError, ValueError):
            body = None
        if isinstance(body, dict):
            if body.get("success") is False:
                raise Re0AuthError(f"RE0 登录失败：{_error_message(body)}")
            bind_secret = body.get("bindSecret")
            if isinstance(bind_secret, str) and bind_secret:
                return bind_secret
        raise Re0AuthError(f"RE0 登录失败：{_error_message(response.text[:500])}")

    async def checkin(self, username: str, password: str) -> CheckinResult:
        """登录后执行普通每日签到，返回签到结果。

        签到动作等价于网页用户菜单中的“每日签到”，不使用高风险翻倍模式。
        """
        await self.login(username, password)
        home_html = await self._get_text("")
        if "/app/(auth)/login/page-" in home_html:
            raise Re0AuthError("RE0 登录态无效")
        action_id = await self._discover_action(
            home_html, "checkIn", r"/app/\(app\)/layout-"
        )
        response = await self._post_action(
            "",
            action_id,
            [False],
            referer_path="/",
            router_state_tree=HOME_ROUTER_STATE_TREE,
        )
        if _looks_like_action_missing(response):
            refreshed_html = await self._get_text("")
            action_id = await self._discover_action(
                refreshed_html, "checkIn", r"/app/\(app\)/layout-"
            )
            response = await self._post_action(
                "",
                action_id,
                [False],
                referer_path="/",
                router_state_tree=HOME_ROUTER_STATE_TREE,
            )
        if response.status_code in {401, 403}:
            raise Re0AuthError(f"RE0 登录态已失效（HTTP {response.status_code}）")
        if response.status_code != 200:
            raise Re0ProtocolError(
                f"RE0 签到请求失败（HTTP {response.status_code}）：{_error_message(response.text[:500])}"
            )
        return parse_checkin_response(response.text)


def parse_checkin_response(text: str) -> CheckinResult:
    """解析 Server Action 返回的 RSC 文本，区分新签到、今日已签到和失败。"""
    objects = _extract_rsc_objects(text, ("response", "error"))
    payload: Optional[dict[str, Any]] = None
    for candidate in objects:
        if isinstance(candidate.get("response"), dict) or candidate.get("error"):
            payload = candidate
            break
    if payload is None:
        raise Re0ProtocolError(f"无法解析 RE0 签到响应：{_error_message((text or '')[:500])}")

    if payload.get("error"):
        error = payload["error"]
        error_text = _error_message(error)
        if _is_already_text(error_text):
            return CheckinResult(
                status="already",
                message=str(error.get("description") or error.get("message") or "今日已签到")
                if isinstance(error, dict)
                else error_text,
                points=0,
            )
        raise Re0Error(f"RE0 签到失败：{error_text}")

    response = payload.get("response")
    if not isinstance(response, dict):
        raise Re0ProtocolError("RE0 签到响应缺少 response 对象")
    message = str(response.get("message") or "").strip()
    success = response.get("success")
    data = response.get("data")

    if success is not True:
        if _is_already_text(message) and "成功" not in message:
            return CheckinResult(status="already", message=message or "今日已签到")
        raise Re0Error(f"RE0 签到失败：{_error_message(response)}")

    points: Optional[int] = None
    if isinstance(data, dict):
        for key in ("points", "reward", "earned"):
            value = data.get(key)
            if isinstance(value, int) and value >= 0:
                points = value
                break
        if points is None and isinstance(data.get("points"), str) and data["points"].isdigit():
            points = int(data["points"])
        if data.get("checked_in") is False:
            return CheckinResult(status="already", message=message or "今日已签到", points=0)
    if points is None:
        match = re.search(r"获得\s*(\d+)\s*积分", message)
        if match:
            points = int(match.group(1))

    if _is_already_text(message) and "成功，获得" not in message and "签到成功，获得" not in message:
        return CheckinResult(status="already", message=message or "今日已签到", points=0)
    if "签到成功" in message or re.search(r"获得\s*\d+\s*积分", message):
        return CheckinResult(status="signed", message=message or "签到成功", points=points)
    if data is None and not message:
        # 站点对“今日已经签到”的重复调用返回 success=true、data=null、无 message。
        return CheckinResult(status="already", message="今日已签到（站点未重复发放积分）", points=0)
    if isinstance(data, dict) and (data.get("checked_in") is True or points is not None):
        return CheckinResult(status="signed", message=message or "签到成功", points=points)
    if success is True and message.lower() in {"success", "ok"}:
        return CheckinResult(status="signed", message="签到成功", points=points)
    return CheckinResult(status="signed", message=message or "签到成功", points=points)


async def checkin_once(
    username: str,
    password: str,
    *,
    proxy: Optional[str] = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> CheckinResult:
    """便捷函数：新建客户端、登录并签到一次。"""
    async with Re0Client(proxy=proxy, timeout=timeout) as client:
        return await client.checkin(username, password)
