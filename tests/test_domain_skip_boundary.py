#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_domain_skip_boundary.py — 学段词豁免目录边界回归（审-P1-6，2026-12-04）

病灶：`check_domain_neutral.py:237` 用 `rel.startswith(s)` 判豁免，
s="references/profiles" 会把 `references/profiles-old/` / `profiles_v2/`
一并跳过 ⇒ 这些新目录里的学段硬编码词静默逃脱判据（fail-open）。

修复：豁免按「精确文件 或 目录段前缀 s+'/'」判定。
本测试直接调用生产函数 check_audience_terms()，不复制判定逻辑。

运行：python3 -m pytest tests/test_domain_skip_boundary.py -q
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import check_domain_neutral as cdn  # noqa: E402


@pytest.fixture()
def root():
    d = Path(tempfile.mkdtemp(prefix='stt_dom_skip_'))
    try:
        (d / 'references' / 'profiles').mkdir(parents=True)
        (d / 'references' / 'profiles-old').mkdir(parents=True)
        (d / 'references' / 'profiles_v2').mkdir(parents=True)
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _write(root: Path, rel: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text('# 说明\n职业本科学生直接使用本表。\n', encoding='utf-8')


def test_exempt_dir_still_skipped(root):
    """正例：真正的豁免目录 references/profiles/ 仍不命中。"""
    _write(root, 'references/profiles/x.md')
    hard, _soft = cdn.check_audience_terms(root)
    assert not [h for h in hard if h['file'].startswith('references/profiles/')], hard


def test_sibling_prefix_dirs_are_scanned(root):
    """负例：仅前缀相同的兄弟目录不得被误豁免——这是审-P1-6 的核心断言。"""
    _write(root, 'references/profiles-old/legacy.md')
    _write(root, 'references/profiles_v2/new.md')
    hard, _soft = cdn.check_audience_terms(root)
    files = {h['file'] for h in hard}
    assert 'references/profiles-old/legacy.md' in files, (
        f'profiles-old 被前缀匹配误豁免 ⇒ 学段硬编码词逃脱判据: {files}')
    assert 'references/profiles_v2/new.md' in files, (
        f'profiles_v2 被前缀匹配误豁免 ⇒ 学段硬编码词逃脱判据: {files}')


def test_exempt_file_still_skipped(root):
    """反例：精确文件豁免 references/audience-profiles.md 不得被边界收紧误伤。"""
    _write(root, 'references/audience-profiles.md')
    hard, _soft = cdn.check_audience_terms(root)
    assert 'references/audience-profiles.md' not in {h['file'] for h in hard}, hard
