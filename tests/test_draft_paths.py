#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""版本化稿名解析 SSOT 回归（★批次五，2026-11-11）。

背景：最终验收 V3/V4 实测发现 `verify_citations_r7.py` / `build_manuscript.py` /
`assemble_sections.py` 三处各自硬编码 `章节/{ch}/draft.md`，而协议规定
PRODUCE-R2 的真实产物名是 `draft_R2.md` ⇒ 三处对「真实产出是哪一稿」给出
不同答案，V3/V4 在真实工作区直接 exit 2「draft 不存在」。

本文件锁定 SSOT 行为 + 三个消费方**都必须**走 SSOT（防止漂移回潮）。

★负控制纪律（PK-TEST-01）：负向用例必须断言命中具体项，不能只看状态。
"""
import importlib.util
import sys
from pathlib import Path

import pytest

PKG_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = PKG_ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import _draft_paths as dp  # noqa: E402


def _mk(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('# x\n', encoding='utf-8')
    return path


class TestResolveDraft:
    """resolve_draft 的四种情形。"""

    def test_stable_draft_wins(self, tmp_path):
        _mk(tmp_path / 'draft.md')
        _mk(tmp_path / 'draft_R2.md')
        got = dp.resolve_draft(tmp_path)
        assert got is not None and got.name == 'draft.md', \
            f'稳定稿应优先：{got}'

    def test_versioned_draft_used_when_no_stable(self, tmp_path):
        _mk(tmp_path / 'draft_R1.md')
        _mk(tmp_path / 'draft_R2.md')
        got = dp.resolve_draft(tmp_path)
        assert got is not None and got.name == 'draft_R2.md', \
            f'应取版本号最大者：{got}'

    def test_version10_beats_version2(self, tmp_path):
        _mk(tmp_path / 'draft_R2.md')
        _mk(tmp_path / 'draft_R10.md')
        got = dp.resolve_draft(tmp_path)
        assert got is not None and got.name == 'draft_R10.md', \
            f'R10 应大于 R2（数值比较非字典序）：{got}'

    def test_none_when_no_draft(self, tmp_path):
        assert dp.resolve_draft(tmp_path) is None

    def test_none_when_dir_missing(self, tmp_path):
        assert dp.resolve_draft(tmp_path / 'nope') is None

    def test_none_when_none_given(self):
        assert dp.resolve_draft(None) is None


class TestVersionKey:
    def test_version_key_numeric_ordering(self):
        assert dp.draft_version_key('draft_R10.md') > dp.draft_version_key('draft_R2.md')
        assert dp.draft_version_key('draft.md') == (0,)

    def test_candidates_describe(self, tmp_path):
        _mk(tmp_path / 'draft.md')
        _mk(tmp_path / 'draft_R1.md')
        got = dp.describe_draft_candidates(tmp_path)
        assert 'draft.md' in got and 'draft_R1.md' in got, got


class TestConsumersUseSSOT:
    """所有消费方都不得回潮到硬编码 draft.md。"""

    CONSUMERS = [
        'scripts/verify_citations_r7.py',
        'scripts/build_manuscript.py',
        'scripts/assemble_sections.py',
        # ★审计补录（2026-12-11）：批次五收口时漏掉的第四个旁路执行体——
        # 本文件此前自持一份 `_draft_version_key` + glob + sorted，
        # 与 SSOT 逐字相同 ⇒ 改 SSOT 时本处不跟着改（漂移源）。
        'scripts/compute_metrics.py',
    ]

    @pytest.mark.parametrize('rel', CONSUMERS)
    def test_consumer_imports_ssot(self, rel):
        src = (PKG_ROOT / rel).read_text(encoding='utf-8')
        assert '_draft_paths' in src, f'{rel} 未引用版本化稿名 SSOT'

    @pytest.mark.parametrize('rel', CONSUMERS)
    def test_consumer_has_no_hardcoded_draft_assignment(self, rel):
        src = (PKG_ROOT / rel).read_text(encoding='utf-8')
        for bad in ('draft = ch_dir / "draft.md"', "draft = ch_dir / 'draft.md'"):
            assert bad not in src, f'{rel} 仍硬编码：{bad}'

    @pytest.mark.parametrize('rel', CONSUMERS)
    def test_consumer_has_no_private_version_key_impl(self, rel):
        """任何消费方都不得**自持**一份版本号排序键实现。

        判据依据：唯一的排序键定义在 `_draft_paths.draft_version_key`。
        消费方若自己写 `draft_R(\\d+)` 的解析，即为口径漂移源
        （改 SSOT 时它不会跟着改 ⇒ 两套口径给出不同答案）。
        """
        src = (PKG_ROOT / rel).read_text(encoding='utf-8')
        assert 'draft_R(\\d+)' not in src and "draft_R(\\d+)" not in src, \
            f'{rel} 自持版本号排序键实现（应走 _draft_paths SSOT）'


class TestNegativeControl:
    """PK-TEST-01：整块摘除实现 ⇒ 用例必须红。

    负向语义：摘掉「版本化稿降级」分支后，只有 draft_R2.md 的目录
    **必须解析不出稿件**（返回 None）—— 这证明降级分支是真在起作用的，
    不是恒返回 None 的死代码。
    """

    def test_negative_control_removing_versioned_fallback(self, tmp_path):
        src = (SCRIPTS / '_draft_paths.py').read_text(encoding='utf-8')
        anchor = """    versioned = sorted(
        (p for p in ch_dir.glob('draft_R*.md') if p.is_file()),
        key=lambda p: draft_version_key(p.name))
    return versioned[-1] if versioned else None
"""
        assert anchor in src, '版本化降级锚点未命中（SSOT 已变，负控制需同步）'
        broken = src.replace(anchor, '    return None\n')
        assert broken != src, '负控制未生效'

        broken_path = SCRIPTS / '_tmp_broken_dp.py'
        try:
            broken_path.write_text(broken, encoding='utf-8')
            spec = importlib.util.spec_from_file_location('broken_dp', broken_path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            d = tmp_path / 'ch'
            _mk(d / 'draft_R2.md')
            assert mod.resolve_draft(d) is None, \
                '摘掉降级分支后仍解析出版本化稿 ⇒ 负控制无效'
            # 同一场景下，**真实现**必须解析出 draft_R2.md（证明降级真的有用）
            assert dp.resolve_draft(d) is not None, \
                '真实现应解析出版本化稿 ⇒ 降级分支是死代码'
        finally:
            if broken_path.exists():
                broken_path.unlink()
