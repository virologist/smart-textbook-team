#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_gate_retrieval.py 门禁 2 linter 测试（正向 + 负向）

注：本环境 pytest 自带 tmp_path 被沙箱 broker 拦截，故自建临时目录（os.makedirs 可用）。
"""
from __future__ import annotations
import os
import subprocess
import sys
import shutil
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_gate_retrieval.py"
# 放 /tmp 而非 repo 内 .pytest-tmp：repo 扫描类门禁（学科中立/静态契约）会扫到
# 测试产物里的绝对路径而误报；同时避免污染仓库。
_BASE = Path("/tmp/stt_test_gate_retrieval")
DESIGN = "# 章节设计\n\n## 知识域\nscope\n\n时数：2\n\n## 知识块锚点\nx\n"


def _setup() -> Path:
    d = _BASE / f"run_{os.getpid()}_{len(os.listdir(_BASE)) if _BASE.exists() else 0}"
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    return d


def _run(retrieval_text: str, base: Path) -> subprocess.CompletedProcess:
    rd = base / "retrieval"
    os.makedirs(rd, exist_ok=True)
    (rd / "RETRIEVED.md").write_text(retrieval_text, encoding="utf-8")
    (base / "chapter_design.md").write_text(DESIGN, encoding="utf-8")
    return subprocess.run([sys.executable, str(SCRIPT), "--design", str(base / "chapter_design.md"),
                          "--retrieval-dir", str(rd)], capture_output=True, text=True)


GOOD = """# 检索产物
AIV H5N1 在 2023 年发病率上升 [实]。
2022 年病死率为 30% [实]。
2021 年免疫程序覆盖率为 80% [估]。
"""


def test_gate_retrieval_pass():
    b = _setup()
    r = _run(GOOD, b)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "[PASS]" in r.stdout


def test_gate_retrieval_fail_low_coverage():
    b = _setup()
    bad = ("AIV H5N1 发病率很高。\n"
           "2022 年病死率约三成。\n")
    r = _run(bad, b)
    assert r.returncode == 1
    assert "G2.1" in r.stdout and "FAIL" in r.stdout


def test_gate_retrieval_fail_old_timeline():
    b = _setup()
    bad = ("1995 年发病率上升 [实]。\n"
           "1988 年病死率为 30% [实]。\n")
    r = _run(bad, b)
    assert r.returncode == 1
    assert "G2.2" in r.stdout


def test_gate_retrieval_warn_conflict():
    b = _setup()
    text = ("2023 年发病率上升 [实]。\n"
            "研究 A 与 研究 B 结论冲突 [待核实]。\n")
    r = _run(text, b)
    assert "G2.3" in r.stdout and "WARN" in r.stdout


def test_gate_retrieval_missing_dir():
    b = _setup()
    r = subprocess.run([sys.executable, str(SCRIPT), "--design", str(b / "d.md"),
                       "--retrieval-dir", str(b / "nope")],
                      capture_output=True, text=True)
    assert r.returncode == 2


# ══════════════════════════════════════════════════════════════════════
# N3 回归（2026-12-02）：读端契约接入 + 0/0 恒真陷阱
#
# ★病灶（主理人沙箱实测复现）：
#   旧实现 `_retrieval_text` 用 `errors="ignore"`——非法字节被静默丢弃。
#   实测：坏字节文件 → 「数据型行 0，带标签 0，覆盖率 100.0%」
#        「年份样本 0，近10年 0，占比 100.0%」→ ok=True exit=0（假绿）
#   即「读不出来的检索稿」被判为「检索质量 100% 合格」。
#   根因两层：① errors='ignore' 吞坏字节；② `cov = ... if lines else 1.0`
#   让 0/0 恒真 ⇒ 样本量为 0 反而 100% 合格。
# ══════════════════════════════════════════════════════════════════════


def _run_raw(retrieval_bytes: bytes, base: Path, name: str = "RETRIEVED.md"):
    rd = base / "retrieval"
    os.makedirs(rd, exist_ok=True)
    (rd / name).write_bytes(retrieval_bytes)
    (base / "chapter_design.md").write_text(DESIGN, encoding="utf-8")
    return subprocess.run([sys.executable, str(SCRIPT), "--design",
                           str(base / "chapter_design.md"),
                           "--retrieval-dir", str(rd)],
                          capture_output=True, text=True)


def test_gate_retrieval_bad_bytes_must_not_pass():
    """坏字节文件 ⇒ 不得判 PASS（判据没跑 ⇒ exit 2）。"""
    b = _setup()
    payload = GOOD.encode("utf-8") + b"\xff\xfe bad bytes \xff"
    r = _run_raw(payload, b)
    assert r.returncode != 0, f"坏字节检索稿被判通过（假绿）: rc={r.returncode}\n{r.stdout}"
    assert "G2.1" not in r.stdout or "PASS" not in r.stdout, r.stdout


def test_gate_retrieval_bad_bytes_exit_code_is_2():
    """坏字节 ⇒ exit 2（判据没跑），不是 1（判据跑了但不合格），也不是 0。"""
    b = _setup()
    payload = GOOD.encode("utf-8") + b"\xff\xfe bad \xff"
    r = _run_raw(payload, b)
    assert r.returncode == 2, f"期望 exit 2（判据未执行），实得 {r.returncode}\n{r.stdout}\n{r.stderr}"


def test_gate_retrieval_mixed_good_and_bad_bytes_must_not_pass():
    """1 正常 + 1 坏字节 ⇒ 不得判 PASS（旧实现：坏的那份整份消失仍 PASS）。"""
    b = _setup()
    rd = b / "retrieval"
    os.makedirs(rd, exist_ok=True)
    (rd / "A_good.md").write_text(GOOD, encoding="utf-8")
    (rd / "B_bad.md").write_bytes(b"\xff\xfe garbage \xff")
    (b / "chapter_design.md").write_text(DESIGN, encoding="utf-8")
    r = subprocess.run([sys.executable, str(SCRIPT), "--design",
                        str(b / "chapter_design.md"),
                        "--retrieval-dir", str(rd)],
                       capture_output=True, text=True)
    assert r.returncode == 2, f"混合场景被判通过（假绿）: rc={r.returncode}\n{r.stdout}"


def test_gate_retrieval_unreadable_file_exit_2():
    """权限 000 ⇒ exit 2 且给出可读中文诊断（不抛裸 traceback）。"""
    b = _setup()
    rd = b / "retrieval"
    os.makedirs(rd, exist_ok=True)
    p = rd / "RETRIEVED.md"
    p.write_text(GOOD, encoding="utf-8")
    (b / "chapter_design.md").write_text(DESIGN, encoding="utf-8")
    try:
        os.chmod(p, 0o000)
    except OSError:
        return
    try:
        r = subprocess.run([sys.executable, str(SCRIPT), "--design",
                            str(b / "chapter_design.md"),
                            "--retrieval-dir", str(rd)],
                           capture_output=True, text=True)
        assert r.returncode == 2, f"权限 000 未转 exit 2: rc={r.returncode}\n{r.stdout}"
        assert "Traceback" not in r.stderr, f"抛了裸栈: {r.stderr}"
    finally:
        os.chmod(p, 0o644)


def test_gate_retrieval_zero_data_lines_must_not_pass():
    """0/0 恒真陷阱：检索稿无可判定数据型行 ⇒ 不得判「覆盖率 100% 合格」。

    旧实现 `cov = tagged/lines if lines else 1.0` ⇒ 样本量 0 → 100% → PASS。
    现口径：样本量为 0 ⇒ 判据**不成立** ⇒ FAIL（exit 1）。
    """
    b = _setup()
    no_numbers = "# 检索产物\n\n本节仅含叙述性文字，没有任何数值型陈述。\n"
    r = _run_raw(no_numbers.encode("utf-8"), b)
    assert r.returncode == 1, f"0 样本量未判 FAIL（0/0 恒真假绿）: rc={r.returncode}\n{r.stdout}"
    assert "G2.1" in r.stdout and "G2.2" in r.stdout, r.stdout


def test_gate_retrieval_zero_year_samples_must_not_pass():
    """0 年份样本 ⇒ 时效性判据不成立 ⇒ FAIL（不得 100% 放行）。"""
    b = _setup()
    no_year = ("# 检索产物\n\n"
               "某研究显示病死率为 30% [实]。\n"
               "另有研究显示覆盖率为 80% [估]。\n")
    r = _run_raw(no_year.encode("utf-8"), b)
    assert r.returncode == 1, f"0 年份样本未判 FAIL: rc={r.returncode}\n{r.stdout}"
    assert "G2.2" in r.stdout, r.stdout


def test_gate_retrieval_normal_case_still_passes():
    """回归：正常检索稿仍须 PASS（修复不得把好路径也堵死）。"""
    b = _setup()
    r = _run_raw(GOOD.encode("utf-8"), b)
    assert r.returncode == 0, f"正常检索稿被判失败: {r.stdout}\n{r.stderr}"
    assert "[PASS]" in r.stdout
