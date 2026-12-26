"""Front matter 解析。

优先用 PyYAML；没有 PyYAML 时回退到内置的 YAML 子集解析器，
覆盖本站内容 schema 所需的语法：标量、行内列表、块状列表、单层嵌套映射。
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Any, Dict, Tuple

try:  # pragma: no cover
    import yaml as _yaml

    _HAS_YAML = True
except Exception:  # pragma: no cover
    _yaml = None
    _HAS_YAML = False

_FM_RE = re.compile(r"^---\s*\r?\n(.*?)\r?\n---\s*\r?\n?", re.S)
_INT_RE = re.compile(r"^-?\d+$")
_FLOAT_RE = re.compile(r"^-?\d+\.\d+$")


def _coerce(value: str) -> Any:
    v = value.strip()
    if not v:
        return ""
    if (v[0] == v[-1]) and v[0] in "\"'":
        return v[1:-1]
    low = v.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "none", "~"):
        return None
    if _INT_RE.match(v):
        return int(v)
    if _FLOAT_RE.match(v):
        return float(v)
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        if not inner:
            return []
        return [_coerce(x) for x in inner.split(",")]
    return v


def _fallback_parse(block: str) -> Dict[str, Any]:
    data: Dict[str, Any] = {}
    current_key: str | None = None
    current_map: Dict[str, Any] = {}
    current_list: list = []
    mode = None  # 'map' | 'list'

    def flush() -> None:
        nonlocal current_key, current_map, current_list, mode
        if current_key is not None and mode == "map":
            data[current_key] = current_map
        elif current_key is not None and mode == "list":
            data[current_key] = current_list
        current_map, current_list, mode = {}, [], None
        current_key = None

    for raw in block.split("\n"):
        line = raw.rstrip()
        if not line.strip() or line.strip().startswith("#"):
            continue

        # 块状列表项
        m = re.match(r"^(\s*)-\s+(.*)$", line)
        if m and mode == "list":
            current_list.append(_coerce(m.group(2)))
            continue

        # 嵌套映射项
        m = re.match(r"^(\s+)([A-Za-z_][A-Za-z0-9_\-]*)\s*:\s*(.*)$", line)
        if m and mode == "map":
            current_map[m.group(2)] = _coerce(m.group(3))
            continue

        # 顶层键
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_\-]*)\s*:\s*(.*)$", line)
        if m:
            flush()
            key, val = m.group(1), m.group(2).strip()
            if val == "":
                current_key = key
                mode = None
            elif val == "[]":
                data[key] = []
            else:
                data[key] = _coerce(val)
            continue

        # 顶层键后面紧跟的块状列表
        if current_key and re.match(r"^-\s+", line):
            flush()
            current_key = None

    flush()
    # 处理 "key:" 之后出现列表的情况：重新扫描
    lines = block.split("\n")
    i = 0
    while i < len(lines):
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_\-]*)\s*:\s*$", lines[i].rstrip())
        if m:
            key = m.group(1)
            j = i + 1
            items = []
            while j < len(lines) and re.match(r"^\s*-\s+", lines[j]):
                items.append(_coerce(re.sub(r"^\s*-\s+", "", lines[j]).strip()))
                j += 1
            if items:
                data[key] = items
                i = j
                continue
        i += 1
    return data


def parse(text: str) -> Tuple[Dict[str, Any], str]:
    """返回 (frontmatter dict, 正文 markdown)。"""
    m = _FM_RE.match(text)
    if not m:
        return {}, text
    block = m.group(1)
    body = text[m.end():]
    if _HAS_YAML:
        try:
            data = _yaml.safe_load(block) or {}
            if not isinstance(data, dict):
                data = {}
        except Exception:
            data = _fallback_parse(block)
    else:
        data = _fallback_parse(block)
    return data, body


def to_date(value: Any) -> _dt.date | None:
    if isinstance(value, _dt.datetime):
        return value.date()
    if isinstance(value, _dt.date):
        return value
    if isinstance(value, str):
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S"):
            try:
                return _dt.datetime.strptime(value.strip(), fmt).date()
            except ValueError:
                continue
    return None