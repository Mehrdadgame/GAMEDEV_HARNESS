#!/usr/bin/env python3
"""Static analyzer for Unreal Engine C++ anti-patterns.

Checks recursively for `.cpp` and `.h` files under a target directory (or a single file):
  - Errors (exit code 1):
      * UE001: `bCanEverTick = true` without a substantive justifying comment
               (default Unreal boilerplate comments do not count).
      * UE002: `GetAllActorsOfClass` inside `Tick()` or `TickComponent()`.
      * UE003: Hardcoded `LoadObject` inside `Tick()` or `TickComponent()`.
      * UE004: Synchronous `LoadSynchronous()` inside `Tick()` or `TickComponent()`.
  - Warnings (exit code 0, or 1 with --strict):
      * UE101: `LoadSynchronous()` outside `Tick()` / `TickComponent()` (prefer async load).
      * UE102: `SpawnActor` / `SpawnActorDeferred` inside `Tick()` / `TickComponent()`.
      * UE103: `GetPlayerCharacter` / `GetPlayerPawn` / `GetPlayerController` inside `Tick()`.
      * UE104: Legacy input bindings (`BindAxis` or non-Enhanced `BindAction`).
      * UE105: `Cast<` inside `Tick()` / `TickComponent()` (cache references or use interfaces).
"""

from __future__ import annotations

import argparse
import bisect
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Pattern, Sequence, Set, Tuple

SKIP_DIRS = {
    ".git",
    ".vs",
    "Binaries",
    "Build",
    "DerivedDataCache",
    "Intermediate",
    "Saved",
    "__pycache__",
    "node_modules",
}

TARGET_EXTENSIONS = {".cpp", ".h"}


@dataclass(frozen=True)
class Rule:
    rule_id: str
    severity: str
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


TICK_BODY_RULES: Tuple[Rule, ...] = (
    Rule(
        rule_id="UE002",
        severity="ERROR",
        pattern=re.compile(r"\bGetAllActorsOfClass\s*\("),
        message="Avoid GetAllActorsOfClass() inside {method}(); cache references, register with a Subsystem, or use events.",
    ),
    Rule(
        rule_id="UE003",
        severity="ERROR",
        pattern=re.compile(r"\bLoadObject\s*(?:<|\()"),
        message="Avoid synchronous LoadObject inside {method}(); use TSoftObjectPtr<T> and async loading before Tick.",
    ),
    Rule(
        rule_id="UE004",
        severity="ERROR",
        pattern=re.compile(r"\bLoadSynchronous\s*\("),
        message="Avoid blocking LoadSynchronous() inside {method}(); use FStreamableManager::RequestAsyncLoad.",
    ),
    Rule(
        rule_id="UE102",
        severity="WARNING",
        pattern=re.compile(r"\bSpawnActor(?:Deferred)?\s*(?:<|\()"),
        message="Avoid SpawnActor inside {method}(); use timers, events, or object pooling.",
    ),
    Rule(
        rule_id="UE103",
        severity="WARNING",
        pattern=re.compile(r"\bGetPlayer(?:Character|Pawn|Controller)\s*\("),
        message="Avoid GetPlayer*() inside {method}(); cache the player reference on BeginPlay or via delegate.",
    ),
    Rule(
        rule_id="UE105",
        severity="WARNING",
        pattern=re.compile(r"\bCast\s*<"),
        message="Avoid repeated Cast<T>() inside {method}(); cache typed pointers or use a UInterface.",
    ),
)

CAN_EVER_TICK_RE = re.compile(r"\bbCanEverTick\s*=\s*true\b")
TICK_METHOD_RE = re.compile(r"\bvoid\s+(?:[A-Za-z_]\w*::)?(Tick|TickComponent)\s*\(")
LOAD_SYNC_RE = re.compile(r"\bLoadSynchronous\s*\(")
LEGACY_BIND_AXIS_RE = re.compile(r"\bBindAxis\s*\(")
BIND_ACTION_CALL_RE = re.compile(r"([A-Za-z_]\w*)?\s*(?:->|\.)\s*BindAction\s*\(")

BOILERPLATE_TICK_COMMENT_RE = re.compile(
    r"set this to call tick\(\) every frame"
    r"|you can turn this off to improve performance"
    r"|turn this off to improve performance if you don't need it"
    r"|if you don't need it",
    re.IGNORECASE,
)
TODO_ONLY_RE = re.compile(r"^(?:todo|fixme|hack|note|temp)\b[:\s-]*$", re.IGNORECASE)
WORD_RE = re.compile(r"[A-Za-z]{2,}")


def _mask_char(ch: str) -> str:
    return "\n" if ch == "\n" else " "


def mask_cpp_comments_and_strings(source: str) -> str:
    """Replace C++ comments, strings, raw strings, and char literals with spaces.

    Newlines are preserved so offsets map directly to original line numbers.
    """
    n = len(source)
    out: List[str] = []
    i = 0

    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""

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

        # Raw string literal: R"delim(...)delim"
        if ch == "R" and nxt == '"':
            delim_end = source.find("(", i + 2)
            if delim_end != -1:
                delim = source[i + 2 : delim_end]
                terminator = f'){delim}"'
                out.extend(" " * (delim_end - i + 1))
                i = delim_end + 1
                while i < n:
                    if source.startswith(terminator, i):
                        out.extend(" " * len(terminator))
                        i += len(terminator)
                        break
                    out.append(_mask_char(source[i]))
                    i += 1
                continue

        # Regular string literal
        if ch == '"':
            out.append('"')
            i += 1
            while i < n:
                if source[i] == "\\":
                    if i + 1 < n:
                        out.append(_mask_char(source[i]))
                        out.append(_mask_char(source[i + 1]))
                        i += 2
                        continue
                if source[i] == '"':
                    out.append('"')
                    i += 1
                    break
                out.append(_mask_char(source[i]))
                i += 1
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


def extract_comments_from_line(line: str) -> List[str]:
    """Extract comment text segments from a single raw C++ line, ignoring quotes."""
    comments: List[str] = []
    n = len(line)
    i = 0
    in_str = False
    in_char = False

    while i < n:
        ch = line[i]
        nxt = line[i + 1] if i + 1 < n else ""

        if in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue

        if in_char:
            if ch == "\\":
                i += 2
                continue
            if ch == "'":
                in_char = False
            i += 1
            continue

        if ch == '"':
            in_str = True
            i += 1
            continue
        if ch == "'":
            in_char = True
            i += 1
            continue
        if ch == "/" and nxt == "/":
            comments.append(line[i + 2 :].strip())
            break
        if ch == "/" and nxt == "*":
            end = line.find("*/", i + 2)
            if end != -1:
                comments.append(line[i + 2 : end].strip())
                i = end + 2
                continue
            comments.append(line[i + 2 :].strip())
            break
        i += 1

    return comments


def is_substantive_comment(text: str) -> bool:
    cleaned = BOILERPLATE_TICK_COMMENT_RE.sub("", text).strip(" \t-*:/!.,;")
    if not cleaned or TODO_ONLY_RE.match(cleaned):
        return False
    cleaned = re.sub(r"^(?:todo|fixme|hack)\s*:\s*", "", cleaned, flags=re.IGNORECASE).strip()
    words = WORD_RE.findall(cleaned)
    letter_count = sum(len(w) for w in words)
    return len(words) >= 2 and letter_count >= 8


def has_tick_justification(raw_lines: Sequence[str], masked_lines: Sequence[str], line_idx: int) -> bool:
    """Return True if line_idx (0-based) has an inline or immediately preceding justifying comment."""
    inline_comments = extract_comments_from_line(raw_lines[line_idx])
    if any(is_substantive_comment(c) for c in inline_comments):
        return True

    gathered: List[str] = []
    idx = line_idx - 1
    while idx >= 0:
        if masked_lines[idx].strip() != "":
            break
        raw_prev = raw_lines[idx].strip()
        if not raw_prev:
            break
        if raw_prev.startswith(("//", "/*", "*")) or raw_prev.endswith("*/"):
            stripped = raw_prev.lstrip("/* ").rstrip("*/ ").strip()
            if stripped:
                gathered.append(stripped)
            idx -= 1
            continue
        break

    if gathered:
        gathered.reverse()
        combined = " ".join(gathered)
        return is_substantive_comment(combined)

    return False


def find_tick_bodies(masked: str) -> List[Tuple[str, int, int]]:
    """Return list of (method_name, body_start_offset, body_end_offset) for Tick/TickComponent."""
    bodies: List[Tuple[str, int, int]] = []
    n = len(masked)

    for match in TICK_METHOD_RE.finditer(masked):
        method_name = match.group(1)
        open_paren = match.end() - 1
        depth_p = 1
        cur = open_paren + 1
        while cur < n and depth_p > 0:
            if masked[cur] == "(":
                depth_p += 1
            elif masked[cur] == ")":
                depth_p -= 1
            cur += 1
        if depth_p != 0:
            continue

        while cur < n:
            if masked[cur].isspace():
                cur += 1
                continue
            qual = re.match(r"(?:override|final|const|noexcept(?:\s*\([^)]*\))?)\b", masked[cur:])
            if qual:
                cur += qual.end()
                continue
            break

        if cur >= n or masked[cur] != "{":
            continue

        body_start = cur + 1
        depth_b = 1
        cur = body_start
        while cur < n and depth_b > 0:
            if masked[cur] == "{":
                depth_b += 1
            elif masked[cur] == "}":
                depth_b -= 1
            cur += 1
        if depth_b == 0:
            bodies.append((method_name, body_start, cur - 1))

    return bodies


def collect_cpp_files(target: Path) -> List[Path]:
    if target.is_file():
        return [target] if target.suffix in TARGET_EXTENSIONS else []

    files: List[Path] = []
    for root, dirs, filenames in os.walk(target):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if Path(name).suffix in TARGET_EXTENSIONS:
                files.append(Path(root) / name)
    return files


def scan_file(file_path: Path) -> List[Finding]:
    source = file_path.read_text(encoding="utf-8-sig", errors="replace")
    masked = mask_cpp_comments_and_strings(source)
    raw_lines = source.splitlines()
    masked_lines = masked.splitlines()
    line_starts = build_line_starts(source)
    findings: List[Finding] = []

    # Rule UE001: bCanEverTick = true without substantive justification comment
    for match in CAN_EVER_TICK_RE.finditer(masked):
        line_no = offset_to_line(line_starts, match.start())
        line_idx = line_no - 1
        if 0 <= line_idx < len(raw_lines) and not has_tick_justification(raw_lines, masked_lines, line_idx):
            findings.append(
                Finding(
                    rule_id="UE001",
                    severity="ERROR",
                    file_path=file_path,
                    line_no=line_no,
                    message=(
                        "bCanEverTick = true requires a substantive justifying comment "
                        "(or prefer timers/delegates and set bCanEverTick = false)."
                    ),
                    snippet=raw_lines[line_idx].strip(),
                )
            )

    # Tick() and TickComponent() checks (track ranges to avoid double-reporting LoadSynchronous)
    tick_ranges: List[Tuple[int, int]] = []
    tick_load_sync_offsets: Set[int] = set()
    for method_name, body_start, body_end in find_tick_bodies(masked):
        tick_ranges.append((body_start, body_end))
        body = masked[body_start:body_end]
        for rule in TICK_BODY_RULES:
            for match in rule.pattern.finditer(body):
                abs_offset = body_start + match.start()
                if rule.rule_id == "UE004":
                    tick_load_sync_offsets.add(abs_offset)
                line_no = offset_to_line(line_starts, abs_offset)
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

    # UE101: LoadSynchronous outside Tick() / TickComponent()
    for match in LOAD_SYNC_RE.finditer(masked):
        abs_offset = match.start()
        if abs_offset in tick_load_sync_offsets:
            continue
        if any(start <= abs_offset < end for start, end in tick_ranges):
            continue
        line_no = offset_to_line(line_starts, abs_offset)
        snippet = raw_lines[line_no - 1].strip() if 1 <= line_no <= len(raw_lines) else ""
        findings.append(
            Finding(
                rule_id="UE101",
                severity="WARNING",
                file_path=file_path,
                line_no=line_no,
                message="Avoid synchronous LoadSynchronous() where possible; prefer FStreamableManager::RequestAsyncLoad.",
                snippet=snippet,
            )
        )

    # UE104: Legacy input bindings (BindAxis or non-Enhanced BindAction)
    for match in LEGACY_BIND_AXIS_RE.finditer(masked):
        line_no = offset_to_line(line_starts, match.start())
        snippet = raw_lines[line_no - 1].strip() if 1 <= line_no <= len(raw_lines) else ""
        findings.append(
            Finding(
                rule_id="UE104",
                severity="WARNING",
                file_path=file_path,
                line_no=line_no,
                message="Avoid legacy BindAxis(); migrate to Enhanced Input (UInputMappingContext / UInputAction).",
                snippet=snippet,
            )
        )

    for match in BIND_ACTION_CALL_RE.finditer(masked):
        receiver = match.group(1) or ""
        if "enhanced" in receiver.lower():
            continue
        # Only inspect the current statement so a prior line's EnhancedInputComponent never masks a legacy call
        stmt_start = max(masked.rfind(";", 0, match.start()) + 1, masked.rfind("\n", 0, match.start()) + 1)
        stmt_prefix = masked[stmt_start : match.start()]
        if "EnhancedInputComponent" in stmt_prefix:
            continue
        line_no = offset_to_line(line_starts, match.start())
        snippet = raw_lines[line_no - 1].strip() if 1 <= line_no <= len(raw_lines) else ""
        findings.append(
            Finding(
                rule_id="UE104",
                severity="WARNING",
                file_path=file_path,
                line_no=line_no,
                message="Avoid legacy BindAction(); use UEnhancedInputComponent::BindAction with Enhanced Input.",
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
        description="Static analyzer for Unreal Engine C++ performance anti-patterns."
    )
    parser.add_argument(
        "target",
        nargs="?",
        default=".",
        help="Target directory or .cpp/.h file to scan (default: current directory).",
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

    files = collect_cpp_files(target)
    if not files:
        print(f"Unreal verifier: no .cpp/.h files found under {target}. PASS (0 errors, 0 warnings).")
        return 0

    all_findings: List[Finding] = []
    for cpp_file in files:
        all_findings.extend(scan_file(cpp_file))

    base = target.parent if target.is_file() else target
    errors, warnings = print_findings(all_findings, base)

    failed = errors > 0 or (args.strict and warnings > 0)
    status = "FAIL" if failed else "PASS"
    print(
        f"Unreal verifier: scanned {len(files)} file(s) -> "
        f"{status} ({errors} error(s), {warnings} warning(s))."
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
