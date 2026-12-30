"""Bounded, explicit-host crawler for public source documents."""

import ipaddress
import socket
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

USER_AGENT = "TestTapImport/0.1"
REDIRECT_STATUSES = {301, 302, 303, 307, 308}
ANTIBOT_MARKERS = (
    "cf-browser-verification",
    "cdn-cgi/challenge-platform",
    "just a moment...",
    "verify you are human",
    "attention required! | cloudflare",
)


class AccessControlBlockedError(ValueError):
    """Raised when a source returns auth/anti-bot/access-control blocks."""


class RedirectOutsideAllowlistError(ValueError):
    """Raised when a redirect points outside the configured allowlist."""

    def __init__(self, message, target_url):
        super().__init__(message)
        self.target_url = target_url


@dataclass
class FetchResult:
    body: bytes
    mime: str
    final_url: str
    status_code: int = 200
    etag: str | None = None
    last_modified: str | None = None
    not_modified: bool = False
    redirects: list[str] | None = None


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag in {"a", "iframe", "embed"}:
            values = dict(attrs)
            value = values.get("href" if tag == "a" else "src")
            if value:
                self.urls.append(value)


def _looks_like_antibot(body: bytes, mime: str) -> bool:
    if "html" not in (mime or "").lower():
        return False
    sample = body[:32_768].decode("utf-8", errors="ignore").lower()
    return any(marker in sample for marker in ANTIBOT_MARKERS)


class Crawler:
    def __init__(self, hosts, delay=2, max_bytes=25_000_000, max_redirects=0):
        self.hosts = set(hosts)
        self.delay = max(2, delay)
        self.max_bytes = max_bytes
        self.max_redirects = max(0, min(int(max_redirects), 5))
        self.last_request = 0
        self.robots = {}
        self.client = httpx.Client(timeout=30, follow_redirects=False,
                                   trust_env=False, headers={"User-Agent": USER_AGENT})

    def close(self):
        self.client.close()

    def check_url(self, url):
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or parsed.hostname not in self.hosts
                or parsed.username or parsed.password or parsed.port not in {None, 443}):
            raise ValueError("URL phải là HTTPS trên host được cho phép.")
        addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise ValueError("Không tải địa chỉ nội bộ hoặc đặc biệt.")
        return parsed

    def _request_once(self, url, limit, missing_robots=False, extra_headers=None):
        for attempt in range(3):
            time.sleep(max(0, self.delay - (time.monotonic() - self.last_request)))
            self.last_request = time.monotonic()
            try:
                with self.client.stream("GET", url, headers=extra_headers or None) as response:
                    # RFC 9309 §2.3.1.3: a missing policy is not a Disallow rule.
                    # Only this exact robots fetch accepts 404/410; access denials stay errors.
                    if missing_robots and response.status_code in {404, 410}:
                        return FetchResult(b"", "text/plain", url, status_code=response.status_code)
                    if response.status_code == 304 and extra_headers:
                        return FetchResult(
                            b"", response.headers.get("content-type", ""), url,
                            status_code=304,
                            etag=response.headers.get("etag"),
                            last_modified=response.headers.get("last-modified"),
                            not_modified=True,
                        )
                    if response.status_code in {429, 500, 502, 503, 504} and attempt < 2:
                        time.sleep(2 ** attempt)
                        continue
                    if response.status_code in REDIRECT_STATUSES:
                        location = response.headers.get("location")
                        if not location or missing_robots or self.max_redirects <= 0:
                            raise ValueError(f"HTTP {response.status_code}; không vượt kiểm soát truy cập.")
                        return FetchResult(
                            b"", "", urljoin(url, location), status_code=response.status_code
                        )
                    if response.status_code in {401, 403}:
                        raise AccessControlBlockedError(
                            f"HTTP {response.status_code}; nguồn chặn truy cập hoặc yêu cầu đăng nhập."
                        )
                    if response.status_code != 200:
                        raise ValueError(f"HTTP {response.status_code}; không vượt kiểm soát truy cập.")
                    result = bytearray()
                    for chunk in response.iter_bytes():
                        result.extend(chunk)
                        if len(result) > limit:
                            raise ValueError("Tài liệu vượt giới hạn kích thước.")
                    mime = response.headers.get("content-type", "")
                    body = bytes(result)
                    if not missing_robots and _looks_like_antibot(body, mime):
                        raise AccessControlBlockedError("Nguồn trả về trang xác minh chống bot; dừng tải.")
                    return FetchResult(
                        body=body, mime=mime, final_url=url, status_code=200,
                        etag=response.headers.get("etag"),
                        last_modified=response.headers.get("last-modified"),
                    )
            except httpx.TransportError:
                if attempt == 2:
                    raise
        raise ValueError("Đã hết số lần tải lại.")

    def _request(self, url, limit, missing_robots=False):
        res = self._request_once(url, limit, missing_robots=missing_robots)
        if res.status_code in REDIRECT_STATUSES:
            raise ValueError(f"HTTP {res.status_code}; không vượt kiểm soát truy cập.")
        return res.body, res.mime

    def _check_robots(self, url):
        parsed = self.check_url(url)
        origin = f"https://{parsed.netloc}"
        if origin not in self.robots:
            raw, _ = self._request(origin + "/robots.txt", 512_000, missing_robots=True)
            robot = RobotFileParser()
            robot.parse(raw.decode("utf-8", errors="replace").splitlines())
            self.robots[origin] = robot
        robot = self.robots[origin]
        if not robot.can_fetch(USER_AGENT, url):
            raise AccessControlBlockedError("robots.txt không cho phép tải URL.")
        self.delay = max(self.delay, robot.crawl_delay(USER_AGENT) or 0)
        rate = robot.request_rate(USER_AGENT)
        if rate:
            self.delay = max(self.delay, rate.seconds / rate.requests)
        return parsed

    def fetch_with_meta(self, url, *, etag=None, last_modified=None):
        current = url
        redirects = []
        extra_headers = {}
        if etag:
            extra_headers["If-None-Match"] = etag
        if last_modified:
            extra_headers["If-Modified-Since"] = last_modified
        for hop in range(self.max_redirects + 1):
            self._check_robots(current)
            res = self._request_once(current, self.max_bytes, extra_headers=extra_headers if hop == 0 else None)
            if res.status_code in REDIRECT_STATUSES:
                target = res.final_url
                try:
                    self.check_url(target)
                except ValueError:
                    raise RedirectOutsideAllowlistError(
                        "Redirect trỏ ra ngoài danh sách host được cho phép.", target
                    ) from None
                if hop >= self.max_redirects:
                    raise ValueError("Vượt quá số bước redirect cho phép.")
                redirects.append(target)
                current = target
                continue
            res.redirects = redirects
            return res
        raise ValueError("Vượt quá số bước redirect cho phép.")

    def fetch(self, url):
        res = self.fetch_with_meta(url)
        return res.body, res.mime

    def discover(self, seeds, max_pages=10, progress=None, single_page=False):
        queue, visited, pdfs = list(seeds), set(), []
        while queue and len(visited) < max_pages:
            url = queue.pop(0).split("#")[0]
            if url in visited:
                continue
            visited.add(url)
            body, mime = self.fetch(url)
            if progress:
                progress(len(visited))
            if body.startswith(b"%PDF-"):
                pdfs.append(url)
                continue
            if "text/html" not in mime:
                continue
            parser = Links()
            parser.feed(body.decode("utf-8", errors="replace"))
            for value in parser.urls:
                target = urljoin(url, value).split("#")[0]
                if single_page:
                    parsed_target = urlsplit(target)
                    if (parsed_target.scheme == "https" and parsed_target.hostname in self.hosts
                            and parsed_target.path.lower().endswith(".pdf")):
                        pdfs.append(target)
                    continue
                if urlsplit(target).hostname in self.hosts and target not in visited and target not in queue:
                    queue.append(target)
                    if len(queue) >= 500:
                        break
        return sorted(set(pdfs))
