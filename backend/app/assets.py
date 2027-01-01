"""Validated, sanitized immutable figure/diagram assets for exam versions."""
import base64
import hashlib
import io
import re
import time
import xml.etree.ElementTree as ET

from PIL import Image

MAX_ASSET_BYTES = 2 * 1024 * 1024
MAX_DIMENSION = 4096

ALLOWED_SVG_TAGS = {
    "svg", "g", "path", "line", "polyline", "polygon", "rect", "circle",
    "ellipse", "text", "tspan", "defs", "marker", "clipPath",
    "linearGradient", "radialGradient", "stop", "title", "desc", "use",
}

ALLOWED_SVG_ATTRS = {
    "xmlns", "viewBox", "width", "height", "x", "y", "x1", "y1", "x2", "y2",
    "cx", "cy", "r", "rx", "ry", "d", "points", "fill", "fill-opacity",
    "fill-rule", "stroke", "stroke-width", "stroke-dasharray", "stroke-linecap",
    "stroke-linejoin", "stroke-opacity", "opacity", "transform", "id", "class",
    "font-family", "font-size", "font-weight", "font-style", "text-anchor",
    "dominant-baseline", "dx", "dy", "letter-spacing", "marker-end",
    "marker-start", "marker-mid", "markerWidth", "markerHeight", "refX", "refY",
    "orient", "clip-path", "offset", "stop-color", "stop-opacity",
    "gradientUnits", "spreadMethod", "preserveAspectRatio", "aria-label",
    "role", "href",
}

UNSAFE_XML_PATTERN = re.compile(r"<!(?:DOCTYPE|ENTITY)|<\?xml-stylesheet", re.I)
UNSAFE_VALUE_PATTERN = re.compile(r"(?:javascript:|data:|vbscript:|expression\s*\(|url\s*\(\s*['\"]?https?:)", re.I)
SVG_NS = "http://www.w3.org/2000/svg"
XLINK_HREF = "{http://www.w3.org/1999/xlink}href"


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def sanitize_svg(svg_text: str) -> tuple[bytes, int | None, int | None]:
    raw = svg_text.strip()
    if not raw or len(raw.encode("utf-8")) > MAX_ASSET_BYTES:
        raise ValueError("SVG rỗng hoặc vượt giới hạn 2 MiB.")
    if UNSAFE_XML_PATTERN.search(raw):
        raise ValueError("SVG chứa khai báo XML không được phép.")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as error:
        raise ValueError("SVG không hợp lệ.") from error
    if _local_name(root.tag) != "svg":
        raise ValueError("Thẻ gốc của hình vector phải là <svg>.")

    ET.register_namespace("", SVG_NS)

    def clean(element: ET.Element):
        name = _local_name(element.tag)
        if name not in ALLOWED_SVG_TAGS:
            raise ValueError(f"Thẻ SVG không được phép: {name}.")
        element.tag = f"{{{SVG_NS}}}{name}"
        cleaned_attrs = {}
        for attr_key, attr_value in list(element.attrib.items()):
            if attr_key == XLINK_HREF:
                local_attr = "href"
            elif "}" in attr_key:
                raise ValueError(f"Thuộc tính SVG có namespace không được phép: {attr_key}.")
            else:
                local_attr = attr_key
            if local_attr.lower().startswith("on") or local_attr not in ALLOWED_SVG_ATTRS:
                raise ValueError(f"Thuộc tính SVG không được phép: {local_attr}.")
            if UNSAFE_VALUE_PATTERN.search(attr_value):
                raise ValueError(f"Giá trị thuộc tính SVG không an toàn: {local_attr}.")
            if local_attr == "href" and not attr_value.startswith("#"):
                raise ValueError("SVG chỉ cho phép tham chiếu nội bộ (#id).")
            cleaned_attrs[local_attr] = attr_value
        element.attrib.clear()
        element.attrib.update(cleaned_attrs)
        for child in list(element):
            clean(child)

    clean(root)
    width = _parse_svg_dim(root.attrib.get("width"))
    height = _parse_svg_dim(root.attrib.get("height"))
    if (width is not None and width > MAX_DIMENSION) or (height is not None and height > MAX_DIMENSION):
        raise ValueError("Kích thước SVG vượt giới hạn 4096 px.")
    data = ET.tostring(root, encoding="utf-8", xml_declaration=False)
    if len(data) > MAX_ASSET_BYTES:
        raise ValueError("SVG sau chuẩn hóa vượt giới hạn 2 MiB.")
    return data, width, height


def _parse_svg_dim(value: str | None) -> int | None:
    if not value:
        return None
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:px)?\s*", value)
    if not match:
        return None
    parsed = int(round(float(match.group(1))))
    return parsed if parsed > 0 else None


def validate_raster(data: bytes, mime: str) -> tuple[bytes, int, int]:
    if not data or len(data) > MAX_ASSET_BYTES:
        raise ValueError("Ảnh rỗng hoặc vượt giới hạn 2 MiB.")
    signatures = {
        "image/png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/jpeg": data.startswith(b"\xff\xd8\xff"),
        "image/webp": data[:4] == b"RIFF" and data[8:12] == b"WEBP",
    }
    if not signatures.get(mime, False):
        raise ValueError("Chữ ký ảnh không khớp định dạng MIME.")
    try:
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
            if width <= 0 or height <= 0 or width > MAX_DIMENSION or height > MAX_DIMENSION:
                raise ValueError("Kích thước ảnh vượt giới hạn 4096 px.")
            if getattr(image, "n_frames", 1) != 1:
                raise ValueError("Không hỗ trợ ảnh động nhiều frame.")
            image.verify()
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("Dữ liệu ảnh không hợp lệ.") from error
    return data, width, height


def prepare_asset(asset: dict) -> tuple[dict, bytes | None]:
    """Validate an asset declaration and return (public_metadata, binary_bytes_or_none)."""
    mime = asset["mime"]
    has_svg = "svg" in asset
    has_b64 = "data_base64" in asset
    if has_svg and has_b64:
        raise ValueError("Mỗi asset chỉ được cung cấp svg hoặc data_base64.")

    raw_bytes: bytes | None = None
    width = asset.get("width")
    height = asset.get("height")

    if has_svg:
        if mime != "image/svg+xml":
            raise ValueError("Trường svg chỉ áp dụng cho image/svg+xml.")
        raw_bytes, parsed_w, parsed_h = sanitize_svg(asset["svg"])
        width = width or parsed_w
        height = height or parsed_h
    elif has_b64:
        try:
            decoded = base64.b64decode(asset["data_base64"], validate=True)
        except Exception as error:
            raise ValueError("data_base64 của asset không hợp lệ.") from error
        if mime == "image/svg+xml":
            raw_bytes, parsed_w, parsed_h = sanitize_svg(decoded.decode("utf-8"))
            width = width or parsed_w
            height = height or parsed_h
        else:
            raw_bytes, parsed_w, parsed_h = validate_raster(decoded, mime)
            width = width or parsed_w
            height = height or parsed_h
    else:
        if not asset.get("sha256"):
            raise ValueError("Asset phải có svg, data_base64 hoặc sha256 đã lưu.")

    sha256 = hashlib.sha256(raw_bytes).hexdigest() if raw_bytes is not None else asset["sha256"]
    if raw_bytes is not None and asset.get("sha256") and asset["sha256"] != sha256:
        raise ValueError("sha256 của asset không khớp dữ liệu sau chuẩn hóa.")

    metadata = {
        "id": asset["id"],
        "kind": asset.get("kind", "figure"),
        "mime": mime,
        "sha256": sha256,
        "url": f"/api/assets/{sha256}",
        "alt": asset["alt"],
    }
    if width is not None:
        metadata["width"] = int(width)
    if height is not None:
        metadata["height"] = int(height)
    if asset.get("caption"):
        metadata["caption"] = asset["caption"]
    return metadata, raw_bytes


def store_asset(session, ExamAsset, metadata: dict, raw_bytes: bytes | None):
    existing = session.get(ExamAsset, metadata["sha256"])
    if existing is not None:
        if existing.mime_type != metadata["mime"]:
            raise ValueError("Asset trùng sha256 nhưng khác MIME.")
        return
    if raw_bytes is None:
        raise ValueError(f"Thiếu dữ liệu binary cho asset {metadata['id']} ({metadata['sha256']}).")
    session.add(ExamAsset(
        sha256=metadata["sha256"],
        mime_type=metadata["mime"],
        content=raw_bytes,
        size_bytes=len(raw_bytes),
        width=metadata.get("width"),
        height=metadata.get("height"),
        created_at=time.time(),
    ))
