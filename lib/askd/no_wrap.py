from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field


_ENGLISH_JSON_ONLY_MARKERS = (
    "json only",
    "return exactly",
    "return exactly keys",
    "single json object",
    "json object",
    "only output",
)

_CHINESE_JSON_ONLY_MARKERS = (
    "单个 JSON 对象",
    "只需输出一个 JSON 对象",
    "仅输出 JSON",
    "只输出 JSON",
    "JSON 对象",
)


def wants_json_only_reply(message: str) -> bool:
    """Best-effort detection for prompts that require a single machine-parseable JSON payload."""
    raw = message or ""
    msg = raw.lower()
    if "json" not in msg:
        return False
    return any(marker in msg for marker in _ENGLISH_JSON_ONLY_MARKERS) or any(
        marker in raw for marker in _CHINESE_JSON_ONLY_MARKERS
    )


def strip_markdown_json_fence(reply: str) -> str:
    """Accept fenced JSON replies so no-wrap callers can still parse common model output."""
    text = (reply or "").strip()
    if not text.startswith("```"):
        return text
    lines = text.splitlines()
    if len(lines) >= 3 and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip()
    return text


def _next_nonspace(text: str, start: int) -> str | None:
    for index in range(max(0, start), len(text)):
        char = text[index]
        if not char.isspace():
            return char
    return None


def _extract_outer_json_payload(text: str) -> str:
    stripped = strip_markdown_json_fence(text).strip()
    if not stripped:
        return ""
    if stripped[0] not in "{[":
        first_obj = stripped.find("{")
        first_arr = stripped.find("[")
        starts = [pos for pos in (first_obj, first_arr) if pos >= 0]
        if not starts:
            return stripped
        stripped = stripped[min(starts) :]

    opener = stripped[0]
    closer = "}" if opener == "{" else "]"
    depth = 0
    in_string = False
    escaped = False
    for index, char in enumerate(stripped):
        if in_string:
            if escaped:
                escaped = False
                continue
            if char == "\\":
                escaped = True
                continue
            if char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
            continue
        if char == opener:
            depth += 1
            continue
        if char == closer:
            depth -= 1
            if depth == 0:
                return stripped[: index + 1]
    return stripped


def _repair_jsonish_text(text: str) -> str:
    raw = _extract_outer_json_payload(text)
    if not raw:
        return raw

    out: list[str] = []
    in_string = False
    escaped = False

    for index, char in enumerate(raw):
        if in_string:
            if escaped:
                out.append(char)
                escaped = False
                continue
            if char == "\\":
                out.append(char)
                escaped = True
                continue
            if char == '"':
                nxt = _next_nonspace(raw, index + 1)
                if nxt in {None, ",", "]", "}", ":"}:
                    out.append(char)
                    in_string = False
                else:
                    out.append('\\"')
                continue
            if char in {"\n", "\r", "\t"}:
                out.append(" ")
                continue
            out.append(char)
            continue

        if char == '"':
            in_string = True
            out.append(char)
            continue
        out.append(char)

    repaired = "".join(out)
    repaired = re.sub(r",(\s*[}\]])", r"\1", repaired)
    return repaired


def parse_jsonish_payload(reply: str) -> object | None:
    candidates = [
        strip_markdown_json_fence(reply).strip(),
        _extract_outer_json_payload(reply),
        _repair_jsonish_text(reply),
    ]
    seen: set[str] = set()
    for candidate in candidates:
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        try:
            return json.loads(candidate)
        except Exception:
            continue
    return None


def normalize_json_only_reply(message: str, reply: str) -> str | None:
    if not wants_json_only_reply(message):
        return None
    parsed = parse_jsonish_payload(reply)
    if parsed is None:
        return None
    return json.dumps(parsed, ensure_ascii=False)


def is_valid_json_payload(reply: str) -> bool:
    return parse_jsonish_payload(reply) is not None


def should_accept_nowrap_reply(message: str, reply: str) -> bool:
    text = (reply or "").strip()
    if not text:
        return False
    return wants_json_only_reply(message) and is_valid_json_payload(text)


@dataclass
class NoWrapCompletionTracker:
    """Unifies no-wrap completion semantics across providers.

    JSON-only prompts complete only after a valid JSON payload arrives.
    Plain-text prompts complete after the reply stops changing for the idle window.
    """
    message: str
    idle_timeout_s: float
    last_snapshot: str = ""
    last_changed_at: float = field(default_factory=time.time)
    json_only: bool = field(init=False)

    def __post_init__(self) -> None:
        self.json_only = wants_json_only_reply(self.message)

    def observe(self, reply: str, *, now: float | None = None) -> bool:
        text = (reply or "").strip()
        if not text:
            return False
        if now is None:
            now = time.time()

        changed = text != self.last_snapshot
        if changed:
            self.last_snapshot = text
            self.last_changed_at = now

        if self.json_only:
            return is_valid_json_payload(text)

        return (not changed) and (now - self.last_changed_at >= self.idle_timeout_s)
