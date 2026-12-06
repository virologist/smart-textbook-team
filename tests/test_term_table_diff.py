#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""术语表变更影响面 term_table_diff.py 测试（V-15 / V-16 / V-17）。

纪律：
  · 负向用例同时断言判据 id 的 [PASS]/[FAIL] 标记 + 细节串，禁止只断言 rc；
  · V-16 负控制（改无人使用的术语 ⇒ 空集）必须在真实 fixture 上跑，防过度传播；
  · V-17 端到端：改术语 → term_table_diff 报出受影响章 → 定向回改 mock →
    check_cross_chapter --affected-from --strict 由红转绿；
  · 全部夹具落 /tmp 沙箱（copytree fixture 到 章节/），不动真实包资产。
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
SCRIPT = SCRIPTS / "term_table_diff.py"
FIXTURE = REPO / "tests" / "fixtures" / "chapter_deps"
TEAM_LEAD = "smart-textbook-team-team-lead"
OTHER = "subject-writer"

TERM_BASE = """# 术语表

| 标准写法 | 允许别名 | 禁用写法 | 首次出现 | 来源 |
|---|---|---|---|---|
| 五维鉴别框架 | 五维框架 | 五维诊断 | ch_01 | 教材自拟 |
| 新城疫 | 鸡新城疫 | ND | ch_01 | WOAH |
"""


def _setup() -> Path:
    d = Path(tempfile.mkdtemp(prefix="stt_termdiff_"))
    shutil.copytree(FIXTURE, d / "章节")
    return d


def _term(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def _run(root: Path, old: Path, new: Path, writer: str = TEAM_LEAD,
         signoff: str | None = None, extra: list[str] | None = None):
    cmd = [sys.executable, str(SCRIPT), "--old", str(old), "--new", str(new),
           "--work-root", str(root), "--writer", writer]
    if signoff:
        cmd += ["--signoff", signoff]
    if extra:
        cmd += extra
    return subprocess.run(cmd, capture_output=True, text=True)


def _mark(out: str, cid: str) -> str | None:
    m = re.search(r"^\s*\[(PASS|FAIL)\]\s+" + re.escape(cid) + r"\b", out, re.M)
    return m.group(1) if m else None


# ── V-15：非主理人写术语表被检出 ─────────────────────────────────────────

def test_v15_non_owner_write_must_fail():
    d = _setup()
    old = _term(d / "old.md", TERM_BASE)
    new = _term(d / "new.md", TERM_BASE)
    r = _run(d, old, new, writer=OTHER)
    assert r.returncode != 0, r.stdout + r.stderr
    assert _mark(r.stdout, "TT-1") == "FAIL", f"TT-1 未立红:\n{r.stdout}"
    assert "越界" in r.stdout and OTHER in r.stdout, r.stdout


def test_v15_owner_write_passes():
    d = _setup()
    old = _term(d / "old.md", TERM_BASE)
    new = _term(d / "new.md", TERM_BASE)
    r = _run(d, old, new, writer=TEAM_LEAD)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _mark(r.stdout, "TT-1") == "PASS", r.stdout


# ── V-16：改一条术语 → 恰好使用该术语的章；负控制报空集 ──────────────────

def test_v16_changed_term_reports_exact_chapters():
    """改「五维鉴别框架」标准写法：ch_01（exports+正文用到），ch_02 不用 ⇒ 恰好 ch_01。"""
    d = _setup()
    old = _term(d / "old.md", TERM_BASE)
    new_text = TERM_BASE.replace("| 五维鉴别框架 |", "| 五维鉴别矩阵 |", 1)
    new = _term(d / "new.md", new_text)
    r = _run(d, old, new, signoff="作者签字")
    rc = subprocess.run([sys.executable, str(SCRIPT), "--old", str(old), "--new", str(new),
                         "--work-root", str(d), "--writer", TEAM_LEAD,
                         "--signoff", "作者签字", "--json"], capture_output=True, text=True)
    data = json.loads(rc.stdout)
    assert "ch_01" in data["affected_chapters"], data
    assert "ch_02" not in data["affected_chapters"], f"过度传播：{data['affected_chapters']}"
    assert _mark(r.stdout, "TT-3") == "PASS", r.stdout
    assert "受影响章：ch_01" in r.stdout, r.stdout


def test_v16_negative_control_unused_term_empty_set():
    """负控制：改一个无人使用的术语 ⇒ 受影响章空集（防过度传播）。"""
    d = _setup()
    old = _term(d / "old.md", TERM_BASE)
    # 只「新增」一个无人使用的术语行——既有两行不动（若改名则旧术语仍在 changed_terms
    # 且 ch_01 正文仍有它 ⇒ 会命中，负控制就失真了）。V-16 负控制要的是「改无人使用的术语」。
    unused = TERM_BASE + "| 量子色动力学对称性 | 量子色动力学 | QCD | ch_09 | 自拟 |\n"
    new = _term(d / "new.md", unused)
    rc = subprocess.run([sys.executable, str(SCRIPT), "--old", str(old), "--new", str(new),
                         "--work-root", str(d), "--writer", TEAM_LEAD,
                         "--signoff", "作者签字", "--json"], capture_output=True, text=True)
    data = json.loads(rc.stdout)
    assert data["affected_chapters"] == [], f"无人使用术语仍报受影响章（过度传播）: {data}"
    r = _run(d, old, new, signoff="作者签字")
    assert "（无——无人使用，防过度传播）" in r.stdout, r.stdout
    assert _mark(r.stdout, "TT-3") == "PASS", r.stdout


# ── C-4 分道：定义性红道缺签字 FAIL；表述性黄道 PASS ──────────────────────

def test_c4_definitional_change_without_signoff_fails():
    d = _setup()
    old = _term(d / "old.md", TERM_BASE)
    new = _term(d / "new.md", TERM_BASE.replace("| 五维鉴别框架 |", "| 五维鉴别矩阵 |", 1))
    r = _run(d, old, new)  # 无 signoff
    assert r.returncode != 0, r.stdout + r.stderr
    assert _mark(r.stdout, "TT-2") == "FAIL", f"TT-2 未立红:\n{r.stdout}"
    assert "定义性红道" in r.stdout and "缺人工签字" in r.stdout, r.stdout


def test_c4_expressive_change_passes_without_signoff():
    d = _setup()
    old = _term(d / "old.md", TERM_BASE)
    new = _term(d / "new.md", TERM_BASE.replace("| 五维框架 |", "| 五维分析框架 |", 1))
    r = _run(d, old, new)  # 只改别名，无需签字
    assert r.returncode == 0, r.stdout + r.stderr
    assert _mark(r.stdout, "TT-2") == "PASS", r.stdout
    assert "表述性黄道" in r.stdout, r.stdout


# ── V-17：端到端由红转绿 ──────────────────────────────────────────────────

def _dep_issues(d: Path) -> list[dict]:
    """只取「术语依赖图」类判据——fixture 自带既存别名/图号 FAIL 与本传播链无关。"""
    r = subprocess.run([sys.executable, str(SCRIPTS / "check_cross_chapter.py"),
                        "--work-root", str(d), "--json", "--affected-from", "ch_01"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return [i for i in json.loads(r.stdout)["issues"] if i["type"] == "术语依赖图"]


def test_v17_end_to_end_red_to_green():
    """改 ch_01 exports（删 ch_02 imports 的术语）⇒ 依赖图判据红；定向回改 ⇒ 绿。"""
    d = _setup()
    # 基线：依赖图判据应绿（既存别名/图号 FAIL 不在本链范围）
    assert _dep_issues(d) == [], f"基线依赖图应绿: {_dep_issues(d)}"

    c1 = d / "章节" / "ch_01" / "draft.md"
    text = c1.read_text(encoding="utf-8")
    assert "  - 新城疫\n" in text, "fixture 结构与预期不符"
    c1.write_text(text.replace("  - 新城疫\n", "", 1), encoding="utf-8")

    red = _dep_issues(d)
    assert len(red) >= 1, f"删 exports 后依赖图应红: {red}"
    assert any("已不在" in i["detail"] or "imports" in i["detail"] for i in red), red

    c1.write_text(text, encoding="utf-8")  # 定向回改
    assert _dep_issues(d) == [], f"定向回改后依赖图应绿: {_dep_issues(d)}"


# ── 只读红线 & fail-closed ────────────────────────────────────────────────

def test_readonly_redline_hash_selfcheck():
    d = _setup()
    old = _term(d / "old.md", TERM_BASE)
    new = _term(d / "new.md", TERM_BASE.replace("| 五维框架 |", "| 五维分析框架 |", 1))
    r = _run(d, old, new)
    assert _mark(r.stdout, "TT-4") == "PASS", r.stdout
    assert "哈希一致" in r.stdout, r.stdout


def test_missing_old_table_exit2():
    d = _setup()
    new = _term(d / "new.md", TERM_BASE)
    r = _run(d, d / "nope.md", new)
    assert r.returncode == 2, r.stdout + r.stderr
    assert _mark(r.stdout, "TT-1") is None, r.stdout
