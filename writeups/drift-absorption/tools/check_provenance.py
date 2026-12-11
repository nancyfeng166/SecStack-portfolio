#!/usr/bin/env python3
"""校验比赛/盲测决策文档与纠偏台账的出处完整性。

文档规则：
    R0 体积守卫：超过 2MB 跳过。
    R1 文件级出处：至少一条可 grep 来源（file:line / commit / task-N / 消息#N / 平台回执）。
    R2 禁用模糊来源：之前讨论过 / 印象中 / 大家都同意 / 大概是。
    R3 痛点：必须带「证据：」或可 grep 来源，且不能只有形容词。
    R4 引用的文件路径必须存在；裸文件名须在仓库内唯一，或落在文档所属顶层目录下。
    R5 引用的 commit 必须存在于 `git log --all`，且前缀唯一。

纠偏台账规则（datacon_competition/decisions/CORRECTIONS.md，按 `## C-xxx` 分节）：
    C1 每条含 原始诉求 / 目标 / 判据 / 本体 / 默认值 / 验收点 / 出处。
    C2 目标 / 判据 / 本体 / 默认值 必须声明变更（含 → 或「不变」）。
    C3 每条带可校验出处：引用文件存在，引用 commit 存在且唯一。

说明：只有裸写的 `commit <hash>` 会被当作本仓 commit 校验；引用外部仓库时
用反引号包裹（如「来源 commit `698f0912...`」），不会被本门禁误判。

用法：
    python scripts/check_provenance.py                     # docs + corrections
    python scripts/check_provenance.py --kind docs
    python scripts/check_provenance.py --kind corrections
    python scripts/check_provenance.py --warn-only         # 只报警，退出码 0
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_GLOBS = (
    "datacon_competition/experiments/*prereg*.md",
    "datacon_competition/experiments/*result*.md",
)
CORRECTIONS_REL = "datacon_competition/decisions/CORRECTIONS.md"
MAX_FILE_BYTES = 2 * 1024 * 1024

PROVENANCE_FILE_RE = re.compile(
    r"([\w./\\-]+\.(?:md|py|json|jsonl|log|ya?ml|txt)):(\d+)",
    re.IGNORECASE,
)
PROVENANCE_COMMIT_RE = re.compile(r"commit\s+([0-9a-f]{7,40})", re.IGNORECASE)
PROVENANCE_RE = re.compile(
    PROVENANCE_FILE_RE.pattern
    + r"|(?:commit\s+[0-9a-f]{7,40})"
    + r"|(?:task-\d+)"
    + r"|(?:消息\s*#\d+)"
    + r"|(?:平台回执)",
    re.IGNORECASE,
)
BANNED_PHRASES = ("之前讨论过", "印象中", "大家都同意", "大概是")
PAIN_RE = re.compile(
    r"^[ \t]*(?:#{1,6}[ \t]*)?(?:[-*][ \t]*)?"
    r"(?:当前最大痛点|当前痛点|痛点)[ \t]*(?:[:：][ \t]*(.*))?$"
)
EVIDENCE_RE = re.compile(r"证据\s*[:：]|" + PROVENANCE_RE.pattern, re.IGNORECASE)
ADJECTIVE_ONLY_RE = re.compile(
    r"^(?:泛化不好|效果不好|效果差|不稳定|不够好|性能差|召回低|精度低)\s*(?:[（(。.]|$)"
)

CORRECTION_HEAD_RE = re.compile(r"^##\s+(C-\d+)\b(.*)$")
CORRECTION_FIELD_RE = re.compile(
    r"^[ \t]*(?:[-*][ \t]*)?(原始诉求|目标|判据|本体|默认值|验收点|出处)[ \t]*[:：]"
)
CORRECTION_FIELDS = ("原始诉求", "目标", "判据", "本体", "默认值", "验收点", "出处")
CORRECTION_CHANGE_FIELDS = ("目标", "判据", "本体", "默认值")


@dataclass(frozen=True)
class Finding:
    path: Path
    line: int
    rule: str
    message: str


class RepoVerifier:
    """用 git 校验引用文件与 commit 是否真实存在。git 不可用时返回 unverifiable。"""

    def __init__(self, root: Path):
        self.root = root
        self._files: list[str] | None = None
        self._files_loaded = False
        self._commits: list[str] | None = None
        self._commits_loaded = False

    def _git(self, *args: str) -> str | None:
        try:
            proc = subprocess.run(
                ["git", "-C", str(self.root), *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return proc.stdout if proc.returncode == 0 else None

    def _load_files(self) -> list[str] | None:
        if not self._files_loaded:
            out = self._git("ls-files", "-z")
            self._files = [p for p in out.split("\0") if p] if out is not None else None
            self._files_loaded = True
        return self._files

    def _load_commits(self) -> list[str] | None:
        if not self._commits_loaded:
            out = self._git("log", "--all", "--format=%H")
            self._commits = out.split() if out is not None else None
            self._commits_loaded = True
        return self._commits

    def resolve_file(self, doc: Path, rel: str) -> tuple[str, str]:
        norm = rel.replace("\\", "/")
        while norm.startswith("./"):
            norm = norm[2:]
        if norm.startswith("//"):
            return "skip", ""
        if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
            return "missing", f"禁止绝对路径引用：{rel}"
        if ".." in norm.split("/"):
            return "missing", f"路径含 ..：{rel}"

        if "/" in norm:
            cur = doc.parent
            while True:
                if (cur / norm).is_file():
                    return "ok", ""
                if cur == self.root or cur.parent == cur:
                    break
                cur = cur.parent
            if (self.root / norm).is_file():
                return "ok", ""
            return "missing", f"文件不存在：{rel}"

        files = self._load_files()
        if files is None:
            return "unverifiable", "git 不可用，无法按文件名解析"
        matches = [f for f in files if f.rsplit("/", 1)[-1] == norm]
        if len(matches) == 1:
            return "ok", ""
        if len(matches) > 1:
            try:
                top = doc.resolve().relative_to(self.root).as_posix().split("/", 1)[0]
            except ValueError:
                top = ""
            if top:
                sub = [f for f in matches if f.split("/", 1)[0] == top]
                if len(sub) == 1:
                    return "ok", ""
            return "ambiguous", f"文件名不唯一（{len(matches)} 处），请补全路径：{rel}"
        return "missing", f"仓库内无此文件：{rel}"

    def resolve_commit(self, abbrev: str) -> tuple[str, str]:
        commits = self._load_commits()
        if commits is None:
            return "unverifiable", "git 不可用，无法校验 commit"
        key = abbrev.lower()
        hits = [c for c in commits if c.lower().startswith(key)]
        if len(hits) == 1:
            return "ok", ""
        if not hits:
            return "missing", f"git log --all 无此 commit：{abbrev}"
        return "ambiguous", f"commit 前缀匹配 {len(hits)} 个，请写更长的唯一前缀：{abbrev}"


def _line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _verify_citations(
    path: Path, text: str, verifier: RepoVerifier | None, file_rule: str, commit_rule: str
) -> list[Finding]:
    findings: list[Finding] = []
    if verifier is None:
        return findings
    for match in PROVENANCE_FILE_RE.finditer(text):
        if match.group(1).replace("\\", "/").startswith("//"):
            continue
        status, detail = verifier.resolve_file(path, match.group(1))
        if status not in ("ok", "skip"):
            findings.append(Finding(path, _line_of(text, match.start()), file_rule, detail))
    for match in PROVENANCE_COMMIT_RE.finditer(text):
        status, detail = verifier.resolve_commit(match.group(1))
        if status not in ("ok", "skip"):
            findings.append(Finding(path, _line_of(text, match.start()), commit_rule, detail))
    return findings


def _pain_points(lines: list[str]):
    for idx, line in enumerate(lines):
        match = PAIN_RE.match(line)
        if not match:
            continue
        following = []
        for nxt in lines[idx + 1:]:
            if nxt.strip():
                following.append(nxt.strip())
                if len(following) == 3:
                    break
        yield idx + 1, (match.group(1) or "").strip(), following


def check_file(path: Path, verifier: RepoVerifier | None = None) -> list[Finding]:
    if path.stat().st_size > MAX_FILE_BYTES:
        return [Finding(path, 0, "R0", f"文件超过 {MAX_FILE_BYTES // 1024 // 1024}MB，跳过")]
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    lines = text.splitlines()
    findings: list[Finding] = []

    if not PROVENANCE_RE.search(text):
        findings.append(Finding(
            path, 0, "R1",
            "缺少可 grep 出处（file:line / commit / task-N / 消息#N / 平台回执）",
        ))

    for lineno, line in enumerate(lines, 1):
        for phrase in BANNED_PHRASES:
            if phrase in line:
                findings.append(Finding(path, lineno, "R2", f"禁用模糊来源「{phrase}」"))

    for lineno, raw, following in _pain_points(lines):
        body = raw + "\n" + "\n".join(following)
        if ADJECTIVE_ONLY_RE.match(raw):
            findings.append(Finding(path, lineno, "R3", "痛点是形容词，不是因果陈述"))
        if not EVIDENCE_RE.search(body):
            findings.append(Finding(path, lineno, "R3", "痛点缺少「证据：」或可 grep 来源"))

    findings.extend(_verify_citations(path, text, verifier, "R4", "R5"))
    return findings


def _correction_sections(lines: list[str]):
    sections = []
    current = None
    for lineno, line in enumerate(lines, 1):
        match = CORRECTION_HEAD_RE.match(line)
        if match:
            if current:
                sections.append(current)
            current = {"sid": match.group(1), "line": lineno, "body": []}
            continue
        if current is not None:
            if re.match(r"^##\s+", line):
                sections.append(current)
                current = None
            else:
                current["body"].append((lineno, line))
    if current:
        sections.append(current)
    return sections


def check_corrections(path: Path, verifier: RepoVerifier | None = None) -> list[Finding]:
    if path.stat().st_size > MAX_FILE_BYTES:
        return [Finding(path, 0, "C1", f"文件超过 {MAX_FILE_BYTES // 1024 // 1024}MB，跳过")]
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    lines = text.splitlines()
    sections = _correction_sections(lines)
    if not sections:
        return [Finding(path, 0, "C1", "台账无 C-xxx 条目")]

    findings: list[Finding] = []
    for section in sections:
        sid = section["sid"]
        start = section["line"]
        body = section["body"]
        body_text = "\n".join(line for _, line in body)

        missing = [field for field in CORRECTION_FIELDS if field not in body_text]
        if missing:
            findings.append(Finding(path, start, "C1", f"{sid} 缺字段：{'、'.join(missing)}"))

        for lineno, line in body:
            match = CORRECTION_FIELD_RE.match(line)
            if not match:
                continue
            field = match.group(1)
            if field in CORRECTION_CHANGE_FIELDS and "→" not in line and "不变" not in line:
                findings.append(Finding(
                    path, lineno, "C2", f"{sid} 的「{field}」未声明变更（缺 → 或「不变」）",
                ))

        if not PROVENANCE_RE.search(body_text):
            findings.append(Finding(path, start, "C3", f"{sid} 缺少可 grep 出处"))
            continue
        for lineno, line in body:
            for match in PROVENANCE_FILE_RE.finditer(line):
                if match.group(1).replace("\\", "/").startswith("//"):
                    continue
                if verifier is None:
                    continue
                status, detail = verifier.resolve_file(path, match.group(1))
                if status not in ("ok", "skip"):
                    findings.append(Finding(path, lineno, "C3", f"{sid} 出处不可用：{detail}"))
            for match in PROVENANCE_COMMIT_RE.finditer(line):
                if verifier is None:
                    continue
                status, detail = verifier.resolve_commit(match.group(1))
                if status not in ("ok", "skip"):
                    findings.append(Finding(path, lineno, "C3", f"{sid} 出处不可用：{detail}"))

    return findings


def collect_files(root: Path, explicit: list[str]) -> list[Path]:
    candidates: list[Path] = []
    if explicit:
        for raw in explicit:
            p = Path(raw)
            candidates.append(p if p.is_absolute() else root / p)
    else:
        for pattern in DEFAULT_GLOBS:
            candidates.extend(root.glob(pattern))

    seen: set[str] = set()
    files: list[Path] = []
    for p in candidates:
        resolved = p.resolve()
        try:
            resolved.relative_to(root)
        except ValueError:
            print(f"skip (outside root): {resolved}")
            continue
        if not resolved.is_file():
            print(f"skip (not a file): {resolved}")
            continue
        key = str(resolved).lower()
        if key in seen:
            continue
        seen.add(key)
        files.append(resolved)
    return sorted(files, key=lambda p: str(p).lower())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="检查决策文档与纠偏台账的出处完整性")
    parser.add_argument("paths", nargs="*", help="要检查的文档；省略则用默认 glob")
    parser.add_argument("--root", default=".", help="仓库根目录，默认当前目录")
    parser.add_argument("--kind", choices=("docs", "corrections", "all"), default="all")
    parser.add_argument("--warn-only", action="store_true", help="只报警，不返回非零")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    root = Path(args.root).resolve()
    verifier = RepoVerifier(root)
    findings: list[Finding] = []
    doc_files: list[Path] = []
    ledger_checked = False

    if args.kind in ("docs", "all"):
        doc_files = collect_files(root, args.paths)
        for path in doc_files:
            findings.extend(check_file(path, verifier))
    elif args.paths:
        print("skip (--kind corrections 时忽略位置参数)")

    if args.kind in ("corrections", "all"):
        ledger = (root / CORRECTIONS_REL).resolve()
        if ledger.is_file():
            findings.extend(check_corrections(ledger, verifier))
            ledger_checked = True
        else:
            findings.append(Finding(ledger, 0, "C0", f"纠偏台账不存在：{CORRECTIONS_REL}"))

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    mode = "warn-only" if args.warn_only else "fail-closed"
    print(
        f"[{stamp}] provenance check: kind={args.kind} docs={len(doc_files)} "
        f"ledger={'yes' if ledger_checked else 'no'} findings={len(findings)} mode={mode}"
    )
    for f in findings:
        label = "WARN" if args.warn_only else "FAIL"
        loc = f"{f.path.name}:{f.line}" if f.line else f.path.name
        print(f"{label} {loc} [{f.rule}] {f.message}")
    if args.kind in ("docs", "all") and not doc_files:
        print("no docs matched; nothing to check")

    return 0 if args.warn_only or not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
