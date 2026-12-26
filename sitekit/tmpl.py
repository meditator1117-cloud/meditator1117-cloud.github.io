"""极简模板引擎。

支持：
  {{ expr }}          HTML 转义输出
  {{{ expr }}}       原样输出
  {% if expr %} ... {% elif expr %} ... {% else %} ... {% endif %}
  {% for item in expr %} ... {% endfor %}     （提供 loop.index / loop.first / loop.last）
  {{ expr | filter }} / {{ expr | filter(arg) }}

表达式用 Python 的 eval 求值，命名空间限定为传入的上下文 + 内置过滤器。
模板文件由站点维护者自己编写，不存在不可信输入。
"""
from __future__ import annotations

import html
import re
from typing import Any, Dict, List, Sequence, Tuple

TOKEN_RE = re.compile(
    r"\{\{\{\s*(?P<raw>.*?)\s*\}\}\}"
    r"|\{\{\s*(?P<esc>.*?)\s*\}\}"
    r"|\{%\s*(?P<tag>.*?)\s*%\}",
    re.S,
)

FOR_RE = re.compile(r"^for\s+([A-Za-z_][A-Za-z0-9_]*(?:\s*,\s*[A-Za-z_][A-Za-z0-9_]*)*)\s+in\s+(.+)$", re.S)
IF_RE = re.compile(r"^if\s+(.+)$", re.S)


# --------------------------------------------------------------------------- #
# 过滤器
# --------------------------------------------------------------------------- #

def _f_upper(v: Any) -> str:
    return str(v).upper()


def _f_lower(v: Any) -> str:
    return str(v).lower()


def _f_trim(v: Any) -> str:
    return str(v).strip()


def _f_escape(v: Any) -> str:
    return html.escape(str(v), quote=True)


class SafeString(str):
    """标记为「已经安全，无需转义」的字符串。"""

    __slots__ = ()


def _f_safe(v: Any) -> Any:
    return SafeString(v if isinstance(v, str) else str(v))


def _f_default(v: Any, fallback: str = "") -> Any:
    return fallback if v in (None, "", [], {}) else v


def _f_truncate(v: Any, length: int = 120, suffix: str = "…") -> str:
    s = str(v)
    return s if len(s) <= length else s[:length].rstrip() + suffix


def _f_date(v: Any, fmt: str = "%Y-%m-%d") -> str:
    import datetime as _dt

    if isinstance(v, (_dt.datetime, _dt.date)):
        return v.strftime(fmt)
    return str(v)


def _f_join(v: Any, sep: str = ", ") -> str:
    if isinstance(v, (list, tuple)):
        return sep.join(str(x) for x in v)
    return str(v)


def _f_number(v: Any) -> str:
    try:
        return f"{int(v):,}"
    except (TypeError, ValueError):
        return str(v)


def _f_length(v: Any) -> int:
    try:
        return len(v)
    except TypeError:
        return 0


FILTERS = {
    "length": _f_length,
    "count": _f_length,
    "upper": _f_upper,
    "lower": _f_lower,
    "trim": _f_trim,
    "escape": _f_escape,
    "safe": _f_safe,
    "default": _f_default,
    "truncate": _f_truncate,
    "date": _f_date,
    "join": _f_join,
    "number": _f_number,
}


# --------------------------------------------------------------------------- #
# 解析
# --------------------------------------------------------------------------- #

class _IfNode:
    __slots__ = ("branches",)

    def __init__(self) -> None:
        self.branches: List[Tuple[str | None, List[Any]]] = []


def _tokenize(source: str) -> List[Tuple[str, str]]:
    tokens: List[Tuple[str, str]] = []
    pos = 0
    for m in TOKEN_RE.finditer(source):
        if m.start() > pos:
            tokens.append(("text", source[pos : m.start()]))
        if m.group("raw") is not None:
            tokens.append(("raw", m.group("raw")))
        elif m.group("esc") is not None:
            tokens.append(("esc", m.group("esc")))
        else:
            tokens.append(("tag", m.group("tag")))
        pos = m.end()
    if pos < len(source):
        tokens.append(("text", source[pos:]))
    return tokens


def _parse(tokens: Sequence[Tuple[str, str]]) -> List[Any]:
    """返回节点列表。

    节点类型：
      ("text"|"raw"|"esc", value)
      ("for", name, expr, children)
      ("if", _IfNode)
    """
    root: List[Any] = []
    containers: List[List[Any]] = [root]
    if_stack: List[_IfNode] = []

    i = 0
    while i < len(tokens):
        kind, value = tokens[i]
        cur = containers[-1]

        if kind == "text":
            cur.append(("text", value))
            i += 1
            continue
        if kind in ("raw", "esc"):
            cur.append((kind, value))
            i += 1
            continue

        tag = value.strip()

        if tag.startswith("for "):
            m = FOR_RE.match(tag)
            if not m:
                raise ValueError(f"非法的 for 标签: {tag}")
            children: List[Any] = []
            cur.append(("for", m.group(1), m.group(2).strip(), children))
            containers.append(children)
            i += 1
            continue

        if tag.startswith("if "):
            m = IF_RE.match(tag)
            if not m:
                raise ValueError(f"非法的 if 标签: {tag}")
            node = _IfNode()
            branch_children: List[Any] = []
            node.branches.append((m.group(1).strip(), branch_children))
            cur.append(("if", node))
            containers.append(branch_children)
            if_stack.append(node)
            i += 1
            continue

        if tag == "elif":
            if not if_stack:
                raise ValueError("elif 没有对应的 if")
            node = if_stack[-1]
            branch_children = []
            node.branches.append((value.strip()[4:].strip(), branch_children))
            containers.append(branch_children)
            i += 1
            continue

        if tag == "else":
            if not if_stack:
                raise ValueError("else 没有对应的 if")
            node = if_stack[-1]
            branch_children = []
            node.branches.append((None, branch_children))
            containers.append(branch_children)
            i += 1
            continue

        if tag == "endif":
            if not if_stack:
                raise ValueError("endif 没有对应的 if")
            containers.pop()
            if_stack.pop()
            i += 1
            continue

        if tag == "endfor":
            containers.pop()
            i += 1
            continue

        if tag.startswith("comment"):
            i += 1
            continue

        raise ValueError(f"未知的模板标签: {tag}")

    return root


# --------------------------------------------------------------------------- #
# 求值与渲染
# --------------------------------------------------------------------------- #

_FILTER_CALL_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*(?:\((.*)\))?$", re.S)


def _split_pipes(expr: str) -> List[str]:
    """按 | 切分，但忽略字符串字面量与括号内的 |。"""
    parts: List[str] = []
    depth = 0
    quote = ""
    buf: List[str] = []
    for ch in expr:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = ""
            continue
        if ch in "\"'":
            quote = ch
            buf.append(ch)
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "|" and depth == 0:
            parts.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
    parts.append("".join(buf))
    return parts


_COMPARE_OPS = {
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    ">=": lambda a, b: a >= b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    "<": lambda a, b: a < b,
}


def _find_top_level_compare(expr: str) -> Tuple[int, str | None]:
    """找到最外层的比较运算符位置，忽略字符串字面量和括号内部。"""
    depth = 0
    quote = ""
    i = 0
    n = len(expr)
    while i < n:
        ch = expr[i]
        if quote:
            if ch == quote:
                quote = ""
            i += 1
            continue
        if ch in "\"'":
            quote = ch
            i += 1
            continue
        if ch in "([{":
            depth += 1
            i += 1
            continue
        if ch in ")]}":
            depth -= 1
            i += 1
            continue
        if depth == 0:
            for op in ("==", "!=", ">=", "<=", ">", "<"):
                if expr.startswith(op, i):
                    return i, op
        i += 1
    return -1, None


def _eval_value(expr: str, ctx: Dict[str, Any]) -> Any:
    """求值一段可能带过滤器链的表达式。"""
    segments = _split_pipes(expr.strip())
    value = eval(segments[0], {"__builtins__": {"len": len, "range": range, "str": str, "int": int}}, dict(ctx))
    for seg in segments[1:]:
        seg = seg.strip()
        if not seg:
            continue
        m = _FILTER_CALL_RE.match(seg)
        if not m or m.group(1) not in FILTERS:
            raise ValueError(f"未知的过滤器: {seg}")
        fn = FILTERS[m.group(1)]
        arg = m.group(2)
        if arg is None:
            value = fn(value)
        else:
            value = fn(value, eval(arg, {"__builtins__": {}}, dict(ctx)))
    return value


def _eval_expr(expr: str, ctx: Dict[str, Any]) -> Any:
    """求值表达式，支持「过滤器链 + 比较运算符」组合，例如 toc | length > 2。"""
    expr = expr.strip()
    idx, op = _find_top_level_compare(expr)
    if idx >= 0 and op is not None:
        left = _eval_value(expr[:idx], ctx)
        right = _eval_value(expr[idx + len(op) :], ctx)
        return _COMPARE_OPS[op](left, right)
    return _eval_value(expr, ctx)


def _render_nodes(nodes: Sequence[Any], ctx: Dict[str, Any]) -> str:
    out: List[str] = []
    for node in nodes:
        kind = node[0]
        if kind == "text":
            out.append(node[1])
        elif kind == "raw":
            out.append(str(_eval_expr(node[1], ctx)))
        elif kind == "esc":
            value = _eval_expr(node[1], ctx)
            if isinstance(value, SafeString):
                out.append(str(value))
            else:
                out.append(html.escape(str(value), quote=True))
        elif kind == "for":
            _, names, expr, children = node
            names = [n.strip() for n in names.split(",") if n.strip()]
            seq = _eval_expr(expr, ctx) or []
            if isinstance(seq, dict):
                seq = list(seq.items())
            total = len(seq)
            for idx, item in enumerate(seq):
                sub = dict(ctx)
                if len(names) == 1:
                    sub[names[0]] = item
                elif len(names) == 2:
                    try:
                        k, v = item
                    except (TypeError, ValueError):
                        k, v = idx, item
                    sub[names[0]], sub[names[1]] = k, v
                else:
                    sub[names[0]] = item
                sub["loop"] = {
                    "index": idx + 1,
                    "index0": idx,
                    "first": idx == 0,
                    "last": idx == total - 1,
                    "length": total,
                }
                out.append(_render_nodes(children, sub))
        elif kind == "if":
            _, node_if = node
            for cond, children in node_if.branches:
                if cond is None:
                    out.append(_render_nodes(children, ctx))
                    break
                try:
                    truthy = bool(_eval_expr(cond, ctx))
                except Exception:
                    truthy = False
                if truthy:
                    out.append(_render_nodes(children, ctx))
                    break
    return "".join(out)


# --------------------------------------------------------------------------- #
# 对外接口
# --------------------------------------------------------------------------- #

class AttrDict(dict):
    """支持属性访问的字典，让模板里能写 site.tagline 而不是 site['tagline']。"""

    def __getattr__(self, item: str) -> Any:
        try:
            return self[item]
        except KeyError as exc:  # pragma: no cover
            raise AttributeError(item) from exc

    def __setattr__(self, key: str, value: Any) -> None:
        self[key] = value


def _wrap(value: Any) -> Any:
    """递归地把字典转成 AttrDict，列表里的元素同样处理。"""
    if isinstance(value, AttrDict):
        return value
    if isinstance(value, dict):
        return AttrDict({k: _wrap(v) for k, v in value.items()})
    if isinstance(value, list):
        return [_wrap(v) for v in value]
    if isinstance(value, tuple):
        return tuple(_wrap(v) for v in value)
    return value


class Template:
    def __init__(self, source: str, name: str = "<string>") -> None:
        self.name = name
        self._nodes = _parse(_tokenize(source))

    def render(self, **ctx: Any) -> str:
        scope = _wrap(dict(ctx))
        scope.setdefault("loop", {})
        return _render_nodes(self._nodes, scope)


def render_string(source: str, **ctx: Any) -> str:
    return Template(source).render(**ctx)