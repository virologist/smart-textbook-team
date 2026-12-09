#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_read_endpoints.py — 读端三态契约全仓扫描门禁（P0-4，2026-12-04）

==============================================================================
判据 SSOT：README.md「门禁脚本读端契约」节 + `.harness-kb/learnings.md`
PK-GATE-02（candidate）：判据的输入读不出来，绝不能降级为「空内容」。

三态契约（scripts/_common.py 的 read_text）：
  str        读取成功             → 正常走判据
  None       路径不存在（合法缺席）→ 按缺席语义处理
  ReadError  路径存在但读不出（权限 / 非 UTF-8 / 竞态删除 / 误传目录）
             → 升级为「判据没跑」→ exit 2，不得降级为空串

本文件做三件事（都要「先红后绿」可证）：
  A. 静态扫描：READ_ENDPOINT_SCOPE 内脚本禁止四类假绿形态——
     ① errors="ignore" 读端（白名单外）
     ② 裸 pathlib.read_text（未走 SSOT）
     ③ except OSError: continue/return 空 的读端吞错
     ④ import 了 ReadError 却从未 except（承诺「判据未执行」却没接线）
     ★范围纪律：裸读判据②只覆盖本轮已收口脚本。全仓其余 scripts 的
       历史裸读是分期技术债，由 test_bare_read_debt_does_not_grow 封顶，
       **只许减不许增**；不能把分期债务误判为本轮 P0-4 失败，也不能
       让新债务悄悄溜进来。
  B. 动态负向：对已收口脚本实测「坏字节 ⇒ exit 2 且 stderr 出现本脚本
     的读失败标记」——证明收口不是注释工程，且 rc=2 不是 argparse
     用法错误凑出来的（防负向用例空转假绿）。
  C. 债务封顶：非 scope 脚本裸读数不得超过 BARE_READ_DEBT_CEILING。

★扫描器纪律（learnings「负向用例空转」反模式）：扫描只针对**可执行行**
（剥离注释与文档字符串）——本仓历史注释里大量「旧实现 errors=ignore」的
叙述是证据要求，不是活代码；不剥离会把门禁变成对注释的误报机。
每个正则都带前置自检（失真即守卫空转）。

白名单（显式声明，须附理由）：
  - scripts/contract_check.py 的 `errors='ignore'`：`_embedded_writers` 只读
    产物头部 10 行自述写者，L3 证据分级里只产生「疑似」不直接判违规
    （首轮审计观察项 1 的原判，v2.20.6 复核维持）。

退出码：pytest 语义（0 全过 / 1 有失败）。
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"

# ── 白名单：file -> (行内特征, 理由) ──────────────────────────────
WHITELIST = {
    "contract_check.py": (
        "errors='ignore'",
        "_embedded_writers 只读产物头部 10 行自述写者；L3 证据分级只产生"
        "「疑似」不判违规（首轮审计观察项 1 原判，v2.20.6 复核维持）",
    ),
}

RE_IGNORE = re.compile(r"""errors\s*=\s*['"]ignore['"]""")
RE_BARE_READ = re.compile(r"\.\s*read_text\s*\(")
RE_SILENT_OSERROR = re.compile(
    r"except\s+OSError\s*:?\s*\n\s*(?:continue|return\s+(\[\]|\{\}|''|None))"
)
RE_IMPORT_READERROR = re.compile(r"^from _common import .*ReadError", re.M)
RE_WIRING = re.compile(r"except\s+ReadError|raise\s+ReadError")

# 已收口脚本（具备独立 CLI、可作为动态负向对象）
CLOSED_SCRIPTS = (
    "check_cross_refs.py",
    "check_md_links.py",
    "check_declaration.py",
)

# 读端三态契约适用范围：本轮 P0-4 已收口 + 新增收口的脚本。
# 静态判据②只扫这些文件；其余脚本的裸读计入分期债务（见下方 CEILING）。
#
# R-01/R-02（2026-12-09）：e3_window.py / watchdog.py 纳入 scope。
#   这两个脚本此前**不在** scope 内（属分期债务），但它们的读端手抄旧式
#   `except (json.JSONDecodeError, OSError): return {}` —— 漏 UnicodeDecodeError
#   ⇒ 裸栈 + rc=1；而 rc=1 在 e3_window 的语义是「OPEN（熔断生效）」，
#   在 watchdog 的语义是「DEAD」⇒ **故障与判定结果撞车**。且「降级 {}」
#   在熔断器上 = 安全闸静默失效、在 watchdog 上 = 僵死进程漏杀。
#   两者已收口到 `_common.read_json()`（裸读数 = 0，ReadError 已接线），
#   故纳入 scope 纳入静态守护，防止将来回退到手抄读端。
READ_ENDPOINT_SCOPE = CLOSED_SCRIPTS + (
    "check_gate_design.py",
    "_profile_loader.py",
    "e3_window.py",
    "watchdog.py",
)

# 各脚本真实 CLI 签名（按 argparse 实参补齐，不靠猜测；传错参数会让
# argparse 也返回 rc=2，从而把负向测试伪装成通过）。
CLEAN_ARGS = {
    "check_cross_refs.py": ("--root",),
    "check_md_links.py": ("--pkg-root",),
    "check_declaration.py": ("--root",),
}

# rc=2 必须伴随本脚本的读失败标记，用于区分「判据未执行」与「用法错误」。
FAIL_MARKERS = {
    "check_cross_refs.py": "[check_cross_refs] 读取失败（判据未执行）",
    "check_md_links.py": "[check_md_links] 读取失败（判据未执行）",
    "check_declaration.py": "[check_declaration] 读取失败（判据未执行）",
}

# 分期债务封顶（2026-12-04 实测：scope 外 85 处裸读 / 27 个文件）。
# 语义：只许减不许增。有人收口后应同步下调此数，上调即视为债务扩散。
BARE_READ_DEBT_CEILING = 85


# ── 注释/文档字符串剥离 ──────────────────────────────────────────

def strip_comments_and_docstrings(text: str) -> str:
    out: list[str] = []
    in_doc = False
    delim = ""
    for ln in text.splitlines():
        s = ln.strip()
        if in_doc:
            if delim in s:
                in_doc = False
            out.append("")
            continue
        if s.startswith('"""') or s.startswith("'''"):
            d = s[:3]
            if s.count(d) >= 2 and len(s) > 5:
                out.append("")
                continue
            in_doc = True
            delim = d
            out.append("")
            continue
        out.append(_strip_line_comment(ln))
    return "\n".join(out)


def _strip_line_comment(ln: str) -> str:
    """去掉 # 后的行内注释（# 在引号内则保留）。"""
    q = None
    i = 0
    while i < len(ln):
        c = ln[i]
        if q:
            if c == "\\":
                i += 2
                continue
            if c == q:
                q = None
        elif c in ("'", '"'):
            q = c
        elif c == "#":
            return ln[:i]
        i += 1
    return ln


def hits_code(pattern: re.Pattern, path: Path) -> list[tuple[int, str]]:
    """只扫可执行行：返回 (行号, 原行)。"""
    raw = path.read_text(encoding="utf-8")
    stripped = strip_comments_and_docstrings(raw)
    raw_lines = raw.splitlines()
    return [(i + 1, raw_lines[i]) for i, ln in enumerate(stripped.splitlines())
            if pattern.search(ln)]


# ── A. 静态扫描 ──────────────────────────────────────────────────

def test_no_errors_ignore_outside_whitelist():
    """判据 A①：scripts/ 不得出现白名单外的 errors="ignore" 读端。"""
    bad = []
    for p in sorted(SCRIPTS.glob("*.py")):
        wl = WHITELIST.get(p.name)
        for ln_no, line in hits_code(RE_IGNORE, p):
            if wl and wl[0] in line:
                continue
            bad.append(f"{p.relative_to(REPO)}:{ln_no}: {line.strip()[:90]}")
    assert not bad, "白名单外的 errors='ignore' 读端（假绿形态①）：\n" + "\n".join(bad)


def test_no_bare_read_text_outside_ssot():
    """判据 A②：已收口脚本禁止裸 pathlib.read_text（PK-PROP-01 收敛 SSOT）。

    范围限定 READ_ENDPOINT_SCOPE：本轮 P0-4 的施工面。全仓历史裸读由
    test_bare_read_debt_does_not_grow 封顶，避免把分期债务误判为本轮失败。
    """
    # 前置自检（防正则失真 ⇒ 守卫空转）
    assert RE_BARE_READ.search("x = foo.read_text(encoding='utf-8')"), "RE_BARE_READ 失真"
    assert not RE_BARE_READ.search("foo.read_text"), "RE_BARE_READ 过宽"
    assert READ_ENDPOINT_SCOPE, "READ_ENDPOINT_SCOPE 为空 ⇒ 守卫空转"

    bad = []
    for name in READ_ENDPOINT_SCOPE:
        p = SCRIPTS / name
        assert p.is_file(), f"scope 内脚本已不存在：{name}"
        for ln_no, line in hits_code(RE_BARE_READ, p):
            bad.append(f"{p.relative_to(REPO)}:{ln_no}: {line.strip()[:90]}")
    assert not bad, (
        "未走 _common.read_text() SSOT 的裸读端（假绿形态②）——"
        "PK-PROP-01：同源读端必须收敛到 SSOT：\n" + "\n".join(bad)
    )


def test_bare_read_debt_does_not_grow():
    """判据 C：scope 外裸读债务只许减不许增（防新债务悄悄扩散）。"""
    scope = set(READ_ENDPOINT_SCOPE) | {"_common.py"}
    total = 0
    for p in sorted(SCRIPTS.glob("*.py")):
        if p.name not in scope:
            total += len(hits_code(RE_BARE_READ, p))
    assert total <= BARE_READ_DEBT_CEILING, (
        f"scope 外裸读债务从 {BARE_READ_DEBT_CEILING} 涨到 {total}——"
        "新增裸读必须走 _common.read_text() SSOT；若已收口旧债，"
        "请同步下调 BARE_READ_DEBT_CEILING 并说明依据。"
    )


def test_no_silent_oserror_skip_around_read():
    """判据 A③：except OSError: continue/return 空 的读端吞错形态。"""
    assert RE_SILENT_OSERROR.search("except OSError:\n        return []"), "RE 失真"
    bad = []
    for p in sorted(SCRIPTS.glob("*.py")):
        for ln_no, _ in hits_code(RE_SILENT_OSERROR, p):
            bad.append(f"{p.relative_to(REPO)}:{ln_no}")
    assert not bad, "except OSError 静默跳过形态（假绿形态③）：\n" + "\n".join(bad)


def test_readerror_import_has_except_wiring():
    """判据 A④：import ReadError 却零 except/raise/重导出 = 承诺未接线。"""
    bad = []
    for p in sorted(SCRIPTS.glob("*.py")):
        text = p.read_text(encoding="utf-8")
        if not RE_IMPORT_READERROR.search(text):
            continue
        code = strip_comments_and_docstrings(text)
        has_wiring = bool(RE_WIRING.search(code))
        m = re.search(r"__all__\s*=\s*\[[^\]]*\]", code)
        has_reexport = bool(m and "ReadError" in m.group(0))
        if not has_wiring and not has_reexport:
            bad.append(f"{p.relative_to(REPO)}: import ReadError 但零 except/raise/重导出")
    assert not bad, "读端承诺未接线（假绿形态④）：\n" + "\n".join(bad)


def test_whitelist_entries_are_alive_and_explained():
    """白名单必须附理由且指向仍存在的文件（防白名单变后门）。"""
    for fname, (_sig, reason) in WHITELIST.items():
        assert reason and len(reason) > 20, f"白名单 {fname} 缺理由"
        assert (SCRIPTS / fname).is_file(), f"白名单文件已不存在：{fname}"


# ── B. 动态负向：收口脚本必须真的立红 ────────────────────────────

def _make_bad_tree(root: Path) -> Path:
    (root / "skills").mkdir(parents=True, exist_ok=True)
    (root / "skills" / "bad.md").write_bytes(b"\xff\xfe bad")
    (root / "skills" / "ok.md").write_text("# ok\n", encoding="utf-8")
    return root


def _cli(script: str, root: Path) -> list[str]:
    """按脚本真实 argparse 签名构造命令。

    绝不能统一塞 --root/--pkg-root：argparse 用法错误同样返回 rc=2，
    会把「读端没立红」伪装成「负向用例通过」（2026-12-04 实测踩坑）。
    """
    assert script in CLEAN_ARGS, f"{script} 缺 CLI 签名，拒绝猜测参数"
    return [sys.executable, str(SCRIPTS / script), *CLEAN_ARGS[script], str(root)]


def test_closed_scripts_fail_closed_on_bad_utf8(tmp_path):
    """动态负向：坏字节 ⇒ rc=2 **且** stderr 出现本脚本读失败标记。

    第二条断言是元护栏：rc=2 也可能来自 argparse 用法错误，
    只有读到读失败标记才证明读端真的立红。
    """
    for script in CLOSED_SCRIPTS:
        assert script in FAIL_MARKERS, f"{script} 缺读失败标记，负向断言会空转"
        work = _make_bad_tree(tmp_path / script.replace(".py", ""))
        r = subprocess.run(_cli(script, work),
                           capture_output=True, text=True, timeout=120)
        assert r.returncode == 2, (
            f"{script} 对坏字节 rc={r.returncode}（预期 2 判据未执行）\n"
            f"stdout: {r.stdout[-400:]}\nstderr: {r.stderr[-400:]}"
        )
        assert FAIL_MARKERS[script] in r.stderr, (
            f"{script} rc=2 但未见读失败标记「{FAIL_MARKERS[script]}」——"
            "可能是 argparse 用法错误凑出的假红，读端并未真正立红。\n"
            f"stderr: {r.stderr[-400:]}"
        )


def test_closed_scripts_pass_on_clean_repo():
    """防误伤（正例）：真实包态下收口脚本仍 rc=0（收口不得引入假红）。"""
    for script in CLOSED_SCRIPTS:
        r = subprocess.run(_cli(script, REPO),
                           capture_output=True, text=True, timeout=180)
        assert r.returncode == 0, (
            f"{script} 在真实包态 rc={r.returncode}（收口引入了假红）\n"
            f"stdout: {r.stdout[-400:]}\nstderr: {r.stderr[-400:]}"
        )


def test_profile_loader_raises_readerror_on_unreadable(tmp_path):
    """_profile_loader：profile 读不出必须抛 ReadError，不得静默返回空触发词。

    注意：三级查找的第一级是 {WORK_ROOT}/学科标准/profile-overrides.md；
    本测试把它构造成坏字节文件，验证「存在但读不出」分支。
    """
    sys.path.insert(0, str(SCRIPTS))
    import _profile_loader  # noqa: E402  pylint: disable=import-error
    from _common import ReadError  # noqa: E402  pylint: disable=import-error

    (tmp_path / "学科标准").mkdir(parents=True)
    (tmp_path / "学科标准" / "profile-overrides.md").write_bytes(b"\xff\xfe bad")
    try:
        _profile_loader.load_section7(tmp_path, "veterinary", "number_triggers")
    except ReadError:
        return  # 预期分支
    raise AssertionError(
        "load_section7 对坏字节 profile 未抛 ReadError（读失败被降级成了空触发词）"
    )


def test_profile_loader_falls_back_when_absent(tmp_path):
    """防误伤（缺席语义）：profile 文件**不存在**（None 分支）时仍回落默认，
    不得因「缺席」也报错——缺席是合法状态。"""
    sys.path.insert(0, str(SCRIPTS))
    import _profile_loader  # noqa: E402  pylint: disable=import-error

    triggers = _profile_loader.load_section7(tmp_path, "veterinary", "number_triggers")
    assert isinstance(triggers, list), f"缺席时应返回 list（实得 {type(triggers)}）"
