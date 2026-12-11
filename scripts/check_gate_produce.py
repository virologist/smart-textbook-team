#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_gate_produce.py — 门禁 3（PRODUCE 后 · 内容闸口）确定性 linter

==============================================================================
判据 SSOT（唯一权威源，改判据先改此处并同步本文件的判据注释）：
  skills/textbook-pipeline-workflow/SKILL.md:499-504（门禁 3 表）
  skills/textbook-pipeline-workflow/SKILL.md:591-602（门禁 3.5 专业规范挂载点）
  references/role-assembly.md:88（§7「声明格式（draft frontmatter 强制）」）
  组装算法：references/role-assembly.md:48-54（§5「组装算法」）
  命名约定：references/role-assembly.md:43-46（§4「命名约定」）

判据拆分（一个判据 = 一个可机械观察点，便于定位返修位置）：
  G3.1a 数据标签完整率（行级）：含数值触发词的正文陈述必须带
        `[实]/[估]/[引]/[待核实]`；与 assemble_sections 节级自查同源。
        默认 WARN（存量章节防集体变红），--strict 切 FAIL。
  G3.3a frontmatter 含 `角色团:` 且为非空列表（SKILL.md:503「含 `角色团:`」）
  G3.3b 每项 `role_id` 存在且为 kebab-case
        （正则口径 = role-assembly.md:43「小写 kebab-case」+ :46「禁止下划线 /
         泛名 / 中英混排」；`^[a-z0-9]+(-[a-z0-9]+)*$` 恰好排除下划线、
         空格、大写、中文与首尾/连续连字符）
  G3.3c 每项 `role_name` 存在且非空（SKILL.md:503）
  G3.3d 每项 `examines` 存在且 ≥1 项（SKILL.md:503「≥1 项」+ §5 第 5 条）
  G3.3e `examines` 元素均为非空字符串
        （防 `examines: [""]` / `[null]` / `[术语精确性, ""]` 这类「项数够了
          但实质为空」的蒙混——§5 第 5 条要的是「可观察维度」，空串不是维度）
  G3.4a–d 图/表位题注一一对应 + 编号连续（复用 check_manuscript 4.2a/4.2b）：
        a=图位题注对应，b=图题注连续，c=表位题注对应，d=表题注连续。
  G3.5 checklist 条目 ID 集合 ↔ alignment_report 勾稽（纯集合运算）；
        无 checklist ⇒ N/A 且不阻塞（SKILL.md:597/601）。

★口径澄清（务必先读，否则后人会给本脚本加错判据）：
  references/role-assembly.md:54（§5 第 5 条）原文：
    「每角色 examines ≥1 项可观察维度（…**全空 = 无效声明 → blocking**；
      声明 3 项但未覆盖 4 标准维**不构成 FAIL**——覆盖面由 examiner 4 维兜底…）。
      原『≥3 项否则 blocking』与该条款矛盾，废止」
  故本脚本**刻意不判**以下两项：
    ① 不判「examines 项数 ≥3」——该旧口径已被 §5 第 5 条明确废止；
    ② 不判「4 标准维（术语精确性 / 因果链完整性 / 鉴别点充分性 / 学段可消化性）
       全覆盖」——role-assembly.md:36 末段明确「角色团的 examines 是额外视角，
       **不替代** 4 维兜底…未覆盖某标准维不构成 FAIL」。
  加任何一条都会把合法声明判红（误伤），这条注释就是防线。

退出码（与 check_gate_design.py / check_gate_retrieval.py 同口径）：
  0 全部 PASS（可含 WARN / N/A）
  1 存在 FAIL（内容不合规：无 frontmatter / 角色团缺或空 / 角色字段不全 /
    --strict 下标签缺失 / 图题注断号 / checklist 未勾稽 …）
  2 输入缺失或判据失效（文件不存在 / 读不出 / PyYAML 不可用 / YAML 语法错误 /
    profile 读不出）

★为何「判据依赖不可用」一律 exit 2 而不是放行（PK-GATE-02 / PK-GATE-01 纪律）：
  PyYAML 缺失时若静默跳过 YAML 类判据，脚本会照常打印「结论：全部通过」——
  把「判据没跑」伪装成「角色团声明合格」，这正是本仓最危险的假绿形态
  （`.harness-kb/learnings.md`「反模式」节：读端吞异常 / 判据零命中照样绿灯）。
  YAML 语法错误同理：既不能判 PASS（结构没读到），也不能判 FAIL（内容是否合规
  未知），只能判「判据未执行」。宁可红，不可错绿。

★读端纪律：走 `_common.read_text()` 三态契约（str / None=不存在 / ReadError=读不出），
  不用 `errors="ignore"`，不 `except: return ""`——见 _common.py:11-46 与
  learnings.md「读端吞异常当空文件」。

用法：
  python3 scripts/check_gate_produce.py --draft 章节/ch01/draft.md
  python3 scripts/check_gate_produce.py --draft 章节/ch01/draft.md --json
  python3 scripts/check_gate_produce.py --draft 章节/ch01/draft.md --strict
  python3 scripts/check_gate_produce.py --draft 章节/ch01/draft.md \
      --checklist 章节/ch01/standards_checklist.md \
      --alignment-report 章节/ch01/review/alignment_report.md
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# 读端三态契约 SSOT（F3 v2.20.4）：只 import 共享函数，不另抄一份读文件逻辑
# （PK-PROP-01：同源缺陷的多副本修复必须收敛到 SSOT，否则必然复发）
from _common import ReadError, read_text  # noqa: E402
# R-11：门禁 3 判据口径 SSOT（3.1 / 3.4 / 3.5 与节级、门禁 4 共用）
from _gate_criteria import (  # noqa: E402
    find_untagged_data_lines, caption_criteria, slot_criteria,
    extract_item_ids, missing_checklist_ids,
    RE_DATA_TAG,
)
from _profile_loader import (  # noqa: E402
    load_section7, load_section7_whitelist, read_discipline,
)

# role_id 命名口径（role-assembly.md:43）：小写 kebab-case（连字符）。
# 该正则同时排除：下划线（domain_expert）、空格与大写（Textbook Editor）、
# 中文泛名（领域专家）、首尾/连续连字符（`-a` / `a--b`）——与 §4 命名约定一一对应。
RE_ROLE_ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

# frontmatter 切分：与 assemble_sections.py:66 的 RE_FRONTMATTER 同形
# （「`---` 开头 + 非贪婪捕获 + 闭合 `---`」），仅两处差异且都只放宽不收紧：
#   ① 允许行尾 CRLF（Windows 侧写的 draft 不应因换行符被判「无 frontmatter」）；
#   ② 闭合行后允许文件结束（`(?:\r?\n|\Z)`）——旧形要求闭合 `---` 后必须换行，
#      若 frontmatter 恰好在 EOF 收尾会被误判成「没有 frontmatter」。
# 保持同形的意义：门禁与写作链对「frontmatter 从哪到哪」的理解必须一致，
# 否则会出现「writer 认为有、门禁认为没有」的口径分裂（C-05 类病灶）。
RE_FRONTMATTER = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.S)

# 判据名（打印用，与 SKILL.md 的表述对齐）
# ★P0-3（2026-12-11）：G3.4a–d 的判据名同步改口径——
#   旧名「每个图位都有对应图题注」是**执行体跑偏**时的名字（题注校验归门禁 4），
#   文档声明的是「图表位与习题位编号连续」⇒ 判据名向文档对齐。
# ★P0-5：G3.1a 判据名去掉「（无标签率=0）」——该括注与 detail 矛盾
#   （无标签率=0 时判据应 PASS，但缺标签时又会 FAIL）；
#   实际比率由**动态渲染**的「数据标签完整率 {n_lab}/{n_trig}」给出（见 _crit 的 name 覆盖）。
NAMES = {
    "G3.1a": "数据标签完整率",
    "G3.3a": "角色团已声明且非空",
    "G3.3b": "role_id 存在且为 kebab-case",
    "G3.3c": "role_name 存在且非空",
    "G3.3d": "examines 存在且 ≥1 项",
    "G3.3e": "examines 元素均非空字符串",
    "G3.4a": "图表位编号格式合法（{章}-{序}）",
    "G3.4b": "图表位编号连续（步长 1，无跳号）",
    "G3.4c": "习题位编号格式合法且全章流水号连续",
    "G3.4d": "图表位/习题位齐备（无则 N/A）",
    "G3.5": "checklist 条目均在 alignment_report 中被勾稽",
}

G34_IDS = ("G3.4a", "G3.4b", "G3.4c", "G3.4d")

# G3.3a 不成立时，b–e 的统一话术：判据「不成立」而不是「通过」
_NOT_EVALUABLE = "判据不成立：角色团未声明或为空，无从判定（不是通过）"


def _crit(cid: str, passed: bool, detail: str, level: str | None = None,
          name: str | None = None) -> dict:
    """构造单条判据结果（字段与 check_gate_design.py:63-67 同形，便于汇总层复用）。

    level 仅新判据使用：WARN（默认观察期）/ FAIL（--strict）/ N/A（无 checklist）。
    旧字段 id/name/pass/detail 保持不变，既有消费方无需改。

    ★P0-5：新增 `name` 覆盖参数——G3.1a 的判据名须渲染实测分子/分母，
    静态 NAMES 里那条「无标签率=0」不含实测值，读者无法判断覆盖规模。
    """
    out = {"id": cid, "name": name or NAMES[cid], "pass": bool(passed),
           "detail": detail}
    if level:
        out["level"] = level
    return out


def _label_coverage(body: str, triggers: list[str] | None = None) -> tuple[int, int]:
    """返回 (已带标签的数值陈述行数, 数值陈述总行数)。

    分母 = 命中「学科触发词 或 数字+百分号」的**正文陈述行**（与
    `find_untagged_data_lines` 的命中集合同口径，且同样排除图表位行 /
    Markdown 表格行 / 元信息段）——否则分子分母口径不一致，
    渲染出的完整率是假的。
    """
    from _gate_criteria import _meta_section_line_ranges, RE_FIG_SLOT_LINE, \
        RE_TABLE_ROW_LINE, RE_HEADING_LINE, RE_PERCENT

    triggers = triggers or []
    meta_ranges = _meta_section_line_ranges(body)
    total = labeled = 0
    for i, line in enumerate(body.splitlines(), 1):
        if RE_HEADING_LINE.match(line):
            continue
        if RE_FIG_SLOT_LINE.match(line) or RE_TABLE_ROW_LINE.match(line):
            continue
        if any(a <= i <= b for a, b in meta_ranges):
            continue
        hit = any(t and t in line for t in triggers) or bool(RE_PERCENT.search(line))
        if not hit:
            continue
        total += 1
        if RE_DATA_TAG.search(line):
            labeled += 1
    return labeled, total


def _all_not_evaluable(reason: str) -> list:
    """G3.3a 失败时产出 b–e 四条「判据不成立」，避免它们被记成 PASS（假绿）。"""
    detail = f"{_NOT_EVALUABLE}（{reason}）"
    return [_crit(cid, False, detail) for cid in ("G3.3b", "G3.3c", "G3.3d", "G3.3e")]


def _blank(v) -> bool:
    """空白判定：None / 非字符串 / 去空白后为空串，三者都算「空」。"""
    return not isinstance(v, str) or not v.strip()


def _role_criteria(text: str, yaml) -> tuple[list, str | None]:
    """G3.3a–e 的唯一实现（从原 check() 原样上提，行为零变化）。"""
    # ── G3.3a：frontmatter 含 `角色团:` 且为非空列表 ─────────────────
    m = RE_FRONTMATTER.match(text)
    if m is None:
        # 无 frontmatter 属「内容不合规」，不是「判据失效」⇒ FAIL（exit 1）
        results = [_crit("G3.3a", False,
                         "文件开头无 frontmatter（未找到以 `---` 起止的 YAML 块）")]
        results += _all_not_evaluable("无 frontmatter")
        return results, None

    try:
        data = yaml.safe_load(m.group(1))
    except yaml.YAMLError as e:
        # 语法错误：结构没读到，既不能判 PASS 也不能判 FAIL ⇒ 判据未执行（exit 2）
        return [], f"frontmatter YAML 解析失败，判据未执行：{e}"

    if data is None:
        # 空 frontmatter（`---\n---`）：等价于没声明任何键
        results = [_crit("G3.3a", False, "frontmatter 为空，无 `角色团:` 键")]
        results += _all_not_evaluable("frontmatter 为空")
        return results, None

    if not isinstance(data, dict):
        # 顶层不是键值映射（如误写成列表 / 纯量）：同样视为「无 角色团 声明」
        results = [_crit("G3.3a", False,
                         f"frontmatter 顶层不是键值映射（实为 {type(data).__name__}），"
                         "无 `角色团:` 键")]
        results += _all_not_evaluable("frontmatter 结构异常")
        return results, None

    if "角色团" not in data:
        results = [_crit("G3.3a", False, "frontmatter 缺 `角色团:` 键")]
        results += _all_not_evaluable("缺 `角色团:` 键")
        return results, None

    roles = data["角色团"]
    if not isinstance(roles, list):
        results = [_crit("G3.3a", False,
                         f"`角色团:` 须为列表（实为 {type(roles).__name__}）")]
        results += _all_not_evaluable("`角色团:` 不是列表")
        return results, None

    if not roles:
        results = [_crit("G3.3a", False, "`角色团:` 为空列表（0 个角色）")]
        results += _all_not_evaluable("`角色团:` 为空列表")
        return results, None

    # ── G3.3b–e：逐角色核对 role_id / role_name / examines ────────────
    # 逐条问题累积成列表，detail 里点名「第几项(role_id)」，让返修者能直接定位。
    bad_b: list[str] = []   # role_id 缺失 / 非 kebab-case
    bad_c: list[str] = []   # role_name 缺失 / 空白
    bad_d: list[str] = []   # examines 缺失 / 非列表 / 空列表
    bad_e: list[str] = []   # examines 元素空白 / 非字符串

    for idx, item in enumerate(roles, start=1):
        if not isinstance(item, dict):
            # 整项不是键值映射（写成纯字符串等）：三条字段判据同时不成立
            label = f"第 {idx} 项"
            reason = f"{label} 不是键值映射（实为 {type(item).__name__}）"
            bad_b.append(f"{reason}，无 role_id")
            bad_c.append(f"{reason}，无 role_name")
            bad_d.append(f"{reason}，无 examines")
            continue

        # role_id：先判存在、再判类型、最后判格式（三种 FAIL 的返修动作不同，
        # detail 必须能区分——否则返修者拿到一句笼统的「role_id 不合规」还得自己猜）
        rid = item.get("role_id")
        label = f"第 {idx} 项"
        if rid is None:
            bad_b.append(f"{label} 缺 role_id")
        elif not isinstance(rid, str):
            bad_b.append(f"{label} role_id 须为字符串（实为 {type(rid).__name__}）")
        elif not rid.strip():
            bad_b.append(f"{label} role_id 为空白")
        elif not RE_ROLE_ID.match(rid.strip()):
            bad_b.append(f"{label} role_id={rid!r} 非 kebab-case"
                         "（须小写字母/数字，连字符分隔，禁下划线·空格·大写·中文）")
        else:
            # role_id 合规时把 label 换成可读标识，后续 detail 更易定位
            label = f"第 {idx} 项({rid.strip()})"

        # role_name：存在且非空（SKILL.md:503「每角色必带 … role_name」）
        rname = item.get("role_name")
        if rname is None:
            bad_c.append(f"{label} 缺 role_name")
        elif not isinstance(rname, str):
            bad_c.append(f"{label} role_name 须为字符串（实为 {type(rname).__name__}）")
        elif not rname.strip():
            bad_c.append(f"{label} role_name 为空白")

        # examines：存在 + 是列表 + ≥1 项（§5 第 5 条：全空 = 无效声明 → blocking）
        ex = item.get("examines")
        if ex is None:
            bad_d.append(f"{label} 缺 examines")
        elif not isinstance(ex, list):
            bad_d.append(f"{label} examines 须为列表（实为 {type(ex).__name__}）")
        elif not ex:
            bad_d.append(f"{label} examines 为空列表（≥1 项方可，全空 = 无效声明）")
        else:
            # 元素级核对：项数够了但内容为空（[""]/ [null] / [术语精确性, ""]）
            # 仍不是「可观察维度」⇒ G3.3e FAIL（防「项数蒙混」）
            blanks = [f"第 {i} 个元素" for i, v in enumerate(ex, start=1) if _blank(v)]
            if blanks:
                bad_e.append(f"{label} examines 含空白/非字符串元素：{'、'.join(blanks)}")

    n = len(roles)
    return [
        _crit("G3.3a", True, f"已声明角色团 {n} 个角色"),
        _crit("G3.3b", not bad_b,
              f"{n} 个角色的 role_id 均为 kebab-case" if not bad_b else "；".join(bad_b)),
        _crit("G3.3c", not bad_c,
              f"{n} 个角色的 role_name 均非空" if not bad_c else "；".join(bad_c)),
        _crit("G3.3d", not bad_d,
              f"{n} 个角色的 examines 均 ≥1 项" if not bad_d else "；".join(bad_d)),
        _crit("G3.3e", not bad_e,
              "examines 元素均为非空字符串" if not bad_e else "；".join(bad_e)),
    ], None


def _infer_work_root(draft_path: str) -> Path:
    """`{WORK_ROOT}/章节/ch##/draft.md` → WORK_ROOT；其它布局退回 draft 所在目录。"""
    p = Path(draft_path).resolve()
    if p.parent.name.startswith("ch") and p.parent.parent.name == "章节":
        return p.parent.parent.parent
    return p.parent


def _load_triggers(draft_path: str) -> list[str]:
    """3.1 学科触发词：profile §7（与 assemble_sections 三级查找同源）。"""
    p = Path(draft_path).resolve()
    chapter = p.parent.name if p.parent.name.startswith("ch") else None
    work_root = _infer_work_root(draft_path)
    discipline = read_discipline(work_root, chapter=chapter)
    return load_section7(work_root, discipline, "number_triggers")


def _load_whitelist(draft_path: str) -> list[str]:
    """3.1 触发词白名单：profile §7 `trigger_whitelist`（★P0-5）。

    白名单词命中的行**不算数值陈述**（典型是表格列标题 / 清单条目名）。
    读不到 ⇒ 空列表（**不放宽**判据，只是不额外豁免）。
    """
    p = Path(draft_path).resolve()
    chapter = p.parent.name if p.parent.name.startswith("ch") else None
    work_root = _infer_work_root(draft_path)
    discipline = read_discipline(work_root, chapter=chapter)
    return load_section7_whitelist(work_root, discipline)


def _checklist_crit(draft_path: str, checklist: str | None,
                    alignment_report: str | None) -> dict:
    """G3.5：checklist ↔ alignment_report 条目 ID 集合勾稽（无 checklist ⇒ N/A）。"""
    base = Path(draft_path).resolve().parent
    ck_path = Path(checklist) if checklist else base / "standards_checklist.md"
    ar_path = Path(alignment_report) if alignment_report else base / "review" / "alignment_report.md"

    ck_text = read_text(ck_path)
    if ck_text is None:
        return _crit("G3.5", True,
                     "无 standards_checklist.md，按 SKILL.md:597/601 判 N/A（不阻塞）",
                     level="N/A")

    ids = extract_item_ids(ck_text)
    if not ids:
        # agents/standards-alignment.md：checklist 空 ⇒ 上报主理人，不默认放行
        return _crit("G3.5", False, "checklist 存在但无可判定的条目 ID（不得默认放行）")

    ar_text = read_text(ar_path)
    if ar_text is None:
        return _crit("G3.5", False,
                     f"checklist 有 {len(ids)} 条目，但 alignment_report 缺失：{ar_path}")

    missing = missing_checklist_ids(ck_text, ar_text)
    if missing:
        return _crit("G3.5", False,
                     f"{len(missing)} 个 checklist 条目未在 alignment_report 中被勾稽: "
                     f"{missing}")
    return _crit("G3.5", True, f"{len(ids)} 个条目均已在 alignment_report 中被引用")


def check(draft_path: str, *, strict: bool = False,
          triggers: list[str] | None = None,
          checklist: str | None = None,
          alignment_report: str | None = None) -> dict:
    """判 draft 的门禁 3：G3.1a / G3.3a–e / G3.4a–d / G3.5。

    返回 dict：{ok, exit, criteria[], error?}
      · error 存在 ⇒ 判据未执行（exit 2），调用方必须显式报错，不得当成「全过」
      · 否则 criteria 为 11 条判据，exit = 0/1；G3.1a 的 WARN 不影响 ok
    """
    # ── 读端（三态契约）────────────────────────────────────────────────
    try:
        text = read_text(draft_path)
    except ReadError as e:
        # 路径存在但读不出（权限 / 非 UTF-8 / 误传目录）：判据没跑 ⇒ exit 2
        return {"ok": False, "exit": 2, "criteria": [],
                "error": f"draft 读取失败，判据未执行：{e}"}
    if text is None:
        # 文件不存在：输入缺失 ⇒ exit 2（不得落到「0 项未通过」伪装成全过）
        return {"ok": False, "exit": 2, "criteria": [],
                "error": f"draft 文件不存在：{draft_path}"}

    # ── YAML 依赖：缺失即显式失败（禁止静默跳过判据）──────────────────
    try:
        import yaml
    except ImportError:
        return {"ok": False, "exit": 2, "criteria": [],
                "error": "PyYAML 不可用，判据未执行（G3.3 须解析 YAML frontmatter；"
                         "请 pip install PyYAML）"}

    # ── G3.3a–e（原实现，行为零变化）─────────────────────────────────
    role_results, error = _role_criteria(text, yaml)
    if error:
        return {"ok": False, "exit": 2, "criteria": [], "error": error}
    results = list(role_results)

    # ── G3.1a：整章级数据标签完整率（与节级自查共用 SSOT 谓词）────────
    fm = RE_FRONTMATTER.match(text)
    body = text[fm.end():] if fm else text
    try:
        eff_triggers = triggers if triggers is not None else _load_triggers(draft_path)
        eff_whitelist = _load_whitelist(draft_path)
    except ReadError as e:
        return {"ok": False, "exit": 2, "criteria": [],
                "error": f"学科 profile 读取失败，G3.1a 判据未执行：{e}"}
    untagged = find_untagged_data_lines(body, eff_triggers, eff_whitelist)
    # ── ★P0-5：判据名动态渲染「数据标签完整率 {n_lab}/{n_trig}」──
    #   病灶：旧判据名恒为「数据标签完整率（无标签率=0）」——**不含实测值**，
    #   读者无法从门禁输出判断「这条判据到底覆盖了多少行」，
    #   也无法区分「全书 0 条陈述」与「全书 400 条陈述且全覆盖」。
    #   现渲染实测分子/分母，判据名本身即携带证据。
    n_lab, n_trig = _label_coverage(body, eff_triggers)
    crit_name = f"数据标签完整率 {n_lab}/{n_trig}"
    if untagged:
        detail = (f"{len(untagged)} 行数值陈述缺数据标签（正文行号: {untagged[:20]}"
                  f"{'…' if len(untagged) > 20 else ''}）")
        if not strict:
            detail += "；默认 WARN 观察期，--strict 转 FAIL"
        level = "FAIL" if strict else "WARN"
        g31 = _crit("G3.1a", False, detail, level=level, name=crit_name)
    else:
        g31 = _crit("G3.1a", True,
                    "数值陈述均已带 [实]/[估]/[引]/[待核实] 标签", name=crit_name)

    # ── G3.4a–d：★P0-3 相位对齐——改判文档声明的口径 ─────────────────
    #   文档（textbook-pipeline-workflow SKILL.md:504）判据 3.4 =
    #     「图表位与习题位编号连续」；
    #   旧执行体判「每个图位都有对应图题注」⇒ 题注（VISUALIZE 相位产出）
    #   在 PRODUCE 相位天然缺失 ⇒ 真实稿恒 FAIL ⇒ 门禁 3 一次通过率 0%。
    #   现改判编号连续 + 格式合法；题注一一对应移交门禁 4（交付相位）。
    slots = slot_criteria(text)
    g34 = [_crit(cid, slots[cid]["pass"], slots[cid]["detail"]) for cid in G34_IDS]

    # ── G3.5：checklist 集合勾稽（缺席 ⇒ N/A 且 rc=0）────────────────
    try:
        g35 = _checklist_crit(draft_path, checklist, alignment_report)
    except ReadError as e:
        return {"ok": False, "exit": 2, "criteria": [],
                "error": f"checklist 读取失败，G3.5 判据未执行：{e}"}

    return _summarize([g31] + results + g34 + [g35])


def _summarize(results: list) -> dict:
    """汇总：FAIL 判据 ⇒ ok=False / exit=1；WARN 与 N/A 不使 ok=False。"""
    failed = [r for r in results if not r["pass"] and r.get("level") != "WARN"]
    warned = [r for r in results if r.get("level") == "WARN"]
    return {
        "ok": not failed,
        "exit": 0 if not failed else 1,
        "passed": len([r for r in results if r["pass"]]),
        "total": len(results),
        "warned": len(warned),
        "criteria": results,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="门禁 3（PRODUCE 后内容闸口）linter")
    ap.add_argument("--draft", required=True, help="draft.md 路径（含 YAML frontmatter）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--strict", action="store_true",
                    help="G3.1a 缺标签由 WARN 升为 FAIL（默认 WARN 只提示不阻塞）")
    ap.add_argument("--triggers", default=None,
                    help="覆盖 G3.1a 学科触发词（逗号分隔）；缺省读 profile §7")
    ap.add_argument("--checklist", default=None,
                    help="standards_checklist.md 路径；缺省取 draft 同目录")
    ap.add_argument("--alignment-report", default=None,
                    help="alignment_report.md 路径；缺省取 draft 同目录 review/")
    args = ap.parse_args()

    rep = check(args.draft, strict=args.strict,
                triggers=[t for t in (args.triggers or "").split(",") if t.strip()] or None,
                checklist=args.checklist,
                alignment_report=args.alignment_report)
    # 输入缺失 / 判据失效必须显式报错并退出 2，禁止落到空 criteria 上打印
    # 「全部通过」——那会把「判据没跑」在文字上伪装成「判据全过」（静默吞错）。
    if "error" in rep:
        sys.stderr.write(f"[check_gate_produce] {rep['error']}\n")
        return int(rep.get("exit", 2))
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(f"门禁 3 检查：{args.draft}")
        for r in rep["criteria"]:
            mark = r.get("level") or ("PASS" if r["pass"] else "FAIL")
            print(f"  [{mark}] {r['id']} {r['name']} — {r['detail']}")
        failed_n = len([r for r in rep["criteria"]
                        if not r["pass"] and r.get("level") != "WARN"])
        verdict = "全部通过" if not failed_n else f"{failed_n} 项未通过"
        if rep.get("warned"):
            verdict += f"（{rep['warned']} 项警告）"
        print(f"结论：{verdict}")
    return int(rep.get("exit", 2))


if __name__ == "__main__":
    sys.exit(main())
