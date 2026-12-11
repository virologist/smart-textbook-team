#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P0-4 门禁 4「交付态与豁免」专项测试（正向 + 负向双向）

覆盖四项改动：
  ① `check_manuscript.py --phase` —— DELIVER 判 FAIL / 早跑相位降级 WARN
  ② 4.11 术语禁用词**英文对照豁免**（含范围收窄到正文区）
  ③ 4.12b 允许标识符存在于**溯源表或参考文献节任一**
  ④ 装配脚本自动生成「## 参考文献」节

纪律（PK-TEST-01）：每个负向用例**断言命中的判据 ID 与 detail 关键词**，
不只看退出码——只断言退出码的用例，在「判据 A 失效但判据 B 恰好也红」时照样绿。

注：本环境 pytest 自带 tmp_path 被沙箱 broker 拦截，故自建临时目录；
产物落 /tmp 而非仓库内，避免被「学科中立 / 静态契约」等扫描类门禁扫到而误报。
"""
from __future__ import annotations
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "check_manuscript.py"
BUILD = REPO / "scripts" / "build_manuscript.py"
_BASE = Path("/tmp/stt_test_p0_4")

sys.path.insert(0, str(REPO / "scripts"))
import check_manuscript as CM  # noqa: E402
import build_manuscript as BM  # noqa: E402


def _setup() -> Path:
    """建一个独立临时目录（避免跨用例互相污染）。"""
    n = len(os.listdir(_BASE)) if _BASE.exists() else 0
    d = _BASE / f"run_{os.getpid()}_{n}"
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    return d


def _run_gate(work_root: Path, chapter: str = "ch02", phase: str | None = None,
              strict: bool = False) -> tuple[int, str]:
    """跑门禁 4 CLI，返回 (rc, stdout+stderr 合并文本)。

    ⚠️ `phase` 必须显式成对传（不能塞进 *extra）——否则 `--phase PRODUCE-R1`
    会被 argparse 当成 `--chapter` 的值 ⇒ usage 错误而非真实判据结果。
    """
    cmd = [sys.executable, str(SCRIPT), "--work-root", str(work_root),
           "--chapter", chapter]
    if phase:
        cmd += ["--phase", phase]
    if strict:
        cmd.append("--strict")
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


# ── 夹具：一份最小可交付书稿 ────────────────────────────────────────────
# 夹具章节用 ch02：profile §5.1 术语表里「新城疫」声明首见 ch02
# ⇒ 4.11c（不得早于声明首章出现）不会把夹具判红，测试聚焦本次改动的语义。
# 字数目标写 0 ⇒ 判据 4.7 走「未给定字数目标」WARN 分支，不干扰其它判据。
GOOD_MD = """---
教材名: 测试教材
章节号: ch02
章节标题: 第二章 新城疫（Newcastle Disease）
字数目标: 0
实际净字数: 29
版本: R2
学科profile: veterinary
---

# 第二章 新城疫（Newcastle Disease）

## §1 认识病原

[图 2-1：病毒结构示意｜教学目的：建立结构认知锚点｜数据来源：纯示意（无数据支撑）]

[习题 2-1]

新城疫病毒属副黏病毒科[实：PMID:33066232 等]。结构名跟着图 2-1 认即可。
"""


def _make_workroot(base: Path, md: str = GOOD_MD, chapter: str = "ch02",
                   with_prov: bool = False,
                   prov_ident: str = "PMID:33066232") -> Path:
    """造一个含「交付/<教材>_<ch>.md」的工作区。

    `prov_ident` = 溯源表登记的标识符（4.12 覆盖判定按标识符比对，
    正文写什么标识符，溯源表就得登记同一个）。
    """
    delivery = base / "交付"
    delivery.mkdir(parents=True, exist_ok=True)
    (delivery / f"测试教材_{chapter}.md").write_text(md, encoding="utf-8")
    if with_prov:
        (delivery / f"测试教材_{chapter}.溯源.md").write_text(
            "# 溯源表\n\n"
            "| 序 | 正文位置 | 陈述要点 | 标识符/来源 | 核验状态 |\n"
            "|---|---|---|---|---|\n"
            f"| 1 | §1 | 核验通过 | {prov_ident} | 无 |\n",
            encoding="utf-8")
    return base


# ══════════════════════════════════════════════════════════════════════
# ① --phase 相位感知
# ══════════════════════════════════════════════════════════════════════
class TestPhaseAware:
    """`--phase` 区分 DELIVER（FAIL）与早跑（WARN）。"""

    def test_phase_is_optional_and_keeps_legacy_semantics(self):
        """不给 --phase ⇒ 保持历史口径（缺项仍 FAIL），零破坏既有调用方。"""
        base = _setup()
        _make_workroot(base)          # 无 docx ⇒ 4.5d/4.6d FAIL
        rc, out = _run_gate(base)
        assert "FAIL" in out
        # 无 --phase 时缺 docx 仍判 FAIL
        assert "4.5d" in out and "✗" in out

    def test_early_phase_downgrades_delivery_only_failures_to_warn(self):
        """早跑相位 ⇒ 交付态缺项（docx 未出）降级为 WARN，detail 标明早跑豁免。"""
        base = _setup()
        _make_workroot(base)
        rc, out = _run_gate(base, phase="PRODUCE-R1", strict=True)
        assert "早跑豁免" in out, out
        assert "4.5d" in out
        # 该判据不应再计入 FAIL
        for line in out.splitlines():
            if "[4.5d]" in line:
                assert "✗" not in line, line

    def test_deliver_phase_keeps_fail_semantics(self):
        """DELIVER 相位 ⇒ 交付态缺项仍是 FAIL（豁免不得反向生效）。"""
        base = _setup()
        _make_workroot(base)
        rc, out = _run_gate(base, phase="DELIVER", strict=True)
        assert rc == 1, out
        for line in out.splitlines():
            if "[4.5d]" in line:
                assert "✗" in line, line

    def test_early_phase_does_not_downgrade_produce_phase_failures(self):
        """早跑相位**不得**豁免本相位就该 FAIL 的判据（豁免不得滥用）。"""
        base = _setup()
        # 4.8b legacy 习题位属 PRODUCE-R1 ⇒ 早跑 PRODUCE-R1 时必须仍 FAIL
        bad = GOOD_MD.replace("[习题 2-1]", "[习题位 1.1：记忆×2]")
        _make_workroot(base, bad)
        rc, out = _run_gate(base, phase="PRODUCE-R1", strict=True)
        assert "4.8b" in out
        for line in out.splitlines():
            if "[4.8b]" in line:
                assert "✗" in line, line

    def test_result_phase_gate_table_covers_all_major_criteria(self):
        """相位归属表须覆盖关键判据，避免漏配导致早跑假红。"""
        for cid in ("4.0", "4.2a-图", "4.5d", "4.10", "4.11", "4.12", "4.12b",
                    "4.13c", "4.6d"):
            assert CM._crit_phase(cid) is not None, f"{cid} 未配置归属相位"

    def test_crit_phase_unknown_returns_none(self):
        """未知判据 ID ⇒ 不豁免（fail-closed，不得静默放行）。"""
        assert CM._crit_phase("9.99") is None


class TestPhaseSubsetDerivedFromSSOT:
    """门禁 4 的相位子集必须与 progress.py 的 SSOT 保持一致（防漂移）。

    ★为何是「测试守护」而不是运行时 import：
      门禁 4 是 CI 关键路径。历史上 `protocol_eval.py` 正是因在严格
      环境里 import 同目录模块失败（ModuleNotFoundError）导致 CI 红，
      且该 OAuth token 无 `workflow` scope 改不了 CI ⇒ 教训是
      **不在关键路径上新增 import 依赖**。故此处用测试做单向守卫：
      子集与 SSOT 不一致时测试红，但不影响门禁 4 运行时。

    ★口径：门禁 4 校验的是「书稿及其交付态」，书稿在 PRODUCE-R1 才存在，
      故合法相位 = SSOT 中**书稿存在之后**的相位段（PRODUCE-R1 起），
      且不含全书域（BOOK_*）相位——门禁 4 不判全书层。
    """

    def test_phase_subset_is_ordered_subsequence_of_ssot(self):
        """子集必须是 SSOT 的**有序子序列**（顺序保持 + 元素都在 SSOT 内）。"""
        import progress as PROG  # noqa: E402 — scripts 同目录

        ssot = PROG.PHASE_ORDER
        sub = CM.PHASE_ORDER
        for p in sub:
            assert p in ssot, f"门禁 4 相位子集含 SSOT 中不存在的相位：{p}"
        assert [p for p in ssot if p in sub] == sub, (
            f"门禁 4 相位子集顺序与 SSOT 不一致：\n  sub={sub}\n"
            f"  ssot_filtered={[p for p in ssot if p in sub]}")

    def test_phase_subset_starts_at_first_produce_phase(self):
        """子集起点必须是 PRODUCE-R1（书稿存在之前门禁 4 无意义）。"""
        assert CM.PHASE_ORDER[0] == "PRODUCE-R1", CM.PHASE_ORDER

    def test_phase_subset_excludes_book_phases(self):
        """子集不含全书域相位（门禁 4 不判全书层）。"""
        for p in CM.PHASE_ORDER:
            assert not p.startswith("BOOK_"), f"门禁 4 相位子集不应含全书域相位：{p}"

    def test_every_ssot_phase_after_produce_r1_is_covered(self):
        """SSOT 中 PRODUCE-R1 之后新增的相位必须被纳入子集。

        这是本测试的核心价值：将来 progress.py 新增一个 PRODUCE/VERIFY 之间的
        相位时，本例会红 ⇒ 提醒把新相位补进门禁 4 的 --phase 选项，
        而不是让它静默缺失（argparse 会拒绝传入 ⇒ 调用方无从使用该相位）。
        """
        import progress as PROG  # noqa: E402 — scripts 同目录

        ssot = PROG.PHASE_ORDER
        start = ssot.index("PRODUCE-R1")
        expected = [p for p in ssot[start:] if not p.startswith("BOOK_")]
        assert CM.PHASE_ORDER == expected, (
            "门禁 4 相位子集与 SSOT 派生结果不一致——SSOT 新增/调整了相位？\n"
            f"  expected={expected}\n  actual  ={CM.PHASE_ORDER}")


# ══════════════════════════════════════════════════════════════════════
# ② 4.11 术语禁用词英文对照豁免
# ══════════════════════════════════════════════════════════════════════
class TestTerminologyParityExemption:
    """4.11 禁用词的英文对照豁免 + 检查范围收窄到正文区。"""

    def test_parity_occurrence_detected_for_chinese_adjacent_form(self):
        """`新城疫（Newcastle Disease）` ⇒ 判为英文对照位。"""
        text = "# 第一章 新城疫（Newcastle Disease）\n\n正文。"
        indep, parity = CM._english_parity_occurrences(text, "Newcastle", "新城疫")
        assert indep == []
        assert len(parity) == 1

    def test_standalone_occurrence_is_not_exempt(self):
        """独立出现（不挨着中文标准名）⇒ 不豁免。"""
        text = "本节讨论 Newcastle 病的流行情况。"
        indep, parity = CM._english_parity_occurrences(text, "Newcastle", "新城疫")
        assert len(indep) == 1
        assert parity == []

    def test_book_title_form_is_exempt(self):
        """书名号内 ⇒ 豁免。"""
        text = "参见《Newcastle Disease Reference》。"
        indep, parity = CM._english_parity_occurrences(text, "Newcastle", "新城疫")
        assert indep == []
        assert len(parity) == 1

    def test_terminology_scope_excludes_reference_and_proofread_sections(self):
        """4.11 检查范围须排除参考文献节与校稿结论节。"""
        text = ("# 第一章\n\n正文写了 Newcastle。\n\n"
                "## 参考文献\n\n[1] Newcastle Disease Virus in China[J]. 2020.\n\n"
                "## 校稿结论\n\n- 结论：PASS\n")
        scope = CM._terminology_scope(text)
        assert "正文写了" in scope
        assert "Newcastle Disease Virus in China" not in scope
        assert "结论：PASS" not in scope

    def test_gate_terminology_passes_with_parity_form(self):
        """端到端：标题用中英对照写法 ⇒ 4.11 不判 FAIL。"""
        base = _setup()
        md = GOOD_MD.replace("# 第一章 测试", "# 第一章 新城疫（Newcastle Disease）")
        _make_workroot(base, md)
        rc, out = _run_gate(base, phase="PRODUCE-R1")
        for line in out.splitlines():
            if "[4.11]" in line:
                assert "✗" not in line, line

    def test_gate_terminology_still_fails_on_standalone_english_name(self):
        """负向：正文独立出现英文名 ⇒ 4.11 仍判 FAIL（豁免不得滥用）。"""
        base = _setup()
        md = GOOD_MD.replace(
            "新城疫病毒属副黏病毒科",
            "Newcastle 病毒属副黏病毒科")
        _make_workroot(base, md)
        rc, out = _run_gate(base, phase="PRODUCE-R1")
        assert "[4.11]" in out
        found_fail = any("[4.11]" in line and "✗" in line for line in out.splitlines())
        assert found_fail, out


# ══════════════════════════════════════════════════════════════════════
# ③ 4.12b 溯源表 ∪ 参考文献节
# ══════════════════════════════════════════════════════════════════════
class TestProvenanceRefSection:
    """4.12b：标识符存在于溯源表或参考文献节任一即 PASS。"""

    def test_identifier_in_reference_section_passes(self):
        """标识符只在正文「## 参考文献」节里 ⇒ PASS。"""
        base = _setup()
        md = GOOD_MD + "\n## 参考文献\n\n[1] 某文献. 2020. PMID:33066232.\n"
        _make_workroot(base, md, with_prov=True)
        rc, out = _run_gate(base, phase="ASSEMBLE")
        for line in out.splitlines():
            if "[4.12b]" in line:
                assert "✗" not in line, line

    def test_identifier_in_provenance_section_passes(self):
        """标识符只在正文「## 溯源表」节里 ⇒ PASS（口径放宽）。"""
        base = _setup()
        md = (GOOD_MD + "\n## 溯源表\n\n"
              "| 序 | 位置 | 要点 | 标识符 | 状态 |\n|---|---|---|---|---|\n"
              "| 1 | §1 | 要点 | PMID:33066232 | 无 |\n")
        _make_workroot(base, md, with_prov=True)
        rc, out = _run_gate(base, phase="ASSEMBLE")
        for line in out.splitlines():
            if "[4.12b]" in line:
                assert "✗" not in line, line

    def test_identifier_nowhere_fails(self):
        """负向：标识符在两处都没有 ⇒ 4.12b 仍 FAIL（判据有牙齿）。"""
        base = _setup()
        md = GOOD_MD.replace("[实：PMID:33066232 等]", "[实]")
        _make_workroot(base, md, with_prov=True)
        rc, out = _run_gate(base, phase="ASSEMBLE")
        found = [ln for ln in out.splitlines() if "[4.12b]" in ln]
        assert found, out
        assert any("✗" in ln for ln in found), out

    def test_doi_trailing_punctuation_does_not_break_coverage(self):
        """负向回归：DOI 尾部带句点/逗号时，4.12 覆盖判定不得假红。

        正文写 `10.3390/pathogens9100837`（无尾点），参考文献节写
        `10.3390/pathogens9100837,`（带逗号）——两处形态不同但同源，
        覆盖判定必须认得出同一个 DOI。
        """
        base = _setup()
        md = GOOD_MD.replace(
            "[实：PMID:33066232 等]",
            "[实：10.3390/pathogens9100837]")
        md += ("\n## 参考文献\n\n"
               "[1] 某文献. 2020. DOI: 10.3390/pathogens9100837.\n")
        _make_workroot(base, md, with_prov=True,
                       prov_ident="10.3390/pathogens9100837")
        rc, out = _run_gate(base, phase="ASSEMBLE")
        for line in out.splitlines():
            if "[4.12]" in line and "4.12b" not in line:
                assert "✗" not in line, line

    def test_norm_ident_canonicalizes_pmid_and_doi(self):
        """标识符规范化：PMID 前缀统一、DOI 去尾点并小写。"""
        assert CM._norm_ident("PMID：33066232") == "PMID:33066232"
        assert CM._norm_ident("PMID: 33066232") == "PMID:33066232"
        assert CM._norm_ident("10.3390/Pathogens9100837.") == "10.3390/pathogens9100837"


# ══════════════════════════════════════════════════════════════════════
# ④ 装配脚本自动生成「## 参考文献」节
# ══════════════════════════════════════════════════════════════════════
class TestReferenceSectionGeneration:
    """装配链自动生成「## 参考文献」节。"""

    def _workroot_with_r7(self, base: Path) -> Path:
        """造一个含 r7_result.json + r3 日志的工作区。"""
        ch_dir = base / "章节" / "ch02"
        (ch_dir / "review").mkdir(parents=True, exist_ok=True)
        (ch_dir / "draft.md").write_text(GOOD_MD, encoding="utf-8")
        (ch_dir / "review" / "r7_result.json").write_text(
            '[{"pmid": "33066232", "title": "Insights into Genotype VII.", '
            '"journal": "Pathogens"}]',
            encoding="utf-8")
        (ch_dir / "review" / "r3_verification_log.md").write_text(
            "# r3\n\n"
            "| 位置 | 标识符 | 结果 | 动作 |\n|---|---|---|---|\n"
            "| §1 行1 | PMID:33066232 | 核验通过（Pathogens 2020, "
            "10.3390/pathogens9100837） | 无 |\n",
            encoding="utf-8")
        return base

    def test_generate_reference_section_from_r7_and_r3(self):
        """从 r7 + r3 生成参考文献节，含题名/刊名/年份/DOI/PMID。"""
        base = _setup()
        self._workroot_with_r7(base)
        delivery = base / "交付"
        delivery.mkdir(parents=True, exist_ok=True)
        md_path = delivery / "测试教材_ch02.md"
        md_path.write_text(GOOD_MD, encoding="utf-8")
        assert BM.generate_reference_section(base, "ch02", md_path) is True
        text = md_path.read_text(encoding="utf-8")
        assert "## 参考文献" in text
        assert "Insights into Genotype VII[J]" in text
        assert "Pathogens" in text
        assert "2020" in text
        assert "10.3390/pathogens9100837" in text
        assert "PMID: 33066232" in text or "PMID:33066232" in text

    def test_generate_reference_section_is_idempotent(self):
        """已有参考文献节 ⇒ 跳过，不覆盖人工编辑内容。"""
        base = _setup()
        self._workroot_with_r7(base)
        delivery = base / "交付"
        delivery.mkdir(parents=True, exist_ok=True)
        md_path = delivery / "测试教材_ch02.md"
        md_path.write_text(GOOD_MD + "\n## 参考文献\n\n[1] 人工写的条目. 2020.\n",
                           encoding="utf-8")
        assert BM.generate_reference_section(base, "ch02", md_path) is False
        text = md_path.read_text(encoding="utf-8")
        assert "人工写的条目" in text
        assert text.count("## 参考文献") == 1

    def test_generate_reference_section_without_sources_is_noop(self):
        """无可核验来源 ⇒ 不生成（不编造），返回 False。"""
        base = _setup()
        delivery = base / "交付"
        delivery.mkdir(parents=True, exist_ok=True)
        md_path = delivery / "测试教材_ch02.md"
        md_path.write_text(GOOD_MD, encoding="utf-8")
        assert BM.generate_reference_section(base, "ch02", md_path) is False
        assert "## 参考文献" not in md_path.read_text(encoding="utf-8")

    def test_format_reference_entry_marks_missing_fields(self):
        """缺字段时显式标注，绝不编造题名/年份。"""
        entry = BM._format_reference_entry("PMID:99999999", {})
        assert "[题名缺失]" in entry
        assert "[年份缺失]" in entry
        assert "PMID:99999999" in entry

    def test_reference_entries_are_numbered_from_one(self):
        """生成的条目从 [1] 起连续编号（判据 4.4a）。"""
        base = _setup()
        self._workroot_with_r7(base)
        delivery = base / "交付"
        delivery.mkdir(parents=True, exist_ok=True)
        md_path = delivery / "测试教材_ch02.md"
        md_path.write_text(GOOD_MD, encoding="utf-8")
        BM.generate_reference_section(base, "ch02", md_path)
        text = md_path.read_text(encoding="utf-8")
        assert "[1]" in text

    def test_assemble_pipeline_wires_reference_generation(self):
        """负向护栏：装配链 main() 必须真的调用参考文献生成。

        直接调 API 的用例**测不到 main() 的接线**——若有人把
        `generate_reference_section(...)` 从装配流程里摘掉，
        API 层测试照样全绿。故本例走完整 CLI 装配链，断言产物含参考文献节。
        """
        base = _setup()
        self._workroot_with_r7(base)
        p = subprocess.run(
            [sys.executable, str(BUILD), "--work-root", str(base),
             "--chapter", "ch02", "--textbook", "测试教材", "--assemble",
             "--dry-run"],
            capture_output=True, text=True)
        out = (p.stdout or "") + (p.stderr or "")
        assert p.returncode == 0, out
        md_path = base / "交付" / "测试教材_ch02.md"
        assert md_path.is_file(), out
        text = md_path.read_text(encoding="utf-8")
        assert "## 参考文献" in text, (
            "装配链未生成参考文献节——main() 的接线被摘掉了？\n" + out)
        assert "Insights into Genotype VII" in text, out


# ══════════════════════════════════════════════════════════════════════
# 交叉：相位感知不得削弱 DELIVER 终审能力
# ══════════════════════════════════════════════════════════════════════
class TestDeliverStillStrict:
    """DELIVER 相位必须保持终审严格性。"""

    def test_deliver_phase_reports_all_missing_delivery_artifacts(self):
        """DELIVER ⇒ 溯源表/校稿结论/docx 缺一即 FAIL。"""
        base = _setup()
        _make_workroot(base)     # 只放 md，无溯源表、无 docx
        rc, out = _run_gate(base, phase="DELIVER", strict=True)
        assert rc == 1, out
        for cid in ("4.12", "4.5d", "4.6d"):
            assert any(cid in ln and "✗" in ln for ln in out.splitlines()), \
                f"{cid} 未在 DELIVER 相位判 FAIL：\n{out}"

    def test_stt_gate_deliver_passes_phase_through(self):
        """stt.py gate --phase deliver 须把 DELIVER 相位透传给门禁 4。"""
        base = _setup()
        _make_workroot(base)
        p = subprocess.run(
            [sys.executable, str(REPO / "scripts" / "stt.py"), "gate",
             "--phase", "deliver", "--work-root", str(base), "--chapter", "ch02"],
            capture_output=True, text=True)
        out = (p.stdout or "") + (p.stderr or "")
        assert "早跑豁免" not in out, out
        assert p.returncode == 1, out

    def test_stt_gate_proofread_downgrades_to_warn(self):
        """stt.py gate --phase proofread 须走早跑口径（交付态缺项降 WARN）。"""
        base = _setup()
        _make_workroot(base)
        p = subprocess.run(
            [sys.executable, str(REPO / "scripts" / "stt.py"), "gate",
             "--phase", "proofread", "--work-root", str(base), "--chapter", "ch02"],
            capture_output=True, text=True)
        out = (p.stdout or "") + (p.stderr or "")
        assert "早跑豁免" in out, out
        assert p.returncode == 0, out
