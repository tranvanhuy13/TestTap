"""Domain/archetype adapters and unified source probing. Website text is data, never instructions."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

from .crawler import Crawler
from .site_adapters import Node, Tree

REPO = Path(__file__).resolve().parents[1]
TRUST_TIERS = {
    "official_primary",
    "official_news",
    "school_or_department",
    "secondary_reference",
}
DOC_EXTENSIONS = (".pdf", ".xlsx", ".xls", ".docx", ".doc", ".zip")
PII_PATTERNS = (
    re.compile(r"danh\s*s[áa]ch\s*(h[ọo]c\s*sinh|th[íi]\s*sinh)", re.I),
    re.compile(r"danh-sach-(hoc-sinh|thi-sinh)", re.I),
    re.compile(r"ph[òo]ng\s*thi|phong-thi", re.I),
    re.compile(r"s[ốo]\s*b[áa]o\s*danh|so-bao-danh", re.I),
    re.compile(r"k[ếe]t\s*qu[ảa]\s*h[ọo]c\s*sinh|ket-qua-hoc-sinh", re.I),
    re.compile(r"h[ọo]c\s*sinh\s*gi[ỏo]i|hoc-sinh-gioi", re.I),
)
SUBJECT_KEYWORDS = (
    ("english", ("tiếng anh", "tieng anh", "tienganh", "english")),
    ("math", ("môn toán", "toán học", "toanmath", "01-toan", "toán")),
    ("literature", ("ngữ văn", "nguvan")),
    ("physics", ("vật lý", "vật lí", "vatli", "vatly")),
    ("chemistry", ("hóa học", "hoá học", "hoahoc")),
    ("biology", ("sinh học", "sinhhoc")),
    ("history", ("lịch sử", "lichsu")),
    ("geography", ("địa lý", "địa lí", "diali")),
    ("civics", ("gdcd", "gdktpl", "giáo dục kinh tế", "giáo dục công dân")),
    ("informatics", ("tin học", "tinhoc")),
)


def load_profiles(repo_root: Path | None = None) -> dict[str, dict]:
    root = Path(repo_root) if repo_root else REPO
    paths = [root / "worker/source.example.json", *sorted((root / "worker/sources").glob("*.json"))]
    profiles = {}
    for path in paths:
        if path.exists():
            item = json.loads(path.read_text(encoding="utf-8"))
            profiles[item["id"]] = item
    return profiles


def resolve_adapter_name(profile: dict) -> str:
    return profile.get("domain_adapter") or profile.get("adapter") or ""


def validate_source_url(profile: dict, url: str) -> str:
    clean = url.strip().split("#")[0]
    parsed = urlsplit(clean)
    allowed_hosts = set(profile.get("allowed_hosts") or [])
    if (
        parsed.scheme != "https"
        or parsed.hostname not in allowed_hosts
        or parsed.username
        or parsed.password
        or parsed.port not in {None, 443}
    ):
        raise ValueError("URL phải là HTTPS trên host trong danh sách cho phép của nguồn.")
    path_and_query = parsed.path + (f"?{parsed.query}" if parsed.query else "")
    deny_patterns = profile.get("deny_patterns") or []
    for pattern in deny_patterns:
        if re.search(pattern, path_and_query, re.I):
            raise ValueError(f"URL khớp mẫu bị chặn ({pattern}); từ chối crawl.")
    url_patterns = profile.get("url_patterns") or []
    if url_patterns and not any(re.search(pattern, path_and_query, re.I) for pattern in url_patterns):
        raise ValueError("URL không khớp mẫu đường dẫn bài viết/tài liệu của nguồn.")
    return clean


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _classes(node: Node) -> set[str]:
    return set((node.attrs.get("class") or "").split())


def _is_allowed_https(url: str, allowed_hosts: set[str]) -> bool:
    parsed = urlsplit(url)
    return (
        parsed.scheme == "https"
        and parsed.hostname in allowed_hosts
        and not parsed.username
        and not parsed.password
        and parsed.port in {None, 443}
    )


def _format_hint(url: str, label: str = "") -> str:
    low = (urlsplit(url).path + " " + label).lower()
    for ext, name in (
        (".pdf", "pdf"),
        (".xlsx", "xlsx"),
        (".xls", "xls"),
        (".docx", "docx"),
        (".doc", "doc"),
        (".zip", "zip"),
        (".png", "image"),
        (".jpg", "image"),
        (".jpeg", "image"),
        (".webp", "image"),
    ):
        if ext in low:
            return name
    return "unknown"


def _classify_external(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    path = urlsplit(url).path.lower()
    if host == "drive.google.com":
        return "google_drive_folder" if "/folders/" in path else "google_drive_file"
    if host == "docs.google.com":
        return "google_docs"
    if any(path.endswith(ext) for ext in DOC_EXTENSIONS):
        return "external_document"
    return "external_link"


def has_pii_signal(text: str, url: str = "") -> bool:
    combined = f"{text} {url}"
    return any(pattern.search(combined) for pattern in PII_PATTERNS)


def detect_metadata(title: str, text: str = "") -> dict:
    sample = f"{title}\n{text[:4000]}"
    years = sorted({int(m) for m in re.findall(r"\b(20(?:1[89]|2\d|30))\b", sample)})
    low = sample.lower()
    subjects = []
    for code, keywords in SUBJECT_KEYWORDS:
        if any(kw in low for kw in keywords):
            subjects.append(code)
    codes = sorted({m.group(1) for m in re.finditer(r"mã\s*đề(?:\s*thi)?\s*[:：]?\s*(\d{3,4})", sample, re.I)})
    return {
        "years": years,
        "subjects": subjects,
        "exam_codes": codes,
        "metadata_status": "hint_only_requires_review",
    }


def _extract_title(tree: Tree) -> str:
    for tag in ("h1", "title"):
        for node in tree.root.walk():
            if node.tag == tag:
                text = _norm(node.text())
                if text:
                    return text
    return ""


def _base_bundle(profile: dict, adapter_version: str, url: str, final_url: str, html: str, title: str, text_sample: str) -> dict:
    trust_tier = profile.get("trust_tier") or "secondary_reference"
    warnings = []
    if trust_tier == "secondary_reference":
        warnings.append("Nguồn thứ cấp/tham khảo: bắt buộc đối chiếu đề và đáp án với công bố chính thức của Bộ/Sở.")
    elif trust_tier == "school_or_department":
        warnings.append("Nguồn Sở/Trường: kiểm tra đúng khối 12, môn, mã đề và tuyệt đối không nhập thông tin học sinh.")
    return {
        "adapter": adapter_version,
        "source_id": profile["id"],
        "source_name": profile.get("name", profile["id"]),
        "trust_tier": trust_tier,
        "page_url": url,
        "final_url": final_url,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "article_sha256": hashlib.sha256(html.encode("utf-8", errors="replace")).hexdigest(),
        "title": title,
        "detected_metadata": detect_metadata(title, text_sample),
        "assets": [],
        "article_links": [],
        "external_references": [],
        "blocked_links": [],
        "reference_answers": {},
        "warnings": warnings,
        "review_required": True,
        "auto_publish": False,
    }


def _extract_moet_portal(profile: dict, url: str, final_url: str, html: str) -> dict:
    tree = Tree()
    tree.feed(html)
    roots = [n for n in tree.root.walk() if n.attrs.get("id") == "news-bodyhtml" or "bodytext" in _classes(n)]
    if not roots:
        raise ValueError("Cấu trúc trang Bộ GDĐT đã thay đổi: không tìm thấy vùng nội dung bài viết.")
    root = roots[0]
    title = _extract_title(tree)
    bundle = _base_bundle(profile, "moet_portal_v1", url, final_url, html, title, _norm(root.text()))
    allowed_hosts = set(profile.get("allowed_hosts") or [])
    seen_assets, seen_ext = set(), set()

    for node in root.walk():
        if node.tag != "a" or not node.attrs.get("href"):
            continue
        target = urljoin(final_url, node.attrs["href"]).split("#")[0]
        label = _norm(node.text())
        parsed = urlsplit(target)
        if parsed.scheme != "https":
            continue
        if _is_allowed_https(target, allowed_hosts):
            fmt = _format_hint(target, label)
            if fmt != "unknown" and target not in seen_assets:
                seen_assets.add(target)
                bundle["assets"].append({
                    "role": "official_document",
                    "url": target,
                    "format_hint": fmt,
                    "section": "",
                    "label": label,
                    "order": len(bundle["assets"]),
                })
        else:
            kind = _classify_external(target)
            if kind != "external_link" and target not in seen_ext:
                seen_ext.add(target)
                bundle["external_references"].append({
                    "url": target,
                    "kind": kind,
                    "label": label,
                    "reason": "Kho tài liệu ngoài allowlist (vd: Google Drive); tải thủ công có kiểm soát quyền rồi nạp local/upload.",
                })

    if not bundle["assets"] and not bundle["external_references"]:
        raise ValueError("Không tìm thấy tệp công bố hoặc liên kết kho tài liệu trên trang Bộ GDĐT.")
    if bundle["external_references"]:
        bundle["warnings"].append("Trang dẫn liên kết ngoài allowlist (Google Drive); không tự vượt redirect/đăng nhập.")
    return bundle


def _extract_chinhphu_article(profile: dict, url: str, final_url: str, html: str) -> dict:
    tree = Tree()
    tree.feed(html)
    roots = [n for n in tree.root.walk() if n.attrs.get("itemprop") == "articleBody"]
    if not roots:
        roots = [n for n in tree.root.walk() if "detail-content" in _classes(n)]
    if not roots:
        roots = [n for n in tree.root.walk() if "detail-mcontent" in _classes(n)]
    if not roots:
        raise ValueError("Cấu trúc bài viết Báo Chính phủ đã thay đổi: không tìm thấy vùng nội dung.")
    root = roots[0]
    title = _extract_title(tree)
    bundle = _base_bundle(profile, "chinhphu_article_v2", url, final_url, html, title, _norm(root.text()))
    allowed_hosts = set(profile.get("allowed_hosts") or [])
    seen_assets, seen_ext = set(), set()
    section = ""

    for node in root.walk():
        if node.tag in {"h2", "h3", "h4"}:
            section = _norm(node.text())
        if node.tag == "a" and node.attrs.get("href"):
            target = urljoin(final_url, node.attrs["href"]).split("#")[0]
            label = _norm(node.text())
            fmt = _format_hint(target, label)
            if fmt in {"pdf", "xlsx", "xls", "docx", "zip"}:
                if _is_allowed_https(target, allowed_hosts):
                    if target not in seen_assets:
                        seen_assets.add(target)
                        role = "answer_pdf" if ("đáp án" in (title + " " + section + " " + label).lower()) else "exam_or_attachment_pdf"
                        bundle["assets"].append({
                            "role": role,
                            "url": target,
                            "format_hint": fmt,
                            "section": section,
                            "label": label,
                            "order": len(bundle["assets"]),
                        })
                elif target not in seen_ext:
                    seen_ext.add(target)
                    bundle["external_references"].append({
                        "url": target,
                        "kind": _classify_external(target),
                        "label": label,
                        "reason": "Tài liệu nằm trên host ngoài allowlist; cần xác minh host CDN trước khi tải.",
                    })
        elif node.tag == "img":
            raw_src = node.attrs.get("data-original") or node.attrs.get("src") or ""
            if not raw_src:
                continue
            target = urljoin(final_url, raw_src).split("#")[0]
            alt = _norm(node.attrs.get("alt", ""))
            sec_low = section.lower()
            alt_low = alt.lower()
            role = None
            if "gợi ý" in sec_low or "lời giải" in sec_low:
                role = "suggestion_image"
            elif "đáp án" in sec_low:
                role = "answer_table"
            elif "đề thi" in sec_low or "mã đề" in sec_low:
                role = "exam_page"
            elif not sec_low:
                if "đáp án" in alt_low:
                    role = "answer_table"
                elif "đề thi" in alt_low or "mã đề" in alt_low:
                    role = "exam_page"
            if role and _is_allowed_https(target, allowed_hosts) and target not in seen_assets:
                seen_assets.add(target)
                bundle["assets"].append({
                    "role": role,
                    "url": target,
                    "format_hint": "image",
                    "section": section,
                    "label": alt,
                    "order": len(bundle["assets"]),
                })

    if not bundle["assets"] and not bundle["external_references"]:
        raise ValueError("Bài viết Báo Chính phủ không chứa PDF hoặc ảnh đề/đáp án hợp lệ trên host cho phép.")
    if any(a["role"] == "answer_table" for a in bundle["assets"]):
        bundle["warnings"].append("Có bảng đáp án dạng ảnh; bắt buộc đối chiếu thủ công từng cột mã đề và đính chính.")
    return bundle


def _extract_edu_vn_portal(profile: dict, url: str, final_url: str, html: str) -> dict:
    tree = Tree()
    tree.feed(html)
    title = _extract_title(tree)
    allowed_hosts = set(profile.get("allowed_hosts") or [])
    detail_roots = [
        n for n in tree.root.walk()
        if "qicontentdetail" in _classes(n) or "right_detail_content" in _classes(n) or "content_page" in _classes(n)
    ]
    is_detail = "/ct/" in urlsplit(final_url).path or bool(detail_roots)
    root = detail_roots[0] if detail_roots else tree.root
    bundle = _base_bundle(profile, "edu_vn_portal_v1", url, final_url, html, title, _norm(root.text()))

    if is_detail:
        seen_assets, seen_ext, seen_blocked = set(), set(), set()

        def walk_with_parent(node: Node, parent: Node | None = None):
            if node.tag == "a" and node.attrs.get("href"):
                target = urljoin(final_url, node.attrs["href"]).split("#")[0]
                link_text = _norm(node.text())
                context_text = _norm(parent.text()) if parent is not None else link_text
                path_low = urlsplit(target).path.lower()
                is_tai = "/tai/" in path_low
                fmt = _format_hint(target, context_text)
                if is_tai or fmt in {"pdf", "xlsx", "xls", "docx", "doc", "zip"}:
                    label = context_text[:140] if (not link_text or link_text.lower() == "tải về") else link_text
                    if has_pii_signal(label, target):
                        if target not in seen_blocked:
                            seen_blocked.add(target)
                            bundle["blocked_links"].append({
                                "url": target,
                                "label": label,
                                "reason": "pii_student_data_blocked",
                            })
                    elif _is_allowed_https(target, allowed_hosts):
                        if target not in seen_assets:
                            seen_assets.add(target)
                            bundle["assets"].append({
                                "role": "portal_attachment",
                                "url": target,
                                "format_hint": fmt if fmt != "unknown" else "attachment_endpoint",
                                "section": "",
                                "label": label,
                                "order": len(bundle["assets"]),
                            })
                    elif target not in seen_ext:
                        seen_ext.add(target)
                        bundle["external_references"].append({
                            "url": target,
                            "kind": _classify_external(target),
                            "label": label,
                            "reason": "Tệp đính kèm nằm trên host ngoài allowlist.",
                        })
            for child in node.children:
                if isinstance(child, Node):
                    walk_with_parent(child, node)

        walk_with_parent(root)
        if not bundle["assets"] and not bundle["external_references"]:
            raise ValueError("Trang chi tiết cổng giáo dục không có tệp đính kèm (/tai/ hoặc PDF/XLSX) hợp lệ.")
    else:
        seen_articles: dict[str, dict] = {}
        seen_blocked = set()
        for node in root.walk():
            if node.tag != "a" or not node.attrs.get("href"):
                continue
            target = urljoin(final_url, node.attrs["href"]).split("#")[0]
            if not _is_allowed_https(target, allowed_hosts):
                continue
            if "/ct/" not in urlsplit(target).path:
                continue
            label = _norm(node.text())
            if not label or label.lower() in {"xem chi tiết", "chi tiết"}:
                continue
            if has_pii_signal(label, target):
                if target not in seen_blocked:
                    seen_blocked.add(target)
                    bundle["blocked_links"].append({
                        "url": target,
                        "label": label,
                        "reason": "pii_student_data_blocked",
                    })
                continue
            low = label.lower()
            if any(k in low for k in ("đề thi", "đáp án", "khảo sát", "thi thử", "kiểm tra", "hki", "hkii")):
                existing = seen_articles.get(target)
                if existing is None or len(label) > len(existing["title"]):
                    seen_articles[target] = {
                        "url": target,
                        "title": label,
                        "grade_12_hint": ("12" in low or "thpt" in low),
                    }
        bundle["article_links"] = list(seen_articles.values())
        if not bundle["article_links"] and not bundle["blocked_links"]:
            raise ValueError("Trang danh mục cổng giáo dục không tìm thấy bài viết đề/đáp án nào.")

    if bundle["blocked_links"]:
        bundle["warnings"].append(
            f"Đã tự động chặn {len(bundle['blocked_links'])} liên kết có dấu hiệu chứa thông tin học sinh/phòng thi."
        )
    return bundle


def _extract_zim_article(profile: dict, url: str, final_url: str, html: str) -> dict:
    tree = Tree()
    tree.feed(html)
    roots = [n for n in tree.root.walk() if "prose" in _classes(n)]
    if not roots:
        raise ValueError("Cấu trúc bài viết ZIM đã thay đổi: không tìm thấy vùng .prose.")
    root = roots[0]
    title = _extract_title(tree)
    bundle = _base_bundle(profile, "zim_article_v2", url, final_url, html, title, _norm(root.text()))
    allowed_hosts = set(profile.get("allowed_hosts") or [])
    seen_assets, seen_ext = set(), set()
    section = ""

    for node in root.walk():
        text = _norm(node.text())
        if node.tag in {"h2", "h3", "h4"}:
            section = text
        if node.tag in {"p", "li"} and text:
            match = re.match(r"^Câu\s+(\d+)\s*:\s*([ABCD])(?:[.\s]|$)", text)
            if match:
                number = int(match.group(1))
                if 1 <= number <= 200 and str(number) not in bundle["reference_answers"]:
                    bundle["reference_answers"][str(number)] = match.group(2)
        if node.tag == "a" and node.attrs.get("href"):
            target = urljoin(final_url, node.attrs["href"]).split("#")[0]
            if not _is_allowed_https(target, allowed_hosts):
                kind = _classify_external(target)
                if kind in {"google_drive_folder", "google_drive_file", "google_docs"} and target not in seen_ext:
                    seen_ext.add(target)
                    bundle["external_references"].append({
                        "url": target,
                        "kind": kind,
                        "label": text,
                        "reason": "Liên kết ngoài allowlist trong bài viết tham khảo.",
                    })
        if node.tag == "img":
            raw_src = node.attrs.get("data-original") or node.attrs.get("src") or ""
            if not raw_src:
                continue
            target = urljoin(final_url, raw_src).split("#")[0]
            alt = _norm(node.attrs.get("alt", ""))
            hint = (alt + " " + section).lower()
            role = None
            if "đáp án" in hint:
                role = "answer_table"
            elif "đề thi" in hint or "câu " in alt.lower():
                role = "exam_page"
            if role and _is_allowed_https(target, allowed_hosts) and target not in seen_assets:
                seen_assets.add(target)
                bundle["assets"].append({
                    "role": role,
                    "url": target,
                    "format_hint": "image",
                    "section": section,
                    "label": alt,
                    "order": len(bundle["assets"]),
                })

    if not bundle["assets"] and not bundle["reference_answers"]:
        raise ValueError("Bài viết ZIM không trích được ảnh đề/đáp án hoặc lời giải tham khảo.")
    return bundle


def _extract_aggregator_article(profile: dict, url: str, final_url: str, html: str) -> dict:
    tree = Tree()
    tree.feed(html)
    roots = [n for n in tree.root.walk() if "entry-content" in _classes(n)]
    if not roots:
        roots = [n for n in tree.root.walk() if n.tag == "article"]
    if not roots:
        raise ValueError("Cấu trúc trang tổng hợp đã thay đổi: không tìm thấy vùng nội dung bài viết.")
    root = roots[0]
    title = _extract_title(tree)
    bundle = _base_bundle(profile, "aggregator_article_v1", url, final_url, html, title, _norm(root.text()))
    allowed_hosts = set(profile.get("allowed_hosts") or [])
    seen_assets, seen_ext = set(), set()

    for node in root.walk():
        if node.tag == "a" and node.attrs.get("href"):
            target = urljoin(final_url, node.attrs["href"]).split("#")[0]
            label = _norm(node.text())
            fmt = _format_hint(target, label)
            if fmt in {"pdf", "docx", "xlsx", "zip"}:
                if _is_allowed_https(target, allowed_hosts):
                    if target not in seen_assets:
                        seen_assets.add(target)
                        bundle["assets"].append({
                            "role": "exam_or_attachment_pdf",
                            "url": target,
                            "format_hint": fmt,
                            "section": "",
                            "label": label,
                            "order": len(bundle["assets"]),
                        })
                elif target not in seen_ext:
                    seen_ext.add(target)
                    bundle["external_references"].append({
                        "url": target,
                        "kind": _classify_external(target),
                        "label": label,
                        "reason": "Tài liệu nằm ngoài allowlist host của nguồn tổng hợp.",
                    })
        elif node.tag in {"iframe", "embed"} and node.attrs.get("src"):
            src = urljoin(final_url, node.attrs["src"])
            qs = parse_qs(urlsplit(src).query)
            embedded_file = (qs.get("file") or [None])[0]
            if embedded_file:
                target = urljoin(src, embedded_file).split("#")[0]
                if _is_allowed_https(target, allowed_hosts) and target not in seen_assets:
                    seen_assets.add(target)
                    bundle["assets"].append({
                        "role": "embedded_pdf",
                        "url": target,
                        "format_hint": _format_hint(target),
                        "section": "",
                        "label": "PDF.js embed",
                        "order": len(bundle["assets"]),
                    })

    if not bundle["assets"] and not bundle["external_references"]:
        raise ValueError("Bài viết nguồn tổng hợp không có tệp PDF hoặc liên kết tài liệu hợp lệ.")
    return bundle


ADAPTERS = {
    "moet_portal_v1": _extract_moet_portal,
    "chinhphu_article_v2": _extract_chinhphu_article,
    "edu_vn_portal_v1": _extract_edu_vn_portal,
    "zim_article_v2": _extract_zim_article,
    "aggregator_article_v1": _extract_aggregator_article,
}


def extract_from_profile(profile: dict, url: str, html: str, *, final_url: str | None = None) -> dict:
    clean_url = validate_source_url(profile, url)
    adapter_name = resolve_adapter_name(profile)
    extractor = ADAPTERS.get(adapter_name)
    if extractor is None:
        raise ValueError(f"Không có domain adapter cho cấu hình nguồn ({adapter_name or 'chưa khai báo'}).")
    return extractor(profile, clean_url, final_url or clean_url, html)


def probe_source(profile: dict, url: str | None = None, *, crawler: Crawler | None = None) -> dict:
    """Fetch one public article page under profile policy and run its domain adapter.

    Never downloads linked PDFs/images or auto-publishes; returns structured extraction metadata.
    """
    target_url = validate_source_url(profile, url or (profile.get("seed_urls") or [""])[0])
    policy = profile.get("fetch_policy") or {}
    owned_crawler = crawler is None
    if crawler is None:
        crawler = Crawler(
            profile["allowed_hosts"],
            delay=policy.get("min_delay_sec", 2),
            max_bytes=policy.get("max_bytes", 10_000_000),
            max_redirects=policy.get("max_redirects", 2),
        )
    try:
        fetched = crawler.fetch_with_meta(target_url)
        if "html" not in (fetched.mime or "").lower():
            raise ValueError(f"Nguồn không trả về HTML (Content-Type: {fetched.mime}).")
        html = fetched.body.decode("utf-8", errors="replace")
        bundle = extract_from_profile(profile, target_url, html, final_url=fetched.final_url)
        bundle["http"] = {
            "status_code": fetched.status_code,
            "content_type": fetched.mime,
            "bytes": len(fetched.body),
            "etag": fetched.etag,
            "last_modified": fetched.last_modified,
            "redirects": fetched.redirects or [],
        }
        return bundle
    finally:
        if owned_crawler:
            crawler.close()
