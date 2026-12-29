#!/usr/bin/env python3
"""Static analyzer for Unity C# anti-patterns.

Checks recursively for `.cs` files under a target directory (or a single file):
  - Errors (exit code 1): Inside Update(), FixedUpdate(), or LateUpdate():
      * UNITY001: GetComponent< / GetComponents< / GetComponentInChildren< / GetComponentInParent< (plus string/typeof overloads)
      * UNITY002: GameObject.Find / FindWithTag / FindGameObjectWithTag / FindGameObjectsWithTag
      * UNITY003: FindObjectOfType / FindObjectsOfType
      * UNITY004: Camera.main
      * UNITY005: LINQ (.Where(, .Select(, .SelectMany(, .ToList(, .ToArray(, .ToDictionary(, .OrderBy*(, .GroupBy(, .Distinct(, .Any(, .FirstOrDefault(, .SingleOrDefault(, .LastOrDefault()
      * UNITY006: FindFirstObjectByType / FindAnyObjectByType / FindObjectsByType
      * UNITY007: Allocating Physics/Physics2D queries (*All, Physics.OverlapSphere/Box/Capsule)
  - Warnings (exit code 0, or 1 with --strict):
      * UNITY101: Resources.Load / LoadAll / LoadAsync (anywhere in file; recommends Addressables)
      * UNITY102: Empty Update() / FixedUpdate() / LateUpdate() body (hidden lifecycle cost)
      * UNITY103: SendMessage / BroadcastMessage (anywhere in file; reflection overhead)
      * UNITY104: Debug.Log / LogWarning / LogFormat inside hot loops
      * UNITY105: new List< / Dictionary< / HashSet< / Queue< / Stack< / StringBuilder inside hot loops
      * UNITY106: Instantiate / Destroy inside hot loops (recommends ObjectPool<T>)
      * UNITY107: Interpolated string ($"...") or string.Format/Concat inside hot loops (GC allocation)
      * UNITY108: Legacy Input.GetAxis/GetButton/GetKey polling (recommends Unity Input System)
      * UNITY109: Array allocation (new T[...] / new[]) inside hot loops (GC allocation)
      * UNITY110: .tag == / .tag != inside hot loops (allocates string; recommends CompareTag)
      * UNITY111: yield return new WaitForSeconds(Realtime) (anywhere in file; cache WaitForSeconds)
      * UNITY112: *renderer.material / .materials access (anywhere in file; leaks copy & breaks batching)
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
        pattern=re.compile(r"\bGetComponent(?:s|InChildren|InParent)?\s*(?:<|\(\s*(?:typeof\s*\(|\"))"),
        message="Avoid GetComponent() inside {method}(); cache references in Awake() or Start().",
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
        pattern=re.compile(
            r"\.(?:Where|Select|SelectMany|ToList|ToArray|ToDictionary|OrderBy|OrderByDescending|GroupBy|Distinct|Any|FirstOrDefault|SingleOrDefault|LastOrDefault)\s*\("
        ),
        message="Avoid LINQ allocations inside {method}(); use a zero-alloc for loop and reusable buffers.",
    ),
    Rule(
        rule_id="UNITY006",
        severity="ERROR",
        pattern=re.compile(r"\bFind(?:First|Any)ObjectByType\b|\bFindObjectsByType\b"),
        message="Avoid Find*Object(s)ByType inside {method}(); cache references or use a registry/event.",
    ),
    Rule(
        rule_id="UNITY007",
        severity="ERROR",
        pattern=re.compile(
            r"\bPhysics\.(?:RaycastAll|SphereCastAll|BoxCastAll|CapsuleCastAll|OverlapSphere|OverlapBox|OverlapCapsule)\s*\("
            r"|\bPhysics2D\.(?:RaycastAll|BoxCastAll|CircleCastAll|CapsuleCastAll|OverlapBoxAll|OverlapCircleAll|OverlapAreaAll|OverlapPointAll)\s*\("
        ),
        message="Avoid allocating physics queries inside {method}(); use *NonAlloc with a pre-allocated buffer.",
    ),
    Rule(
        rule_id="UNITY104",
        severity="WARNING",
        pattern=re.compile(r"\bDebug\.(?:Log|LogWarning|LogFormat)\s*\("),
        message="Avoid Debug.Log* inside {method}(); console formatting and logging cause per-frame overhead.",
    ),
    Rule(
        rule_id="UNITY105",
        severity="WARNING",
        pattern=re.compile(r"\bnew\s+(?:List|Dictionary|HashSet|Queue|Stack)\s*<|\bnew\s+StringBuilder\b"),
        message="Avoid allocating collections or StringBuilder inside {method}(); reuse a pre-allocated field and Clear() it.",
    ),
    Rule(
        rule_id="UNITY106",
        severity="WARNING",
        pattern=re.compile(r"\b(?:Instantiate|Destroy|DestroyImmediate)\s*\("),
        message="Avoid Instantiate/Destroy inside {method}(); use UnityEngine.Pool.ObjectPool<T> for frequent spawns.",
    ),
    Rule(
        rule_id="UNITY107",
        severity="WARNING",
        pattern=re.compile(r"\b[sS]tring\.(?:Format|Concat)\s*\("),
        message="Avoid string.Format/Concat allocation inside {method}(); format only when values change.",
    ),
    Rule(
        rule_id="UNITY109",
        severity="WARNING",
        pattern=re.compile(r"\bnew(?:\s+[A-Za-z_][\w.]*(?:\s*<[^;{}()]*>)?\s*\[|\s*\[\s*\])"),
        message="Avoid array allocation (new T[...]) inside {method}(); reuse a pre-allocated buffer field.",
    ),
    Rule(
        rule_id="UNITY110",
        severity="WARNING",
        pattern=re.compile(r"\.tag\s*(?:==|!=)"),
        message="Avoid .tag == / != inside {method}() (allocates a string copy); use CompareTag() or LayerMask.",
    ),
)

FILE_WIDE_RULES: Tuple[Rule, ...] = (
    Rule(
        rule_id="UNITY101",
        severity="WARNING",
        pattern=re.compile(r"\bResources\.Load(?:All|Async)?\b"),
        message="Avoid Resources.Load(); prefer Addressables (Addressables.LoadAssetAsync<T> / AssetReferenceT<T>).",
    ),
    Rule(
        rule_id="UNITY103",
        severity="WARNING",
        pattern=re.compile(r"\b(?:SendMessage|BroadcastMessage)(?:Upwards)?\s*\("),
        message="Avoid SendMessage/BroadcastMessage; use C# events, delegates, or direct interfaces.",
    ),
    Rule(
        rule_id="UNITY108",
        severity="WARNING",
        pattern=re.compile(r"\b(?:UnityEngine\.)?Input\.(?:GetAxis(?:Raw)?|GetButton(?:Down|Up)?|GetKey(?:Down|Up)?)\s*\("),
        message="Avoid legacy UnityEngine.Input polling; prefer the Unity Input System (InputAction / InputActionReference).",
    ),
    Rule(
        rule_id="UNITY111",
        severity="WARNING",
        pattern=re.compile(r"\byield\s+return\s+new\s+WaitForSeconds(?:Realtime)?\s*\("),
        message="Avoid allocating WaitForSeconds inside yield return; cache it in a field (or reuse one instance).",
    ),
    Rule(
        rule_id="UNITY112",
        severity="WARNING",
        pattern=re.compile(r"(?:GetComponent\s*<\s*\w*Renderer\s*>\s*\(\s*\)|\b\w*[Rr]enderer)\s*\.\s*materials?\b"),
        message="Avoid *renderer.material(s) (clones material, leaks memory, breaks batching); use sharedMaterial, GPU Instancing, or MaterialPropertyBlock (non-SRP-batched).",
    ),
)

METHOD_DECL_RE = re.compile(r"\bvoid\s+(Update|FixedUpdate|LateUpdate)\s*\(\s*\)")


def _mask_char(ch: str) -> str:
    return "\n" if ch == "\n" else " "


def mask_csharp_comments_and_strings(source: str) -> Tuple[str, List[int]]:
    """Replace C# comments and string/char literal contents with spaces.

    Newlines are preserved so offsets map cleanly to original line numbers.
    Executable expressions inside interpolated strings ($"...{expr}...") are
    kept intact so hot-loop violations inside interpolation are still caught.

    Returns (masked_source, interpolated_string_start_offsets).
    """
    n = len(source)
    out: List[str] = []
    interp_offsets: List[int] = []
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
            interp_offsets.append(i)
            out.append('  "')
            i = consume_string_content(i + 3, is_verbatim=True, is_interp=True)
            continue
        if ch == "@" and nxt == "$" and i + 2 < n and source[i + 2] == '"':
            interp_offsets.append(i)
            out.append('  "')
            i = consume_string_content(i + 3, is_verbatim=True, is_interp=True)
            continue
        if ch == "$" and nxt == '"':
            interp_offsets.append(i)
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

    return "".join(out), interp_offsets


def build_line_starts(text: str) -> List[int]:
    starts = [0]
    for idx, ch in enumerate(text):
        if ch == "\n":
            starts.append(idx + 1)
    return starts


def offset_to_line(line_starts: Sequence[int], offset: int) -> int:
    return bisect.bisect_right(line_starts, offset)


def find_lifecycle_bodies(masked: str) -> List[Tuple[str, int, int, int]]:
    """Return list of (method_name, decl_offset, body_start_offset, body_end_offset)."""
    bodies: List[Tuple[str, int, int, int]] = []
    n = len(masked)

    for match in METHOD_DECL_RE.finditer(masked):
        method_name = match.group(1)
        decl_offset = match.start()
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
                bodies.append((method_name, decl_offset, body_start, cur - 1))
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
                    bodies.append((method_name, decl_offset, body_start, cur))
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
    masked, interp_offsets = mask_csharp_comments_and_strings(source)
    raw_lines = source.splitlines()
    line_starts = build_line_starts(source)
    findings: List[Finding] = []

    # Hot-loop checks inside Update / FixedUpdate / LateUpdate
    for method_name, decl_offset, body_start, body_end in find_lifecycle_bodies(masked):
        body = masked[body_start:body_end]

        if body.strip() == "":
            line_no = offset_to_line(line_starts, decl_offset)
            snippet = raw_lines[line_no - 1].strip() if 1 <= line_no <= len(raw_lines) else ""
            findings.append(
                Finding(
                    rule_id="UNITY102",
                    severity="WARNING",
                    file_path=file_path,
                    line_no=line_no,
                    message=f"Remove empty {method_name}() method to avoid unnecessary Unity lifecycle overhead.",
                    snippet=snippet,
                )
            )
            continue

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

        # UNITY107: interpolated strings inside hot loops
        for offset in interp_offsets:
            if body_start <= offset < body_end:
                line_no = offset_to_line(line_starts, offset)
                snippet = raw_lines[line_no - 1].strip() if 1 <= line_no <= len(raw_lines) else ""
                findings.append(
                    Finding(
                        rule_id="UNITY107",
                        severity="WARNING",
                        file_path=file_path,
                        line_no=line_no,
                        message=(
                            f"Avoid interpolated string allocation ($\"...\") inside {method_name}(); "
                            "format only when values change."
                        ),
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
        help="Treat warnings as errors and exit with code 1.",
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
