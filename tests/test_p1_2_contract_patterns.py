#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_p1_2_contract_patterns.py — P1-2：版本化产物契约

病灶（方案 P1-2「触发原因」）：
  `member-contracts.json` 的 subject-writer `must_produce = ["章节/{ch}/draft.md"]`，
  但 e2e-p1 真实产出是 `章节/ch08/draft_R2.md`（任务包明确要求此路径）
  ⇒ 契约核对���真实工作区判 **MISSING exit 2**（实测复现）。
  且 `chapter_design.md` 的 must_produce 同理。

修法（方案 P1-2「改动」）：
  ① 契约增 `must_produce_patterns`（版本化产物）；
     核对口径 = 稳定路径存在 OR 版本化路径存在 ⇒ 即算产物存在。
  ② 核对从「文件存在」升级为「文件存在 + trace.artifacts 声明 + 成员 from 匹配」。
  ③ 契约补 `team-lead` 的 must_produce（workflow-state.yaml + progress.md）。

验收重点：
  ① e2e-p1 副本跑 contract_check ⇒ PASS（当前 MISSING）；
  ② 负向：产物存在但 trace.artifacts 未声明 ⇒ 仍判疑似不 PASS；
  ③ 负向：from 不匹配（他人声明）⇒ 不算本成员交付；
  ④ `_files_under` 中间通配修复（`draft_R*.md` 旧实现恒返回空）；
  ⑤ team-lead 契约补齐（workflow-state.yaml + progress.md 齐备）。

运行：python3 -m pytest tests/test_p1_2_contract_patterns.py -q
"""
from __future__ import annotations

import json

import pytest
import shutil
import subprocess
import sys
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = PKG_ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import contract_check as cc  # noqa: E402

# ── 真实取证样本（e2e-p1）路径 ───────────────────────────────────────
# 该目录含：章节/ch08/{chapter_design.md, draft_R1.md, draft_R2.md, review/*}
# trace.jsonl 里 subject-writer 自报 artifacts = ["章节/ch08/draft_R2.md"]
E2E_P1 = (PKG_ROOT.parent / 'tb-writer' / '.omc' / 'e2e-p1')

CONTRACTS_PATH = PKG_ROOT / 'references' / 'member-contracts.json'


def _out(r) -> str:
    return (r.stdout or '') + (r.stderr or '')


def _cli(work_root: Path, member: str, chapter: str = 'ch08',
         extra: list[str] | None = None):
    cmd = [sys.executable, str(SCRIPTS / 'contract_check.py'),
           '--work-root', str(work_root), '--member', member,
           '--chapter', chapter]
    cmd += (extra or [])
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120)


def _copy_e2e_p1(tmp_path: Path, name: str = 'case') -> Path:
    """把真实取证样本拷到 tmp 下（只读原目录，绝不修改）。"""
    if not E2E_P1.is_dir():
        pytest.skip(f'真实取证样本缺失：{E2E_P1}')
    dst = tmp_path / name
    shutil.copytree(E2E_P1, dst)
    return dst


def _trace_records(work_root: Path) -> list[dict]:
    p = work_root / '运行态' / 'trace.jsonl'
    return [json.loads(l) for l in p.read_text(encoding='utf-8').splitlines()
            if l.strip()]


def _rewrite_trace(work_root: Path, records: list[dict]) -> None:
    p = work_root / '运行态' / 'trace.jsonl'
    p.write_text('\n'.join(json.dumps(d, ensure_ascii=False) for d in records) + '\n',
                 encoding='utf-8')


# ═══════════════════════════════════════════════════════════════════
# ① 契约文件层：must_produce_patterns 键 + team-lead 补齐
# ═══════════════════════════════════════════════════════════════════


class TestContractFile:
    """契约 JSON 层的 SSOT 断言。"""

    def test_version_is_1_2_or_above(self):
        d = json.loads(CONTRACTS_PATH.read_text(encoding='utf-8'))
        assert tuple(int(x) for x in d['version'].split('.')) >= (1, 2, 0), d['version']

    def test_every_member_has_must_produce_patterns_key(self):
        d = json.loads(CONTRACTS_PATH.read_text(encoding='utf-8'))
        for name, mc in d['members'].items():
            assert 'must_produce_patterns' in mc, f'{name} 缺 must_produce_patterns'

    def test_subject_writer_has_versioned_draft_pattern(self):
        d = json.loads(CONTRACTS_PATH.read_text(encoding='utf-8'))
        pats = d['members']['subject-writer']['must_produce_patterns']
        assert '章节/{ch}/draft_R*.md' in pats, pats

    def test_team_lead_must_produce_has_workflow_state_and_progress(self):
        """P1-2③：team-lead 的 must_produce 补齐 workflow-state.yaml + progress.md。"""
        d = json.loads(CONTRACTS_PATH.read_text(encoding='utf-8'))
        mp = d['members']['smart-textbook-team-team-lead']['must_produce']
        assert '运行态/workflow-state.yaml' in mp, mp
        assert '运行态/progress.md' in mp, mp

    def test_team_lead_must_not_write_excludes_its_own_must_produce(self):
        """补 must_produce 后不能与 must_not_write 自相矛盾。"""
        d = json.loads(CONTRACTS_PATH.read_text(encoding='utf-8'))
        tl = d['members']['smart-textbook-team-team-lead']
        for pat in tl['must_produce']:
            for banned in tl['must_not_write']:
                assert pat not in banned, f'{pat} 同时出现在 must_produce/must_not_write'


# ═══════════════════════════════════════════════════════════════════
# ② _files_under 中间通配修复（P1-2 的隐性前置）
# ═══════════════════════════════════════════════════════════════════


class TestFilesUnderWildcard:
    """`_files_under` 对「* 在路径中间」的模式必须能命中。

    旧实现 `pat.split('*')[0].rstrip('/')` 在 `章节/ch08/draft_R*.md` 上
    得到前缀 `章节/ch08/draft_R`（不存在的目录）⇒ 恒返回空列表。
    这会让 must_produce_patterns 静默失效（P1-2 修法的隐性前置）。
    """

    def test_middle_wildcard_matches(self, tmp_path):
        d = tmp_path / '章节' / 'ch08'
        d.mkdir(parents=True)
        (d / 'draft_R1.md').write_text('x', encoding='utf-8')
        (d / 'draft_R2.md').write_text('x', encoding='utf-8')
        hits = cc._files_under(tmp_path, '章节/ch08/draft_R*.md')
        assert '章节/ch08/draft_R1.md' in hits, hits
        assert '章节/ch08/draft_R2.md' in hits, hits

    def test_trailing_wildcard_still_works(self, tmp_path):
        d = tmp_path / '章节' / 'ch08'
        d.mkdir(parents=True)
        (d / 'draft.md').write_text('x', encoding='utf-8')
        hits = cc._files_under(tmp_path, '章节/ch08/*.md')
        assert '章节/ch08/draft.md' in hits, hits

    def test_non_wildcard_exact_path(self, tmp_path):
        d = tmp_path / '章节' / 'ch08'
        d.mkdir(parents=True)
        (d / 'draft.md').write_text('x', encoding='utf-8')
        assert cc._files_under(tmp_path, '章节/ch08/draft.md') == ['章节/ch08/draft.md']

    def test_no_match_returns_empty(self, tmp_path):
        (tmp_path / '章节').mkdir(parents=True)
        assert cc._files_under(tmp_path, '章节/ch08/draft_R*.md') == []


# ═══════════════════════════════════════════════════════════════════
# ③ 正向：e2e-p1 副本 ⇒ PASS（方案 V6 期望）
# ═══════════════════════════════════════════════════════════════════


class TestRealSamplePasses:
    """V6：真实工作区（e2e-p1）契约核对 ⇒ PASS。"""

    def test_subject_writer_passes_on_real_e2e_p1(self, tmp_path):
        wr = _copy_e2e_p1(tmp_path)
        r = _cli(wr, 'subject-writer')
        out = _out(r)
        assert 'PASS' in out, out
        assert r.returncode == 0, out

    def test_no_not_declared_missing_entry(self, tmp_path):
        """PASS 时不应残留 NOT_DECLARED_IN_TRACE 缺项。"""
        wr = _copy_e2e_p1(tmp_path)
        r = _cli(wr, 'subject-writer')
        out = _out(r)
        assert 'NOT_DECLARED_IN_TRACE' not in out.split('疑似（无写者证据')[0], out

    def test_matched_pattern_reported(self, tmp_path):
        """版本化产物命中须在输出中可见（审计可见，不静默）。"""
        wr = _copy_e2e_p1(tmp_path)
        r = _cli(wr, 'subject-writer')
        out = _out(r)
        assert 'draft_R*.md' in out, out


# ═══════════════════════════════════════════════════════════════════
# ④ 负向：产物存在但 trace.artifacts 未声明 ⇒ 不判 PASS
# ═══════════════════════════════════════════════════════════════════


class TestNegativeUndeclared:
    """方案 P1-2 验证方法②：产物存在但 trace.artifacts 未声明 ⇒ 仍判疑似不 PASS。"""

    def test_undeclared_artifacts_fails(self, tmp_path):
        wr = _copy_e2e_p1(tmp_path, 'undeclared')
        recs = _trace_records(wr)
        for d in recs:
            if d.get('from') == 'subject-writer':
                d['artifacts'] = []
        _rewrite_trace(wr, recs)
        r = _cli(wr, 'subject-writer')
        out = _out(r)
        assert 'PASS' not in out.split('**')[-1] or 'MISSING' in out, out
        assert r.returncode != 0, out
        assert 'NOT_DECLARED_IN_TRACE' in out, out

    def test_declared_by_other_member_does_not_count(self, tmp_path):
        """from 不匹配：产物由他人声明 ⇒ 不算本成员交付。"""
        wr = _copy_e2e_p1(tmp_path, 'othermember')
        recs = _trace_records(wr)
        for d in recs:
            if d.get('from') == 'subject-writer':
                d['from'] = 'quality-examiner'
        _rewrite_trace(wr, recs)
        r = _cli(wr, 'subject-writer')
        out = _out(r)
        assert r.returncode != 0, out
        assert 'NOT_DECLARED_IN_TRACE' in out, out

    def test_empty_artifacts_array_is_not_declared(self, tmp_path):
        """artifacts 为空数组（真实样本 7/15 的形态）⇒ 不算声明。"""
        wr = _copy_e2e_p1(tmp_path, 'emptyart')
        recs = _trace_records(wr)
        for d in recs:
            if d.get('from') == 'subject-writer':
                d['artifacts'] = []
        _rewrite_trace(wr, recs)
        r = _cli(wr, 'subject-writer')
        assert r.returncode != 0, _out(r)

    def test_non_pathlike_artifact_does_not_count(self, tmp_path):
        """artifacts 里的中文描述（「情境策略」）不是路径 ⇒ 不算声明。"""
        wr = _copy_e2e_p1(tmp_path, 'nonpath')
        recs = _trace_records(wr)
        for d in recs:
            if d.get('from') == 'subject-writer':
                d['artifacts'] = ['情境策略', '项目地图']
        _rewrite_trace(wr, recs)
        r = _cli(wr, 'subject-writer')
        assert r.returncode != 0, _out(r)


# ═══════════════════════════════════════════════════════════════════
# ⑤ 团队契约：team-lead 双工件
# ═══════════════════════════════════════════════════════════════════


class TestTeamLeadContract:
    """team-lead 的 must_produce 双工件（黑板 SSOT + 检查点协议）。"""

    def test_team_lead_passes_when_both_present(self, tmp_path):
        wr = tmp_path / 'tl'
        (wr / '运行态').mkdir(parents=True)
        (wr / '运行态' / 'workflow-state.yaml').write_text('x: 1\n', encoding='utf-8')
        (wr / '运行态' / 'progress.md').write_text('# 进度\n', encoding='utf-8')
        recs = [{
            'from': 'smart-textbook-team-team-lead',
            'to': 'x', 'type': 'RESULT', 'outcome': 'OK',
            'artifacts': ['运行态/workflow-state.yaml', '运行态/progress.md'],
        }]
        _rewrite_trace(wr, recs)
        r = _cli(wr, 'smart-textbook-team-team-lead')
        out = _out(r)
        assert 'PASS' in out, out
        assert r.returncode == 0, out

    def test_team_lead_partial_when_one_missing(self, tmp_path):
        wr = tmp_path / 'tl2'
        (wr / '运行态').mkdir(parents=True)
        (wr / '运行态' / 'progress.md').write_text('# 进度\n', encoding='utf-8')
        recs = [{
            'from': 'smart-textbook-team-team-lead',
            'to': 'x', 'type': 'RESULT', 'outcome': 'OK',
            'artifacts': ['运行态/progress.md'],
        }]
        _rewrite_trace(wr, recs)
        r = _cli(wr, 'smart-textbook-team-team-lead')
        out = _out(r)
        assert r.returncode != 0, out
        assert 'workflow-state.yaml' in out, out
