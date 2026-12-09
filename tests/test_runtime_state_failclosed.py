#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_runtime_state_failclosed.py — 运行态状态文件损坏时的 fail-closed 契约
（R-01 / R-02，2026-12-09）

==============================================================================
判据 SSOT：`.harness-kb/learnings.md` PK-GATE-02（读端三态）+
PK-TEST-01（缺陷修复必须配负向回归用例）。

病灶（均为**实测复现**，非推演）：
  R-01 `scripts/e3_window.py` 的 `_load` / `_load_state` 手抄旧式读端
       `except (json.JSONDecodeError, OSError): return {}`：
         ① 漏 UnicodeDecodeError ⇒ 裸 Python 栈 + rc=1，而 rc=1 在本脚本
            的语义是 **OPEN（熔断生效）** ⇒「文件坏了」被误读成「熔断了」；
         ② JSON 合法但顶层不是对象 ⇒ 下游 `.get` 抛 AttributeError ⇒
            裸栈 + rc=1 ⇒ 同样与 OPEN 撞车；
         ③ 「JSON 损坏」降级 {} ⇒ 熔断计数归零 ⇒ **安全闸静默失效**。
  R-02 `scripts/watchdog.py` 的 `_load_handles` 同款手抄：
         kill_task 取不到 pid ⇒ 走 NO_PID 分支 ⇒「文件坏了」被伪装成
         「未登记 pid」⇒ 僵死进程漏杀且零留痕。

修复后的契约（每条都必须可机械断言）：
  ① 坏字节 ⇒ **exit 3**（「判据未执行」档），不是 1/2，也不是裸栈；
  ② stderr 必须是**中文诊断**，且同时含**文件路径**与**失败类型**；
  ③ **不得**出现 NO_WINDOWS / NO_TASKS / NO_PID / STATE= / VERDICT=
     —— 那是「合法缺席」或「判定结果」的专属输出，坏字节落到它就是
     「把故障伪装成缺席 / 伪装成判定成功」；
  ④ 合法缺席（文件根本不存在）行为**零变化**（不得被误伤）。

★负控制自证（D 组）：把沙箱副本的读端改回旧式（吞错降级 {}），
  用**同一套断言**跑它 ⇒ 必须立红。断言与负控制共用同一判据函数，
  杜绝「负向用例空转」（learnings 反模式：自己合成路径再拿另一份谓词去找）。

★坏字节夹具一律落临时目录（tmp_path），**不入库**——二进制垃圾进版本库
  会污染 diff 且无法 review；中文路径另需注意 `git ls-files` 的八进制转义
  （本文件不在仓库内造夹具，故不涉及）。

退出码：pytest 语义（0 全过 / 1 有失败）。
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"

# ── 契约常量（断言与负控制共用同一份，禁止各写各的）─────────────────
EXIT_FAIL_CLOSED = 3          # 「判据未执行」档（与 OPEN=1 / HALF_OPEN=2 / DEAD=1 区分开）

# e3_window 的四个入口
E3_ENTRIES = ("--status", "--probe", "--record")
# watchdog 的五个入口。「判存活」是**默认动作**（无 flag，只给 --task-id）——
# 写成 "--check" 会撞 argparse 用法错误（rc=2），把负向断言伪装成通过
# （本仓 test_read_endpoints.py 记载过这个坑：rc=2 也可能来自用法错误）。
WD_ENTRIES = ("--list", "--register", "--heartbeat", "--kill", "判存活")

# 「看起来正常」的专属输出——坏字节落到它们即为故障伪装
E3_NORMAL_MARKERS = ("NO_WINDOWS", "STATE=")
WD_NORMAL_MARKERS = ("NO_TASKS", "NO_PID", "VERDICT=")

# 失败类型标记（诊断串必须点明「为什么读不出来」）
FAIL_TYPE_TOKENS = (
    "UnicodeDecodeError",   # 非 UTF-8 坏字节
    "JSONDecodeError",      # 非法 JSON
    "IsADirectoryError",    # 路径是目录
    "PermissionError",      # 权限
    "JSON 顶层类型不符",     # 顶层形状不对
    "形状不对",              # 条目形状不对
)


# ── 运行器 ──────────────────────────────────────────────────────────
def _run(script: str, *args: str, scripts_dir: Path | None = None) -> subprocess.CompletedProcess:
    """跑 scripts/ 下某脚本。scripts_dir 可指向沙箱副本（负控制用）。"""
    base = scripts_dir if scripts_dir is not None else SCRIPTS
    cmd = [sys.executable, str(base / script)] + list(args)
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120)


def _write_bad(path: Path, payload: bytes) -> Path:
    """写坏字节文件（父目录自动建）。返回该路径。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return path


# ── 共用判据（正例与负控制跑**同一个**函数，防断言空转）──────────────
def _assert_fail_closed(r: subprocess.CompletedProcess, script: str, label: str,
                        normal_markers: tuple[str, ...]) -> None:
    """断言一次调用是「判据未执行」而非「看起来正常」。

    正例与负控制共用本函数 ⇒ 负控制若没能让本函数失败，即为负控制空转
    （比没有负控制更糟：给人「已覆盖」的错觉）。
    """
    assert r.returncode == EXIT_FAIL_CLOSED, (
        f"{script} {label}: 坏字节应 exit {EXIT_FAIL_CLOSED}（判据未执行），"
        f"实为 {r.returncode}\nstdout={r.stdout}\nstderr={r.stderr}")
    assert "判据未执行" in r.stderr, (
        f"{script} {label}: stderr 缺「判据未执行」诊断\nstderr={r.stderr}")
    assert not any(m in r.stdout for m in normal_markers), (
        f"{script} {label}: 坏字节不得输出 {normal_markers} 中的任一标记"
        f"（那是「合法缺席」或「判定结果」的专属输出）\nstdout={r.stdout}")
    assert "Traceback" not in r.stderr, (
        f"{script} {label}: 不得抛裸 Python 栈\nstderr={r.stderr}")


def _assert_diagnosis(r: subprocess.CompletedProcess, script: str, label: str,
                      filename: str) -> None:
    """断言诊断串含**文件路径**与**失败类型**（便于定位）。"""
    assert filename in r.stderr, (
        f"{script} {label}: 诊断串必须含损坏文件名「{filename}」\nstderr={r.stderr}")
    assert any(tok in r.stderr for tok in FAIL_TYPE_TOKENS), (
        f"{script} {label}: 诊断串必须含失败类型（{FAIL_TYPE_TOKENS} 之一）"
        f"\nstderr={r.stderr}")


# ═══════════════════════════════════════════════════════════════════════
# A. R-01 —— e3_window（熔断安全闸）
# ═══════════════════════════════════════════════════════════════════════
class TestE3WindowFailClosed:
    """R-01：熔断状态文件坏字节 ⇒ exit 3 + 中文诊断，不得伪装成「无记录」。"""

    def test_corrupt_window_file_exits_3(self, tmp_path):
        p = _write_bad(tmp_path / "运行态" / "e3-window.json", b"\xff\xfe\x00bad")
        r = _run("e3_window.py", "--work-root", str(tmp_path),
                 "--correlation-id", "ch01", "--status")
        _assert_fail_closed(r, "e3_window.py", "--status", E3_NORMAL_MARKERS)
        _assert_diagnosis(r, "e3_window.py", "--status", "e3-window.json")
        assert str(p.name) in r.stderr

    def test_corrupt_state_file_exits_3(self, tmp_path):
        _write_bad(tmp_path / "运行态" / "e3-window.json", b'{"ch01": []}')
        _write_bad(tmp_path / "运行态" / "e3-state.json", b"NOT-JSON-AT-ALL")
        r = _run("e3_window.py", "--work-root", str(tmp_path),
                 "--correlation-id", "ch01", "--status")
        _assert_fail_closed(r, "e3_window.py", "--status", E3_NORMAL_MARKERS)
        _assert_diagnosis(r, "e3_window.py", "--status", "e3-state.json")

    def test_corrupt_state_with_absent_window_exits_3(self, tmp_path):
        """★GAP-F 回归：窗口文件**合法缺席** + 状态文件损坏。

        旧顺序（先判 `if not data` 就早退）会打出 NO_WINDOWS + exit 0 ——
        「状态文件坏了」被伪装成「没有窗口」。两个文件都是运行态真相，
        缺一不可 ⇒ 状态也必须读，且不得被早退跳过。
        """
        _write_bad(tmp_path / "运行态" / "e3-state.json", b"NOT-JSON-AT-ALL")
        r = _run("e3_window.py", "--work-root", str(tmp_path), "--list")
        _assert_fail_closed(r, "e3_window.py", "--list", E3_NORMAL_MARKERS)
        _assert_diagnosis(r, "e3_window.py", "--list", "e3-state.json")

    def test_non_dict_top_level_exits_3(self, tmp_path):
        """★GAP-B 回归：JSON **合法**但顶层是 list ⇒ 旧写法下游 `.get` 抛
        AttributeError ⇒ 裸栈 + rc=1（与 OPEN 撞车）。"""
        _write_bad(tmp_path / "运行态" / "e3-window.json", b"[1, 2, 3]")
        r = _run("e3_window.py", "--work-root", str(tmp_path),
                 "--correlation-id", "ch01", "--status")
        _assert_fail_closed(r, "e3_window.py", "--status", E3_NORMAL_MARKERS)
        _assert_diagnosis(r, "e3_window.py", "--status", "e3-window.json")

    def test_nested_entry_shape_exits_3(self, tmp_path):
        """★GAP-C 回归：顶层是 dict，但窗口记录不是 dict ⇒ `w.get('e3')`
        抛 AttributeError ⇒ 裸栈 + rc=1（与 OPEN 撞车）。"""
        _write_bad(tmp_path / "运行态" / "e3-window.json", b'{"ch01": ["notadict"]}')
        r = _run("e3_window.py", "--work-root", str(tmp_path),
                 "--correlation-id", "ch01", "--status")
        _assert_fail_closed(r, "e3_window.py", "--status", E3_NORMAL_MARKERS)

    def test_state_entry_shape_exits_3(self, tmp_path):
        """状态文件条目形状不对（值是 str 而非 dict）⇒ 同样不得裸栈。"""
        _write_bad(tmp_path / "运行态" / "e3-state.json", b'{"ch01": "OPEN"}')
        r = _run("e3_window.py", "--work-root", str(tmp_path),
                 "--correlation-id", "ch01", "--status")
        _assert_fail_closed(r, "e3_window.py", "--status", E3_NORMAL_MARKERS)

    def test_directory_instead_of_state_file_exits_3(self, tmp_path):
        """路径是**目录**（误传 / 竞态）⇒ 读不出 ⇒ 判据未执行，不得静默 {}。"""
        (tmp_path / "运行态" / "e3-window.json").mkdir(parents=True)
        r = _run("e3_window.py", "--work-root", str(tmp_path),
                 "--correlation-id", "ch01", "--status")
        _assert_fail_closed(r, "e3_window.py", "--status", E3_NORMAL_MARKERS)

    @pytest.mark.parametrize("entry", E3_ENTRIES)
    def test_all_entries_fail_closed(self, tmp_path, entry):
        """四个入口（record / probe / status / list）一律 exit 3。"""
        _write_bad(tmp_path / "运行态" / "e3-window.json", b"\xff\xfe\x00bad")
        args = ["e3_window.py", "--work-root", str(tmp_path),
                "--correlation-id", "ch01"]
        if entry == "--record":
            args += ["--outcome", "ERROR"]
        if entry == "--list":
            args = ["e3_window.py", "--work-root", str(tmp_path), "--list"]
        r = _run(*args)
        _assert_fail_closed(r, "e3_window.py", entry, E3_NORMAL_MARKERS)

    def test_absent_state_still_normal(self, tmp_path):
        """合法缺席（文件不存在）行为零变化：--list ⇒ NO_WINDOWS + exit 0。"""
        r = _run("e3_window.py", "--work-root", str(tmp_path), "--list")
        assert r.returncode == 0, r.stderr
        assert "NO_WINDOWS" in r.stdout, r.stdout


# ═══════════════════════════════════════════════════════════════════════
# B. R-02 —— watchdog（E2 存活检测）
# ═══════════════════════════════════════════════════════════════════════
class TestWatchdogFailClosed:
    """R-02：任务句柄文件坏字节 ⇒ exit 3 + 中文诊断，不得伪装成「无任务」。"""

    def test_corrupt_handles_exits_3(self, tmp_path):
        _write_bad(tmp_path / "运行态" / "task-handles.json", b'{"ch01-T1": ')
        r = _run("watchdog.py", "--work-root", str(tmp_path), "--list")
        _assert_fail_closed(r, "watchdog.py", "--list", WD_NORMAL_MARKERS)
        _assert_diagnosis(r, "watchdog.py", "--list", "task-handles.json")

    def test_kill_does_not_report_no_pid(self, tmp_path):
        """★R-02 的核心危害点：坏字节不得走 NO_PID 分支。

        NO_PID 的语义是「确实没登记 pid」⇒ 编排者据此认为「没有需要杀的
        进程」⇒ 僵死进程漏杀。真相是「句柄文件坏了」⇒ 处置动作完全不同。
        """
        _write_bad(tmp_path / "运行态" / "task-handles.json", b"\xff\xfe\x00bad")
        r = _run("watchdog.py", "--work-root", str(tmp_path),
                 "--task-id", "ch01-T1", "--kill")
        _assert_fail_closed(r, "watchdog.py", "--kill", WD_NORMAL_MARKERS)
        _assert_diagnosis(r, "watchdog.py", "--kill", "task-handles.json")

    def test_non_dict_top_level_exits_3(self, tmp_path):
        """★GAP-B 同构回归：顶层是 list ⇒ 旧写法 `.get` 抛 AttributeError
        ⇒ 裸栈 + rc=1（DEAD 的语义 ⇒ 处置动作完全相反）。"""
        _write_bad(tmp_path / "运行态" / "task-handles.json", b'["x"]')
        r = _run("watchdog.py", "--work-root", str(tmp_path), "--list")
        _assert_fail_closed(r, "watchdog.py", "--list", WD_NORMAL_MARKERS)

    def test_nested_entry_shape_exits_3(self, tmp_path):
        """句柄条目形状不对（值是 str 而非 dict）⇒ 同样不得裸栈。"""
        _write_bad(tmp_path / "运行态" / "task-handles.json", b'{"t1": "notadict"}')
        r = _run("watchdog.py", "--work-root", str(tmp_path), "--list")
        _assert_fail_closed(r, "watchdog.py", "--list", WD_NORMAL_MARKERS)

    def test_directory_instead_of_handles_exits_3(self, tmp_path):
        (tmp_path / "运行态" / "task-handles.json").mkdir(parents=True)
        r = _run("watchdog.py", "--work-root", str(tmp_path), "--list")
        _assert_fail_closed(r, "watchdog.py", "--list", WD_NORMAL_MARKERS)

    @pytest.mark.parametrize("entry", WD_ENTRIES)
    def test_all_entries_fail_closed(self, tmp_path, entry):
        """五个入口（register / heartbeat / 判存活 / kill / list）一律 exit 3。"""
        _write_bad(tmp_path / "运行态" / "task-handles.json", b"\xff\xfe\x00bad")
        args = ["watchdog.py", "--work-root", str(tmp_path)]
        if entry == "--list":
            args.append("--list")
        elif entry == "判存活":
            args += ["--task-id", "ch01-T1"]     # 默认动作：判存活（无 flag）
        else:
            args += ["--task-id", "ch01-T1", entry]
        r = _run(*args)
        _assert_fail_closed(r, "watchdog.py", entry, WD_NORMAL_MARKERS)

    def test_absent_handles_still_normal(self, tmp_path):
        """合法缺席（文件不存在）行为零变化：--list ⇒ NO_TASKS + exit 0。"""
        r = _run("watchdog.py", "--work-root", str(tmp_path), "--list")
        assert r.returncode == 0, r.stderr
        assert "NO_TASKS" in r.stdout, r.stdout


# ═══════════════════════════════════════════════════════════════════════
# C. 负控制自证（D 组）—— 证明上面的用例真的有牙齿
# ═══════════════════════════════════════════════════════════════════════
def _sandbox_scripts(base: Path) -> Path:
    """把整个 scripts/ 复制到沙箱副本目录。

    ⚠ 必须**整目录**复制：e3_window import progress + _common，
    单文件副本会因兄弟模块解析不到而行为漂移（learnings 反模式）。
    """
    dst = base / "sandbox" / "scripts"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SCRIPTS, dst, dirs_exist_ok=True)
    return dst


_E3_NEG_SHIM = '''# ── NEG：旧式手抄读端（R-01/R-02 修复前形态）────────────────────
def _load(work_root):
    p = _path(work_root)
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except (json.JSONDecodeError, OSError):
        return {}


def _load_state(work_root):
    p = _state_path(work_root)
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except (json.JSONDecodeError, OSError):
        return {}
'''

_WD_NEG_SHIM = '''# ── NEG：旧式手抄读端（R-01/R-02 修复前形态）────────────────────
def _load_handles(work_root):
    p = _handles_path(work_root)
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except (json.JSONDecodeError, OSError):
        return {}
'''


def _inject_neg_shim(src: Path, shim: str) -> None:
    """把旧式读端注入沙箱副本（覆盖新实现）。

    ⚠ 注入点必须在 `if __name__ == '__main__':` **之前**——否则脚本以
    `python3 x.py` 方式跑时，main() 早已执行完，注入的旧读端根本不生效
    （负控制静默空转 ⇒ 用例假装有牙齿）。
    """
    txt = src.read_text(encoding="utf-8")
    anchor = "if __name__ == '__main__':"
    assert anchor in txt, f"负控制注入点缺失：{src.name}"
    assert txt.count(anchor) == 1, f"负控制注入点不唯一：{src.name}"
    assert "# ── NEG：" not in txt, f"负控制已注入过（重复注入）：{src.name}"
    src.write_text(txt.replace(anchor, shim.rstrip() + "\n\n\n" + anchor),
                   encoding="utf-8")


class TestNegativeControlIsNotVacuous:
    """D 组：把负控制本身当作被测对象。

    若负控制注入后正例仍然通过，说明**负控制是空的**——用例根本没在测
    fail-closed 语义。这比没有负控制更糟：给人「已覆盖」的错觉。
    """

    def test_D1_e3_window_old_read_end_makes_case_red(self, tmp_path):
        """D1：e3_window 副本换回旧读端 ⇒ 正例断言**必须**失败。"""
        sandbox = _sandbox_scripts(tmp_path)
        _inject_neg_shim(sandbox / "e3_window.py", _E3_NEG_SHIM)
        _write_bad(tmp_path / "wr" / "运行态" / "e3-window.json", b"\xff\xfe\x00bad")
        r = _run("e3_window.py", "--work-root", str(tmp_path / "wr"),
                 "--correlation-id", "ch01", "--status",
                 scripts_dir=sandbox)
        with pytest.raises(AssertionError):
            _assert_fail_closed(r, "e3_window.py", "--status", E3_NORMAL_MARKERS)

    def test_D2_e3_window_old_read_end_json_case_red(self, tmp_path):
        """D2：旧读端吞掉 JSONDecodeError ⇒ 降级 {} ⇒ 打成 NO_WINDOWS ⇒ 立红。"""
        sandbox = _sandbox_scripts(tmp_path)
        _inject_neg_shim(sandbox / "e3_window.py", _E3_NEG_SHIM)
        _write_bad(tmp_path / "wr" / "运行态" / "e3-window.json", b'{"ch01": [')
        r = _run("e3_window.py", "--work-root", str(tmp_path / "wr"),
                 "--correlation-id", "ch01", "--status",
                 scripts_dir=sandbox)
        with pytest.raises(AssertionError):
            _assert_fail_closed(r, "e3_window.py", "--status", E3_NORMAL_MARKERS)

    def test_D3_watchdog_old_read_end_makes_case_red(self, tmp_path):
        """D3：watchdog 副本换回旧读端 ⇒ 正例断言**必须**失败。"""
        sandbox = _sandbox_scripts(tmp_path)
        _inject_neg_shim(sandbox / "watchdog.py", _WD_NEG_SHIM)
        _write_bad(tmp_path / "wr" / "运行态" / "task-handles.json", b"\xff\xfe\x00bad")
        r = _run("watchdog.py", "--work-root", str(tmp_path / "wr"), "--list",
                 scripts_dir=sandbox)
        with pytest.raises(AssertionError):
            _assert_fail_closed(r, "watchdog.py", "--list", WD_NORMAL_MARKERS)

    def test_D4_watchdog_old_read_end_kill_red(self, tmp_path):
        """D4：旧读端 ⇒ --kill 走 NO_PID 分支（伪装成「未登记 pid」）⇒ 立红。"""
        sandbox = _sandbox_scripts(tmp_path)
        _inject_neg_shim(sandbox / "watchdog.py", _WD_NEG_SHIM)
        _write_bad(tmp_path / "wr" / "运行态" / "task-handles.json", b'{"t1": ')
        r = _run("watchdog.py", "--work-root", str(tmp_path / "wr"),
                 "--task-id", "t1", "--kill", scripts_dir=sandbox)
        with pytest.raises(AssertionError):
            _assert_fail_closed(r, "watchdog.py", "--kill", WD_NORMAL_MARKERS)

    def test_D5_negative_control_does_not_touch_production_code(self, tmp_path):
        """D5：负控制跑完后，生产代码**逐字节未变**（自证「只破坏副本」）。

        ⚠ 本仓历史教训（learnings 反模式）：靠 try/finally 还原生产资产，
        进程被 SIGTERM 杀死时 finally 不执行 ⇒ 破坏样本永久留在生产资产
        （实测已发生）。故负控制必须改沙箱副本。
        """
        targets = [SCRIPTS / "e3_window.py", SCRIPTS / "watchdog.py",
                   SCRIPTS / "_common.py"]
        before = {p: p.read_bytes() for p in targets}
        sandbox = _sandbox_scripts(tmp_path)
        try:
            _inject_neg_shim(sandbox / "e3_window.py", _E3_NEG_SHIM)
            _inject_neg_shim(sandbox / "watchdog.py", _WD_NEG_SHIM)
            _write_bad(tmp_path / "wr" / "运行态" / "e3-window.json", b"bad")
            _write_bad(tmp_path / "wr" / "运行态" / "task-handles.json", b"bad")
            _run("e3_window.py", "--work-root", str(tmp_path / "wr"),
                 "--correlation-id", "ch01", "--status", scripts_dir=sandbox)
            _run("watchdog.py", "--work-root", str(tmp_path / "wr"), "--list",
                 scripts_dir=sandbox)
        finally:
            shutil.rmtree(tmp_path, ignore_errors=True)
        for p, blob in before.items():
            assert p.read_bytes() == blob, f"负控制污染了生产代码：{p}"
