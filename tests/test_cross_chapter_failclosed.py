#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_cross_chapter_failclosed.py — 字数判据 fail-open 回归（审-P1-7，2026-12-04）

病灶
----
`check_cross_chapter.py::check_word_budget` 里：
    try: import count_net_words; actual = ...
    except Exception: actual = 0
    if not actual: continue
依赖损坏 / 字数为 0 时静默跳过整章，7 项跨章判据仍打印「未发现跨章矛盾」
并返回 exit 0 —— 与同文件 <2 章分支的「判据没跑不得算通过」纪律自相矛盾。

修复：收集 skipped 章，main 统一 exit 2（fail-closed）。
预算 0 / 章无 draft 属有意跳过，不计数。

运行：python3 -m pytest tests/test_cross_chapter_failclosed.py -q
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import types
from pathlib import Path

import pytest

PKG_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = PKG_ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import check_cross_chapter as ccc  # noqa: E402


@pytest.fixture()
def work_root():
    d = tempfile.mkdtemp(prefix='stt_xch_failclosed_')
    try:
        yield Path(d)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _draft(root: Path, ch: str) -> None:
    p = root / '章节' / ch / 'draft.md'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text('\n'.join([
        '---', f'章节号: {ch}', '教材名: 测试教材', '字数目标: 500',
        '实际净字数: 500', '版本: v1', '学科profile: veterinary',
        '---', '', '本章正文，介绍基本概念与操作。', '',
    ]), encoding='utf-8')


def _book_spec(root: Path) -> None:
    p = root / '运行态' / 'book-spec.md'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text('\n'.join([
        '---', 'textbook: 测试教材', 'total_word_budget: 1000', 'chapters:',
        '  - id: ch01', '    word_budget: 500', '    difficulty: L1',
        '  - id: ch02', '    word_budget: 500', '    difficulty: L2',
        '---', '', '# 全书规格', '',
    ]), encoding='utf-8')


def test_word_budget_collects_skipped_on_dependency_failure(monkeypatch):
    """函数级：count_net_words 抛异常必须进 skipped，不得静默吞掉。"""
    fake = types.ModuleType('count_net_words')

    def boom(*_a, **_k):
        raise RuntimeError('模拟依赖损坏')

    fake.count_net_words = boom
    monkeypatch.setitem(sys.modules, 'count_net_words', fake)

    skipped = []
    issues = ccc.check_word_budget(
        Path('/tmp'), [{'id': 'ch01', 'word_budget': 500}],
        {'ch01': '正文'}, skipped)
    assert issues == []
    assert len(skipped) == 1
    assert skipped[0].startswith('ch01:')
    assert 'RuntimeError' in skipped[0] or '模拟依赖损坏' in skipped[0]


def test_word_budget_ignores_intentional_skips(monkeypatch):
    """反例：预算 0 与无 draft 是有意跳过，不得触发 exit 2。"""
    skipped = []
    issues = ccc.check_word_budget(
        Path('/tmp'),
        [{'id': 'ch01', 'word_budget': 0}, {'id': 'ch02', 'word_budget': 500}],
        {'ch01': '正文'}, skipped)
    assert issues == [] and skipped == [], skipped


def test_main_exits_2_when_budget_judgement_skipped(monkeypatch, work_root,
                                                    capsys):
    """main 级：依赖不可用 ⇒ exit 2 + JSON 显式 error，不得假绿。"""
    _draft(work_root, 'ch01')
    _draft(work_root, 'ch02')
    _book_spec(work_root)

    def fake_budget(_wr, _spec, _chapters, skipped, **_kw):
        skipped.append('ch01: 模拟依赖不可用')
        return []

    monkeypatch.setattr(ccc, 'check_word_budget', fake_budget)
    monkeypatch.setattr(sys, 'argv', [
        'check_cross_chapter.py', '--work-root', str(work_root), '--json'])

    rc = ccc.main()
    out = capsys.readouterr().out
    assert rc == 2, f'判据未执行却返回 {rc}'
    payload = json.loads(out)
    assert payload['status'] == 'error'
    assert payload['error'] == 'word_budget_judgement_skipped'


def test_main_still_passes_when_no_skip(monkeypatch, work_root, capsys):
    """反向例：无跳过时不得被新增 fail-closed 分支误伤。"""
    _draft(work_root, 'ch01')
    _draft(work_root, 'ch02')
    _book_spec(work_root)

    monkeypatch.setattr(sys, 'argv', [
        'check_cross_chapter.py', '--work-root', str(work_root), '--json'])
    rc = ccc.main()
    capsys.readouterr()
    assert rc == 0, '无跳过时应维持原有 exit 0'
