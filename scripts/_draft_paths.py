#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""版本化稿名解析 —— 唯一 SSOT（★批次五收尾，2026-11-11）。

病灶（最终验收 V3/V4 实测暴露）：
  `verify_citations_r7.py` / `build_manuscript.py` / `assemble_sections.py`
  三处各自硬编码 `章节/{ch}/draft.md` ⇒ 真实产出是 `draft_R2.md` 的工作区
  （协议规定 PRODUCE-R2 的产物名就是 draft_R2.md）直接 exit 2「draft 不存在」
  ⇒ **V3/V4 在真实工作区不可执行**。

本模块提供唯一口径，三处统一引用，不再各写各的：

  resolve_draft(ch_dir)
      定位待用稿：优先 `draft.md`；否则取 `draft_R*.md` 中版本号最大者。
      返回 None 表示该章确实没有稿件。

  draft_version_key(name)
      版本号排序键：`draft_R2.md` → (2,)；非版本化名 → (0,)。

  canonical_draft_name(ch_dir)
      拼接产物（assemble_sections）的规范落盘名：沿用既有 `draft.md` 约定，
      **不改变对外行为**（只统一「读」的解析口径）。

★只做**路径解析**（属确定性工程），不含任何语义判断。
"""
import re
from pathlib import Path

__all__ = ('draft_version_key', 'resolve_draft', 'canonical_draft_name',
           'describe_draft_candidates')

_DRAFT_R_RE = re.compile(r'draft_R(\d+)\.md$')


def draft_version_key(name: str):
    """版本化稿名排序键：draft_R2.md → (2,)；非版本化名 → (0,)。"""
    m = _DRAFT_R_RE.search(name)
    return (int(m.group(1)),) if m else (0,)


def resolve_draft(ch_dir):
    """定位待用稿。ch_dir: Path → Path | None。

    优先稳定稿 `draft.md`；否则取版本化稿 `draft_R*.md` 中版本号最大者。
    """
    if ch_dir is None:
        return None
    ch_dir = Path(ch_dir)
    if not ch_dir.is_dir():
        return None
    stable = ch_dir / 'draft.md'
    if stable.is_file():
        return stable
    versioned = sorted(
        (p for p in ch_dir.glob('draft_R*.md') if p.is_file()),
        key=lambda p: draft_version_key(p.name))
    return versioned[-1] if versioned else None


def canonical_draft_name(ch_dir):
    """拼接产物的规范落盘名（沿用 `draft.md` 约定，不改变对外行为）。"""
    return 'draft.md'


def describe_draft_candidates(ch_dir):
    """列出该章可见的候选稿名（排障用，不改任何文件）。"""
    try:
        return sorted(p.name for p in Path(ch_dir).glob('draft*.md') if p.is_file())
    except OSError:
        return []
