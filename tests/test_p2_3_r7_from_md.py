#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_p2_3_r7_from_md.py — ★P2-3 引用核验的双轨统一（r3 md ⇄ r7 json）

覆盖方案 P2-3：
  改动① verify_citations_r7.py 支持消费 md 形态（解析表格）
  改动② 提供 `from-md` 子命令
  改动③ 两者产**同一份 SSOT JSON**（r7_result.json）
  验证方法：对 e2e-p1 副本跑 r7 ⇒ 引用核验通过率从 N/A 变为 7/7 = 1.00
  回采字段：{总数, 支持, 不支持, 主题错配, 来源}

产物契约（不可回退）：
  · `r7_result.json` 必须是 **list**（与联网模式逐条同构）
    ⇒ `compute_metrics.py`（读 verdict）与 `build_manuscript.py`
       （读 pmid/title/journal）零改动即可消费；
  · 聚合统计落 sidecar `r7_summary.json`（不回填进 list）。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parents[1]
R7 = PKG_ROOT / 'scripts' / 'verify_citations_r7.py'

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2

R3_MD = """# r3_verification_log · ch08-VERIFY-R2

> 7 条 PMID ≤15，未触发分批制。

| 位置 | 标识符 | 结果 | 动作 |
|------|--------|------|------|
| §1 行41 | PMID:33066232 | 核验通过（Pathogens 2020, 10.3390/pathogens9100837） | 无 |
| §1 行41 | PMID:37124632 | 核验通过（J Poult Sci 2023, 10.2141/jpsa.2023010） | 无 |
| §2 行55 | PMID:36126448 | 核验通过（Poult Sci 2022, 10.1016/j.psj.2022.102138） | 无 |
| §2 行55 | PMID:29911151 | 核验通过（Virusdisease 2018, 10.1007/s13337-018-0445-5） | 无 |

统计：核验 4 / 通过 4 / 失败 0 / 待核实 0
"""


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(R7), *args],
                          capture_output=True, text=True, timeout=120)


def _work_root(tmp_path: Path, md: str = R3_MD) -> Path:
    review = tmp_path / '章节' / 'ch08' / 'review'
    review.mkdir(parents=True, exist_ok=True)
    (review / 'r3_verification_log.md').write_text(md, encoding='utf-8')
    return tmp_path


class TestFromMdBasics:
    """from-md 基本行为。"""

    def test_parses_all_rows(self, tmp_path):
        wr = _work_root(tmp_path)
        r = _run('from-md', '--work-root', str(wr), '--chapter', 'ch08')
        assert r.returncode == EXIT_OK, r.stdout + r.stderr
        data = json.loads(
            (wr / '章节' / 'ch08' / 'review' / 'r7_result.json')
            .read_text(encoding='utf-8'))
        assert len(data) == 4, data
        assert {d['pmid'] for d in data} == {
            '33066232', '37124632', '36126448', '29911151'}

    def test_result_is_list_contract(self, tmp_path):
        """★产物契约：r7_result.json 必须是 list（下游 compute_metrics 依赖）。"""
        wr = _work_root(tmp_path)
        _run('from-md', '--work-root', str(wr), '--chapter', 'ch08')
        data = json.loads(
            (wr / '章节' / 'ch08' / 'review' / 'r7_result.json')
            .read_text(encoding='utf-8'))
        assert isinstance(data, list), type(data)
        for row in data:
            assert isinstance(row, dict)
            assert 'pmid' in row and 'verdict' in row

    def test_verdicts_are_support(self, tmp_path):
        wr = _work_root(tmp_path)
        _run('from-md', '--work-root', str(wr), '--chapter', 'ch08')
        data = json.loads(
            (wr / '章节' / 'ch08' / 'review' / 'r7_result.json')
            .read_text(encoding='utf-8'))
        assert {d['verdict'] for d in data} == {'支持'}

    def test_summary_sidecar_has_backfill_fields(self, tmp_path):
        """★回采字段：{总数, 支持, 不支持, 主题错配, 来源}。"""
        wr = _work_root(tmp_path)
        _run('from-md', '--work-root', str(wr), '--chapter', 'ch08')
        s = json.loads(
            (wr / '章节' / 'ch08' / 'review' / 'r7_summary.json')
            .read_text(encoding='utf-8'))
        for k in ('总数', '支持', '不支持', '主题错配', '来源'):
            assert k in s, s
        assert s['总数'] == 4
        assert s['支持'] == 4
        assert s['通过率'] == 1.0

    def test_summary_does_not_break_list_contract(self, tmp_path):
        """聚合统计走 sidecar，**不得**污染 r7_result.json 的 list 形态。"""
        wr = _work_root(tmp_path)
        _run('from-md', '--work-root', str(wr), '--chapter', 'ch08')
        data = json.loads(
            (wr / '章节' / 'ch08' / 'review' / 'r7_result.json')
            .read_text(encoding='utf-8'))
        assert isinstance(data, list)
        assert not any('总数' in d for d in data)


class TestVerdictClassification:
    """判定口径：失败 / 部分 / 通过 / 主题错配。"""

    def _one(self, tmp_path, result_cell: str) -> dict:
        md = (f'| 位置 | 标识符 | 结果 | 动作 |\n'
              f'|------|--------|------|------|\n'
              f'| §1 行41 | PMID:33066232 | {result_cell} | 无 |\n')
        wr = _work_root(tmp_path, md)
        r = _run('from-md', '--work-root', str(wr), '--chapter', 'ch08')
        assert r.returncode == EXIT_OK, r.stdout + r.stderr
        return json.loads(
            (wr / '章节' / 'ch08' / 'review' / 'r7_result.json')
            .read_text(encoding='utf-8'))[0]

    def test_fail_verdict(self, tmp_path):
        rec = self._one(tmp_path, '核验失败（PMID 查无此文）')
        assert rec['verdict'].startswith('不支持'), rec

    def test_theme_mismatch_verdict(self, tmp_path):
        rec = self._one(tmp_path, '不支持（主题错配）')
        assert rec['verdict'] == '不支持（主题错配）', rec
        assert rec['theme_mismatch'] is True

    def test_no_theme_mismatch_not_flagged(self, tmp_path):
        """「无主题错配」不得被当成主题错配（否定式误判回归）。"""
        rec = self._one(tmp_path, '核验通过（无主题错配）')
        assert rec['verdict'] == '支持', rec
        assert rec['theme_mismatch'] is False

    def test_partial_verdict(self, tmp_path):
        rec = self._one(tmp_path, '部分支持（数值未在摘要出现）')
        assert rec['verdict'].startswith('部分支持'), rec

    def test_meta_extracted(self, tmp_path):
        rec = self._one(tmp_path, '核验通过（Pathogens 2020, 10.3390/pathogens9100837）')
        assert rec['journal'] == 'Pathogens', rec
        assert rec['year'] == '2020', rec
        assert rec['doi'] == '10.3390/pathogens9100837', rec


class TestTableIsolation:
    """表格隔离：非核验结论表不得被误当核验记录。"""

    def test_provenance_table_not_counted(self, tmp_path):
        """round*_report.md 的「PMID | 检索产物位置 | 一致性」表无结论列 ⇒ 不计。"""
        md = ("| PMID | 检索产物位置 | 一致性 |\n"
              "|------|-------------|--------|\n"
              "| 33066232 | 缺口1 第1条 | √ |\n"
              "| 37124632 | 缺口1 第2条 | √ |\n")
        wr = _work_root(tmp_path, md)
        r = _run('from-md', '--work-root', str(wr), '--chapter', 'ch08')
        assert r.returncode == EXIT_FAIL, (
            '无核验结论却判通过——这是最危险的假绿\n' + r.stdout + r.stderr)
        assert '未解析出任何核验结论' in r.stderr

    def test_no_md_is_not_success(self, tmp_path):
        """缺 md ⇒ exit 2（输入缺失），不得当「无引用即通过」。"""
        (tmp_path / '章节' / 'ch08' / 'review').mkdir(parents=True)
        r = _run('from-md', '--work-root', str(tmp_path), '--chapter', 'ch08')
        assert r.returncode == EXIT_USAGE, r.stdout + r.stderr

    def test_stats_cross_check_warns_on_mismatch(self, tmp_path):
        """解析条数与 md 自报统计不一致 ⇒ 显式 WARN（不静默）。"""
        md = R3_MD.replace('统计：核验 4 / 通过 4 / 失败 0 / 待核实 0',
                           '统计：核验 9 / 通过 9 / 失败 0 / 待核实 0')
        wr = _work_root(tmp_path, md)
        r = _run('from-md', '--work-root', str(wr), '--chapter', 'ch08')
        assert r.returncode == EXIT_OK, r.stdout + r.stderr
        assert '不一致' in r.stderr, r.stderr


class TestFallbackSource:
    """md 源定位：显式 > r3_verification_log.md > 最新 round*_report.md。"""

    def test_fallback_to_round_report(self, tmp_path):
        review = tmp_path / '章节' / 'ch08' / 'review'
        review.mkdir(parents=True)
        (review / 'round1_report.md').write_text(
            '| # | 标识符 | 结论 |\n|---|--------|------|\n'
            '| 1 | PMID:11111111 | **PASS** |\n', encoding='utf-8')
        (review / 'round2_report.md').write_text(
            '| # | 标识符 | 结论 |\n|---|--------|------|\n'
            '| 1 | PMID:22222222 | **PASS** |\n', encoding='utf-8')
        r = _run('from-md', '--work-root', str(tmp_path), '--chapter', 'ch08')
        assert r.returncode == EXIT_OK, r.stdout + r.stderr
        data = json.loads(
            (review / 'r7_result.json').read_text(encoding='utf-8'))
        assert data[0]['pmid'] == '22222222', data

    def test_explicit_md_overrides(self, tmp_path):
        review = tmp_path / '章节' / 'ch08' / 'review'
        review.mkdir(parents=True)
        (review / 'r3_verification_log.md').write_text(R3_MD, encoding='utf-8')
        other = tmp_path / 'other.md'
        other.write_text(
            '| 位置 | 标识符 | 结果 |\n|------|--------|------|\n'
            '| §9 行99 | PMID:99999999 | 核验通过（X 2020, 10.1/x） |\n',
            encoding='utf-8')
        r = _run('from-md', '--work-root', str(tmp_path), '--chapter', 'ch08',
                 '--md', str(other))
        assert r.returncode == EXIT_OK, r.stdout + r.stderr
        data = json.loads(
            (review / 'r7_result.json').read_text(encoding='utf-8'))
        assert data[0]['pmid'] == '99999999', data


class TestDownstreamCompatibility:
    """★改动③：同一份 SSOT JSON ⇒ 下游零改动即可消费。"""

    def test_compute_metrics_consumes_from_md(self, tmp_path):
        """compute_metrics 读到 1.00 的引用核验通过率（不再是 N/A）。"""
        cm = PKG_ROOT / 'scripts' / 'compute_metrics.py'
        review = tmp_path / '章节' / 'ch08' / 'review'
        review.mkdir(parents=True)
        (review / 'r3_verification_log.md').write_text(R3_MD, encoding='utf-8')
        (tmp_path / '章节' / 'ch08' / 'draft_R2.md').write_text(
            '# 第八章 新城疫\n\n## §1 认识病原\n\n'
            '新城疫病毒属副黏病毒科[实：PMID:33066232 等]。\n',
            encoding='utf-8')
        assert _run('from-md', '--work-root', str(tmp_path),
                    '--chapter', 'ch08').returncode == EXIT_OK
        r = subprocess.run(
            [sys.executable, str(cm), '--work-root', str(tmp_path)],
            capture_output=True, text=True, timeout=180)
        # 注：exit code 可能是 1（结构/标签门槛项 FAIL，属设计行为），
        #     此处断言的是**引用核验这一维度**的值。
        assert '引用核验通过' in r.stdout
        assert '1.000' in r.stdout, r.stdout
        assert 'N/A(无审查报告)' not in r.stdout, r.stdout

    def test_compute_metrics_finds_versioned_draft(self, tmp_path):
        """★连带修复：仅有 draft_R2.md（无 draft.md）时也能算。"""
        cm = PKG_ROOT / 'scripts' / 'compute_metrics.py'
        review = tmp_path / '章节' / 'ch08' / 'review'
        review.mkdir(parents=True)
        (review / 'r3_verification_log.md').write_text(R3_MD, encoding='utf-8')
        (tmp_path / '章节' / 'ch08' / 'draft_R1.md').write_text(
            '# 旧稿\n', encoding='utf-8')
        (tmp_path / '章节' / 'ch08' / 'draft_R2.md').write_text(
            '# 第八章 新城疫\n\n## §1 认识病原\n\n'
            '新城疫病毒属副黏病毒科[实：PMID:33066232 等]。\n',
            encoding='utf-8')
        _run('from-md', '--work-root', str(tmp_path), '--chapter', 'ch08')
        r = subprocess.run(
            [sys.executable, str(cm), '--work-root', str(tmp_path)],
            capture_output=True, text=True, timeout=180)
        assert 'draft_R2.md' in r.stdout, r.stdout


class TestExistingModesUnaffected:
    """既有调用形态不受影响。"""

    def test_self_test_still_works(self):
        r = _run('--self-test')
        assert r.returncode == EXIT_OK, r.stdout + r.stderr

    def test_missing_work_root_is_usage_error(self):
        r = _run('--chapter', 'ch01')
        assert r.returncode == 2, r.stdout + r.stderr

    def test_from_md_is_real_subcommand(self):
        """from-md 必须是独立子命令（不是被 --work-root 吞掉的参数）。"""
        r = _run('from-md', '--help')
        assert r.returncode == EXIT_OK, r.stdout + r.stderr
        assert 'from-md' in r.stdout or 'md 核验日志' in r.stdout


class TestNegativeControl:
    """负控制（PK-TEST-01）：摘掉实现 ⇒ 用例必须红。"""

    def test_negative_control_verdict_classifier(self, tmp_path):
        """把「失败 ⇒ 不支持」整块换成「失败 ⇒ 支持」⇒ 失败行被误判为通过。

        断言「verdict == 支持」成立即证明原实现确实判「不支持」——
        断言咬到的是**行为**，不是退出码。
        """
        src = R7.read_text(encoding='utf-8')
        old = ("        if any(k in text for k in _KW_FAIL):\n"
               "            v = (\"不支持（主题错配）\" if theme_mismatch\n"
               "                 else \"不支持（核验未通过）\")\n"
               "            return v, theme_mismatch")
        assert src.count(old) == 1, src.count(old)
        broken = src.replace(old, (
            "        if any(k in text for k in _KW_FAIL):\n"
            "            return \"支持\", theme_mismatch"))
        compile(broken, 'broken.py', 'exec')
        # ⚠ 副本必须落在包内 scripts/：R7 的 `_PKG_ROOT` 由 __file__ 推导，
        #   判据数据文件（references/profiles/r7-entities-*.json）挂在包根下
        #   ⇒ 副本放 /tmp 会因数据文件缺失而 ImportError（测的就不是行为了）。
        scripts_dir = PKG_ROOT / 'scripts'
        broken_path = scripts_dir / '_tmp_broken_r7_negctl.py'
        try:
            broken_path.write_text(broken, encoding='utf-8')
            md = ('| 位置 | 标识符 | 结果 |\n|------|--------|------|\n'
                  '| §1 行41 | PMID:33066232 | 核验失败（查无此文） |\n')
            wr = tmp_path / 'wr'
            (wr / '章节' / 'ch08' / 'review').mkdir(parents=True)
            (wr / '章节' / 'ch08' / 'review'
             / 'r3_verification_log.md').write_text(md, encoding='utf-8')
            r = subprocess.run(
                [sys.executable, str(broken_path), 'from-md',
                 '--work-root', str(wr), '--chapter', 'ch08'],
                capture_output=True, text=True, timeout=120)
            data = json.loads(
                (wr / '章节' / 'ch08' / 'review' / 'r7_result.json')
                .read_text(encoding='utf-8'))
            assert data[0]['verdict'] == '支持', (
                '负控制失效：摘掉失败判定后仍判「核验失败」⇒ 断言没咬到行为\n'
                + r.stdout + r.stderr)
        finally:
            broken_path.unlink(missing_ok=True)
