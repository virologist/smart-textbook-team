#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_blackboard_reconcile.py — ★P1-3 黑板脚本化推进与对账

病灶（方案 P1-3「触发原因」）：
  ① 无 diff 机制（artifacts 键名 before=`draft` → p1=`draft_r1`）；
  ② gates 恒 pending；
  ③ 黑板由主理人**手工补建**（e2e-before 自白原文）；
  ④ 黑板 tokens_used=8000 vs trace 实际 64300（**8 倍差**），p1 黑板
     tokens_used=0 vs trace 23208（**完全没记**）⇒ 双源打架。

修法：
  ① diff 落盘 `运行态/blackboard-diff.jsonl`；
  ② artifacts 键名固定，版本进值不进键；
  ③ `record_trace.py --blackboard-patch` 原子更新黑板 + 记 diff；
  ④ `scripts/blackboard_reconcile.py` 对账 tokens/gates/phase，不一致 exit 1；
  ⑤ `scripts/init_chapter.py` 一条命令完成「初始化双工件」。

验收重点（方案 P1-3「验证方法」）：
  ① e2e-before 副本跑 reconcile ⇒ 报出 tokens 差 56300、gates 未推进；
  ② 新跑最小闭环 SPECIFY → PRODUCE ⇒ reconcile PASS；
  ③ 负例：改黑板 tokens ⇒ 必须 FAIL。

运行：python3 -m pytest tests/test_blackboard_reconcile.py -q
"""
from __future__ import annotations


import pytest
import shutil
import subprocess
import sys
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = PKG_ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import _blackboard as bb  # noqa: E402
import blackboard_reconcile as br  # noqa: E402

E2E_BEFORE = (PKG_ROOT.parent / 'tb-writer' / '.omc' / 'e2e-before')


def _out(r) -> str:
    return (r.stdout or '') + (r.stderr or '')


def _cli(script: str, *args: str):
    cmd = [sys.executable, str(SCRIPTS / script), *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120)


def _copy_e2e_before(tmp_path: Path) -> Path:
    if not E2E_BEFORE.is_dir():
        pytest.skip(f'真实取证样本缺失：{E2E_BEFORE}')
    dst = tmp_path / 'e2e-before'
    shutil.copytree(E2E_BEFORE, dst)
    return dst


def _init(tmp_path: Path, phase: str = 'SPECIFY') -> Path:
    """用 init_chapter.py 初始化一个干净工作区。"""
    wr = tmp_path / 'wr'
    wr.mkdir(parents=True, exist_ok=True)
    r = _cli('init_chapter.py', '--work-root', str(wr),
             '--chapter', 'ch08', '--textbook', '禽病学', '--phase', phase)
    assert r.returncode == 0, _out(r)
    return wr


def _record(wr: Path, task_id: str, src: str, phase: str,
            tin: int, tout: int, artifacts: str = '',
            patch: str = '') -> subprocess.CompletedProcess:
    args = ['record_trace.py', '--work-root', str(wr),
            '--task-id', task_id, '--from', src,
            '--to', 'smart-textbook-team-team-lead',
            '--type', 'RESULT', '--outcome', 'OK',
            '--duration-ms', '1000',
            '--tokens-in', str(tin), '--tokens-out', str(tout),
            '--phase', phase, '--start', '2026-12-11T02:00:00+00:00']
    if artifacts:
        args += ['--artifacts', artifacts]
    if patch:
        args += ['--blackboard-patch', patch]
    return _cli(*args)


# ═══════════════════════════════════════════════════════════════════
# ① V13 负例基线：e2e-before ⇒ 报 tokens 差 56300 + gates 未推进
# ═══════════════════════════════════════════════════════════════════


class TestRealSampleMismatch:
    """V13：真实取证样本（e2e-before）必须报出不一致。"""

    def test_reconcile_reports_mismatch(self, tmp_path):
        wr = _copy_e2e_before(tmp_path)
        r = _cli('blackboard_reconcile.py', '--work-root', str(wr),
                 '--chapter', 'ch08')
        out = _out(r)
        assert r.returncode == 1, out
        assert 'MISMATCH' in out or '不一致' in out, out

    def test_reports_tokens_delta_56300(self, tmp_path):
        """方案原文：「应报出 tokens 差 56300」。"""
        wr = _copy_e2e_before(tmp_path)
        res = br.reconcile(wr, chapter='ch08')
        tok = [m for m in res['mismatches'] if m['aspect'] == 'tokens']
        assert tok, res['mismatches']
        assert tok[0]['expected'] == 64300, tok[0]
        assert tok[0]['actual'] == 8000, tok[0]
        assert tok[0]['delta'] == -56300, tok[0]

    def test_reports_gates_not_advanced(self, tmp_path):
        """方案原文：「gates 未推进」。"""
        wr = _copy_e2e_before(tmp_path)
        res = br.reconcile(wr, chapter='ch08')
        gates = [m for m in res['mismatches'] if m['aspect'] == 'gates']
        assert gates, res['mismatches']
        assert any('pending' in str(m.get('actual', '')) for m in gates), gates

    def test_reports_phase_mismatch(self, tmp_path):
        wr = _copy_e2e_before(tmp_path)
        res = br.reconcile(wr, chapter='ch08')
        ph = [m for m in res['mismatches'] if m['aspect'] == 'phase']
        assert ph, res['mismatches']


# ═══════════════════════════════════════════════════════════════════
# ② 正向：最小闭环 ⇒ reconcile PASS
# ═══════════════════════════════════════════════════════════════════


class TestMinimalLoopPasses:
    """方案原文：「新跑一个 SPECIFY → PRODUCE 的最小闭环 ⇒ reconcile 应 PASS」。"""

    def test_specify_loop_passes(self, tmp_path):
        wr = _init(tmp_path)
        r = _record(wr, 'ch08-SPECIFY', 'didactic-architect', 'SPECIFY',
                    4200, 3800,
                    artifacts='章节/ch08/chapter_design.md',
                    patch='budget.tokens_used=8000,budget.turns_used=1,'
                          'artifacts.design=章节/ch08/chapter_design.md,'
                          'gates.gate1=pass')
        assert r.returncode == 0, _out(r)
        # 门禁裁决持久化证据
        (wr / '运行态' / 'gate-verdicts.jsonl').write_text(
            '{"gate":"gate1","verdict":"pass"}\n', encoding='utf-8')
        res = br.reconcile(wr, chapter='ch08')
        assert res['ok'], res['mismatches']
        assert res['verdict'] == 'PASS', res

    def test_cli_reconcile_exit_zero(self, tmp_path):
        wr = _init(tmp_path)
        _record(wr, 'ch08-SPECIFY', 'didactic-architect', 'SPECIFY',
                4200, 3800, artifacts='章节/ch08/chapter_design.md',
                patch='budget.tokens_used=8000,gates.gate1=pass')
        (wr / '运行态' / 'gate-verdicts.jsonl').write_text(
            '{"gate":"gate1","verdict":"pass"}\n', encoding='utf-8')
        r = _cli('blackboard_reconcile.py', '--work-root', str(wr),
                 '--chapter', 'ch08')
        assert r.returncode == 0, _out(r)
        assert '一致' in _out(r), _out(r)

    def test_produce_phase_loop_passes(self, tmp_path):
        """SPECIFY → PRODUCE 两轮最小闭环。"""
        wr = _init(tmp_path)
        _record(wr, 'ch08-SPECIFY', 'didactic-architect', 'SPECIFY',
                4200, 3800, artifacts='章节/ch08/chapter_design.md',
                patch='budget.tokens_used=8000,budget.turns_used=1,'
                      'artifacts.design=章节/ch08/chapter_design.md,'
                      'gates.gate1=pass')
        _record(wr, 'ch08-PRODUCE-R1', 'subject-writer', 'PRODUCE',
                21000, 4500, artifacts='章节/ch08/draft.md',
                patch='budget.tokens_used=33500,budget.turns_used=2,'
                      'artifacts.draft=章节/ch08/draft.md,gates.gate2=pass')
        (wr / '运行态' / 'gate-verdicts.jsonl').write_text(
            '{"gate":"gate1","verdict":"pass"}\n'
            '{"gate":"gate2","verdict":"pass"}\n', encoding='utf-8')
        res = br.reconcile(wr, chapter='ch08')
        assert res['ok'], res['mismatches']


# ═══════════════════════════════════════════════════════════════════
# ③ 负例：改黑板 tokens ⇒ 必须 FAIL
# ═══════════════════════════════════════════════════════════════════


class TestNegativeTokenTamper:
    """方案原文：「负例：改黑板 tokens ⇒ 必须 FAIL」。"""

    def test_tampered_tokens_fails(self, tmp_path):
        wr = _init(tmp_path)
        _record(wr, 'ch08-SPECIFY', 'didactic-architect', 'SPECIFY',
                4200, 3800, artifacts='章节/ch08/chapter_design.md',
                patch='budget.tokens_used=8000,gates.gate1=pass')
        (wr / '运行态' / 'gate-verdicts.jsonl').write_text(
            '{"gate":"gate1","verdict":"pass"}\n', encoding='utf-8')
        # 篡改黑板 tokens
        data = bb.load_blackboard(wr)
        data['budget']['tokens_used'] = 999999
        bb.save_blackboard(wr, data)
        res = br.reconcile(wr, chapter='ch08')
        assert not res['ok'], res
        tok = [m for m in res['mismatches'] if m['aspect'] == 'tokens']
        assert tok, res['mismatches']

    def test_tampered_gates_fails(self, tmp_path):
        wr = _init(tmp_path)
        _record(wr, 'ch08-SPECIFY', 'didactic-architect', 'SPECIFY',
                4200, 3800, artifacts='章节/ch08/chapter_design.md',
                patch='budget.tokens_used=8000,gates.gate1=pass')
        (wr / '运行态' / 'gate-verdicts.jsonl').write_text(
            '{"gate":"gate1","verdict":"pass"}\n', encoding='utf-8')
        data = bb.load_blackboard(wr)
        data['gates']['gate1'] = 'fail'
        bb.save_blackboard(wr, data)
        res = br.reconcile(wr, chapter='ch08')
        assert not res['ok'], res

    def test_tampered_phase_fails(self, tmp_path):
        wr = _init(tmp_path)
        _record(wr, 'ch08-SPECIFY', 'didactic-architect', 'SPECIFY',
                4200, 3800, artifacts='章节/ch08/chapter_design.md',
                patch='budget.tokens_used=8000,gates.gate1=pass')
        (wr / '运行态' / 'gate-verdicts.jsonl').write_text(
            '{"gate":"gate1","verdict":"pass"}\n', encoding='utf-8')
        data = bb.load_blackboard(wr)
        data['phase'] = 'LEARN'
        bb.save_blackboard(wr, data)
        res = br.reconcile(wr, chapter='ch08')
        assert not res['ok'], res

    def test_wrong_chapter_fails(self, tmp_path):
        wr = _init(tmp_path)
        _record(wr, 'ch08-SPECIFY', 'didactic-architect', 'SPECIFY',
                4200, 3800, artifacts='章节/ch08/chapter_design.md',
                patch='budget.tokens_used=8000,gates.gate1=pass')
        (wr / '运行态' / 'gate-verdicts.jsonl').write_text(
            '{"gate":"gate1","verdict":"pass"}\n', encoding='utf-8')
        res = br.reconcile(wr, chapter='ch99')
        assert not res['ok'], res


# ═══════════════════════════════════════════════════════════════════
# ④ diff 落盘 + 键名固定
# ═══════════════════════════════════════════════════════════════════


class TestDiffLedger:
    """diff 落盘与 artifacts 键名固定。"""

    def test_patch_writes_diff_record(self, tmp_path):
        wr = _init(tmp_path)
        _record(wr, 'ch08-SPECIFY', 'didactic-architect', 'SPECIFY',
                4200, 3800, artifacts='章节/ch08/chapter_design.md',
                patch='budget.tokens_used=8000')
        diffs = bb.load_diffs(wr)
        assert len(diffs) == 1, diffs
        d = diffs[0]
        assert set(d) >= {'ts', 'actor', 'key', 'old', 'new', 'task_id'}, d
        assert d['key'] == 'budget.tokens_used', d
        assert d['old'] == 0 and d['new'] == 8000, d
        assert d['actor'] == 'didactic-architect', d
        assert d['task_id'] == 'ch08-SPECIFY', d

    def test_diff_accumulates(self, tmp_path):
        wr = _init(tmp_path)
        _record(wr, 'ch08-SPECIFY', 'didactic-architect', 'SPECIFY',
                4200, 3800, patch='budget.tokens_used=8000')
        _record(wr, 'ch08-PRODUCE-R1', 'subject-writer', 'PRODUCE',
                21000, 4500, patch='budget.tokens_used=33500')
        diffs = bb.load_diffs(wr)
        assert len(diffs) == 2, diffs
        assert [d['key'] for d in diffs] == ['budget.tokens_used'] * 2

    def test_artifact_keys_are_fixed(self, tmp_path):
        """artifacts 键名固定（版本进值不进键）。"""
        wr = _init(tmp_path)
        data = bb.load_blackboard(wr)
        assert set(data['artifacts']) <= set(bb.ARTIFACT_KEYS), data['artifacts']
        assert 'draft' in data['artifacts'], data['artifacts']

    def test_normalize_artifact_keys_moves_version_into_value(self):
        """旧黑板的 `draft_r1` 键名 ⇒ 归一为 `draft`，版本进值。"""
        data = {'artifacts': {'draft_r1': '章节/ch08/draft_R1.md'}}
        out, changes = bb.normalize_artifact_keys(data)
        assert 'draft' in out['artifacts'], out
        assert out['artifacts']['draft'] == '章节/ch08/draft_R1.md', out
        assert 'draft_r1' not in out['artifacts'], out
        assert changes, changes

    def test_normalize_artifact_keys_merges_duplicates(self):
        data = {'artifacts': {'draft_r1': 'a.md', 'draft_r2': 'b.md'}}
        out, changes = bb.normalize_artifact_keys(data)
        assert out['artifacts']['draft'] == ['a.md', 'b.md'], out

    def test_normalize_keeps_unmappable_in_extra(self):
        data = {'artifacts': {'weird_key': 'x.md'}}
        out, changes = bb.normalize_artifact_keys(data)
        assert 'weird_key' not in out['artifacts'], out
        assert out['artifacts_extra']['weird_key'] == 'x.md', out

    def test_reconcile_flags_unfixed_artifact_keys(self, tmp_path):
        wr = _init(tmp_path)
        _record(wr, 'ch08-SPECIFY', 'didactic-architect', 'SPECIFY',
                4200, 3800, artifacts='章节/ch08/chapter_design.md',
                patch='budget.tokens_used=8000,gates.gate1=pass')
        (wr / '运行态' / 'gate-verdicts.jsonl').write_text(
            '{"gate":"gate1","verdict":"pass"}\n', encoding='utf-8')
        data = bb.load_blackboard(wr)
        data['artifacts']['draft_r1'] = '章节/ch08/draft_R1.md'
        bb.save_blackboard(wr, data)
        res = br.reconcile(wr, chapter='ch08')
        keys = [m for m in res['mismatches'] if m['aspect'] == 'artifacts_keys']
        assert keys, res['mismatches']


# ═══════════════════════════════════════════════════════════════════
# ⑤ init_chapter.py：初始化双工件
# ═══════════════════════════════════════════════════════════════════


class TestInitChapter:
    """初始化强制化：一条命令完成「双工件」。"""

    def test_creates_both_artifacts(self, tmp_path):
        wr = tmp_path / 'wr'
        wr.mkdir(parents=True)
        r = _cli('init_chapter.py', '--work-root', str(wr),
                 '--chapter', 'ch08', '--textbook', '禽病学', '--phase', 'SPECIFY')
        assert r.returncode == 0, _out(r)
        assert (wr / '运行态' / 'workflow-state.yaml').is_file()
        assert (wr / '运行态' / 'progress.md').is_file()

    def test_blackboard_has_fixed_skeleton(self, tmp_path):
        wr = tmp_path / 'wr'
        wr.mkdir(parents=True)
        _cli('init_chapter.py', '--work-root', str(wr), '--chapter', 'ch08')
        data = bb.load_blackboard(wr)
        assert data['chapter'] == 'ch08'
        assert data['phase'] == 'SPECIFY'
        assert set(data['artifacts']) <= set(bb.ARTIFACT_KEYS)
        assert data['budget']['tokens_used'] == 0
        assert data['gates']['gate1'] == 'pending'

    def test_does_not_overwrite_without_force(self, tmp_path):
        wr = tmp_path / 'wr'
        wr.mkdir(parents=True)
        _cli('init_chapter.py', '--work-root', str(wr), '--chapter', 'ch08')
        data = bb.load_blackboard(wr)
        data['phase'] = 'VERIFY-R1'
        bb.save_blackboard(wr, data)
        _cli('init_chapter.py', '--work-root', str(wr), '--chapter', 'ch08')
        assert bb.load_blackboard(wr)['phase'] == 'VERIFY-R1', '不应被覆盖'

    def test_force_overwrites(self, tmp_path):
        wr = tmp_path / 'wr'
        wr.mkdir(parents=True)
        _cli('init_chapter.py', '--work-root', str(wr), '--chapter', 'ch08')
        data = bb.load_blackboard(wr)
        data['phase'] = 'VERIFY-R1'
        bb.save_blackboard(wr, data)
        _cli('init_chapter.py', '--work-root', str(wr), '--chapter', 'ch08',
             '--force')
        assert bb.load_blackboard(wr)['phase'] == 'SPECIFY'

    def test_dry_run_writes_nothing(self, tmp_path):
        wr = tmp_path / 'wr'
        wr.mkdir(parents=True)
        r = _cli('init_chapter.py', '--work-root', str(wr), '--chapter', 'ch08',
                 '--dry-run')
        assert r.returncode == 0, _out(r)
        assert not (wr / '运行态' / 'workflow-state.yaml').exists()

    def test_progress_has_phase_row(self, tmp_path):
        wr = tmp_path / 'wr'
        wr.mkdir(parents=True)
        _cli('init_chapter.py', '--work-root', str(wr), '--chapter', 'ch08',
             '--phase', 'SPECIFY')
        txt = (wr / '运行态' / 'progress.md').read_text(encoding='utf-8')
        assert 'SPECIFY' in txt, txt
        assert 'init_chapter.py' in txt, txt


# ═══════════════════════════════════════════════════════════════════
# ⑥ patch 失败必须显式报错（不静默）
# ═══════════════════════════════════════════════════════════════════


class TestPatchFailClosed:
    """黑板 patch 失败 ⇒ 显式报错、非 0 退出（黑板是断点续跑唯一依据）。"""

    def test_patch_on_missing_blackboard_fails_loudly(self, tmp_path):
        wr = tmp_path / 'nobb'
        wr.mkdir(parents=True)
        r = _record(wr, 'ch08-SPECIFY', 'didactic-architect', 'SPECIFY',
                    4200, 3800, patch='budget.tokens_used=8000')
        assert r.returncode != 0, _out(r)
        assert '黑板 patch 失败' in _out(r), _out(r)

    def test_malformed_patch_fails(self, tmp_path):
        wr = _init(tmp_path)
        r = _record(wr, 'ch08-SPECIFY', 'didactic-architect', 'SPECIFY',
                    4200, 3800, patch='no_equals_sign')
        assert r.returncode != 0, _out(r)
        assert '黑板 patch 失败' in _out(r), _out(r)
