#!/usr/bin/env python
"""commit-msg 钩子：commit message 声明 ``Correction: C-xxx`` 时，
要求本次暂存 diff 在纠偏台账里新增对应的 ``## C-xxx`` 节。

用法（pre-commit 自动调用）::

    python scripts/check_correction_trailer.py <commit-msg-file>

边界：没有 ``Correction`` trailer 的提交不做任何检查。本钩子只验证完整性，
不判断某句反馈是否属于方向性纠偏——那需要语义，关键词误报会让门禁失去信任。
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

LEDGER_PATH = "datacon_competition/decisions/CORRECTIONS.md"
TRAILER_RE = re.compile(r"^\s*Correction:\s*(.+)$", re.IGNORECASE)
CORRECTION_ID_RE = re.compile(r"\bC-\d+\b", re.IGNORECASE)
SECTION_RE = re.compile(r"^##\s+(C-\d+)\b", re.IGNORECASE)


def parse_trailers(message: str) -> list[str]:
    """从 commit message 里取出所有 Correction trailer 声明的 C-xxx（去重、保序）。"""
    ids: list[str] = []
    for line in message.splitlines():
        if line.lstrip().startswith("#"):
            continue
        match = TRAILER_RE.match(line)
        if not match:
            continue
        for cid in CORRECTION_ID_RE.findall(match.group(1)):
            cid = cid.upper()
            if cid not in ids:
                ids.append(cid)
    return ids


def added_sections(diff_text: str) -> set[str]:
    """从 ``git diff`` 文本里取出本次新增的 ``## C-xxx`` 节编号。"""
    found: set[str] = set()
    for line in diff_text.splitlines():
        if not line.startswith("+") or line.startswith("+++"):
            continue
        match = SECTION_RE.match(line[1:].strip())
        if match:
            found.add(match.group(1).upper())
    return found


def validate(message: str, diff_text: str) -> list[str]:
    """返回错误列表；空列表表示通过。"""
    trailers = parse_trailers(message)
    if not trailers:
        return []
    added = added_sections(diff_text)
    return [
        f"commit 声明了 Correction: {cid}，但本次暂存 diff 未在 {LEDGER_PATH} 新增 ## {cid} 节"
        for cid in trailers
        if cid not in added
    ]


def staged_ledger_diff(repo_root: Path) -> str:
    proc = subprocess.run(
        ["git", "diff", "--cached", "--unified=0", "--", LEDGER_PATH],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "git diff --cached 失败")
    return proc.stdout


def repo_root() -> Path:
    proc = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    root = proc.stdout.strip()
    return Path(root) if proc.returncode == 0 and root else Path.cwd()


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    if len(argv) < 2:
        print("用法: python scripts/check_correction_trailer.py <commit-msg-file>", file=sys.stderr)
        return 2

    try:
        message = Path(argv[1]).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"[correction-trailer] 无法读取 commit message: {exc}", file=sys.stderr)
        return 2

    try:
        diff_text = staged_ledger_diff(repo_root())
    except RuntimeError as exc:
        print(f"[correction-trailer] {exc}", file=sys.stderr)
        return 2

    errors = validate(message, diff_text)
    if not errors:
        return 0

    print("[correction-trailer] 纠偏台账完整性校验未通过：", file=sys.stderr)
    for err in errors:
        print(f"  - {err}", file=sys.stderr)
    print(
        f"\n修复：在 {LEDGER_PATH} 增加对应 ## C-xxx 节并 git add，"
        "或从 commit message 删除该 Correction: trailer。",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
