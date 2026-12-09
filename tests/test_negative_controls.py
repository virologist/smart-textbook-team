#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_negative_controls.py — 负向验证元护栏三件套（P0-5，2026-12-04）

病灶
----
tests/test_read_endpoints.py 曾出现「负向用例空转假绿」：rc=2 实际来自
argparse 用法错误，而不是判据真的因为坏 UTF-8 立红。本文件把那次个案
泛化为可复用的元护栏：

  M-1 tests/fixtures/gate_negatives/ 存真实病灶形态负控制：frontmatter 缺
      必填字段 / 声明与实现不符 / 坏 UTF-8 字节 / 断链 / 门禁 3.3 role_id
      非法；另有合法但边缘的宽松样本（空目录、纯注释、最小 frontmatter、
      单角色单维度、可解析占位符等）标注「不应立红」。每个 fixture 在
      tests/fixtures/gate_negatives/manifest.json 标注 expect 与预期 rc。

  M-2 所有用例都调用 scripts/ 下真实生产判据：每个 fixture 先跑
      <module>.main()（真实 CLI 入口），再用同一模块的 run/check/
      check_links/check_tool/... 函数复核报告。测试里不复制判定逻辑。

  M-3 结构化断言：红样本 rc 与标注一致且输出带读失败/不合规标记，
      绿样本 rc=0 且生产报告为绿；红样本数量 ≥ 被守卫的守卫用例数量
      （按 AST 统计 manifest.guarded_test_files 里的 test_* 函数），
      防止负样本被删空后测试仍绿。

硬边界：不修改 scripts/、三份既有守卫测试、skills/*/SKILL.md、CI workflow。
退出码：pytest 语义（0 全过 / 1 有失败）。
"""
from __future__ import annotations

import ast
import importlib.util
import itertools
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TESTS = REPO / "tests"
FIXROOT = TESTS / "fixtures" / "gate_negatives"
MANIFEST = FIXROOT / "manifest.json"
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))

from _common import ReadError  # noqa: E402  —— 生产读端 SSOT（仅用于识别异常类型）

# 生产谓词登记表：key = manifest.predicate；value = (CLI 入口, 报告级谓词)。
# 测试只做归一化断言，任何判定逻辑都不在本文件重写。
PRODUCTION_PREDICATES = {
    "check_skill_frontmatter": ("main", "run"),
    "check_declaration": ("main", "check_tool/check_criterion/check_flag/read"),
    "check_md_links": ("main", "check_links"),
    "check_cross_refs": ("main", "check"),
    "check_gate_produce": ("main", "check"),
    # C-03/T-02（2026-12-08）：v2.22.0 三个新门禁纳入同一元护栏——
    # 三者都有真实 CLI main() + 报告级 check()，M-2 要求守卫与被守卫共用
    # 同一生产谓词，本文件不复制任何判定逻辑。
    "check_access_status": ("main", "check"),
    "check_patch": ("main", "check"),
    "term_table_diff": ("main", "check"),
}

assert MANIFEST.is_file(), f"负控制 manifest 缺失：{MANIFEST}"
_MANIFEST_DATA = json.loads(MANIFEST.read_text(encoding="utf-8"))
FIXTURES = _MANIFEST_DATA.get("fixtures", [])
GUARDED_TEST_FILES = _MANIFEST_DATA.get("guarded_test_files", [])
_MODULE_IDS = itertools.count()


def _fixture_path(entry: dict) -> Path:
    """新夹具按 cases/<id>/ 目录；兼容早先扁平 .md 夹具的 fixture_path。"""
    rel = entry.get("fixture_path") or f"cases/{entry['id']}"
    return FIXROOT / rel


def _load_script(name: str):
    """按文件路径加载 scripts/<name>.py（唯一模块名，避免跨参数污染）。"""
    assert name in PRODUCTION_PREDICATES, f"未登记的生产谓词：{name}"
    path = SCRIPTS / f"{name}.py"
    assert path.is_file(), f"生产判据脚本不存在：{path}"
    spec = importlib.util.spec_from_file_location(
        f"negctl_{name}_{next(_MODULE_IDS)}", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _resolve(value, fixture: Path):
    """展开 manifest 里的占位符：@FIXTURE@ / @SCRIPTS@。"""
    if isinstance(value, str):
        return (value.replace("@FIXTURE@", str(fixture))
                     .replace("@SCRIPTS@", str(fixture / "scripts")))
    if isinstance(value, list):
        return [_resolve(v, fixture) for v in value]
    return value


def _run_production(entry: dict, fixture: Path, capsys):
    """调用生产 CLI 入口 main()；返回 (module, rc, stdout+stderr)。"""
    mod = _load_script(entry["predicate"])
    argv = [f"{entry['predicate']}.py",
            *[_resolve(a, fixture) for a in entry["args"]]]
    old_argv = sys.argv
    try:
        sys.argv = argv
        rc = int(mod.main())
    finally:
        sys.argv = old_argv
    captured = capsys.readouterr()
    return mod, rc, captured.out + captured.err


def _copy_fixture_to_tmp(fixture: Path) -> Path:
    """把夹具复制到临时目录，生产判据读副本而非仓库内原件。

    集成回归修复（2026-12-04）：负控制库含故意构造的非法 UTF-8 / 断链 / 假
    frontmatter，若让仓库内的全仓扫描门禁（相位一致 / 链接核验 / 静态契约）
    直接读到它们会崩。故生产判据一律读 tmp 副本——仓库内清单仍是可追溯 SSOT，
    运行时副本保证判据语义不变（坏字节仍是坏字节）。
    """
    d = Path(tempfile.mkdtemp(prefix='stt_negctl_'))
    dst = d / fixture.name
    if fixture.is_dir():
        # .gitkeep 只为让 git 跟踪空目录而存在；复制到运行时必须排除，
        # 否则「空目录」夹具变成含文件目录，生产判据语义被悄悄改变。
        shutil.copytree(fixture, dst,
                        ignore=shutil.ignore_patterns('.gitkeep'))
    else:
        shutil.copy2(fixture, dst)
    return dst


def _run_probe(mod, entry: dict, fixture: Path):
    """用同一模块的报告级生产函数复核判据结论。"""
    probe = entry.get("probe")
    if not probe:
        return None
    fn = getattr(mod, probe["name"])
    raw_args = [_resolve(a, fixture) for a in probe["args"]]
    # 生产函数签名混用 str/Path：fixture 内绝对路径统一转 Path，
    # 脚本名/句子/flag 等相对字符串保持原样（不在这里猜判据语义）。
    # 兼容两种夹具根：仓库内 SSOT 与运行时 tmp 副本（集成修复后一律走后者）
    prefixes = (str(FIXROOT), str(fixture))
    args = [Path(a) if isinstance(a, str)
            and any(a.startswith(p) for p in prefixes) else a
            for a in raw_args]
    try:
        value = fn(*args)
    except ReadError as exc:  # 生产读端三态：读不出必须显式失败
        return {"__raised__": "ReadError", "detail": str(exc)}
    # check_cross_refs.check 返回 (refs, dead)，归一化后统一断言
    if isinstance(value, tuple) and len(value) == 2:
        return {"refs": value[0], "dead": value[1]}
    return value


def _assert_probe(value, expect: dict, fid: str) -> None:
    """只解释生产报告字段，不重新实现任何判据。"""
    if not expect:
        return
    if "raises" in expect:
        assert isinstance(value, dict) and value.get("__raised__") == expect["raises"], (
            f"{fid}: 生产谓词未抛 {expect['raises']}（实得 {value!r}）"
        )
        return
    assert not (isinstance(value, dict) and "__raised__" in value), (
        f"{fid}: 生产谓词意外抛读端异常：{value}"
    )

    if isinstance(value, dict):
        if "ok" in expect:
            assert value.get("ok") is expect["ok"], f"{fid}: ok={value.get('ok')}"
        if "exit" in expect:
            assert value.get("exit") == expect["exit"], f"{fid}: exit={value.get('exit')}"
        if "error_contains" in expect:
            assert expect["error_contains"] in value.get("error", ""), (
                f"{fid}: error 缺标记「{expect['error_contains']}」：{value.get('error')}"
            )
        failed_ids = set()
        for c in value.get("criteria", []):
            if not c.get("pass"):
                failed_ids.add(c.get("id"))
        for f in value.get("fails", []):
            failed_ids.add(f.get("id"))
        if "fail_id" in expect:
            assert expect["fail_id"] in failed_ids, (
                f"{fid}: 报告未立红判据 {expect['fail_id']}（实得 {sorted(failed_ids)}）"
            )
        broken = value.get("broken", [])
        if "broken_min" in expect:
            assert len(broken) >= expect["broken_min"], f"{fid}: broken={len(broken)}"
        if "broken_max" in expect:
            assert len(broken) <= expect["broken_max"], f"{fid}: broken={len(broken)}"
        if "dead_min" in expect:
            assert int(value.get("dead", 0)) >= expect["dead_min"], f"{fid}: dead={value.get('dead')}"
        if "dead_max" in expect:
            assert int(value.get("dead", 0)) <= expect["dead_max"], f"{fid}: dead={value.get('dead')}"

    if "reason_nonempty" in expect:
        nonempty = bool(value) if isinstance(value, str) else value is not None
        assert nonempty is expect["reason_nonempty"], f"{fid}: reason={value!r}"
    if "reason_contains" in expect:
        assert expect["reason_contains"] in str(value), (
            f"{fid}: 生产 reason 缺标记「{expect['reason_contains']}」：{value}"
        )


def test_manifest_integrity():
    """manifest 必须非空、id 唯一、标注完整；否则数量守卫会空转。"""
    assert FIXTURES, "manifest.fixtures 为空 ⇒ 负控制被删空"
    assert GUARDED_TEST_FILES, "manifest.guarded_test_files 为空 ⇒ 数量守卫空转"
    ids = [e.get("id") for e in FIXTURES]
    assert len(ids) == len(set(ids)), f"fixture id 重复：{ids}"
    assert all(ids), "存在空 id"
    for e in FIXTURES:
        fid = e["id"]
        assert e.get("expect") in {"red", "green"}, f"{fid}: expect 非法"
        assert isinstance(e.get("rc"), int), f"{fid}: rc 非整数"
        if e["expect"] == "red":
            assert e["rc"] != 0, f"{fid}: 应立红却标注 rc=0"
            assert e.get("marker"), f"{fid}: 应立红缺不合规/读失败标记"
            assert e.get("probe", {}).get("expect"), f"{fid}: 缺生产报告断言"
        else:
            assert e["rc"] == 0, f"{fid}: 不应立红却标注非零 rc"
            assert not e.get("marker"), f"{fid}: 宽松样本不应带立红标记"
        fixture = _fixture_path(e)
        assert fixture.exists(), f"{fid}: fixture 不存在：{fixture}"
        materialize = e.get("materialize")
        if materialize:
            assert (fixture / materialize["source"]).is_file(), (
                f"{fid}: materialize.source 不存在：{materialize['source']}"
            )


def test_all_fixtures_are_git_trackable():
    """每个夹具必须至少有一个 git 跟踪的文件——空目录在 CI 检出后会消失。

    病灶（v2.21.0 CI run 47251673951）：md_empty_dir / xref_empty_dir
    本地存在（git 不跟踪空目录，但工作树里还在）⇒ 本地 655 passed；
    push 后 CI 检出无这两个目录 ⇒ 3 failed。此断言把
    「本地绿 / CI 红」缺口在提交前暴露。
    """
    # core.quotePath=false 必需：git 默认把中文路径输出成
    # "role_missing_\345\233\242"，与 manifest 里的 UTF-8 id 比对不上 ⇒ 假红。
    tracked = set(subprocess.check_output(
        ["git", "-C", str(REPO), "-c", "core.quotePath=false", "ls-files",
         "tests/fixtures/gate_negatives/"],
        text=True, encoding="utf-8").splitlines())
    assert tracked, "git ls-files 对夹具目录返回空——判据空转"
    for entry in FIXTURES:
        fid = entry["id"]
        fixture = _fixture_path(entry)
        rel = fixture.relative_to(REPO).as_posix()
        covered = [t for t in tracked if t == rel or t.startswith(rel + "/")]
        assert covered, (
            f"{fid}: 夹具 {rel} 未被 git 跟踪——git 不提交空目录，"
            "CI 检出后夹具消失会造成「本地绿 / CI 红」"
        )


def test_negative_controls_cover_guarded_cases():
    """M-3(c)：红样本数 ≥ 被守卫的守卫用例数（AST 按 test_* 计数）。"""
    guarded = 0
    for rel in GUARDED_TEST_FILES:
        path = REPO / rel
        assert path.is_file(), f"被守卫的测试文件不存在：{rel}"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        guarded += sum(
            1 for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name.startswith("test_")
        )
    red = sum(1 for e in FIXTURES if e["expect"] == "red")
    green = sum(1 for e in FIXTURES if e["expect"] == "green")
    assert red + green == len(FIXTURES), "fixture 的 expect 标注不完整"
    assert red >= guarded, (
        f"负控制数量 {red} < 被守卫的守卫用例数量 {guarded}"
        "——负样本可能已被删空，元护栏会假绿"
    )


@pytest.mark.parametrize("entry", FIXTURES, ids=[e["id"] for e in FIXTURES])
def test_fixture_matches_production_predicate(entry: dict, capsys):
    """M-3(a)(b)：红样本真立红且标记齐全；绿样本 rc=0 且生产报告为绿。"""
    fid = entry["id"]
    fixture = _fixture_path(entry)
    assert fixture.exists(), f"{fid}: fixture 不存在"
    runtime = _copy_fixture_to_tmp(fixture)
    materialize = entry.get("materialize")
    if materialize:
        # 坏字节源文件在仓库内用 .bad 后缀，避免被全仓门禁读到；
        # 运行时物化为生产判据真正扫描的 .md，判据语义不变。
        (runtime / materialize["target"]).write_bytes(
            (runtime / materialize["source"]).read_bytes()
        )
    try:
        mod, rc, combined = _run_production(entry, runtime, capsys)
        assert rc == entry["rc"], (
            f"{fid}: 生产判据 rc={rc}，manifest 标注 {entry['rc']}\n"
            f"输出：{combined[-600:]}"
        )
        probe = _run_probe(mod, entry, runtime)

        if entry["expect"] == "red":
            marker = entry["marker"]
            assert marker in combined, (
                f"{fid}: 输出缺立红标记「{marker}」——可能是 argparse 用法错误凑出的假红\n"
                f"输出：{combined[-600:]}"
            )
            _assert_probe(probe, entry["probe"]["expect"], fid)
        else:
            _assert_probe(probe, entry.get("probe", {}).get("expect", {}), fid)
    finally:
        shutil.rmtree(runtime.parent, ignore_errors=True)
