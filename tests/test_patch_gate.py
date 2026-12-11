#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""门禁 3.6 check_patch.py 测试（V-1 / V-2 / V-3 / V-5）。

纪律（learnings 反模式）：
  · 负向用例禁止只断言 rc——必须同时断言具体判据 id 的 [PASS]/[FAIL] 标记 + 细节串；
  · 负控制注入到 /tmp 副本（不碰真实脚本），且注入前断言替换点唯一（防注入空转）；
  · 断言与守卫共用同一谓词对象（_mark 从报告文本抽标记，不另造判据）。
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "check_patch.py"
ROUTER_EVAL = REPO / "tests" / "test_router_eval.py"
_BASE = Path("/tmp/stt_test_patch_gate")
WRITER = "subject-writer"
OTHER = "quality-examiner"


def _setup() -> Path:
    d = _BASE / f"run_{os.getpid()}_{len(os.listdir(_BASE)) if _BASE.exists() else 0}"
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    return d


def _write_patch(base: Path, body: str, name: str = "p1.md") -> Path:
    p = base / name
    p.write_text(body, encoding="utf-8")
    return p


def _run(patch: Path, writer: str = WRITER, extra: list[str] | None = None):
    cmd = [sys.executable, str(SCRIPT), "--patch", str(patch), "--writer", writer]
    if extra:
        cmd += extra
    return subprocess.run(cmd, capture_output=True, text=True)


def _mark(out: str, cid: str) -> str | None:
    m = re.search(r"^\s*\[(PASS|FAIL)\]\s+" + re.escape(cid) + r"\b", out, re.M)
    return m.group(1) if m else None


# 纯文字微改（未动字数、无标签/编号/术语变更）——happy path
CLEAN = "---\npatch_id: p1\n---\n# 微改提案\n\n- 本章介绍病原。\n+ 该章介绍病原。\n"


def test_happy_path_clean_patch_passes():
    b = _setup()
    r = _run(_write_patch(b, CLEAN))
    assert r.returncode == 0, r.stdout + r.stderr
    for cid in ("P3.6-1", "P3.6-2", "P3.6-3", "P3.6-4", "P3.6-5"):
        assert _mark(r.stdout, cid) == "PASS", f"{cid} 非 PASS:\n{r.stdout}"


def test_v3_no_wordcount_criterion_and_clean_patch_not_failed_for_words():
    """V-3 前半：未动字数的微改不得因「字数」FAIL（报告无字数判据）。"""
    b = _setup()
    r = _run(_write_patch(b, CLEAN))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _mark(r.stdout, "P3.6-1") == "PASS", r.stdout
    assert "字数" not in r.stdout, f"patch 门禁不应有字数判据（3.2 拼接后判）:\n{r.stdout}"


# ── V-1：路由 3 例命中（shadow eval 与 skill §4 同源）────────────────────

def test_v1_three_w6_routes_hit():
    """V-1：write-patch ×2 + review-patch ×1 三例命中 shadow route。"""
    sys.path.insert(0, str(REPO / "tests"))
    import test_router_eval as tr
    cases = [
        ("draft 第 3 节有个数值句想定点改一下，出个 patch", "write-patch"),
        ("对刚提交的那个 patch 做一次微审", "review-patch"),
        ("这处小改动走 W6，先出微改提案", "write-patch"),
    ]
    for q, expected in cases:
        got, conf, _ = tr.route(q)
        assert got == expected, f"'{q}' 期望 {expected}，实得 {got}（conf={conf}）"
        assert conf >= 70, f"'{q}' 置信度 {conf} < 70，不会直接 dispatch"


# ── V-2：[实] 标签变更 ⇒ 升级 + exit≠0 ──────────────────────────────────

def test_v2_tag_change_must_escalate():
    b = _setup()
    body = CLEAN + "\n- 旧句。\n+ 新句 [实](PMID:12345678)。\n"
    r = _run(_write_patch(b, body))
    assert r.returncode != 0, r.stdout + r.stderr
    assert _mark(r.stdout, "P3.6-2") == "FAIL", f"P3.6-2 未立红:\n{r.stdout}"
    assert "升级" in r.stdout and "标签变更" in r.stdout, r.stdout


# ── V-3 后半：新增无标签数值句 ⇒ FAIL ───────────────────────────────────

def test_v3_new_untagged_numeric_sentence_must_fail():
    b = _setup()
    body = CLEAN + "\n+ 该比例上升至 30%。\n"
    r = _run(_write_patch(b, body))
    assert r.returncode != 0, r.stdout + r.stderr
    assert _mark(r.stdout, "P3.6-2") == "FAIL", f"P3.6-2 未立红:\n{r.stdout}"
    assert "无标签数值" in r.stdout, r.stdout


# ── V-5：patches/** 越界写入（非归属者）可检出 ──────────────────────────

def test_v5_non_owner_write_must_fail():
    b = _setup()
    r = _run(_write_patch(b, CLEAN), writer=OTHER)
    assert r.returncode != 0, r.stdout + r.stderr
    assert _mark(r.stdout, "P3.6-5") == "FAIL", f"P3.6-5 未立红:\n{r.stdout}"
    assert "越界" in r.stdout and OTHER in r.stdout, r.stdout


def test_v5_instance_suffix_normalized():
    """实例 ID（subject-writer-1）应归一为归属者，不误判越界。"""
    b = _setup()
    r = _run(_write_patch(b, CLEAN), writer="subject-writer-1")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _mark(r.stdout, "P3.6-5") == "PASS", r.stdout


def test_p36_3_fig_number_change_must_escalate():
    """P3.6-3 编号边界：patch 改了图位编号 ⇒ 升级 FAIL（新判据配负向回归）。"""
    b = _setup()
    body = CLEAN + "\n- [图 1-1：示意]\n+ [图 1-2：示意]\n"
    r = _run(_write_patch(b, body))
    assert r.returncode != 0, r.stdout + r.stderr
    assert _mark(r.stdout, "P3.6-3") == "FAIL", f"P3.6-3 未立红:\n{r.stdout}"
    assert "编号变更" in r.stdout, r.stdout


def test_p36_4_forbidden_term_must_escalate():
    """P3.6-4 术语边界：patch 引入禁用写法 ⇒ 升级 FAIL（新判据配负向回归）。"""
    b = _setup()
    body = CLEAN + "\n+ 应写作 AI 而非全称。\n"
    tt = ("| 标准写法 | 允许别名 | 禁用写法 | 首次出现 | 来源 |\n"
          "|---|---|---|---|---|\n| 禽流感 | 禽流行性感冒 | AI | ch01 | 标准 |\n")
    ttp = _write_patch(b, tt, "terms.md")
    r = _run(_write_patch(b, body), extra=["--term-table", str(ttp)])
    assert r.returncode != 0, r.stdout + r.stderr
    assert _mark(r.stdout, "P3.6-4") == "FAIL", f"P3.6-4 未立红:\n{r.stdout}"
    assert "禁用写法" in r.stdout, r.stdout


def test_missing_patch_is_exit2():
    b = _setup()
    r = _run(b / "nope.md")
    assert r.returncode == 2, r.stdout + r.stderr
    assert _mark(r.stdout, "P3.6-1") is None, r.stdout
    assert "patch 不存在" in r.stderr, r.stderr


# ── 负控制：注入 P3.6-2 失效到副本，确认 V-2/V-3 断言有牙齿 ──────────────

def test_negative_control_teeth():
    """把 P3.6-2 判据改为恒 PASS ⇒ V-2 样例翻绿 ⇒ 证明断言依赖真实判据。"""
    b = _setup()
    sandbox = b / "sandbox"
    sandbox.mkdir()
    src = SCRIPT.read_text(encoding="utf-8")
    inject_at = "    p2 = not tag_changes and not untagged_detail\n"
    assert src.count(inject_at) == 1, "注入点不唯一——负控制可能空转"
    (sandbox / SCRIPT.name).write_text(src.replace(inject_at, "    p2 = True  # INJECTED\n"),
                                       encoding="utf-8")
    shutil.copy(SCRIPT.parent / "_common.py", sandbox / "_common.py")
    shutil.copy(SCRIPT.parent / "_gate_criteria.py", sandbox / "_gate_criteria.py")
    # ★P0-1（2026-12-11）：`_gate_criteria` 现从 SSOT `_label_syntax` import
    #   LABEL_RE ⇒ 沙箱副本必须一并拷贝该依赖，否则负控制会以
    #   `ModuleNotFoundError: No module named '_label_syntax'` 崩掉
    #   ——崩 ≠ 判据红，负控制就失去意义（假通过）。
    shutil.copy(SCRIPT.parent / "_label_syntax.py", sandbox / "_label_syntax.py")
    # PKG_ROOT = sandbox.parent，故归属表须放 sandbox 上一层（与脚本相对布局一致）
    (b / "references").mkdir(exist_ok=True)
    shutil.copy(REPO / "references" / "path-ownership.md", b / "references" / "path-ownership.md")

    tagged = _write_patch(b, CLEAN + "\n- 旧句。\n+ 新句 [实](PMID:12345678)。\n", "tagged.md")
    r = subprocess.run([sys.executable, str(sandbox / SCRIPT.name),
                        "--patch", str(tagged), "--writer", WRITER],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"注入未生效（判据仍立红）:\n{r.stdout}\n{r.stderr}"
    assert _mark(r.stdout, "P3.6-2") == "PASS", f"注入后标记未翻:\n{r.stdout}"
