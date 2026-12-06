#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""引用访问状态门禁 check_access_status.py 测试（V-6 ~ V-9 四验收点）。

纪律（learnings「负向用例空转」/「负向测试改真实包」）：
  · 负向用例**禁止只断言 rc**——argparse 用法错误也能凑出非零 rc 的假红；
    必须同时断言具体判据 id 的 [PASS]/[FAIL] 报告标记。
  · 全部夹具落 /tmp 沙箱，绝不 try/finally 改真实包资产。
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_access_status.py"
_BASE = Path("/tmp/stt_test_access_status")

# 合法基线：A4 付费墙引用，标注/溯源/清单三处一致
BASE_DRAFT = """---
教材名: 夹具
---
# 正文

已有研究支持该结论 [引·A4]（PMID:11111111）。

## 溯源表

| 标识符 | 访问状态 | 受限原因 | 签字 |
|---|---|---|---|
| PMID:11111111 | A4 | 付费墙 | 作者 |

## 受限文献清单

| 标识符 | 标题 | 受限原因 | 可获取途径 | 签字 |
|---|---|---|---|---|
| PMID:11111111 | A title | 付费墙 | 馆际互借 | 作者 |
"""


def _setup() -> Path:
    d = _BASE / f"run_{os.getpid()}_{len(os.listdir(_BASE)) if _BASE.exists() else 0}"
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    return d


def _write(base: Path, draft: str, restricted: str | None = None) -> Path:
    p = base / "draft.md"
    p.write_text(draft, encoding="utf-8")
    if restricted is not None:
        (base / "restricted.md").write_text(restricted, encoding="utf-8")
    return p


def _run(draft: Path, restricted: Path | None = None) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SCRIPT), "--draft", str(draft)]
    if restricted is not None:
        cmd += ["--restricted-list", str(restricted)]
    return subprocess.run(cmd, capture_output=True, text=True)


def _mark(out: str, cid: str) -> str | None:
    """从报告文本抽某判据 id 的 [PASS]/[FAIL] 标记；id 缺失返回 None。"""
    pat = re.compile(r"^\s*\[(PASS|FAIL)\]\s+" + re.escape(cid) + r"\b", re.M)
    m = pat.search(out)
    return m.group(1) if m else None


# ── 正向基线 ─────────────────────────────────────────────────────────────

def test_baseline_a4_paywall_passes():
    """合法 A4：三处一致 + 清单齐全 ⇒ 全绿，AS-1/2/3/4 均 PASS。"""
    b = _setup()
    r = _run(_write(b, BASE_DRAFT))
    assert r.returncode == 0, r.stdout + r.stderr
    for cid in ("AS-0", "AS-1", "AS-2", "AS-3", "AS-4"):
        assert _mark(r.stdout, cid) == "PASS", f"{cid} 非 PASS:\n{r.stdout}"


# ── V-6：A 级可机械判，A4→A1 立红 ────────────────────────────────────────

def test_v6_a4_escalated_to_a1_must_flag_as1():
    """把正文 [引·A4] 改成 [实·A1] 而溯源表仍 A4 ⇒ AS-1 FAIL（立红）。"""
    b = _setup()
    escalated = BASE_DRAFT.replace("[引·A4]", "[实·A1]", 1)
    r = _run(_write(b, escalated))
    assert r.returncode == 1, r.stdout + r.stderr
    assert _mark(r.stdout, "AS-1") == "FAIL", f"AS-1 未立红:\n{r.stdout}"
    assert "A4 升报 A1" in r.stdout, r.stdout


# ── V-7：A4 未进受限清单 FAIL ─────────────────────────────────────────────

def test_v7_a4_missing_from_registry_must_flag_as2():
    """删掉受限文献清单整节 ⇒ AS-2 FAIL；不得只断言 rc。"""
    b = _setup()
    no_registry = BASE_DRAFT.split("## 受限文献清单")[0]
    r = _run(_write(b, no_registry))
    assert r.returncode == 1, r.stdout + r.stderr
    assert _mark(r.stdout, "AS-2") == "FAIL", f"AS-2 未立红:\n{r.stdout}"
    assert "未进受限文献清单" in r.stdout, r.stdout


def test_v7_a4_registry_missing_signature_must_flag_as2():
    """清单有该条但缺人工签字 ⇒ AS-2 FAIL（C-2：签字不可省）。"""
    b = _setup()
    draft = BASE_DRAFT.replace("| 馆际互借 | 作者 |\n", "| 馆际互借 | — |\n", 1)
    r = _run(_write(b, draft))
    assert r.returncode == 1, r.stdout + r.stderr
    assert _mark(r.stdout, "AS-2") == "FAIL", f"AS-2 未立红:\n{r.stdout}"
    assert "签字" in r.stdout, r.stdout


# ── V-8：A4≠A5 ───────────────────────────────────────────────────────────

def test_v8_tool_unavailable_must_be_a5_blocking():
    """工具未配置 ⇒ 必须 A5 且 AS-3 报阻塞 FAIL（不得降级 A4）。"""
    b = _setup()
    draft = BASE_DRAFT.replace("[引·A4]", "[待核实·A5]", 1)
    draft = draft.replace("| PMID:11111111 | A4 | 付费墙 | 作者 |",
                          "| PMID:11111111 | A5 | 工具未配置 | 作者 |", 1)
    r = _run(_write(b, draft))
    assert r.returncode == 1, r.stdout + r.stderr
    assert _mark(r.stdout, "AS-3") == "FAIL", f"AS-3 未立红:\n{r.stdout}"
    assert "A5 阻塞" in r.stdout, r.stdout


def test_v8_tool_unavailable_disguised_as_a4_must_flag_as3():
    """工具未配置却标 A4 ⇒ AS-3 判分类错误（以受限为名掩盖工具缺失）。"""
    b = _setup()
    draft = BASE_DRAFT.replace("| PMID:11111111 | A4 | 付费墙 | 作者 |",
                               "| PMID:11111111 | A4 | 工具未配置 | 作者 |", 1)
    r = _run(_write(b, draft))
    assert r.returncode == 1, r.stdout + r.stderr
    assert _mark(r.stdout, "AS-3") == "FAIL", f"AS-3 未立红:\n{r.stdout}"
    assert "须判 A5" in r.stdout, r.stdout


def test_v8_paywall_is_a4_not_blocking():
    """付费墙 ⇒ A4 不阻塞：AS-3 PASS 且整单 rc=0（基线即本例）。"""
    b = _setup()
    r = _run(_write(b, BASE_DRAFT))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _mark(r.stdout, "AS-3") == "PASS", r.stdout
    # 只在真正命中 A5 时脚本才输出「阻塞：」前缀；判据名里的「A5 阻塞」不算命中
    assert "阻塞：" not in r.stdout, r.stdout


# ── V-9：A4 承载数值 FAIL、背景引用 PASS ──────────────────────────────────

def test_v9_a4_carrying_data_assertion_must_flag_as4():
    """[实·A4] 承载数据断言 ⇒ AS-4 FAIL（数值不被判已核验）。"""
    b = _setup()
    draft = BASE_DRAFT.replace("[引·A4]", "[实·A4]", 1)
    r = _run(_write(b, draft))
    assert r.returncode == 1, r.stdout + r.stderr
    assert _mark(r.stdout, "AS-4") == "FAIL", f"AS-4 未立红:\n{r.stdout}"
    assert "数值未核" in r.stdout, r.stdout


def test_v9_a4_background_citation_passes():
    """[引·A4] 背景/结论引用 ⇒ AS-4 PASS（与 rc 双重断言）。"""
    b = _setup()
    r = _run(_write(b, BASE_DRAFT))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _mark(r.stdout, "AS-4") == "PASS", r.stdout


# ── 读端 fail-closed（PK-GATE-02：读不出不得降级为空串放行）────────────────

def test_missing_draft_is_exit2_without_any_pass_mark():
    """draft 不存在 ⇒ exit 2；不得出现任何 [PASS] AS-x 假绿。"""
    b = _setup()
    r = _run(b / "nope.md")
    assert r.returncode == 2, r.stdout + r.stderr
    assert _mark(r.stdout, "AS-0") is None, r.stdout
    assert "draft 不存在" in r.stderr, r.stderr


def test_missing_trace_section_is_exit2():
    """溯源表小节缺失 ⇒ 判据未执行 ⇒ exit 2，不是 0。"""
    b = _setup()
    no_trace = "# 正文\n\n只有叙述 [引·A4]（PMID:11111111）。\n"
    r = _run(_write(b, no_trace))
    assert r.returncode == 2, r.stdout + r.stderr
    assert "溯源表" in r.stderr, r.stderr


def test_external_restricted_list_is_honored():
    """--restricted-list 指向独立清单时，登记判定走该文件。"""
    b = _setup()
    registry = ("| 标识符 | 标题 | 受限原因 | 可获取途径 | 签字 |\n"
                "|---|---|---|---|---|\n"
                "| PMID:11111111 | A title | 付费墙 | 馆际互借 | 作者 |\n")
    draft = BASE_DRAFT.split("## 受限文献清单")[0]
    r = _run(_write(b, draft, registry), b / "restricted.md")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _mark(r.stdout, "AS-2") == "PASS", r.stdout
