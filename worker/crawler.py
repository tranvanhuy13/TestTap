"""Bounded, explicit-host crawler for public multi-subject source documents."""

import ipaddress
import re
import socket
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

USER_AGENT = "TestTapImport/0.1"
DEFAULT_EXTENSIONS = (".pdf",)
MAX_REDIRECTS = 3
REDIRECT_STATUSES = {301, 302, 303, 307, 308}
ANTIBOT_MARKERS = (
    "cf-browser-verification",
    "cdn-cgi/challenge-platform",
    "just a moment...",
    "verify you are human",
    "attention required! | cloudflare",
)

SUBJECT_HINTS = {
    "math": re.compile(r"(?i)(?:\bto[aá]n\b|toan[-_\s]|math|giai[-_\s]?tich|hinh[-_\s]?hoc)"),
    "physics": re.compile(r"(?i)(?:v[aậ]t\s*l[yý]|vat[-_\s]?ly|physics|\bl[yý]\s*12\b)"),
    "chemistry": re.compile(r"(?i)(?:h[oó]a\s*h[oọ]c|hoa[-_\s]?hoc|chemistry|\bh[oó]a\s*12\b)"),
    "english": re.compile(r"(?i)(?:ti[eế]ng\s*anh|tieng[-_\s]?anh|english|\banh\s*12\b)"),
    "biology": re.compile(r"(?i)(?:sinh\s*h[oọ]c|sinh[-_\s]?hoc|biology)"),
    "history": re.compile(r"(?i)(?:l[iị]ch\s*s[uử]|lich[-_\s]?su|history)"),
    "geography": re.compile(r"(?i)(?:[đd][iị]a\s*l[yý]|dia[-_\s]?ly|geography)"),
}

ANSWER_ROLE_HINT = re.compile(r"(?i)(?:[đd][aá]p[\s_-]*[aá]n|answers?|bang[\s_-]*dap[\s_-]*an|key)")
BUNDLED_ROLE_HINT = re.compile(r"(?i)(?:c[oó]\s*[đd][aá]p\s*[aá]n|k[eè]m\s*[đd][aá]p\s*[aá]n|l[oờ]i\s*gi[aả]i|full|chi\s*ti[eế]t)")
EXAM_ROLE_HINT = re.compile(r"(?i)(?:[đd][eề][\s_-]*thi|[đd][eề][\s_-]*th[uử]|exam|kh[aả]o\s*s[aá]t)")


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


def infer_subject(*texts: str) -> str | None:
    joined = " ".join(part for part in texts if part)
    for subject, pattern in SUBJECT_HINTS.items():
        if pattern.search(joined):
            return subject
    return None


def infer_role(*texts: str, extension: str = ".pdf") -> str:
    joined = " ".join(part for part in texts if part)
    if extension == ".xlsx":
        return "answer"
    if BUNDLED_ROLE_HINT.search(joined) and EXAM_ROLE_HINT.search(joined):
        return "bundled"
    if ANSWER_ROLE_HINT.search(joined) and not EXAM_ROLE_HINT.search(joined):
        return "answer"
    if EXAM_ROLE_HINT.search(joined):
        return "exam"
    return "unknown"


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []
        self.entries = []
        self.page_title = ""
        self._in_title = False
        self._anchor_href = None
        self._anchor_text = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "a":
            href = values.get("href")
            if href:
                self.urls.append(href)
                self._anchor_href = href
                self._anchor_text = []
        elif tag in {"iframe", "embed"}:
            src = values.get("src")
            if src:
                self.urls.append(src)
                self.entries.append({"href": src, "text": values.get("title", "").strip()})

    def handle_data(self, data):
        if self._in_title:
            self.page_title += data
        if self._anchor_href is not None:
            self._anchor_text.append(data)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
            self.page_title = re.sub(r"\s+", " ", self.page_title).strip()
        elif tag == "a" and self._anchor_href is not None:
            text = re.sub(r"\s+", " ", "".join(self._anchor_text)).strip()
            self.entries.append({"href": self._anchor_href, "text": text})
            self._anchor_href = None
            self._anchor_text = []


def _looks_like_antibot(body: bytes, mime: str) -> bool:
    if "html" not in (mime or "").lower():
        return False
    sample = body[:32_768].decode("utf-8", errors="ignore").lower()
    return any(marker in sample for marker in ANTIBOT_MARKERS)


class Crawler:
    def __init__(self, hosts, delay=2, max_bytes=25_000_000, max_redirects=0, *,
                 download_hosts=None, allow_allowlist_redirects=False):
        self.hosts = set(hosts)
        self.download_hosts = set(download_hosts) if download_hosts is not None else set(hosts)
        self.all_hosts = self.hosts | self.download_hosts
        self.allow_allowlist_redirects = bool(allow_allowlist_redirects)
        self.delay = max(2, delay)
        self.max_bytes = max_bytes
        effective_redirects = max_redirects if max_redirects else (MAX_REDIRECTS if self.allow_allowlist_redirects else 0)
        self.max_redirects = max(0, min(int(effective_redirects), 5))
        self.last_request = 0
        self.robots = {}
        self.client = httpx.Client(timeout=30, follow_redirects=False,
                                   trust_env=False, headers={"User-Agent": USER_AGENT})

    def close(self):
        self.client.close()

    def check_url(self, url, *, allow_download_hosts=True):
        parsed = urlsplit(url)
        allowed = self.all_hosts if allow_download_hosts else self.hosts
        if (parsed.scheme != "https" or parsed.hostname not in allowed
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
                            b"", "", urljoin(url, location).split("#")[0], status_code=response.status_code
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
        parsed = self.check_url(url, allow_download_hosts=True)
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
                    self.check_url(target, allow_download_hosts=True)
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

    def discover_documents(self, seeds, max_pages=10, progress=None, single_page=False, *,
                           allowed_extensions=DEFAULT_EXTENSIONS, exclude_patterns=(),
                           subject_filter=None):
        extensions = tuple(ext.lower() if ext.startswith(".") else f".{ext.lower()}"
                           for ext in (allowed_extensions or DEFAULT_EXTENSIONS))
        excludes = [re.compile(pattern, re.I) for pattern in exclude_patterns]
        queue, visited = list(seeds), set()
        found: dict[str, dict] = {}

        def excluded(target_url, anchor_text=""):
            sample = f"{target_url} {anchor_text}"
            return any(pattern.search(sample) for pattern in excludes)

        def record(target_url, anchor_text="", page_title="", extension=".pdf"):
            subject = infer_subject(anchor_text, target_url, page_title)
            if subject_filter and subject and subject != subject_filter:
                return
            if excluded(target_url, anchor_text):
                return
            found.setdefault(target_url, {
                "url": target_url,
                "filename": urlsplit(target_url).path.rsplit("/", 1)[-1],
                "anchor_text": anchor_text,
                "page_title": page_title,
                "extension": extension,
                "inferred_subject": subject,
                "inferred_role": infer_role(anchor_text, target_url, extension=extension),
            })

        while queue and len(visited) < max_pages:
            url = queue.pop(0).split("#")[0]
            if url in visited:
                continue
            visited.add(url)
            body, mime = self.fetch(url)
            if progress:
                progress(len(visited))
            if body.startswith(b"%PDF-"):
                record(url, extension=".pdf")
                continue
            if body.startswith(b"PK\x03\x04") and ".xlsx" in extensions and urlsplit(url).path.lower().endswith(".xlsx"):
                record(url, extension=".xlsx")
                continue
            if "text/html" not in mime:
                continue
            parser = Links()
            parser.feed(body.decode("utf-8", errors="replace"))
            for entry in parser.entries:
                target = urljoin(url, entry["href"]).split("#")[0]
                parsed_target = urlsplit(target)
                path_lower = parsed_target.path.lower()
                matched_ext = next((ext for ext in extensions if path_lower.endswith(ext)), None)
                if single_page:
                    if (parsed_target.scheme == "https" and parsed_target.hostname in self.all_hosts
                            and matched_ext is not None):
                        record(target, anchor_text=entry["text"], page_title=parser.page_title, extension=matched_ext)
                    continue
                if matched_ext is not None and parsed_target.scheme == "https" and parsed_target.hostname in self.all_hosts:
                    record(target, anchor_text=entry["text"], page_title=parser.page_title, extension=matched_ext)
                elif parsed_target.hostname in self.hosts and target not in visited and target not in queue:
                    if not excluded(target, entry["text"]):
                        queue.append(target)
                        if len(queue) >= 500:
                            break

        documents = sorted(found.values(), key=lambda item: item["url"])
        pdf_urls = [doc["url"] for doc in documents if doc["extension"] == ".pdf"]
        return {"pdf_urls": pdf_urls, "documents": documents}

    def discover(self, seeds, max_pages=10, progress=None, single_page=False):
        result = self.discover_documents(seeds, max_pages=max_pages, progress=progress, single_page=single_page)
        return result["pdf_urls"]
