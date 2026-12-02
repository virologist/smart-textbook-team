#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""N3 回归：rubric SSOT fail-closed（4.14f 反伪造判据不可静默失效）

★为什么必须有这条（PK-TEST-01 缺陷必配负向回归）：
  4.14f 是**唯一**能拦「权重此消彼长但 total 自洽」篡改的判据——
  4.14b 只查权重和 == 100，4.14c 只查 total == Σ(维度×权重)/100，
  两者都能被「调高便宜维度、降贵维度、维持权重和与 total」同时骗过。
  旧实现里 rubric SSOT 一旦解析失败（表格格式漂移 / 标题改名 / 读取异常），
  就被判成「自定义维度集 N/A」直接放行 ⇒ 反伪造能力归零且**零告警**。

本文件覆盖三个负向场景 + 两个正向场景：
  负向①  §2 表权重格式漂移（30% → 30）⇒ rubric 解析必须失败（抛 RubricError）
  负向②  §2 标题改名 ⇒ §2 小节定位失败 ⇒ 必须抛 RubricError
  负向③  rubric 文件不可读（权限 000 / 非 UTF-8）⇒ 必须抛异常，不得静默返回 {}
  正向①  真实 SSOT 解析成功 ⇒ 五维键集 + 权重和 100
  正向②  4.14f 对「篡改权重」仍然 FAIL（回归旧防线不退化）

注：本环境 pytest 的 tmp_path 被沙箱 broker 拦截，故自建临时目录（os.makedirs 可用）。
"""
from __future__ import annotations

import importlib.util as ilu
import json
import os
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
_BASE = Path("/tmp/stt_test_rubric_ssot")

# 迷你 SSOT：结构与真实 references/chapter-structure.md §2 一致（表头 + 五维行）
MINI_RUBRIC_MD = """# 章节结构

## 0. 加载协议
占位。

## 2. 五维质量评分（默认口径）

| 维度 | 权重 | 判据要点 |
|---|---|---|
| 知识严谨性 | 30% | 可溯源 |
| 前沿性 | 15% | 近 10 年 |
| 易懂易学 | 25% | 学段适配 |
| 职业教育适配 | 20% | 岗课赛证 |
| 规范性 | 10% | 术语统一 |

**红线**：总分 < 80 分 = blocking。

## 3. 节级颗粒度推进
占位。
"""


def _setup(tag: str) -> Path:
    d = _BASE / f"{tag}_{os.getpid()}"
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    return d


def _load_score_quality():
    """以独立模块实例加载 score_quality（避免同进程 sys.modules 缓存污染）。"""
    spec = ilu.spec_from_file_location("sq_probe", str(SCRIPTS / "score_quality.py"))
    mod = ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _load_check_manuscript():
    spec = ilu.spec_from_file_location("cm_probe", str(SCRIPTS / "check_manuscript.py"))
    mod = ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ── 正向①：真实 SSOT 解析成功 ─────────────────────────────────────────
def test_default_rubric_parses_real_ssot():
    sq = _load_score_quality()
    rubric = sq.load_default_rubric()
    assert set(rubric) == set(sq.EXPECTED_RUBRIC_DIMS), rubric
    assert sum(rubric.values()) == 100, rubric
    assert rubric["知识严谨性"] == 30, rubric


# ── 负向①：权重格式漂移（去掉 % 号）⇒ 必须**仍能正确解析** ──────────
# 设计取舍（先想清楚再写断言）：
#   旧实现正则要求 `%` 必在 ⇒ 去掉 % 就解析为空 ⇒ 静默假绿（本次修复的病灶）。
#   但若「去掉 %」就 fail-closed（exit 2 / 4.14f FAIL），则一次纯装饰性改写
#   就会阻塞整条 R5 评分链与书稿交付——同样是「过度门禁」。
#   现口径：**正则放宽（% 可选）+ 键集自检 + 权重和自检**：
#     · 装饰性漂移（% 丢失）→ 正常解析，4.14f 照常拦截权重篡改（不退化）
#     · 真正损坏（维度行缺失 / 权重和 ≠100 / §2 定位失败）→ fail-closed
#   ⇒ 断言「漂移后仍解析出正确五维 + 权重和 100」。
def test_weight_format_drift_still_parses_correctly():
    sq = _load_score_quality()
    d = _setup("drift")
    drifted = MINI_RUBRIC_MD.replace("| 知识严谨性 | 30% |", "| 知识严谨性 | 30 |")
    p = d / "chapter-structure.md"
    p.write_text(drifted, encoding="utf-8")
    out = sq.load_default_rubric(p)
    assert out["知识严谨性"] == 30, out
    assert set(out) == set(sq.EXPECTED_RUBRIC_DIMS), out
    assert sum(out.values()) == 100, out


# ── 负向①b：权重写成小数（30.0%）⇒ 必须失败（真损坏，不可静默接受）──
def test_weight_decimal_drift_fails_closed():
    sq = _load_score_quality()
    d = _setup("decimal")
    drifted = MINI_RUBRIC_MD.replace("| 知识严谨性 | 30% |", "| 知识严谨性 | 30.0% |")
    p = d / "chapter-structure.md"
    p.write_text(drifted, encoding="utf-8")
    try:
        sq.load_default_rubric(p)
    except Exception:
        return
    raise AssertionError("小数权重漂移未 fail-closed")


# ── 负向①c：维度行缺失（真损坏）⇒ 键集自检必须拦 ─────────────────────
def test_missing_dimension_row_fails_closed():
    sq = _load_score_quality()
    d = _setup("missing_row")
    # 删掉「规范性」整行 ⇒ 键集少一维 ⇒ 必须失败
    drifted = "\n".join(
        ln for ln in MINI_RUBRIC_MD.splitlines()
        if not ln.startswith("| 规范性 |"))
    p = d / "chapter-structure.md"
    p.write_text(drifted, encoding="utf-8")
    try:
        sq.load_default_rubric(p)
    except Exception:
        return
    raise AssertionError("维度行缺失未 fail-closed（键集自检失效）")


# ── 负向①d：权重和 ≠100（真损坏）⇒ 必须失败 ──────────────────────────
def test_weight_sum_mismatch_fails_closed():
    sq = _load_score_quality()
    d = _setup("sum")
    drifted = MINI_RUBRIC_MD.replace("| 知识严谨性 | 30% |", "| 知识严谨性 | 25% |")
    p = d / "chapter-structure.md"
    p.write_text(drifted, encoding="utf-8")
    try:
        sq.load_default_rubric(p)
    except Exception:
        return
    raise AssertionError("权重和≠100 未 fail-closed")


# ── 负向②：§2 标题改名 ⇒ 小节定位失败 ⇒ 必须失败 ────────────────────
def test_section_heading_rename_fails_closed():
    sq = _load_score_quality()
    d = _setup("heading")
    renamed = MINI_RUBRIC_MD.replace("## 2. 五维质量评分（默认口径）",
                                     "## 二、五维质量评分（默认口径）")
    p = d / "chapter-structure.md"
    p.write_text(renamed, encoding="utf-8")
    try:
        sq.load_default_rubric(p)
    except Exception:
        return
    raise AssertionError("§2 标题改名未 fail-closed（落入全文误匹配或空解析）")


# ── 负向③：rubric 文件不可读 ⇒ 必须抛异常，不得静默返回 {} ────────────
def test_unreadable_rubric_fails_closed():
    sq = _load_score_quality()
    d = _setup("unreadable")
    p = d / "chapter-structure.md"
    p.write_text(MINI_RUBRIC_MD, encoding="utf-8")
    try:
        os.chmod(p, 0o000)
    except OSError:
        # 非 POSIX（Windows）或特权用户下 chmod 不生效 → 跳过该分支
        return
    try:
        out = sq.load_default_rubric(p)
        # 特权用户仍可读时只断言「不抛异常则必须解析正确」
        assert set(out) == set(sq.EXPECTED_RUBRIC_DIMS), out
    except Exception:
        return
    finally:
        os.chmod(p, 0o644)


# ── 负向④：4.14f 在 rubric SSOT 失效时必须 FAIL，不得放行 ─────────────
def test_4_14f_fails_when_rubric_ssot_broken():
    """端到端：把真实 rubric SSOT 改成「解析不出」⇒ 4.14f 必须 FAIL。

    这是本次修复的核心断言。旧实现在此场景输出
    「维度权重与 rubric SSOT 一致（自定义维度集，N/A）」ok=True ⇒ 假绿。
    """
    cm = _load_check_manuscript()
    sq = _load_score_quality()
    d = _setup("e2e")
    score_file = d / "运行态" / "r5-score.json"
    os.makedirs(score_file.parent, exist_ok=True)

    # 篡改权重（此消彼长，但权重和仍 =100、total 仍自洽 ⇒ 4.14b/4.14c 都拦不住）
    dims = {
        "知识严谨性": {"score": 85, "weight": 25, "points": 21.25, "evidence": ["§1.1"]},
        "前沿性": {"score": 80, "weight": 15, "points": 12.0, "evidence": ["§1.1"]},
        "易懂易学": {"score": 85, "weight": 25, "points": 21.25, "evidence": ["§1.1"]},
        "职业教育适配": {"score": 80, "weight": 20, "points": 16.0, "evidence": ["§1.1"]},
        "规范性": {"score": 80, "weight": 15, "points": 12.0, "evidence": ["§1.1"]},
    }
    total = round(sum(v["score"] * v["weight"] / 100.0 for v in dims.values()), 4)
    score_file.write_text(json.dumps({
        "chapter": "ch01", "dims": dims, "total": total,
        "weight_sum": sum(v["weight"] for v in dims.values()), "verdict": "pass",
    }, ensure_ascii=False), encoding="utf-8")

    # 真实 rubric 文件备份 → 破坏 → 探测 → 还原（finally 兜底）
    real = sq.DEFAULT_RUBRIC_PATH
    backup = real.read_bytes()
    try:
        # 破坏方式：**删掉一整个维度行** ⇒ 键集自检失败 ⇒ RubricError（真损坏）
        broken = "\n".join(
            ln for ln in backup.decode("utf-8").splitlines()
            if not ln.startswith("| 规范性 |"))
        real.write_text(broken, encoding="utf-8")

        r = cm.Result()
        cm.check_r5_score(d, "ch01", r)
        items = {i["id"]: i for i in r.items}
        f = items.get("4.14f", {})
        assert f.get("ok") is False, f"4.14f 在 rubric SSOT 失效时判 PASS（假绿）: {f}"
        assert f.get("level") == "FAIL", f
        # 4.14b/4.14c 仍应通过（证明本判据确实是唯一拦截点）
        assert items.get("4.14b", {}).get("ok") is True, items.get("4.14b")
        assert items.get("4.14c", {}).get("ok") is True, items.get("4.14c")
    finally:
        real.write_bytes(backup)
        # 还原校验：字节必须完全一致
        assert real.read_bytes() == backup, "rubric SSOT 还原失败（工作区被污染）"


# ── 正向②：4.14f 对篡改权重仍然 FAIL（旧防线不退化）────────────────────
def test_4_14f_still_blocks_tampered_weights():
    cm = _load_check_manuscript()
    d = _setup("tamper")
    score_file = d / "运行态" / "r5-score.json"
    os.makedirs(score_file.parent, exist_ok=True)
    dims = {
        "知识严谨性": {"score": 85, "weight": 25, "points": 21.25, "evidence": ["§1.1"]},
        "前沿性": {"score": 80, "weight": 15, "points": 12.0, "evidence": ["§1.1"]},
        "易懂易学": {"score": 85, "weight": 25, "points": 21.25, "evidence": ["§1.1"]},
        "职业教育适配": {"score": 80, "weight": 20, "points": 16.0, "evidence": ["§1.1"]},
        "规范性": {"score": 80, "weight": 15, "points": 12.0, "evidence": ["§1.1"]},
    }
    total = round(sum(v["score"] * v["weight"] / 100.0 for v in dims.values()), 4)
    score_file.write_text(json.dumps({
        "chapter": "ch01", "dims": dims, "total": total,
        "weight_sum": sum(v["weight"] for v in dims.values()), "verdict": "pass",
    }, ensure_ascii=False), encoding="utf-8")

    r = cm.Result()
    cm.check_r5_score(d, "ch01", r)
    items = {i["id"]: i for i in r.items}
    assert items.get("4.14f", {}).get("ok") is False, items.get("4.14f")


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))
