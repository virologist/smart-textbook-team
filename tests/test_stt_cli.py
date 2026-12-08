#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stt.py 统一 CLI 入口测试（env / verify / gate / 参数契约）

注：本环境 pytest 自带 tmp_path 被沙箱 broker 拦截，故自建临时目录（os.makedirs 可用）。
临时产物放 /tmp，避免污染 repo 扫描类门禁（学科中立 / 静态契约）。
"""
from __future__ import annotations
import os
import subprocess
import sys
import shutil
from pathlib import Path

STT = Path(__file__).resolve().parent.parent / "scripts" / "stt.py"
PKG = Path(__file__).resolve().parent.parent
_BASE = Path("/tmp/stt_test_stt_cli")

_CONSISTENCY_SCRIPTS = (
    "check_doc_consistency.py",
    "check_phase_consistency.py",
    "check_skill_frontmatter.py",
    "check_redlane_registry.py",
)


def _setup() -> Path:
    d = _BASE / f"run_{os.getpid()}_{len(os.listdir(_BASE)) if _BASE.exists() else 0}"
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    return d


def test_stt_env():
    r = subprocess.run([sys.executable, str(STT), "env"], capture_output=True, text=True)
    assert r.returncode == 0
    assert "EXPERT_DIR" in r.stdout
    # env 的脚本存在性诊断必须被断言覆盖，否则删掉 stt.py:121 该用例照样绿（假覆盖）
    assert "check_gate_produce   : 存在" in r.stdout, r.stdout


def test_stt_verify_on_package():
    r = subprocess.run([sys.executable, str(STT), "verify", "--root", str(PKG)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    # 不只信 rc：断言四个检查器都确实被执行（防「空跑也算通过」）
    for s in _CONSISTENCY_SCRIPTS:
        assert s in r.stdout, f"verify 未执行 {s}"


def test_stt_gate_consistency_matches_verify():
    """consistency 与 verify 收敛到同一执行体后，两者检查器集合必须一致。"""
    a = subprocess.run([sys.executable, str(STT), "verify", "--root", str(PKG)],
                       capture_output=True, text=True)
    b = subprocess.run([sys.executable, str(STT), "gate", "--phase", "consistency", "--root", str(PKG)],
                       capture_output=True, text=True)
    assert a.returncode == b.returncode == 0, a.stdout + b.stdout
    for s in _CONSISTENCY_SCRIPTS:
        assert s in a.stdout and s in b.stdout


def test_stt_gate_help_exposes_new_flags():
    r = subprocess.run([sys.executable, str(STT), "gate", "--help"],
                       capture_output=True, text=True)
    assert r.returncode == 0
    assert "--no-strict" in r.stdout
    assert "--affected-from" in r.stdout


def test_stt_gate_cross_accepts_affected_from():
    """team-lead 文档示例用的 --affected-from 必须是 CLI 认识的参数。

    2026-11-16（A4a）：check_cross_chapter 对 <2 章改为 exit 2（判据没跑不算通过），
    与 argparse 的 exit 2 语义撞车。故本测试不再用 returncode!=2 判断「参数被认识」，
    改为验证：① 无 unrecognized arguments（argparse 真认识该 flag）；
    ② stderr 是「章节不足」的业务错误（证明参数已下达到门禁并被消费）。
    """
    b = _setup()
    r = subprocess.run([sys.executable, str(STT), "gate", "--phase", "cross",
                       "--work-root", str(b), "--affected-from", "ch01"],
                       capture_output=True, text=True)
    combined = r.stdout + r.stderr
    assert "unrecognized arguments" not in combined, combined
    # 参数已被正确解析并传给门禁：要么正常跑，要么因「章节不足」被门禁拒绝
    if r.returncode == 2:
        assert "有效章节" in combined and "<2" in combined, \
            f"exit 2 必须是章节不足的业务错误，而非参数解析失败: {combined}"


def test_stt_gate_design_pass():
    b = _setup()
    d = b / "章节" / "ch01"
    os.makedirs(d, exist_ok=True)
    (d / "chapter_design.md").write_text(
        "# 设计\n\n## 知识域\nscope\n\n时数：3\n\n## 知识块锚点\nx\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(STT), "gate", "--phase", "design",
                       "--work-root", str(b), "--chapter", "ch01"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_stt_gate_design_fail():
    b = _setup()
    d = b / "章节" / "ch01"
    os.makedirs(d, exist_ok=True)
    (d / "chapter_design.md").write_text("# 设计\n\n无知识域声明\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(STT), "gate", "--phase", "design",
                       "--work-root", str(b), "--chapter", "ch01"],
                       capture_output=True, text=True)
    assert r.returncode == 1


def test_stt_unknown_phase():
    r = subprocess.run([sys.executable, str(STT), "gate", "--phase", "nope"],
                       capture_output=True, text=True)
    assert r.returncode == 2


# ══════════════════════════════════════════════════════════════════════
# produce 相位双门禁（v2.20.9）：门禁 3.2 净字数 + 门禁 3.3 角色团声明
#
# ★为什么必须测「串联不短路」：`check_gate_produce.py` 曾经是「脚本存在、
#   CI 有 step、run_all 有 step，但真实流水线入口零执行点」——本仓记载过的
#   agent_ci_gate.py 同类事故。修法是把 3.3 挂进 `stt gate --phase produce`。
#   但若只在「两条都过」的用例上断言 rc=0，那么「3.2 红了就 return、3.3 从没跑」
#   这个缺陷照样绿 ⇒ 故每个负向用例都断言**另一个门禁确实被执行过**。
# ══════════════════════════════════════════════════════════════════════

sys.path.insert(0, str(PKG / "scripts"))
from count_net_words import count_net_words  # noqa: E402

# 合法角色团（2 角色，字段齐全，符合 role-assembly.md §7 声明格式）
_ROLES_OK = """角色团:
  - role_id: poultry-pathologist-vet
    role_name: 禽病学领域专家
    examines: [术语精确性, 因果链完整性]
  - role_id: textbook-senior-editor
    role_name: 教材资深编辑
    examines: [术语一致性]
"""

# 角色团结构合法但 examines 全空 ⇒ 门禁 3.3 的 G3.3d 必 FAIL
# （口径依据 role-assembly.md:54 §5 第 5 条「全空 = 无效声明 → blocking」）
_ROLES_EMPTY_EXAMINES = """角色团:
  - role_id: textbook-senior-editor
    role_name: 教材资深编辑
    examines: []
"""

_BODY = ("# 第1章 测试章节\n\n"
         "本章正文用于净字数与角色团声明两条门禁的端到端冒烟。\n")


def _draft(roles_yaml: str) -> tuple[Path, int]:
    """造 draft 并返回（路径, 实测净字数）。

    净字数由生产计数器（count_net_words）实算，不手写目标值——手写会随正文
    微调漂移，导致用例变成「测自己写的数字」而不是测门禁。
    """
    b = _setup()
    text = (f"---\n教材名: 测试教材\n章节号: ch01\n{roles_yaml}---\n\n" + _BODY)
    p = b / "draft.md"
    p.write_text(text, encoding="utf-8")
    return p, count_net_words(text)["net_final"]


def _gate_produce(draft: Path, target: int) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(STT), "gate", "--phase", "produce",
                           "--target", str(target), "--file", str(draft)],
                          capture_output=True, text=True)


def test_stt_gate_produce_both_gates_pass():
    """正例：3.2 与 3.3 都过 ⇒ rc=0，且两段 `=== 脚本 ===` 分隔都在。

    断言分隔标题而非只看 rc：rc=0 也可能是「只跑了 3.2」——那正是本次要防的
    「脚本存在但零执行点」。
    """
    p, net = _draft(_ROLES_OK)
    r = _gate_produce(p, net)
    out = r.stdout + r.stderr
    assert r.returncode == 0, out
    assert "=== count_net_words.py（门禁 3.2" in out, out
    assert "=== check_gate_produce.py（门禁 3.3" in out, out
    assert "净字数（SSOT 口径）" in out, "3.2 未真正执行"
    assert "[PASS] G3.3a" in out, "3.3 未真正执行"
    # 段标题必须**排在**该段输出之前（管道下块缓冲会把标题甩到后面 ⇒ 报错归属错段）
    assert out.index("=== count_net_words.py") < out.index("净字数（SSOT 口径）"), \
        f"段标题被缓冲甩到子进程输出之后（_run 未 flush）：{out}"
    assert out.index("=== check_gate_produce.py") < out.index("[PASS] G3.3a"), \
        f"段标题顺序错乱：{out}"


def test_stt_gate_produce_33_fail_still_runs_32():
    """3.3 负例（examines 全空）⇒ rc=1 且命中 G3.3d；同时 3.2 必须也已执行。"""
    p, net = _draft(_ROLES_EMPTY_EXAMINES)
    r = _gate_produce(p, net)
    out = r.stdout + r.stderr
    assert r.returncode == 1, out
    assert "[FAIL] G3.3d" in out, out
    assert "无效声明" in out, "detail 未引用 §5 第 5 条口径"
    # 3.2 侧仍须留痕（证明串联而非「3.3 独占」）
    assert "净字数（SSOT 口径）" in out, "3.2 未被执行（produce 相位漏跑 3.2）"


def test_stt_gate_produce_32_fail_still_runs_33():
    """3.2 负例（字数偏离 >5%）⇒ rc=1，且 3.3 **仍被执行并通过**（不短路）。

    这是「串联不短路」的正面实证：若实现写成「3.2 红了即 return」，
    本用例会因看不到 `[PASS] G3.3a` 而失败。
    """
    p, net = _draft(_ROLES_OK)
    # 目标砍半 ⇒ 净字数远低于下限（>5% 偏差），3.2 必红
    r = _gate_produce(p, max(1, net // 2))
    out = r.stdout + r.stderr
    assert r.returncode == 1, out
    # 偏差方向取决于目标值大小（目标砍半时 net 通常「超出上限」），故只断言
    # 「判了偏差、不是达标」，不锁方向——否则用例会因正文微调而假红。
    assert ("超出上限" in out or "低于下限" in out), f"3.2 未判不达标：{out}"
    assert "达标" not in out.split("→")[-1], f"3.2 判成了达标：{out}"
    assert "[PASS] G3.3a" in out, f"3.2 红了之后 3.3 未执行（短路）：{out}"
    assert "[FAIL] G3.3" not in out, f"3.3 本应通过却报 FAIL：{out}"


def test_stt_gate_produce_missing_args_exit_2():
    """缺 --target 或 --file ⇒ rc=2 + 中文诊断（输入缺失不得当成门禁通过）。"""
    p, net = _draft(_ROLES_OK)
    for argv in (
        ["--phase", "produce"],                                # 两者都缺
        ["--phase", "produce", "--target", "1000"],            # 缺 --file
        ["--phase", "produce", "--file", str(p)],              # 缺 --target
    ):
        r = subprocess.run([sys.executable, str(STT), "gate", *argv],
                           capture_output=True, text=True)
        assert r.returncode == 2, f"{argv} 未判 exit 2：{r.stdout}{r.stderr}"
        assert "需要 --target" in r.stderr, f"{argv} 缺中文诊断：{r.stderr}"
