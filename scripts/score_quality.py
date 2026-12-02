#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
score_quality.py — R5 质量评分机械化（ADR-05 硬门槛落盘）

==============================================================================
把 R5 五维评分从「LLM 自评散文」落成**结构化文件 + 门禁读取**：
加权总分、80 分红线、权重和校验全部由本脚本机械判定（脚本为 SSOT 权威），
LLM 只负责逐维给分与证据位置（脚本为主、LLM 为辅）。

用法
------------------------------------------------------------------------------
  python3 scripts/score_quality.py --work-root "$WORK_ROOT" --chapter ch01 \\
      --dim 知识严谨性=85 --dim 前沿性=80 --dim 易懂易学=85 \\
      --dim 职业教育适配=80 --dim 规范性=80 \\
      --evidence 运行态/r5-evidence.json

  # 六维/自定义 rubric（profile 配置）：--rubric 传权重 JSON
  python3 scripts/score_quality.py --work-root "$WR" --chapter ch01 \\
      --rubric references/chapter-structure.md --dim ... --evidence ...

输入
------------------------------------------------------------------------------
  --dim 名称=得分   得分 0–100；名称必须与 rubric 维度名完全一致，且一个不缺
  --evidence JSON   {"维度名": ["证据位置", ...]}；每维 ≥1 条证据位置
  --rubric JSON     可选，{"维度名": 权重(0-100)}，权重和必须 = 100；
                    缺省读 references/chapter-structure.md §2 五维表（SSOT）

输出
------------------------------------------------------------------------------
  {WORK_ROOT}/运行态/r5-score.json:
  {
    "chapter": "ch01",
    "dims": {"知识严谨性": {"score": 85.0, "weight": 30, "points": 25.5,
                             "evidence": ["§1.2 [实]（PMID:38960123）"]}, ...},
    "total": 82.75,          # Σ(score×weight)/100
    "weight_sum": 100,
    "verdict": "pass|fail"   # pass ⇔ total≥80 ∧ weight_sum==100 ∧ 每维证据≥1
  }

退出码
------------------------------------------------------------------------------
  0 verdict=pass   1 verdict=fail   2 输入错误（缺维度/未知维度/证据空/rubric 非法）

反伪造
------------------------------------------------------------------------------
  check_manuscript 4.14 独立重算 Σ(维度×权重)/100 与 weight_sum——
  手改 total 或权重和 ≠100 必被拦截；本脚本拒绝产出不自洽文件。
==============================================================================
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# 缺省 rubric（SSOT：references/chapter-structure.md §2 五维质量评分表）
DEFAULT_RUBRIC_PATH = Path(__file__).resolve().parent.parent / "references" / "chapter-structure.md"

# §2 表行：| 知识严谨性 | 30% | ... |
RE_RUBRIC_ROW = re.compile(r"^\|\s*([^|]+?)\s*\|\s*(\d+)\s*%?\s*\|", re.M)

# ★N3（2026-12-02）：rubric SSOT **自检键集**。
# 病史：原实现只做「正则匹配到几行就收几行」，表格格式一漂移（去掉 % 号 /
#   权重写成小数 / §2 标题改名）就**静默返回空字典**——不抛异常、不告警。
#   而 score_quality.py 主流程判「解析为空 ⇒ exit 2」（fail-closed），
#   check_manuscript.py 的 4.14f 却把它当成「自定义维度集 ⇒ N/A 放行」，
#   两处口径撕裂 ⇒ 4.14f（唯一能拦「权重此消彼长但 total 自洽」篡改的判据）
#   在 SSOT 失效时**静默假绿**。
# 本常量给出期望五维键集：解析结果与之不符 ⇒ 抛 RubricError（判据失效 ≠ 通过）。
EXPECTED_RUBRIC_DIMS = ("知识严谨性", "前沿性", "易懂易学", "职业教育适配", "规范性")


class RubricError(Exception):
    """rubric SSOT 不可用（解析为空 / 键集不符 / 权重和 ≠100）。

    刻意与「用户自定义 rubric」分开：自定义走 `--rubric` 显式传入，
    由 load_rubric_file() 单独处理；此处只针对**默认 SSOT** 的解析失败。
    """


def load_default_rubric(path: Path = DEFAULT_RUBRIC_PATH) -> dict[str, int]:
    """解析 chapter-structure.md §2 五维表 → {维度名: 权重}（权重为整数百分点）。

    ★N3 fail-closed：解析结果必须与 EXPECTED_RUBRIC_DIMS 键集**完全一致**
      且权重和 == 100，否则抛 RubricError——绝不静默返回空字典或残缺字典。
      「判据失效」必须显式失败，不能降级成 N/A 放行。
    """
    text = path.read_text(encoding="utf-8")
    m = re.search(r"^##\s*2\..*?$([\s\S]*?)^##\s", text + "\n## ", re.M)
    if not m:
        raise RubricError(
            f"chapter-structure.md §2 小节定位失败（『## 2.』标题不存在或格式漂移）: {path}")
    section = m.group(1)
    rubric: dict[str, int] = {}
    for name, weight in RE_RUBRIC_ROW.findall(section):
        name = name.strip()
        if name in ("维度", "---") or set(name) <= {"-", " "}:
            continue
        rubric[name] = int(weight)
    # ── 自检：键集 + 权重和 ──
    if not rubric:
        raise RubricError(
            f"chapter-structure.md §2 五维表解析为空（rubric SSOT 失效）: {path}")
    got = set(rubric)
    want = set(EXPECTED_RUBRIC_DIMS)
    if got != want:
        raise RubricError(
            f"rubric 维度键集与期望不符（缺 {sorted(want - got)} / 多 {sorted(got - want)}）: {path}")
    wsum = sum(rubric.values())
    if wsum != 100:
        raise RubricError(f"rubric 权重和 = {wsum}（应为 100）: {path}")
    return rubric


def load_rubric_file(path: Path) -> dict[str, int]:
    """--rubric JSON：{"维度名": 权重}。值须为 int/float 百分点。"""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data:
        raise ValueError("--rubric 须为非空 JSON 对象 {维度名: 权重}")
    out: dict[str, int] = {}
    for k, v in data.items():
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            raise ValueError(f"--rubric 权重非数值: {k}={v!r}")
        out[str(k)] = int(v)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="R5 五维质量评分机械化（ADR-05）")
    ap.add_argument("--work-root", required=True)
    ap.add_argument("--chapter", required=True)
    ap.add_argument("--dim", action="append", required=True, default=[],
                    metavar="名称=得分",
                    help="逐维得分（0–100），可重复传；须覆盖 rubric 全部维度")
    ap.add_argument("--evidence", required=True,
                    help="证据 JSON 路径：{\"维度名\": [\"位置\", ...]}，每维 ≥1 条")
    ap.add_argument("--rubric", default=None,
                    help="自定义权重 JSON（缺省读 chapter-structure.md §2 五维表）")
    args = ap.parse_args()

    # ── rubric（维度列表 + 权重，SSOT）──
    if args.rubric:
        try:
            rubric = load_rubric_file(Path(args.rubric).expanduser())
        except (OSError, ValueError, json.JSONDecodeError) as e:
            print(f"[ERROR] --rubric 不可用: {e}", file=sys.stderr)
            return 2
    else:
        try:
            rubric = load_default_rubric()
        except (RubricError, OSError, UnicodeDecodeError) as e:
            # ★N3：默认 rubric 解析失败 ⇒ fail-closed（exit 2）。
            # 旧实现靠「load_default_rubric 返回空字典」来判失败——但那函数
            # 静默返回 {} 而不抛异常，导致下游把「SSOT 失效」与「用户用了
            # 自定义维度集」混为一谈。现在解析器直接抛 RubricError。
            print(f"[ERROR] chapter-structure.md §2 五维表解析失败"
                  f"（rubric SSOT 失效）: {e}", file=sys.stderr)
            return 2

    # ── --dim 解析：名称=得分 ──
    scores: dict[str, float] = {}
    for spec in args.dim:
        if "=" not in spec:
            print(f"[ERROR] --dim 格式应为 名称=得分: {spec!r}", file=sys.stderr)
            return 2
        name, _, raw = spec.partition("=")
        name = name.strip()
        try:
            score = float(raw.strip())
        except ValueError:
            print(f"[ERROR] --dim 得分非数值: {spec!r}", file=sys.stderr)
            return 2
        if not (0 <= score <= 100):
            print(f"[ERROR] --dim 得分超出 0–100: {spec!r}", file=sys.stderr)
            return 2
        if name in scores:
            print(f"[ERROR] --dim 维度重复: {name}", file=sys.stderr)
            return 2
        scores[name] = score

    missing = sorted(set(rubric) - set(scores))
    extra = sorted(set(scores) - set(rubric))
    if missing or extra:
        print(f"[ERROR] 维度集合不匹配 rubric（缺 {missing} / 多 {extra}）",
              file=sys.stderr)
        return 2

    # ── 证据：每维 ≥1 条位置 ──
    ev_path = Path(args.evidence).expanduser()
    if not ev_path.is_file():
        print(f"[ERROR] 证据文件不存在: {ev_path}", file=sys.stderr)
        return 2
    try:
        evidence = json.loads(ev_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"[ERROR] 证据文件不是合法 JSON: {e}", file=sys.stderr)
        return 2
    if not isinstance(evidence, dict):
        print("[ERROR] 证据文件须为 {维度名: [位置, ...]}", file=sys.stderr)
        return 2
    ev_missing = [d for d in rubric
                  if not evidence.get(d) or
                  (isinstance(evidence[d], list) and not any(str(x).strip() for x in evidence[d]))]
    if ev_missing:
        print(f"[ERROR] 以下维度缺证据位置（每维 ≥1）: {ev_missing}", file=sys.stderr)
        return 2

    # ── 机械判定（脚本为 SSOT 权威）──
    dims: dict[str, dict] = {}
    weighted = 0.0
    for name, weight in rubric.items():
        score = scores[name]
        points = score * weight / 100.0
        weighted += points
        dims[name] = {
            "score": score,
            "weight": weight,
            "points": round(points, 4),
            "evidence": [str(x) for x in evidence[name]],
        }

    weight_sum = sum(rubric.values())
    total = round(weighted, 4)
    verdict = "pass" if (weight_sum == 100 and total >= 80 and not ev_missing) else "fail"

    out = {
        "chapter": args.chapter,
        "dims": dims,
        "total": total,
        "weight_sum": weight_sum,
        "verdict": verdict,
    }

    out_dir = Path(args.work_root).expanduser() / "运行态"
    out_dir.mkdir(parents=True, exist_ok=True)
    # ★G2（v2.10）：双落盘——运行态 SSOT（门禁 4.14 消费）+ 章节契约路径
    # （member-contracts examiner must_produce 的默认路径；编排者漏传 --produce
    #   时评分不再静默无处可寻，contract_check 按契约路径必查）。
    out_file = out_dir / "r5-score.json"
    out_file.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    contract_file = (Path(args.work_root).expanduser() / "章节" / args.chapter
                     / "review" / "r5_score.json")
    try:
        contract_file.parent.mkdir(parents=True, exist_ok=True)
        contract_file.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
        print(f"OK  r5_score.json (契约路径) → {contract_file}")
    except OSError as e:
        # 契约路径写失败不阻塞主产物——主产物（运行态 SSOT）已成功；显式告警不静默
        print(f"[WARN] 契约路径 r5_score.json 写入失败（不阻塞，主产物已落运行态）: {e}",
              file=sys.stderr)

    print(f"OK  r5-score.json → {out_file}")
    print(f"R5_TOTAL={total}")
    print(f"R5_WEIGHT_SUM={weight_sum}")
    print(f"R5_VERDICT={verdict}")
    return 0 if verdict == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
