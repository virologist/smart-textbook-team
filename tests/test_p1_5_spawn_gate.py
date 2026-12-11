#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_p1_5_spawn_gate.py — ★P1-5 派单前 advisory 闸门接线测试

覆盖方案 P1-5 改动②「主理人派单前检查：下一轮派单前必须读台账；
有未处置 advisory ⇒ 强制在派单指令中说明处置结论」
与验证方法②「负向用例：advisory 未处置即派 R2 ⇒ 脚本应拦截」。

接线点：`scripts/stt.py` 的 `cmd_spawn`（自有 CLI，不动联邦 shared-core）。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parents[1]
STT = PKG_ROOT / 'scripts' / 'stt.py'

EXIT_OK = 0
EXIT_BLOCKED = 1
EXIT_USAGE = 2


def _ledger(chapter_dir: Path, rows: list[dict]) -> Path:
    """写 advisory 台账（提出但未处置 ⇒ action 为空）。"""
    review = chapter_dir / 'review'
    review.mkdir(parents=True, exist_ok=True)
    p = review / 'advisories.jsonl'
    p.write_text(
        '\n'.join(json.dumps(r, ensure_ascii=False) for r in rows) + '\n',
        encoding='utf-8')
    return p


def _proposed(advisory_id: str = 'advisory-4', item: str = '15 项数据缺口') -> dict:
    return {
        'advisory_id': advisory_id,
        'source_report': '章节/ch08/review/round1_report.md',
        'round': 'R1',
        'item': item,
        'action': '',
        'actor': 'quality-examiner',
        'ts': '2026-09-29T22:55:25+00:00',
    }


def _spawn(work_root: Path, *extra: str) -> subprocess.CompletedProcess:
    """跑 stt.py spawn（带 work-root/chapter ⇒ 启用 P1-5 闸门）。"""
    task_file = work_root / 'task_pkg.md'
    if not task_file.exists():
        task_file.write_text('# 任务包 ch08-PRODUCE-R2\n', encoding='utf-8')
    cmd = [sys.executable, str(STT), 'spawn',
           '--member', 'subject-writer',
           '--task-id', 'ch08-PRODUCE-R2',
           '--task-file', str(task_file),
           '--work-root', str(work_root),
           '--chapter', 'ch08']
    cmd.extend(extra)
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120)


class TestSpawnBlocksUnconsumedAdvisory:
    """负向：advisory 未处置即派单 ⇒ 必须拦截。"""

    def test_blocks_with_exit_1(self, tmp_path):
        _ledger(tmp_path / '章节' / 'ch08', [_proposed()])
        r = _spawn(tmp_path)
        assert r.returncode == EXIT_BLOCKED, r.stdout + r.stderr

    def test_no_task_package_produced_when_blocked(self, tmp_path):
        """拦截时**不产出任务包**（否则等于放行了一半）。"""
        _ledger(tmp_path / '章节' / 'ch08', [_proposed()])
        out = tmp_path / 'out_prompt.md'
        r = _spawn(tmp_path, '--out', str(out))
        assert r.returncode == EXIT_BLOCKED, r.stdout + r.stderr
        assert not out.exists(), '被阻断却仍产出了任务包'

    def test_block_message_lists_unconsumed(self, tmp_path):
        _ledger(tmp_path / '章节' / 'ch08', [_proposed(advisory_id='advisory-9')])
        r = _spawn(tmp_path)
        assert 'advisory-9' in r.stdout
        assert '派单被阻断' in r.stdout

    def test_block_message_includes_dispatch_template(self, tmp_path):
        """方案要求：未处置时强制在派单指令中说明处置结论 ⇒ 模板必须打印。"""
        _ledger(tmp_path / '章节' / 'ch08', [_proposed()])
        r = _spawn(tmp_path)
        assert 'advisory 处置说明' in r.stdout
        assert '已派' in r.stdout and '已采纳' in r.stdout and '已驳回' in r.stdout

    def test_disposed_advisory_passes(self, tmp_path):
        """已处置 ⇒ 不阻断。"""
        _ledger(tmp_path / '章节' / 'ch08', [
            dict(_proposed(), action='已派:gap-retrieval')])
        out = tmp_path / 'out_prompt.md'
        r = _spawn(tmp_path, '--out', str(out))
        assert r.returncode == EXIT_OK, r.stdout + r.stderr
        assert out.exists()

    def test_empty_ledger_passes(self, tmp_path):
        """台账为空（无 advisory 提出）⇒ 不阻断。"""
        _ledger(tmp_path / '章节' / 'ch08', [])
        r = _spawn(tmp_path)
        assert r.returncode == EXIT_OK, r.stdout + r.stderr


class TestSpawnOverrideEscapeHatch:
    """例外放行：须留理由。"""

    def test_override_without_reason_is_usage_error(self, tmp_path):
        _ledger(tmp_path / '章节' / 'ch08', [_proposed()])
        r = _spawn(tmp_path, '--advisory-override')
        assert r.returncode == EXIT_USAGE, r.stdout + r.stderr
        assert 'advisory-reason' in (r.stdout + r.stderr)

    def test_override_with_reason_passes(self, tmp_path):
        _ledger(tmp_path / '章节' / 'ch08', [_proposed()])
        out = tmp_path / 'out_prompt.md'
        r = _spawn(tmp_path, '--advisory-override',
                   '--advisory-reason', '本轮为质量复核，缺口回填留 R3',
                   '--out', str(out))
        assert r.returncode == EXIT_OK, r.stdout + r.stderr
        assert out.exists()

    def test_override_reason_is_echoed(self, tmp_path):
        """理由必须留痕（否则「例外放行」等于无约束）。"""
        _ledger(tmp_path / '章节' / 'ch08', [_proposed()])
        r = _spawn(tmp_path, '--advisory-override',
                   '--advisory-reason', '本轮为质量复核')
        assert '本轮为质量复核' in r.stdout


class TestSpawnGateBackwardsCompat:
    """未给 work-root/chapter ⇒ 不启用闸门（旧调用路径不受影响）。"""

    def test_spawn_without_work_root_still_works(self, tmp_path):
        task_file = tmp_path / 'task_pkg.md'
        task_file.write_text('# 任务包\n', encoding='utf-8')
        out = tmp_path / 'out.md'
        cmd = [sys.executable, str(STT), 'spawn',
               '--member', 'subject-writer',
               '--task-id', 'ch08-PRODUCE-R2',
               '--task-file', str(task_file),
               '--out', str(out)]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        assert r.returncode == EXIT_OK, r.stdout + r.stderr
        assert out.exists()

    def test_parser_exposes_new_flags(self):
        """CLI 必须真的暴露新参数（防「文档写了但没接线」）。"""
        r = subprocess.run([sys.executable, str(STT), 'spawn', '--help'],
                           capture_output=True, text=True, timeout=60)
        assert r.returncode == 0
        for flag in ('--work-root', '--chapter', '--phase',
                     '--advisory-override', '--advisory-reason'):
            assert flag in r.stdout, f'{flag} 未暴露'


class TestNegativeControl:
    """负控制：摘除闸门实现 ⇒ 用例必须变红（防「永远绿」）。"""

    def test_removing_gate_block_makes_tests_fail(self, tmp_path):
        """把 cmd_spawn 里的闸门调用摘掉，阻断用例必须失败。

        负控制纪律（PK-TEST-01）：负控制必须**摘除整个实现块**，
        只改标题行会让断言漏过。
        """
        src = STT.read_text(encoding='utf-8')
        # 负控制纪律（PK-TEST-01）：必须**整块摘除**闸门实现，
        # 只替换首行会留下悬挂的 else 分支 ⇒ IndentationError（不是真断言失败）。
        # 连 `else:` 行一起摘（否则 else 变空块 ⇒ IndentationError，
        # 负控制测的就不是行为了）
        old_block = """        else:
            print("\\n=== P1-5 派单前 advisory 检查 ===")
            rc = _check_advisory_gate(args.work_root, args.chapter,
                                      args.phase or "")
            if rc != 0:
                print("\\n❌ 派单被阻断：存在未处置 advisory（方案 P1-5 改动②）")
                print("   请先处置（record_trace.py --advisory-disposition）"
                      "或显式 --advisory-override --advisory-reason 说明例外。")
                return 1 if rc == 1 else 2
"""
        assert old_block in src, '未找到闸门实现块（接线已变？）'
        broken = src.replace(old_block, '', 1)
        # override 提前放行也要摘掉，否则「override 无理由 ⇒ exit 2」仍绿
        old_ovr = """            if not args.advisory_reason:
                sys.stderr.write(
                    "[spawn:advisory] --advisory-override 必须同时给"
                    "--advisory-reason（例外放行必留理由，方案 P1-5）\\n")
                return 2
"""
        if old_ovr in broken:
            broken = broken.replace(old_ovr, '', 1)
        # 语法必须仍合法（否则负控制测的是 IndentationError 而不是行为）
        compile(broken, 'stt_broken.py', 'exec')
        tmp_stt = tmp_path / 'stt_broken.py'
        tmp_stt.write_text(broken, encoding='utf-8')

        _ledger(tmp_path / '章节' / 'ch08', [_proposed()])
        task_file = tmp_path / 'task_pkg.md'
        task_file.write_text('# 任务包\n', encoding='utf-8')
        cmd = [sys.executable, str(tmp_stt), 'spawn',
               '--member', 'subject-writer',
               '--task-id', 'ch08-PRODUCE-R2',
               '--task-file', str(task_file),
               '--work-root', str(tmp_path),
               '--chapter', 'ch08']
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        assert r.returncode != EXIT_BLOCKED, (
            '负控制失效：摘除闸门后仍然阻断 ⇒ 断言抓不到真问题')
