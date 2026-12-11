#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_p1_4_p1_5_silent_advisory.py — ★P1-4 治静默退出 + ★P1-5 advisory 强制消费

P1-4（治静默退出）
  病灶：LE-20261015-05 是该环境最严重的单点故障（15 分钟静默退出、
  三通道全盲）。有效解已知且已写进协议（harness §6.4「开工三件套：
  3 步内先落盘骨架」，重试轮 90 秒出首版产物），
  **但实测两份 spawn 产物中该措辞命中数 = 0** ⇒ 纪律没有下沉到指令层。
  修法：① assemble_spawn_prompt.py 任务包模板尾部强制注入「开工三件套」；
        ② 固化 E1 重试模板三条加固；
        ③ 主理人 spawn 后 T+90s 查产物存在性（silent_exit_detector.py）；
        ④ quality-examiner 首轮 timeout_budget_s 1200 → 300。

P1-5（advisory 必须被消费）
  病灶：R1 报告 advisory-4 要求「R2 前派 gap-retrieval」，但 R2 任务包
  未派 gap-retrieval，R2 的 196 秒里缺口回填为 0（17 条 [待核实] 原样保留）
  ⇒ R2 = 纯扩写。修法：① review/advisories.jsonl 台账；
        ② 派单前强制检查未处置 advisory；③ record_trace.py
        --advisory-disposition；④ gate-retrieval 提示先派 gap-retrieval。

运行：python3 -m pytest tests/test_p1_4_p1_5_silent_advisory.py -q
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

PKG_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = PKG_ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import _advisories as adv  # noqa: E402
import check_advisory_disposition as cad  # noqa: E402
import silent_exit_detector as sed  # noqa: E402

CONTRACTS = PKG_ROOT / 'references' / 'member-contracts.json'
VENDOR_CORE = PKG_ROOT / 'vendor' / 'shared-core' / 'assemble_spawn_prompt.py'


def _out(r) -> str:
    return (r.stdout or '') + (r.stderr or '')


def _cli(script: str, *args: str):
    cmd = [sys.executable, str(SCRIPTS / script), *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120)


def _spawn(member: str = 'quality-examiner', task_file: str = '',
           run_dir: str = '') -> str:
    """跑 assemble_spawn_prompt.py，返回 spawn 文案。"""
    tf = task_file or str(Path(__file__).parent / 'fixtures' / 'task_pkg.md')
    args = ['assemble_spawn_prompt.py', '--member', member,
            '--task-id', 'ch08-VERIFY-R2']
    if Path(tf).is_file():
        args += ['--task-file', tf]
    if run_dir:
        args += ['--run-dir', run_dir]
    r = _cli(*args)
    return _out(r)


@pytest.fixture
def task_pkg(tmp_path):
    p = tmp_path / 'task_pkg.md'
    p.write_text(
        '## 任务包\n'
        '- objective: 复核 ch08 的 R2 引用核验\n'
        '- output_format: 章节/ch08/review/round2_report.md\n'
        '- constraints: [不改 draft, 不编造数值]\n'
        '- task_boundary: 只做引用核验与结论写入\n',
        encoding='utf-8')
    return str(p)


# ═══════════════════════════════════════════════════════════════════
# P1-4 ① ②：开工三件套 + E1 重试模板下沉到派单模板
# ═══════════════════════════════════════════════════════════════════


class TestSpawnTemplateInjection:
    """方案 V8：assemble_spawn_prompt.py 产物中「先落盘骨架」命中数 ≥1。"""

    def test_spawn_contains_skeleton_phrase(self, task_pkg):
        out = _spawn(task_file=task_pkg)
        assert '先落盘骨架' in out, out

    def test_spawn_contains_kit_header(self, task_pkg):
        out = _spawn(task_file=task_pkg)
        assert '开工三件套' in out, out

    def test_spawn_contains_three_steps(self, task_pkg):
        out = _spawn(task_file=task_pkg)
        assert '①' in out and '②' in out and '③' in out, out

    def test_spawn_contains_e1_template(self, task_pkg):
        out = _spawn(task_file=task_pkg)
        assert 'E1 重试派单模板' in out, out

    def test_spawn_e1_has_three_hardening_items(self, task_pkg):
        out = _spawn(task_file=task_pkg)
        assert '重申落盘绝对路径' in out, out
        assert 'URL 降级链' in out, out

    def test_spawn_contains_absolute_path_hint(self, task_pkg, tmp_path):
        run_dir = str(tmp_path / 'run')
        out = _spawn(task_file=task_pkg, run_dir=run_dir)
        assert '落盘绝对路径' in out, out
        assert 'ch08-VERIFY-R2__quality-examiner.md' in out, out

    def test_spawn_without_run_dir_still_has_kit(self, task_pkg):
        """无 run-dir 时也必须注入（不能因缺落盘路径而漏掉纪律）。"""
        out = _spawn(task_file=task_pkg, run_dir='')
        assert '开工三件套' in out, out

    def test_vendor_core_source_has_injection(self):
        """vendor core 源码里必须有注入点（防同步时丢）。"""
        src = VENDOR_CORE.read_text(encoding='utf-8')
        assert '开工三件套' in src, 'vendor core 缺注入点'
        assert 'E1 重试派单模板' in src, 'vendor core 缺 E1 模板'


# ═══════════════════════════════════════════════════════════════════
# P1-4 ③：T+90s 静默退出检测器
# ═══════════════════════════════════════════════════════════════════


class TestSilentExitDetector:
    """方案 P1-4 验证方法②：故意让成员不落盘 ⇒ 检测器在 90s 内报 E1。"""

    def test_no_artifact_after_threshold_is_silent_exit(self, tmp_path):
        wr = tmp_path / 'wr'
        (wr / '章节' / 'ch08' / 'review').mkdir(parents=True)
        spawn = datetime.now(timezone.utc) - timedelta(seconds=120)
        res = sed.detect(wr, 'quality-examiner', 'ch08',
                         spawn.isoformat(), detect_s=90)
        assert res['silent_exit'] is True, res
        assert res['ok'] is False, res

    def test_artifact_present_is_ok(self, tmp_path):
        wr = tmp_path / 'wr'
        (wr / '章节' / 'ch08' / 'review').mkdir(parents=True)
        (wr / '章节' / 'ch08' / 'review' / 'round2_report.md').write_text(
            '# 报告\n', encoding='utf-8')
        spawn = datetime.now(timezone.utc) - timedelta(seconds=120)
        res = sed.detect(wr, 'quality-examiner', 'ch08', spawn.isoformat())
        assert res['ok'] is True, res
        assert res['silent_exit'] is False, res

    def test_empty_artifact_is_not_ok(self, tmp_path):
        """空文件不算首版产物。"""
        wr = tmp_path / 'wr'
        (wr / '章节' / 'ch08' / 'review').mkdir(parents=True)
        (wr / '章节' / 'ch08' / 'review' / 'round2_report.md').write_text(
            '', encoding='utf-8')
        spawn = datetime.now(timezone.utc) - timedelta(seconds=120)
        res = sed.detect(wr, 'quality-examiner', 'ch08', spawn.isoformat())
        assert res['ok'] is False, res

    def test_before_threshold_not_silent(self, tmp_path):
        """未到 T+90s 不报静默（不能误杀正在工作的成员）。"""
        wr = tmp_path / 'wr'
        (wr / '章节' / 'ch08' / 'review').mkdir(parents=True)
        spawn = datetime.now(timezone.utc) - timedelta(seconds=30)
        res = sed.detect(wr, 'quality-examiner', 'ch08', spawn.isoformat())
        assert res['silent_exit'] is False, res

    def test_cli_exit_1_when_silent(self, tmp_path):
        wr = tmp_path / 'wr'
        (wr / '章节' / 'ch08' / 'review').mkdir(parents=True)
        spawn = datetime.now(timezone.utc) - timedelta(seconds=120)
        r = _cli('silent_exit_detector.py', '--work-root', str(wr),
                 '--member', 'quality-examiner', '--chapter', 'ch08',
                 '--spawn-ts', spawn.isoformat())
        assert r.returncode == 1, _out(r)
        assert 'E1' in _out(r), _out(r)

    def test_cli_exit_0_when_artifact_present(self, tmp_path):
        wr = tmp_path / 'wr'
        (wr / '章节' / 'ch08' / 'review').mkdir(parents=True)
        (wr / '章节' / 'ch08' / 'review' / 'round2_report.md').write_text(
            '# 报告\n', encoding='utf-8')
        spawn = datetime.now(timezone.utc) - timedelta(seconds=120)
        r = _cli('silent_exit_detector.py', '--work-root', str(wr),
                 '--member', 'quality-examiner', '--chapter', 'ch08',
                 '--spawn-ts', spawn.isoformat())
        assert r.returncode == 0, _out(r)

    def test_e1_guidance_has_three_items(self):
        g = sed._e1_guidance('quality-examiner', 'ch08')
        assert '①' in g and '②' in g and '③' in g, g


# ═══════════════════════════════════════════════════════════════════
# P1-4 ④：超时预算收紧
# ═══════════════════════════════════════════════════════════════════


class TestTimeoutTightening:
    """quality-examiner 首轮 timeout_budget_s 1200 → 300。"""

    def test_quality_examiner_timeout_is_300(self):
        d = json.loads(CONTRACTS.read_text(encoding='utf-8'))
        assert d['members']['quality-examiner']['timeout_budget_s'] == 300, \
            d['members']['quality-examiner']['timeout_budget_s']

    def test_all_members_have_silent_exit_detect(self):
        d = json.loads(CONTRACTS.read_text(encoding='utf-8'))
        for name, mc in d['members'].items():
            assert mc.get('silent_exit_detect_s') == 90, name


# ═══════════════════════════════════════════════════════════════════
# P1-5 ① ② ③：台账 + 派单前强制检查 + disposition 落台账
# ═══════════════════════════════════════════════════════════════════


class TestAdvisoryLedger:
    """advisory 台账与派单前强制检查。"""

    def _raise(self, wr: Path, chapter: str = 'ch08',
               aid: str = 'advisory-4') -> None:
        rec = adv.new_record(aid, chapter, source_report='round1_report.md',
                             round_no='R1',
                             item='15 项数据缺口须在 R2 前派检索回填',
                             actor='quality-examiner', task_id='ch08-VERIFY-R1')
        adv.append_ledger(wr, chapter, rec)

    def test_ledger_created_at_expected_path(self, tmp_path):
        wr = tmp_path / 'wr'
        self._raise(wr)
        p = wr / '章节' / 'ch08' / 'review' / 'advisories.jsonl'
        assert p.is_file(), p
        assert p.read_text(encoding='utf-8').strip(), '台账为空'

    def test_unresolved_detects_raised_advisory(self, tmp_path):
        wr = tmp_path / 'wr'
        self._raise(wr)
        un = adv.unresolved(wr, 'ch08')
        assert len(un) == 1, un
        assert un[0]['advisory_id'] == 'advisory-4', un

    def test_disposition_clears_unresolved(self, tmp_path):
        wr = tmp_path / 'wr'
        self._raise(wr)
        adv.append_ledger(wr, 'ch08',
                          adv.new_record('advisory-4', 'ch08',
                                         action='已派', detail='gap-retrieval',
                                         actor='team-lead'))
        assert adv.unresolved(wr, 'ch08') == [], '处置后不应仍未处置'

    def test_consumption_rate(self, tmp_path):
        wr = tmp_path / 'wr'
        self._raise(wr, aid='a1')
        self._raise(wr, aid='a2')
        adv.append_ledger(wr, 'ch08',
                          adv.new_record('a1', 'ch08', action='已采纳'))
        st = adv.consumption_rate(wr, 'ch08')
        assert st['total'] == 2, st
        assert st['consumed'] == 1, st
        assert st['unconsumed'] == 1, st
        assert abs(st['rate'] - 0.5) < 1e-6, st

    def test_check_blocks_when_unconsumed(self, tmp_path):
        wr = tmp_path / 'wr'
        self._raise(wr)
        res = cad.check(wr, 'ch08')
        assert res['ok'] is False, res
        assert res['verdict'] == 'UNCONSUMED', res

    def test_check_passes_when_all_disposed(self, tmp_path):
        wr = tmp_path / 'wr'
        self._raise(wr)
        adv.append_ledger(wr, 'ch08',
                          adv.new_record('advisory-4', 'ch08',
                                         action='已派', detail='gap-retrieval'))
        res = cad.check(wr, 'ch08')
        assert res['ok'] is True, res

    def test_cli_exit_1_when_unconsumed(self, tmp_path):
        wr = tmp_path / 'wr'
        self._raise(wr)
        r = _cli('check_advisory_disposition.py', '--work-root', str(wr),
                 '--chapter', 'ch08')
        assert r.returncode == 1, _out(r)
        assert 'advisory-4' in _out(r), _out(r)

    def test_cli_exit_0_when_disposed(self, tmp_path):
        wr = tmp_path / 'wr'
        self._raise(wr)
        adv.append_ledger(wr, 'ch08',
                          adv.new_record('advisory-4', 'ch08',
                                         action='已派', detail='gap-retrieval'))
        r = _cli('check_advisory_disposition.py', '--work-root', str(wr),
                 '--chapter', 'ch08')
        assert r.returncode == 0, _out(r)

    def test_dispatch_template_lists_pending(self, tmp_path):
        wr = tmp_path / 'wr'
        self._raise(wr)
        res = cad.check(wr, 'ch08')
        assert 'advisory-4' in res['dispatch_template'], res['dispatch_template']
        assert '已派 gap-retrieval' in res['dispatch_template'], \
            res['dispatch_template']


# ═══════════════════════════════════════════════════════════════════
# P1-5 ③：record_trace.py --advisory-disposition
# ═══════════════════════════════════════════════════════════════════


class TestAdvisoryDispositionCLI:
    """record_trace.py --advisory-disposition 落台账。"""

    def _record(self, wr: Path, disp: str, aid: str = 'advisory-4'):
        return _cli('record_trace.py', '--work-root', str(wr),
                    '--task-id', 'ch08-PRODUCE-R2',
                    '--from', 'smart-textbook-team-team-lead',
                    '--to', 'smart-textbook-team-team-lead',
                    '--type', 'RESULT', '--outcome', 'OK',
                    '--duration-ms', '1000',
                    '--tokens-in', '100', '--tokens-out', '50',
                    '--phase', 'PRODUCE', '--start', '2026-12-11T02:00:00+00:00',
                    '--advisory-id', aid,
                    '--advisory-source', 'round1_report.md',
                    '--advisory-round', 'R1',
                    '--advisory-disposition', disp)

    def test_disposition_writes_ledger(self, tmp_path):
        wr = tmp_path / 'wr'
        (wr / '章节' / 'ch08' / 'review').mkdir(parents=True)
        r = self._record(wr, '已派:gap-retrieval')
        assert r.returncode == 0, _out(r)
        p = wr / '章节' / 'ch08' / 'review' / 'advisories.jsonl'
        assert p.is_file(), p
        rec = json.loads(p.read_text(encoding='utf-8').splitlines()[0])
        assert rec['action'] == '已派', rec
        assert rec['advisory_id'] == 'advisory-4', rec
        assert rec['detail'] == 'gap-retrieval', rec

    def test_invalid_action_fails_loudly(self, tmp_path):
        wr = tmp_path / 'wr'
        (wr / '章节' / 'ch08' / 'review').mkdir(parents=True)
        r = self._record(wr, '随便处置:xxx')
        assert r.returncode != 0, _out(r)
        assert 'advisory 处置写入失败' in _out(r), _out(r)

    def test_reject_action_allowed(self, tmp_path):
        wr = tmp_path / 'wr'
        (wr / '章节' / 'ch08' / 'review').mkdir(parents=True)
        r = self._record(wr, '已驳回:数据源不可得，保留待核实')
        assert r.returncode == 0, _out(r)

    def test_trace_also_recorded(self, tmp_path):
        """处置同时写 trace（台账 + trace 双落）。"""
        wr = tmp_path / 'wr'
        (wr / '章节' / 'ch08' / 'review').mkdir(parents=True)
        self._record(wr, '已派:gap-retrieval')
        assert (wr / '运行态' / 'trace.jsonl').is_file()


# ═══════════════════════════════════════════════════════════════════
# P1-5 ④：gate-retrieval 提示先派 gap-retrieval
# ═══════════════════════════════════════════════════════════════════


class TestGapRetrievalHint:
    """R2/PRODUCE 轮次前若存在未回填缺口 ⇒ 提示先派 gap-retrieval。"""

    def test_hint_present_when_pending_gap_exists(self, tmp_path):
        wr = tmp_path / 'wr'
        (wr / '章节' / 'ch08').mkdir(parents=True)
        (wr / '章节' / 'ch08' / 'draft.md').write_text(
            '本病病死率 [待核实] 未回填。\n', encoding='utf-8')
        res = cad.check(wr, 'ch08', phase='PRODUCE-R2')
        assert res['pending_gap_count'] == 1, res
        assert 'gap-retrieval' in res['gap_hint'], res['gap_hint']

    def test_no_hint_when_no_gap(self, tmp_path):
        wr = tmp_path / 'wr'
        (wr / '章节' / 'ch08').mkdir(parents=True)
        (wr / '章节' / 'ch08' / 'draft.md').write_text(
            '本病病死率 67.5%。\n', encoding='utf-8')
        res = cad.check(wr, 'ch08', phase='PRODUCE-R2')
        assert res['pending_gap_count'] == 0, res
        assert res['gap_hint'] == '', res

    def test_no_hint_for_specify_phase(self, tmp_path):
        """SPECIFY 轮次不提示（缺口还没产生）。"""
        wr = tmp_path / 'wr'
        (wr / '章节' / 'ch08').mkdir(parents=True)
        (wr / '章节' / 'ch08' / 'draft.md').write_text(
            'x [待核实]\n', encoding='utf-8')
        res = cad.check(wr, 'ch08', phase='SPECIFY')
        assert res['gap_hint'] == '', res

    def test_review_reports_not_counted_as_gap(self, tmp_path):
        """review/ 报告里提到 [待核实] 是引用清单，不是新缺口。"""
        wr = tmp_path / 'wr'
        (wr / '章节' / 'ch08' / 'review').mkdir(parents=True)
        (wr / '章节' / 'ch08' / 'review' / 'round1_report.md').write_text(
            '章内共 17 条 [待核实]\n', encoding='utf-8')
        res = cad.check(wr, 'ch08', phase='PRODUCE-R2')
        assert res['pending_gap_count'] == 0, res
