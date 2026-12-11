#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_candidate_pool.py — ★P2-2 LEARN 候补池路径与命名合规（轻判据）

病灶（方案 P2-2「触发原因」）：
  规范是 `学习/候补/{日期}_{ch##}_候补.yaml`；实际历史目录是
  `学习/le候补/2026-10-15_xxx_候补.yaml`（**拼音残留** + **文件名无 ch##**）。
  v2.22.2 的 test F35a 已拦「le候补」目录名，但**文件名不含 ch## 仍无约束**
  ⇒ 候补条目无法按章节机械检索（LEARN 态可被机械检索率 0%）。

判据：
  C1.1 候补池目录名合规：不得含拼音残留（`le候补`）⇒ 规范为 `学习/候补/`
  C1.2 候补文件名含 ch##：`{日期}_{ch##}_候补.yaml`
       （日期 = YYYY-MM-DD；ch## = ch + 两位数字）
  C1.3 候补 yaml 必含 chapter 字段且与文件名 ch## 一致（防文件名与内容脱节）

⚠ 读端契约（P0-4）：走 `_common.read_text()` 三态契约。
  读不出 ⇒ 抛 ReadError ⇒ main 转 exit 2「判据未执行」，
  不得降级为空串放行（空串 ⇒ 零命中 ⇒ 假绿）。

退出码：0 全部 PASS（可含 WARN）/ 1 存在 FAIL / 2 输入缺失或判据自身失效
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ReadError, read_text  # noqa: E402  F3/P0-4：读端 SSOT

#: 规范候补池目录名（相对工作根）
CANON_DIR = ('学习', '候补')

#: 规范文件名模板：{日期}_{ch##}_候补.yaml
#: 合法章节归属：ch## （真实章节）或 self-evo（自我进化留档，SKILL §3）
RE_CHAPTER_TOKEN = r'(?:ch\d{2}|self-evo)'

RE_CAND_NAME = re.compile(
    r'^(?P<date>\d{4}-\d{2}-\d{2})_'
    r'(?P<ch>' + RE_CHAPTER_TOKEN + r')_'
    r'(?P<topic>.+?)_候补\.yaml$')


def check(work_root: str) -> dict:
    """检查候补池目录与文件名合规。返回结论字典。"""
    root = Path(work_root).expanduser()
    learn_dir = root / '学习'
    if not learn_dir.is_dir():
        # 候补池不存在 ⇒ 合规（没有违规项），但要说明
        return {
            'ok': True, 'exit': 0, 'passed': 3, 'total': 3,
            'criteria': [
                {'id': 'C1.1', 'name': '候补池目录名合规', 'pass': True,
                 'detail': f'未发现 {learn_dir}（无候补池，跳过）'},
                {'id': 'C1.2', 'name': '候补文件名含 ch##', 'pass': True,
                 'detail': '无候补文件，跳过'},
                {'id': 'C1.3', 'name': '候补 yaml chapter 与文件名一致', 'pass': True,
                 'detail': '无候补文件，跳过'},
            ],
            'candidates': [],
        }

    # ── 收集候补文件（含历史拼音残留目录）──
    cands: list[Path] = []
    legacy_dirs: list[str] = []
    for d in sorted(learn_dir.iterdir()):
        if not d.is_dir():
            continue
        if d.name != CANON_DIR[1]:
            legacy_dirs.append(str(d.relative_to(root)))
        cands.extend(sorted(d.glob('*.yaml')))
    # 兼容：**直接**放在 学习/ 下的 yaml（未分目录）
    cands.extend(sorted(p for p in learn_dir.glob('*.yaml')))

    results = []

    # ── C1.1 目录名合规 ──
    dir_ok = not legacy_dirs
    results.append({
        'id': 'C1.1', 'name': '候补池目录名合规',
        'pass': dir_ok,
        'detail': (f'规范目录 {CANON_DIR[0]}/{CANON_DIR[1]} 存在'
                   if (root / CANON_DIR[0] / CANON_DIR[1]).is_dir()
                   else f'未发现规范目录 {CANON_DIR[0]}/{CANON_DIR[1]}')
                  + ('' if dir_ok else
                     f'；发现非规范目录（拼音残留等）：{legacy_dirs}'),
    })

    # ── C1.2 文件名含 ch## 且符合模板 ──
    bad_names = []
    for p in cands:
        if not RE_CAND_NAME.match(p.name):
            bad_names.append(str(p.relative_to(root)))
    name_ok = not bad_names
    results.append({
        'id': 'C1.2', 'name': '候补文件名含 ch##',
        'pass': name_ok,
        'detail': (f'{len(cands)} 个候补文件名全部符合 '
                   f'{{日期}}_{{ch##}}_候补.yaml' if name_ok else
                   f'{len(bad_names)}/{len(cands)} 个文件名不合规'
                   f'（须含 ch## 且符合模板）：{bad_names}'),
    })

    # ── C1.3 yaml 内 chapter 字段与文件名一致 ──
    # ⚠ 独立检查（批次四自测发现的假绿）：早期版本在此处依赖 C1.2 的
    #   正则命中，不合规文件名直接 `continue` ⇒ 6 个**根本没有 chapter
    #   字段**的 yaml 反而被判「一致」PASS。⇒ 本判据必须逐个 yaml 检查。
    mismatch = []
    missing_field = []
    read_errors = []
    for p in cands:
        m = RE_CAND_NAME.match(p.name)
        name_ch = m.group('ch') if m else None
        try:
            text = read_text(p)
        except ReadError as e:
            read_errors.append(str(e))
            continue
        if text is None:
            continue
        cm = re.search(r'^\s*chapter\s*[:：]\s*(\S+)', text, re.M)
        if cm is None:
            missing_field.append(str(p.relative_to(root)))
            continue
        declared = cm.group(1).strip()
        if name_ch is None:
            # 文件名不合模板 ⇒ 无法比对章节，只校验 chapter 字段本身合法
            if not re.fullmatch(RE_CHAPTER_TOKEN, declared):
                mismatch.append(f'{p.relative_to(root)}: chapter={declared}（非法归属）')
            continue
        if declared != name_ch:
            mismatch.append(f'{p.relative_to(root)}: 文件名={name_ch} '
                            f'内容={declared}')
    if read_errors:
        # 读不出 ⇒ 判据未执行，不能判 PASS
        raise ReadError('；'.join(read_errors))
    ch_ok = not mismatch and not missing_field
    _detail_parts = []
    if missing_field:
        _detail_parts.append(f'{len(missing_field)} 个候补缺 chapter 字段：'
                             f'{missing_field}')
    if mismatch:
        _detail_parts.append(f'{len(mismatch)} 处不一致：{mismatch}')
    results.append({
        'id': 'C1.3', 'name': '候补 yaml chapter 与文件名一致',
        'pass': ch_ok,
        'detail': (f'{len(cands)} 个候补的 chapter 字段与文件名章节归属一致'
                   if ch_ok else '；'.join(_detail_parts)),
    })

    failed = [r for r in results if not r['pass']]
    return {
        'ok': len(failed) == 0,
        'exit': 0 if len(failed) == 0 else 1,
        'passed': len(results) - len(failed),
        'total': len(results),
        'criteria': results,
        'candidates': [str(p.relative_to(root)) for p in cands],
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        description='LEARN 候补池路径与命名合规（轻判据）')
    ap.add_argument('--work-root', required=True, help='WORK_ROOT 根目录')
    ap.add_argument('--json', action='store_true', help='输出 JSON')
    args = ap.parse_args()

    try:
        rep = check(args.work_root)
    except ReadError as e:
        sys.stderr.write(f"[check_candidate_pool] 读取失败（判据未执行）：{e}\n")
        return 2
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(f"候补池合规检查：{args.work_root}")
        for r in rep['criteria']:
            mark = 'PASS' if r['pass'] else 'FAIL'
            print(f"  [{mark}] {r['id']} {r['name']} — {r['detail']}")
        failed_n = len([r for r in rep['criteria'] if not r['pass']])
        print(f"结论：{'全部通过' if rep['ok'] else f'{failed_n} 项未通过'}")
    return int(rep.get('exit', 2))


if __name__ == '__main__':
    sys.exit(main())
