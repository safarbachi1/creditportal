"""Safe pure-Python CSS minifier for frontend/styles.css -> frontend/styles.min.css."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "frontend" / "styles.css"
DST = ROOT / "frontend" / "styles.min.css"


def minify_css(css: str) -> str:
    # Protect quoted strings and url(...) values first
    tokens: list[str] = []

    def _stash(match: re.Match[str]) -> str:
        tokens.append(match.group(0))
        return f"__CSS_TOK_{len(tokens) - 1}__"

    # Remove block comments outside strings
    out_parts: list[str] = []
    i = 0
    n = len(css)
    while i < n:
        ch = css[i]
        if ch in ('"', "'"):
            quote = ch
            j = i + 1
            while j < n:
                if css[j] == "\\":
                    j += 2
                    continue
                if css[j] == quote:
                    j += 1
                    break
                j += 1
            out_parts.append(css[i:j])
            i = j
        elif ch == "/" and i + 1 < n and css[i + 1] == "*":
            end = css.find("*/", i + 2)
            i = n if end == -1 else end + 2
        else:
            out_parts.append(ch)
            i += 1
    s = "".join(out_parts)

    # Protect strings and calc(...) expressions (preserve +/- spaces inside calc)
    s = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', _stash, s)
    s = re.sub(r"calc\([^()]*(?:\([^()]*\)[^()]*)*\)", _stash, s)

    # Collapse whitespace
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"\s*([{}:;,>~])\s*", r"\1", s)
    # Restore space after : only for media queries if needed? No, (max-width:900px) is valid CSS.
    # Ensure spaces around combinators/keywords like `and (` and `or (` in @media / @supports
    s = re.sub(r"\band\(", "and (", s)
    s = re.sub(r"\bor\(", "or (", s)
    s = re.sub(r"\bnot\(", "not (", s)
    s = s.replace(";}", "}")
    s = s.strip()

    # Restore tokens in reverse order in case of nested references
    for idx in range(len(tokens) - 1, -1, -1):
        val = tokens[idx]
        if val.startswith("calc("):
            val = re.sub(r"\s+", " ", val)
        s = s.replace(f"__CSS_TOK_{idx}__", val)
    return s


def main() -> None:
    raw = SRC.read_text(encoding="utf-8")
    minified = minify_css(raw)
    # Sanity check balanced braces
    if minified.count("{") != minified.count("}"):
        raise RuntimeError(
            f"Unbalanced braces after minify: {minified.count('{')} vs {minified.count('}')}"
        )
    DST.write_text(minified, encoding="utf-8")
    raw_b = len(raw.encode("utf-8"))
    min_b = len(minified.encode("utf-8"))
    pct = (1.0 - min_b / raw_b) * 100.0 if raw_b else 0.0
    print(f"styles.css: {raw_b:,} B -> styles.min.css: {min_b:,} B ({pct:.1f}% smaller)")


if __name__ == "__main__":
    main()
