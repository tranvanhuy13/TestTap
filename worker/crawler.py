"""Bounded, explicit-host crawler for public source documents."""

import ipaddress
import socket
import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

USER_AGENT = "TestTapImport/0.1"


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


class Crawler:
    def __init__(self, hosts, delay=2, max_bytes=25_000_000):
        self.hosts = set(hosts)
        self.delay = max(2, delay)
        self.max_bytes = max_bytes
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

    def _request(self, url, limit, missing_robots=False):
        for attempt in range(3):
            time.sleep(max(0, self.delay - (time.monotonic() - self.last_request)))
            self.last_request = time.monotonic()
            try:
                with self.client.stream("GET", url) as response:
                    # RFC 9309 §2.3.1.3: a missing policy is not a Disallow rule.
                    # Only this exact robots fetch accepts 404/410; access denials stay errors.
                    if missing_robots and response.status_code in {404, 410}:
                        return b"", "text/plain"
                    if response.status_code in {429, 500, 502, 503, 504} and attempt < 2:
                        time.sleep(2 ** attempt)
                        continue
                    # Redirects are deliberately rejected, including redirects to a CDN.
                    if response.status_code != 200:
                        raise ValueError(f"HTTP {response.status_code}; không vượt kiểm soát truy cập.")
                    result = bytearray()
                    for chunk in response.iter_bytes():
                        result.extend(chunk)
                        if len(result) > limit:
                            raise ValueError("Tài liệu vượt giới hạn kích thước.")
                    return bytes(result), response.headers.get("content-type", "")
            except httpx.TransportError:
                if attempt == 2:
                    raise
        raise ValueError("Đã hết số lần tải lại.")

    def fetch(self, url):
        parsed = self.check_url(url)
        origin = f"https://{parsed.netloc}"
        if origin not in self.robots:
            raw, _ = self._request(origin + "/robots.txt", 512_000, missing_robots=True)
            robot = RobotFileParser()
            robot.parse(raw.decode("utf-8", errors="replace").splitlines())
            self.robots[origin] = robot
        robot = self.robots[origin]
        if not robot.can_fetch(USER_AGENT, url):
            raise ValueError("robots.txt không cho phép tải URL.")
        self.delay = max(self.delay, robot.crawl_delay(USER_AGENT) or 0)
        rate = robot.request_rate(USER_AGENT)
        if rate:
            self.delay = max(self.delay, rate.seconds / rate.requests)
        return self._request(url, self.max_bytes)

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
