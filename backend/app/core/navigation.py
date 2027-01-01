"""Known same-origin destinations after authentication; never arbitrary redirects."""

LOGIN_RETURN_PATHS = frozenset({
    "/", "/history", "/progress", "/admin/crawl",
    "/admin/members", "/admin/results", "/admin/feedback", "/admin/activity",
})


def login_return_to(value: str) -> str:
    return value if value in LOGIN_RETURN_PATHS else "/"
