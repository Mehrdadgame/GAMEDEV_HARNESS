#!/usr/bin/env python3
"""Static analyzer for Unity C# anti-patterns.

Checks recursively for `.cs` files under a target directory (or a single file):
  - Errors (exit code 1): Inside Update(), FixedUpdate(), or LateUpdate():
      * UNITY001: GetComponent< / GetComponents< / GetComponentInChildren< / GetComponentInParent<
      * UNITY002: GameObject.Find / FindWithTag / FindGameObjectWithTag / FindGameObjectsWithTag
      * UNITY003: FindObjectOfType / FindObjectsOfType
      * UNITY004: Camera.main
      * UNITY005: LINQ (.Where(, .Select(, .ToList()
  - Warnings (exit code 0, or 1 with --strict): Anywhere in .cs files:
      * UNITY101: Resources.Load (recommends Addressables)
"""

from __future__ import annotations

import argparse
import bisect
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Pattern, Sequence, Tuple

SKIP_DIRS = {
    ".git",
    ".vs",
    "Library",
    "Temp",
    "Obj",
    "obj",
    "Build",
    "Builds",
    "Logs",
    "UserSettings",
    "__pycache__",
    "node_modules",
}


@dataclass(frozen=True)
class Rule:
    rule_id: str
    severity: str  # "ERROR" or "WARNING"
    pattern: Pattern[str]
    message: str


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: str
    file_path: Path
    line_no: int
    message: str
    snippet: str


HOT_LOOP_RULES: Tuple[Rule, ...] = (
    Rule(
        rule_id="UNITY001",
        severity="ERROR",
        pattern=re.compile(r"\bGetComponent(?:s|InChildren|InParent)?\s*<"),
        message="Avoid GetComponent<T>() inside {method}(); cache references in Awake() or Start().",
    ),
    Rule(
        rule_id="UNITY002",
        severity="ERROR",
        pattern=re.compile(r"\bGameObject\.Find(?:WithTag|GameObjectsWithTag|GameObjectWithTag)?\s*\("),
        message="Avoid GameObject.Find*() inside {method}(); cache references or inject dependencies.",
    ),
    Rule(
        rule_id="UNITY003",
        severity="ERROR",
        pattern=re.compile(r"\bFindObjects?OfType\b"),
        message="Avoid FindObjectOfType inside {method}(); cache references or use a registry/event.",
    ),
    Rule(
        rule_id="UNITY004",
        severity="ERROR",
        pattern=re.compile(r"\bCamera\.main\b"),
        message="Avoid Camera.main inside {method}(); cache the Camera reference in Awake() or Start().",
    ),
    Rule(
        rule_id="UNITY005",
        severity="ERROR",
        pattern=re.compile(r"\.(?:Where|Select|ToList)\s*\("),
        message="Avoid LINQ allocations inside {method}(); use a zero-alloc for loop and reusable buffers.",
    ),
)

FILE_WIDE_RULES: Tuple[Rule, ...] = (
    Rule(
        rule_id="UNITY101",
        severity="WARNING",
        pattern=re.compile(r"\bResources\.Load(?:All|Async)?\b"),
        message="Avoid Resources.Load(); prefer Addressables (Addressables.LoadAssetAsync<T> / AssetReferenceT<T>).",
    ),
)

METHOD_DECL_RE = re.compile(r"\bvoid\s+(Update|FixedUpdate|LateUpdate)\s*\(\s*\)")


def _mask_char(ch: str) -> str:
    return "\n" if ch == "\n" else " "


def mask_csharp_comments_and_strings(source: str) -> str:
    """Replace C# comments and string/char literal contents with spaces.

    Newlines are preserved so offsets map cleanly to original line numbers.
    Executable expressions inside interpolated strings ($"...{expr}...") are
    kept intact so hot-loop violations inside interpolation are still caught.
    """
    n = len(source)
    out: List[str] = []
    i = 0
    # Stack entries: (is_verbatim, brace_depth_inside_interpolation)
    interp_stack: List[Tuple[bool, int]] = []

    def consume_string_content(pos: int, is_verbatim: bool, is_interp: bool) -> int:
        while pos < n:
            ch = source[pos]
            if is_interp and ch == "{":
                if pos + 1 < n and source[pos + 1] == "{":
                    out.append("  ")
                    pos += 2
                    continue
                out.append("(")  # Preserve separator without confusing brace matcher
                interp_stack.append((is_verbatim, 1))
                return pos + 1
            if ch == '"':
                if is_verbatim and pos + 1 < n and source[pos + 1] == '"':
                    out.append("  ")
                    pos += 2
                    continue
                out.append('"')
                return pos + 1
            if not is_verbatim and ch == "\\":
                if pos + 1 < n:
                    out.append(_mask_char(ch))
                    out.append(_mask_char(source[pos + 1]))
                    pos += 2
                    continue
            out.append(_mask_char(ch))
            pos += 1
        return pos

    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""

        # Check interpolation exit
        if interp_stack:
            is_verb, depth = interp_stack[-1]
            if ch == "{":
                interp_stack[-1] = (is_verb, depth + 1)
                out.append(ch)
                i += 1
                continue
            if ch == "}":
                depth -= 1
                if depth == 0:
                    interp_stack.pop()
                    out.append(")")
                    i = consume_string_content(i + 1, is_verb, True)
                    continue
                interp_stack[-1] = (is_verb, depth)
                out.append(ch)
                i += 1
                continue

        # Single-line comment
        if ch == "/" and nxt == "/":
            out.append("  ")
            i += 2
            while i < n and source[i] != "\n":
                out.append(" ")
                i += 1
            continue

        # Block comment
        if ch == "/" and nxt == "*":
            out.append("  ")
            i += 2
            while i < n:
                if source[i] == "*" and i + 1 < n and source[i + 1] == "/":
                    out.append("  ")
                    i += 2
                    break
                out.append(_mask_char(source[i]))
                i += 1
            continue

        # Raw string literal (C# 11): """ ... """
        if ch == '"' and source.startswith('"""', i):
            quote_count = 0
            while i + quote_count < n and source[i + quote_count] == '"':
                quote_count += 1
            closing = '"' * quote_count
            out.extend(" " * quote_count)
            i += quote_count
            while i < n:
                if source.startswith(closing, i):
                    out.extend(" " * quote_count)
                    i += quote_count
                    break
                out.append(_mask_char(source[i]))
                i += 1
            continue

        # Prefixed strings: $@"...", @$"...", $"...", @"..."
        if ch == "$" and nxt == "@" and i + 2 < n and source[i + 2] == '"':
            out.append('  "')
            i = consume_string_content(i + 3, is_verbatim=True, is_interp=True)
            continue
        if ch == "@" and nxt == "$" and i + 2 < n and source[i + 2] == '"':
            out.append('  "')
            i = consume_string_content(i + 3, is_verbatim=True, is_interp=True)
            continue
        if ch == "$" and nxt == '"':
            out.append(' "')
            i = consume_string_content(i + 2, is_verbatim=False, is_interp=True)
            continue
        if ch == "@" and nxt == '"':
            out.append(' "')
            i = consume_string_content(i + 2, is_verbatim=True, is_interp=False)
            continue

        # Regular string literal
        if ch == '"':
            out.append('"')
            i = consume_string_content(i + 1, is_verbatim=False, is_interp=False)
            continue

        # Char literal
        if ch == "'":
            out.append("'")
            i += 1
            while i < n:
                if source[i] == "\\":
                    if i + 1 < n:
                        out.append(_mask_char(source[i]))
                        out.append(_mask_char(source[i + 1]))
                        i += 2
                        continue
                if source[i] == "'":
                    out.append("'")
                    i += 1
                    break
                out.append(_mask_char(source[i]))
                i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


def build_line_starts(text: str) -> List[int]:
    starts = [0]
    for idx, ch in enumerate(text):
        if ch == "\n":
            starts.append(idx + 1)
    return starts


def offset_to_line(line_starts: Sequence[int], offset: int) -> int:
    return bisect.bisect_right(line_starts, offset)


def find_lifecycle_bodies(masked: str) -> List[Tuple[str, int, int]]:
    """Return list of (method_name, body_start_offset, body_end_offset)."""
    bodies: List[Tuple[str, int, int]] = []
    n = len(masked)

    for match in METHOD_DECL_RE.finditer(masked):
        method_name = match.group(1)
        pos = match.end()
        while pos < n and masked[pos].isspace():
            pos += 1

        if pos >= n:
            continue

        # Block body: { ... }
        if masked[pos] == "{":
            depth = 1
            body_start = pos + 1
            cur = body_start
            while cur < n and depth > 0:
                if masked[cur] == "{":
                    depth += 1
                elif masked[cur] == "}":
                    depth -= 1
                cur += 1
            if depth == 0:
                bodies.append((method_name, body_start, cur - 1))
            continue

        # Expression-bodied member: => ... ;
        if masked.startswith("=>", pos):
            body_start = pos + 2
            cur = body_start
            paren = bracket = brace = 0
            while cur < n:
                ch = masked[cur]
                if ch == "(":
                    paren += 1
                elif ch == ")":
                    paren = max(0, paren - 1)
                elif ch == "[":
                    bracket += 1
                elif ch == "]":
                    bracket = max(0, bracket - 1)
                elif ch == "{":
                    brace += 1
                elif ch == "}":
                    brace = max(0, brace - 1)
                elif ch == ";" and paren == 0 and bracket == 0 and brace == 0:
                    bodies.append((method_name, body_start, cur))
                    break
                cur += 1

    return bodies


def collect_cs_files(target: Path) -> List[Path]:
    if target.is_file():
        return [target] if target.suffix == ".cs" else []

    files: List[Path] = []
    for root, dirs, filenames in os.walk(target):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if name.endswith(".cs"):
                files.append(Path(root) / name)
    return files


def scan_file(file_path: Path) -> List[Finding]:
    source = file_path.read_text(encoding="utf-8-sig", errors="replace")
    masked = mask_csharp_comments_and_strings(source)
    raw_lines = source.splitlines()
    line_starts = build_line_starts(source)
    findings: List[Finding] = []

    # Hot-loop checks inside Update / FixedUpdate / LateUpdate
    for method_name, body_start, body_end in find_lifecycle_bodies(masked):
        body = masked[body_start:body_end]
        for rule in HOT_LOOP_RULES:
            for match in rule.pattern.finditer(body):
                line_no = offset_to_line(line_starts, body_start + match.start())
                snippet = raw_lines[line_no - 1].strip() if 1 <= line_no <= len(raw_lines) else ""
                findings.append(
                    Finding(
                        rule_id=rule.rule_id,
                        severity=rule.severity,
                        file_path=file_path,
                        line_no=line_no,
                        message=rule.message.format(method=method_name),
                        snippet=snippet,
                    )
                )

    # File-wide warning checks
    for rule in FILE_WIDE_RULES:
        for match in rule.pattern.finditer(masked):
            line_no = offset_to_line(line_starts, match.start())
            snippet = raw_lines[line_no - 1].strip() if 1 <= line_no <= len(raw_lines) else ""
            findings.append(
                Finding(
                    rule_id=rule.rule_id,
                    severity=rule.severity,
                    file_path=file_path,
                    line_no=line_no,
                    message=rule.message,
                    snippet=snippet,
                )
            )

    findings.sort(key=lambda f: (f.line_no, 0 if f.severity == "ERROR" else 1, f.rule_id))
    return findings


def display_path(path: Path, base: Path) -> str:
    try:
        return str(path.resolve().relative_to(base.resolve()))
    except ValueError:
        return str(path)


def print_findings(findings: Iterable[Finding], base: Path) -> Tuple[int, int]:
    errors = 0
    warnings = 0
    for f in findings:
        if f.severity == "ERROR":
            errors += 1
        else:
            warnings += 1
        rel = display_path(f.file_path, base)
        print(f"{f.severity} [{f.rule_id}] {rel}:{f.line_no}: {f.message}")
        if f.snippet:
            print(f"    | {f.snippet}")
    return errors, warnings


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Static analyzer for Unity C# performance and architecture anti-patterns."
    )
    parser.add_argument(
        "target",
        nargs="?",
        default=".",
        help="Target directory or .cs file to scan (default: current directory).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings (e.g., Resources.Load) as errors and exit with code 1.",
    )
    args = parser.parse_args(argv)

    target = Path(args.target)
    if not target.exists():
        print(f"ERROR: Target path does not exist: {target}", file=sys.stderr)
        return 1

    files = collect_cs_files(target)
    if not files:
        print(f"Unity verifier: no .cs files found under {target}. PASS (0 errors, 0 warnings).")
        return 0

    all_findings: List[Finding] = []
    for cs_file in files:
        all_findings.extend(scan_file(cs_file))

    base = target.parent if target.is_file() else target
    errors, warnings = print_findings(all_findings, base)

    failed = errors > 0 or (args.strict and warnings > 0)
    status = "FAIL" if failed else "PASS"
    print(
        f"Unity verifier: scanned {len(files)} file(s) -> "
        f"{status} ({errors} error(s), {warnings} warning(s))."
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
