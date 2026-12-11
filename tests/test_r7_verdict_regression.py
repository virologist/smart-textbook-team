#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R7 判据三处假阳性/假阴性缺陷的回归护栏（★批次五，2026-11-11）。

真实证据（最终验收 V4 实测暴露）：
  PMID 29911151 / PMC6003064（Virusdisease 2018，DOI 10.1007/s13337-018-0445-5）
  摘要原文： "The mortality rate ranged from 76.80 to 84.41% in different flocks"
  稿件主张： "已免疫印度蛋鸡群那组 76.80%–84.41%"

修复前三处缺陷（均在 scripts/verify_citations_r7.py）：
  ① entities_in() 把中文实体并入「英文实词」列表 → len>=5 过滤掉
     ⇒ 「只含中文实体」的主张恒判「不支持（主题错配）」（假阳性）。
  ② num_hit() 用字面量比对 ⇒ 76.80 vs 76.8 不匹配 ⇒ 误判「定量未获支撑」。
  ③ 区间分隔符集漏英文 to/and/or 与 U+2013 ⇒ 区间两端数值漏检。

★负控制纪律（PK-TEST-01）：负向用例必须断言命中具体判据/关键词，
  不能只看状态——否则「探针跑挂了」也会被误当成「判据正确拦住」。
"""
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import verify_citations_r7 as r7  # noqa: E402

TITLE = ("Pathological and molecular investigation of velogenic viscerotropic "
         "Newcastle disease outbreak in a vaccinated chicken flocks")
ABSTRACT = (
    "Newcastle disease virus (NDV) belongs to genus Avulavirus and family "
    "Paramyxoviridae. Morbidity and mortality rates up to 100% have been reported "
    "in cases of unvaccinated flocks. Despite this, NDV outbreaks have been "
    "reported even in cases of vaccinated populations. In this study we describe "
    "detailed pathological and molecular investigation that were undertaken in an "
    "organized poultry farm from Bareilly region, Uttar Pradesh, India, involving "
    "layer flocks which succumbed to ND outbreak in spite of following strict "
    "vaccination protocol. The mortality rate ranged from 76.80 to 84.41% in "
    "different flocks with an average mortality of 79.50%."
)


class TestDefect1ThemeFalsePositive:
    """缺陷①：中文实体不得被并入英文实词列表。"""

    def test_entities_in_returns_separated_lists(self):
        zh, en_words, all_terms = r7.entities_in('已免疫印度蛋鸡群那组 76.80%')
        assert '鸡' in zh, f'中文实体未抽出：{zh}'
        assert all(w.isascii() for w in en_words), \
            f'英文实词列表混入非 ASCII 项：{en_words}'
        assert '鸡' in all_terms

    def test_chinese_only_claim_is_not_theme_mismatch(self):
        """真实回归：只含中文实体的主张不得被判主题错配。"""
        r = r7.evaluate('已免疫印度蛋鸡群那组 76.80%–84.41%',
                        TITLE, ABSTRACT, ABSTRACT, '全文')
        assert r['theme_ok'] is True, f'中文实体主张被判主题错配（假阳性）：{r}'
        assert r['verdict'] == '支持', f'期望「支持」，实际 {r["verdict"]}'

    def test_real_theme_mismatch_still_blocked(self):
        """负控制：真·主题错配仍须被抓（修复不得把判据变废）。"""
        r = r7.evaluate('曲霉菌病导致鸡群大批死亡',
                        TITLE, ABSTRACT, ABSTRACT, '全文')
        assert r['verdict'] == '不支持（主题错配）', \
            f'真主题错配未被拦（判据失效）：{r["verdict"]}'


class TestDefect2NumericTailZero:
    """缺陷②：尾零写法差异不得造成数值漏检。"""

    def test_num_variants_covers_tail_zero(self):
        variants = r7._num_variants('76.80')
        assert '76.80' in variants
        assert '76.8' in variants, f'尾零归一候选缺失：{variants}'

    def test_num_hit_matches_tail_zero_variant(self):
        assert r7.num_hit(ABSTRACT.lower(), '76.80') is True
        assert r7.num_hit(ABSTRACT.lower(), '76.8') is True
        assert r7.num_hit(ABSTRACT.lower(), '84.41') is True
        assert r7.num_hit(ABSTRACT.lower(), '79.50') is True

    def test_genuinely_absent_number_still_missed(self):
        """负控制：真·数值缺失仍须被判漏检。"""
        assert r7.num_hit(ABSTRACT.lower(), '99.7') is False


class TestDefect3RangeSeparator:
    """缺陷③：英文 to/and/or 与 U+2013 必须纳入区间分隔符集。"""

    def test_range_separator_includes_english_and_dash(self):
        sep = r7._RANGE_SEP_ALT
        for token in ('to', 'and', 'or', '–', '—', '至'):
            assert token in sep, f'区间分隔符缺 {token!r}：{sep}'

    def test_num_hit_matches_english_to_range(self):
        """真实回归：文献 "76.80 to 84.41%" 形式必须命中。"""
        assert r7.num_hit(ABSTRACT.lower(), '76.80') is True

    def test_num_hit_matches_unit_on_term_only(self):
        """区间首项不挂单位时也要命中（"76.80 to 84.41%"）。"""
        body = 'mortality ranged from 76.80 to 84.41%'
        assert r7.num_hit(body.lower(), '76.80') is True


class TestRegressionFullClaim:
    """端到端：29911151 的两条主张都应判「支持」。"""

    def test_both_claims_supported(self):
        c1 = r7.evaluate('发病率与死亡率可达 100%', TITLE, ABSTRACT, ABSTRACT, '全文')
        c2 = r7.evaluate('已免疫印度蛋鸡群那组 76.80%–84.41%',
                         TITLE, ABSTRACT, ABSTRACT, '全文')
        assert c1['verdict'] == '支持', c1
        assert c2['verdict'] == '支持', c2
        assert c2['missed_nums'] == [], c2


class TestNegativeControl:
    """PK-TEST-01：整块摘除实现 ⇒ 用例必须红。"""

    def test_negative_control_removing_theme_fix(self):
        """★PK-TEST-01：整块摘除缺陷①的**整条链** ⇒ 中文主张必须被判主题错配。

        教训（实测踩坑）：只把 `elif zh:` 改成 `elif False:` 是**无效负控制**——
        主张无英文实词 ⇒ 落到 `elif en_words:` 为空 ⇒ theme_ok 保持初始 True
        ⇒ 仍判「支持」⇒ 负控制红（测的是负控制写法，不是判据）。

        正解：把缺陷①涉及的两块**一起**复原为修复前形态：
          ① entities_in 返回 (zh, zh+en)  —— 中文实体混进「英文实词」列表；
          ② 主题判定用旧版 else 分支（只按 len>=5 的英文词判）。
        然后中文实体主张必然判「不支持（主题错配）」。
        """
        src = (SCRIPTS / 'verify_citations_r7.py').read_text(encoding='utf-8')

        # ① 复原 entities_in 的旧返回（中文实体并入第二项）
        old_ent = '    return zh, en_words, zh + en_words'
        assert old_ent in src, 'entities_in 返回锚点未命中（判据已变，负控制需同步）'
        broken = src.replace(old_ent, '    return zh, zh + en_words')

        # ①-b 复原 evaluate 的两元组解包（与旧 entities_in 配套）
        old_unpack = '    zh, en_words, all_terms = entities_in(claim)'
        assert old_unpack in broken, 'evaluate 解包锚点未命中（判据已变，负控制需同步）'
        broken = broken.replace(old_unpack,
                                '    zh, en_words = entities_in(claim)\n'
                                '    all_terms = zh + en_words')

        # ② 复原主题判定的旧 else 分支（整块替换）
        old_theme = """    elif zh:
        theme_ok = any(
            any(hit_en(l1, c) or hit_en(l2, c) for c in ENTITY_MAP[z]) for z in zh
        )
    elif en_words:
        theme_ok = any(hit_en(l1, w) or hit_en(l2, w) for w in en_words if len(w) >= 5)
"""
        new_theme = """    else:
        theme_ok = (not en_words) or any(hit_en(l1, w) or hit_en(l2, w)
                                          for w in en_words if len(w) >= 5)
"""
        assert old_theme in broken, '主题判定块锚点未命中（判据已变，负控制需同步）'
        broken = broken.replace(old_theme, new_theme)
        assert broken != src, '负控制未生效'

        broken_path = SCRIPTS / '_tmp_broken_r7_negctl.py'
        try:
            broken_path.write_text(broken, encoding='utf-8')
            import importlib
            spec = importlib.util.spec_from_file_location(
                'broken_r7', broken_path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            r = mod.evaluate('已免疫印度蛋鸡群那组 76.80%–84.41%',
                             TITLE, ABSTRACT, ABSTRACT, '全文')
            assert r['verdict'] == '不支持（主题错配）', \
                f'复原修复前逻辑后仍判「支持」⇒ 负控制无效：{r["verdict"]}'
        finally:
            if broken_path.exists():
                broken_path.unlink()

    def test_negative_control_removing_range_sep(self):
        """摘掉英文 to 分隔符 ⇒ "76.80 to 84.41%" 必须漏检 76.80。"""
        src = (SCRIPTS / 'verify_citations_r7.py').read_text(encoding='utf-8')
        anchor = "\\bto\\b|\\band\\b|\\bor\\b"
        assert anchor in src, '区间分隔符锚点未命中（判据已变，负控制需同步）'
        broken = src.replace(anchor, "\\bZZZ\\b")
        assert broken != src, '负控制未生效'
        broken_path = SCRIPTS / '_tmp_broken_r7_negctl2.py'
        try:
            broken_path.write_text(broken, encoding='utf-8')
            import importlib
            spec = importlib.util.spec_from_file_location(
                'broken_r7_2', broken_path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            assert mod.num_hit(ABSTRACT.lower(), '76.80') is False, \
                '摘掉 to 分隔符后仍命中 ⇒ 负控制无效'
        finally:
            if broken_path.exists():
                broken_path.unlink()
