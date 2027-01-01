"""Canonical multi-subject metadata shared across API, importer and frontend."""

SUBJECTS = [
    {
        "id": "english",
        "label": "Tiếng Anh",
        "defaultCategory": "reading",
        "defaultQuestionCount": 50,
        "defaultDurationSeconds": 3600,
        "accent": "#0b6b50",
        "tint": "#edf7f1",
        "border": "#b8d9c6",
        "supportsRichMath": False,
        "topics": [
            {"id": "reading", "label": "Đọc hiểu"},
            {"id": "grammar", "label": "Ngữ pháp"},
            {"id": "vocabulary", "label": "Từ vựng"},
        ],
    },
    {
        "id": "math",
        "label": "Toán",
        "defaultCategory": "calculus",
        "defaultQuestionCount": 50,
        "defaultDurationSeconds": 5400,
        "accent": "#1d4ed8",
        "tint": "#eff6ff",
        "border": "#bfdbfe",
        "supportsRichMath": True,
        "topics": [
            {"id": "calculus", "label": "Giải tích & Hàm số"},
            {"id": "algebra", "label": "Đại số & Số phức"},
            {"id": "geometry", "label": "Hình học & Oxyz"},
            {"id": "probability", "label": "Tổ hợp & Xác suất"},
        ],
    },
    {
        "id": "physics",
        "label": "Vật lý",
        "defaultCategory": "mechanics",
        "defaultQuestionCount": 40,
        "defaultDurationSeconds": 3000,
        "accent": "#6d28d9",
        "tint": "#f5f3ff",
        "border": "#ddd6fe",
        "supportsRichMath": True,
        "topics": [
            {"id": "mechanics", "label": "Dao động & Sóng cơ"},
            {"id": "electricity", "label": "Điện xoay chiều & Từ trường"},
            {"id": "optics", "label": "Sóng ánh sáng & Lượng tử"},
            {"id": "nuclear", "label": "Vật lý hạt nhân"},
        ],
    },
    {
        "id": "chemistry",
        "label": "Hóa học",
        "defaultCategory": "organic",
        "defaultQuestionCount": 40,
        "defaultDurationSeconds": 3000,
        "accent": "#9d174d",
        "tint": "#fdf2f8",
        "border": "#fbcfe8",
        "supportsRichMath": True,
        "topics": [
            {"id": "organic", "label": "Hóa hữu cơ"},
            {"id": "inorganic", "label": "Hóa vô cơ & Kim loại"},
            {"id": "equilibrium", "label": "Điện li & Cân bằng"},
            {"id": "electrochemistry", "label": "Điện hóa & Ăn mòn"},
        ],
    },
    {
        "id": "biology",
        "label": "Sinh học",
        "defaultCategory": "general",
        "defaultQuestionCount": 40,
        "defaultDurationSeconds": 3000,
        "accent": "#3f6212",
        "tint": "#f4f9ec",
        "border": "#cde3aa",
        "supportsRichMath": True,
        "topics": [
            {"id": "genetics", "label": "Di truyền học"},
            {"id": "evolution", "label": "Tiến hóa & Sinh thái"},
        ],
    },
    {
        "id": "history",
        "label": "Lịch sử",
        "defaultCategory": "general",
        "defaultQuestionCount": 40,
        "defaultDurationSeconds": 3000,
        "accent": "#9a4a0c",
        "tint": "#fef6ec",
        "border": "#f5d5b0",
        "supportsRichMath": False,
        "topics": [
            {"id": "vietnam_history", "label": "Lịch sử Việt Nam"},
            {"id": "world_history", "label": "Lịch sử Thế giới"},
        ],
    },
    {
        "id": "geography",
        "label": "Địa lý",
        "defaultCategory": "general",
        "defaultQuestionCount": 40,
        "defaultDurationSeconds": 3000,
        "accent": "#0e7490",
        "tint": "#ecfeff",
        "border": "#a5f3fc",
        "supportsRichMath": False,
        "topics": [
            {"id": "physical_geo", "label": "Địa lý tự nhiên"},
            {"id": "economic_geo", "label": "Địa lý kinh tế - xã hội"},
        ],
    },
]

SUBJECT_MAP = {item["id"]: item for item in SUBJECTS}


def normalize_subject(subject: str | None) -> str:
    cleaned = (subject or "english").strip().lower()
    return cleaned if cleaned else "english"


def default_category(subject: str | None) -> str:
    meta = SUBJECT_MAP.get(normalize_subject(subject))
    return meta["defaultCategory"] if meta else "general"


def list_subjects() -> list[dict]:
    return [dict(item) for item in SUBJECTS]
