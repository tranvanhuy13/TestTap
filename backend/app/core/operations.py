"""Bounded per-process request limits for the current single-process deployment."""
import hashlib
import math
from threading import Lock
import time


DEFAULT_LIMITS = {'attempts': 20, 'study_sessions': 30, 'oauth': 10, 'admin': 60, 'feedback': 20, 'question_reports': 20}


class RequestLimiter:
    def __init__(self, *, limits=None, window_seconds=60, max_keys=10_000, clock=time.monotonic):
        self.limits = limits or dict(DEFAULT_LIMITS)
        if window_seconds <= 0 or max_keys <= 0 or any(v <= 0 for v in self.limits.values()):
            raise ValueError('Rate limits must be positive.')
        self.window = window_seconds
        self.max_keys = max_keys
        self.clock = clock
        self.entries = {}
        self.lock = Lock()

    def retry_after(self, method, path, peer):
        if method == 'POST' and (
            path == '/api/attempts'
            or path == '/api/me/wrong-questions/retry'
            or (path.startswith('/api/attempts/') and path.endswith('/retry-wrong'))
        ):
            group = 'attempts'
        elif method == 'POST' and path == '/api/study-sessions':
            group = 'study_sessions'
        elif method == 'GET' and path == '/api/auth/google/start':
            group = 'oauth'
        elif path.startswith('/api/admin/'):
            group = 'admin'
        elif method == 'POST' and path in {'/api/feedback', '/api/feedback/dismiss'}:
            group = 'feedback'
        elif method == 'POST' and path == '/api/question-reports':
            group = 'question_reports'
        else:
            # Saving/submitting an existing attempt or checking a study question is never throttled by this gate.
            return 0
        limit = self.limits.get(group, DEFAULT_LIMITS.get(group, 20))
        key = (group, hashlib.sha256(peer.encode()).digest())
        with self.lock:
            now = self.clock()
            entry = self.entries.get(key)
            if entry is not None and entry[0] + self.window > now:
                start, count = entry
                if count >= limit:
                    return max(1, math.ceil(start + self.window - now))
                self.entries[key] = (start, count+1)
                return 0
            if len(self.entries) >= self.max_keys:
                self.entries = {k:v for k,v in self.entries.items() if v[0] + self.window > now}
                if len(self.entries) >= self.max_keys:
                    return max(1, math.ceil(min(v[0] for v in self.entries.values()) + self.window - now))
            self.entries[key] = (now, 1)
            return 0
