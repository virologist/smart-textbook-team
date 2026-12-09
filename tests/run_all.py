#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run_all.py — 本地全量回归统一入口

本地覆盖：① pytest tests/ 全量（独立 --basetemp，并校验「收集数 == passed+skipped」，
          防漏收新测试却报全绿）② 静态契约评测（计分项数以评测器输出为准）
          ③ 机械门禁（步数以本文件 STEPS 列表为准，静态契约步计入 ②）：
          相位/文档/中立/挂载/引用/链接核验/用例/frontmatter/红道登记/清单同步/
          门禁1/门禁2/门禁3.3（v2.20.9 接入，夹具运行期生成）/
          引用访问状态/门禁3.6 patch/术语表变更（C-03 接入，夹具运行期生成）

判据集说明（诚实声明）：CI harness-gate.yml 另有大量端到端 step，且只单跑少数
pytest 文件（具体以 workflow 实际引用为准）；本文件与 CI 判据集**不完全同源**
（已知待收敛项）。本文件全绿不等于 CI 全绿，反之亦然；发布前仍须看远端 CI 结论。

用法：python3 tests/run_all.py [--fast]   # --fast 跳过 pytest（仅机械门禁+契约）
退出码：0 全绿 | 1 任一失败
"""
from __future__ import annotations

import argparse
import atexit
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _build_gate_fixtures() -> dict:
    """为门禁 1 / 2 / 3.3 + C-03 三新门禁生成确定性夹具（临时目录，运行期重建）。

    ★为何不入库固定样例（三条理由，都是踩过的坑）：
      ① 本仓当前**没有任何 draft / 检索稿样例**入库——新增样例会被「学科中立 /
         静态契约 / 链接核验」等全仓扫描类门禁扫到（绝对路径、学科词、角色团字段
         都会引入误报）；
      ② 门禁 2 的时效性判据（近 10 年占比 ≥80%）依赖**运行年**，写死年份会在
         若干年后自然过期变红（时间炸弹）；
      ③ 夹具内含 `---` frontmatter 与 markdown 表格，放在仓库里也容易被
         「md 链接核验」当成真文档解析。
    故一律 tempfile 生成 + atexit 清理，跨机器/跨次运行结果一致。

    注：本文件各 step 只做**正向冒烟**（命令能跑通且判 PASS）；每个门禁的
    「负例必须红」由 `tests/test_check_gate_*.py` / 三个新门禁各自的 pytest 与
    CI 对应 step 双向实证（C-03 三步在 CI 均为正例 rc=0 + 负例 rc=1/2 + 判据
    id 与诊断串断言），不在此重复（避免同一断言两处维护而漂移）。
    """
    d = Path(tempfile.mkdtemp(prefix="stt-runall-gates-"))
    atexit.register(shutil.rmtree, d, ignore_errors=True)

    # 门禁 1：知识域 + 时数 + 知识块锚点（check_gate_design.py G1.1–G1.3）
    (d / "chapter_design.md").write_text(
        "# 章节设计 ch01\n\n"
        "## 知识域（scope）\n"
        "禽流感病原学、流行病学、防控技术\n\n"
        "## 教学时数\n"
        "时数：4\n\n"
        "## 知识块锚点\n"
        "| 知识块 | 要点 |\n"
        "| --- | --- |\n"
        "| 病原 | AIV 分型 |\n",
        encoding="utf-8")

    # 门禁 2：数据型行全带标签 + 年份取运行年（避免时效性判据过期）
    year = int(__import__("datetime").date.today().year)
    rd = d / "retrieval"
    rd.mkdir()
    (rd / "RETRIEVED.md").write_text(
        "# 检索产物\n\n"
        f"AIV H5N1 在 {year} 年发病率上升 [实]。\n"
        f"{year - 1} 年病死率为 30% [实]。\n"
        f"{year - 2} 年免疫程序覆盖率为 80% [估]。\n",
        encoding="utf-8")

    # 门禁 3.3：draft frontmatter 含三角色角色团（role_id/role_name/examines 齐全）
    (d / "draft.md").write_text(
        "---\n"
        "教材名: 夹具教材\n"
        "章节号: ch01\n"
        "角色团:\n"
        "  - role_id: poultry-pathologist-vet\n"
        "    role_name: 禽病学领域专家\n"
        "    examines: [术语精确性, 因果链完整性, 鉴别点充分性]\n"
        "  - role_id: textbook-senior-editor\n"
        "    role_name: 教材资深编辑\n"
        "    examines: [术语一致性, 引用格式]\n"
        "  - role_id: vocational-edu-adapter\n"
        "    role_name: 学段适配\n"
        "    examines: [学段可消化性]\n"
        "---\n\n"
        "# 第1章 夹具正文\n",
        encoding="utf-8")

    # C-03 ①：引用访问状态——A4 付费墙，正文标注 / 溯源表 / 受限清单三处一致
    (d / "access_draft.md").write_text(
        "---\n教材名: 夹具教材\n章节号: ch01\n---\n"
        "# 正文\n\n"
        "已有研究支持该结论 [引·A4]（PMID:11111111）。\n\n"
        "## 溯源表\n\n"
        "| 标识符 | 访问状态 | 受限原因 | 签字 |\n"
        "|---|---|---|---|\n"
        "| PMID:11111111 | A4 | 付费墙 | 作者 |\n\n"
        "## 受限文献清单\n\n"
        "| 标识符 | 标题 | 受限原因 | 可获取途径 | 签字 |\n"
        "|---|---|---|---|---|\n"
        "| PMID:11111111 | A title | 付费墙 | 馆际互借 | 作者 |\n",
        encoding="utf-8")

    # C-03 ②：门禁 3.6——纯文字 patch，归属者 subject-writer（无标签/编号/术语变更）
    (d / "patch.md").write_text(
        "---\npatch_id: p1\n---\n"
        "# 微改提案\n\n"
        "- 本章介绍病原。\n"
        "+ 该章介绍病原。\n",
        encoding="utf-8")

    # C-03 ③：术语表变更——无变更（表述性黄道的宽松形态）+ 主理人写入。
    # 章节依赖必须 ≥2 章，直接复制仓库内已 git 跟踪的 chapter_deps 夹具到临时目录，
    # 不在仓库内造样例（沿用本函数顶部「不入库固定样例」的三条理由）。
    term_old = d / "term-old.md"
    term_old.write_text(
        "# 术语表\n\n"
        "| 标准写法 | 允许别名 | 禁用写法 | 首次出现 | 来源 |\n"
        "|---|---|---|---|---|\n"
        "| 五维鉴别框架 | 五维框架 | 五维诊断 | ch_01 | 教材自拟 |\n"
        "| 新城疫 | 鸡新城疫 | ND | ch_01 | WOAH |\n",
        encoding="utf-8")
    term_new = d / "term-new.md"
    term_new.write_text(term_old.read_text(encoding="utf-8"), encoding="utf-8")
    term_root = d / "term-work"
    shutil.copytree(REPO / "tests" / "fixtures" / "chapter_deps",
                    term_root / "章节")

    return {"design": str(d / "chapter_design.md"),
            "retrieval": str(rd),
            "draft": str(d / "draft.md"),
            "access_draft": str(d / "access_draft.md"),
            "patch": str(d / "patch.md"),
            "term_old": str(term_old),
            "term_new": str(term_new),
            "term_root": str(term_root)}


_GATE_FIX = _build_gate_fixtures()

STEPS = [
    ("相位一致", [sys.executable, "scripts/check_phase_consistency.py", "--root", str(REPO)]),
    ("文档一致", [sys.executable, "scripts/check_doc_consistency.py", "--root", str(REPO)]),
    ("学科中立", [sys.executable, "scripts/check_domain_neutral.py", "--root", str(REPO)]),
    ("挂载校验", [sys.executable, "scripts/check_external_skills.py", "--work-root", str(REPO)]),
    ("引用一致", [sys.executable, "scripts/check_cross_refs.py", "--root", str(REPO)]),
    ("链接核验", [sys.executable, "scripts/check_md_links.py", "--pkg-root", str(REPO)]),
    ("用例契约", [sys.executable, "scripts/check_test_prompts.py", "--root", str(REPO)]),
    ("frontmatter", [sys.executable, "scripts/check_skill_frontmatter.py", "--root", str(REPO)]),
    # 红道登记 R1-R6：此前仅 stt.py verify 间接调用，本地 STEP 与 CI 都无直接门禁
    ("红道登记", [sys.executable, "scripts/check_redlane_registry.py", "--root", str(REPO)]),
    # M 门禁（跨平台清单同步 33 项）。v2.14.0 实测教训：本文件头注释自称「防本地绿
    # CI 红再现」，但漏收 test_manifest_sync.py，结果 team-lead.md 增容后 README 的
    # KB 声明漂移，本地 run_all 全绿、CI M10c 红——正是本文件承诺要防的事故。
    ("清单同步", [sys.executable, "tests/test_manifest_sync.py"]),
    # 门禁 1 / 2 / 3.3（v2.20.9 接入）：
    #   · 门禁 1 / 2 的脚本早已存在，但此前只被 pytest 间接覆盖——本入口与 CI
    #     都没有独立 step ⇒ 脚本坏了要等有人跑 pytest 才知道；
    #   · 门禁 3.3 在 R-11 前**没有执行体**（check_gate_produce.py 为本次补齐）。
    # 门禁 3 判据执行体口径（原 2026-12-03 两轮实测口径已被 R-11 取代，勿再沿用
    # 「3.1/3.4 至今无机械执行体」「其余四项都有脚本」等旧表述）：
    #   · check_gate_produce.py 是闸口级 SSOT，判 G3.1a / G3.3a–e / G3.4a–d / G3.5；
    #   · G3.1a 整章级数据标签完整率（默认 WARN，--strict 升 FAIL），与节级自查
    #     共用 scripts/_gate_criteria.py 的 find_untagged_data_lines 谓词；
    #   · G3.4a–d 图/表位题注一一对应 + 编号连续，复用 check_manuscript 4.2a/4.2b
    #     （门禁 4 行为零变化）；assemble_sections.py 只判图位**格式**；
    #   · G3.5 checklist ↔ alignment_report 条目 ID 集合勾稽（无 checklist ⇒ N/A）；
    #   · 3.2 净字数仍由 count_net_words.py 判（脚本值唯一权威，writer 自报不作判据）；
    #   · build_manuscript.py 仍不判 3.1/3.4（只做图位↔代码块配对与 orphan 告警）。
    # 夹具来自 _build_gate_fixtures()（tempfile，运行期生成；不入库样例）。
    ("门禁1", [sys.executable, "scripts/check_gate_design.py",
               "--design", _GATE_FIX["design"]]),
    ("门禁2", [sys.executable, "scripts/check_gate_retrieval.py",
               "--design", _GATE_FIX["design"],
               "--retrieval-dir", _GATE_FIX["retrieval"]]),
    ("门禁3.3", [sys.executable, "scripts/check_gate_produce.py",
                 "--draft", _GATE_FIX["draft"]]),
    # C-03（v2.22.0 三新门禁）：此前仅 pytest 覆盖，CI / run_all / stt 三条
    # 生产链路 0 命中——本仓记载过的「脚本存在≠生效」老病一次复发三处。
    # 本入口只做正向冒烟；负向（rc=1 内容不合规 / rc=2 判据未执行 + 判据 id
    # 与诊断串断言）由 CI 对应 step 与各自 pytest 双向兜底。
    ("引用访问状态", [sys.executable, "scripts/check_access_status.py",
                 "--draft", _GATE_FIX["access_draft"]]),
    ("门禁3.6 patch", [sys.executable, "scripts/check_patch.py",
                 "--patch", _GATE_FIX["patch"], "--writer", "subject-writer"]),
    ("术语表变更", [sys.executable, "scripts/term_table_diff.py",
                "--old", _GATE_FIX["term_old"], "--new", _GATE_FIX["term_new"],
                "--work-root", _GATE_FIX["term_root"],
                "--writer", "smart-textbook-team-team-lead"]),
    ("静态契约", [sys.executable, "tests/test_smart_textbook_team.py"]),
]


def run(name: str, cmd: list[str]) -> bool:
    r = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True)
    tail = (r.stdout or r.stderr).strip().splitlines()
    last = tail[-1] if tail else ""
    print(f"  {'✓' if r.returncode == 0 else '✗'} [{name}] rc={r.returncode} {last[:70]}")
    return r.returncode == 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true", help="跳过 pytest 全量")
    args = ap.parse_args()
    print("=" * 62)
    print(f"本地全量回归（{len(STEPS) - 1} 机械门禁 + 静态契约 + pytest 全量；判据集与 CI 不完全同源）")
    print("=" * 62)
    ok = True
    for name, cmd in STEPS:
        ok &= run(name, cmd)
    if not args.fast:
        with tempfile.TemporaryDirectory(prefix="stt-runall-c-") as bt_c, \
             tempfile.TemporaryDirectory(prefix="stt-runall-r-") as bt_r:
            base = [sys.executable, "-m", "pytest", str(REPO / "tests"), "-q", "--disable-warnings"]
            c = subprocess.run(base + ["--collect-only", "--basetemp", bt_c],
                               cwd=REPO, capture_output=True, text=True)
            m = re.search(r"(\d+) tests? collected", c.stdout)
            collected = int(m.group(1)) if m else sum(1 for x in c.stdout.splitlines() if "::" in x)
            r = subprocess.run(base + ["--basetemp", bt_r],
                               cwd=REPO, capture_output=True, text=True)
            pm = re.search(r"(\d+) passed", r.stdout)
            sm = re.search(r"(\d+) skipped", r.stdout)
            passed = int(pm.group(1)) if pm else 0
            skipped = int(sm.group(1)) if sm else 0
            # 防「0 收集 / 漏收新测试仍全绿」：收集数须与 passed+skipped 自洽
            consistent = collected > 0 and r.returncode == 0 and (passed + skipped) == collected
            tail = (r.stdout or "").strip().splitlines()
            print(f"  {'✓' if consistent else '✗'} [pytest 全量] "
                  f"collected={collected} passed={passed} skipped={skipped} | "
                  f"{tail[-1] if tail else ''}")
            ok &= consistent
    print("-" * 62)
    print("全绿" if ok else "存在失败项")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
