#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
stt.py — 智能教材编写天团 统一 CLI 入口（改造批次，2026-11-10）

==============================================================================
消除 team-lead 中重复 5 遍的 EXPERT_DIR 兜底逻辑 + 分散的门禁调用 + 手抄 spawn
装配长串命令。本 CLI 从自身 __file__ 派生专家包根（比 `for r in .workbuddy
.codebuddy` 兜底循环更稳，且不依赖 cwd / 环境变量），对外暴露收敛子命令：

  stt env                          打印解析到的包根与关键路径（诊断用）
  stt gate  --phase <P> ...        按相位调用对应门禁脚本
                                   支持：design / retrieve / produce /
                                         proofread / cross / consistency / governance
                                   produce 相位含**两条**判据：门禁 3.2（净字数 ±5%）
                                   + 门禁 3.3（角色团声明完整），串联执行不短路
                                   governance 是**CLI 门禁组**而非 13 态流水线新增相位
                                   （W6「不新增相位」纪律不变）：引用访问状态 / 门禁 3.6
                                   patch 边界 / 术语表变更影响面三条判据串联不短路
  stt spawn --member <id> ...      封装 assemble_spawn_prompt.py（成员人设注入）
                                   ★P1-5：给了 --work-root/--chapter 时，
                                   派单前**强制** advisory 消费检查，
                                   有未处置 ⇒ 阻断（不产出任务包）
  stt net-words --target <n> <f>   封装 count_net_words.py（门禁 3.2）
  stt verify [--root <pkg>]        跑 4 项静态一致性检查（doc/phase/frontmatter/红道登记）

设计原则：
  · 薄封装：本 CLI 只负责「解析包根 + 派发」，不重写既有脚本逻辑，零回归风险。
  · 包根解析：PKG = dirname(__file__) 的父目录；EXPERT_DIR 环境变量可覆盖。
    这比 team-lead 里 `for r in "$HOME/.workbuddy" "$HOME/.codebuddy"` 兜底循环
    更稳——脚本被哪种方式调用都能定位到自己所在包。
  · 退出码：0 全通过（可含 WARN）/ 1 存在 FAIL / 2 输入缺失或判据自身失效。

用法示例：
  python3 "$EXPERT_DIR/scripts/stt.py" env
  python3 scripts/stt.py gate --phase design --work-root "$WORK_ROOT" --chapter ch01
  python3 scripts/stt.py gate --phase produce --target 12000 --file 章节/ch01/draft.md
  python3 scripts/stt.py gate --phase proofread --work-root "$WORK_ROOT" --chapter ch01 --strict
  python3 scripts/stt.py gate --phase governance --access-draft 章节/ch01/draft.md \\
      --patch 章节/ch01/patches/p1.md --writer subject-writer \\
      --old 学科标准/术语表.old.md --new 学科标准/术语表.md \\
      --work-root "$WORK_ROOT" --term-writer smart-textbook-team-team-lead
  python3 scripts/stt.py spawn --member subject-writer --task-id ch01-PRODUCE-R1 \
      --task-file 章节/ch01/task_pkg.md --run-dir 运行态/.harness-runs/ch01-PRODUCE-R1 --check-task-package
  python3 scripts/stt.py verify --root .
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(_HERE)  # scripts/ 的父目录 = 专家包根


def _merge_rc(rc: int, c: int) -> int:
    """合并串联判据的退出码：数值最大者胜出（0 < 1 < 2 < 3）。

    为什么不能用旧式 `or` 合并（NEW-03 / R-3，2026-12-04 实测）：
      `or` 保留**首个**非零码。前一条判据内容不合规 (1)、后一条判据自身
      没跑 (2) 时返回 1，把 fail-closed 信号「判据未执行」掩盖成普通内容
      失败，下游据此重试只会追错方向。

    调用纪律：保持两行式——先 `c = _run(...)` 存结果，再
    `rc = _merge_rc(rc, c)`。让每条判据的执行点可见、可被测试逐条断言。
    """
    return max(int(rc), int(c))


def resolve_expert_dir() -> str:
    """包根解析：环境变量优先，否则用脚本自身所在包的父目录。"""
    return os.environ.get("EXPERT_DIR") or PKG


def _script(name: str) -> str:
    return os.path.join(_HERE, name)


def _run(script: str, args: list[str], expert_dir: str | None = None) -> int:
    """运行一个同包脚本，透传 stdout/stderr，返回其退出码。

    R-B5（2026-11-23 复测）：被调脚本缺失（安装态被裁剪/宿主 cache 不完整）时
    原先报解释器原话「can't open file ...」，定位成本高。现前置存在性检查，
    给中文诊断 + 独立退出码 3（与 0/1/2 业务码区分）。

    ★v2.20.9 flush（单点修，非逐处）：父进程的 print 在**管道/CI 日志**下是块
    缓冲，而子进程的 stdout 直接写管道 ⇒ 不 flush 时「=== 脚本名 ===」段标题
    会**排在子进程输出之后**，多门禁串联（produce 的 3.2+3.3、consistency 的
    4 个检查器）读起来像「报错归属错段」。在派发前统一 flush 一次，
    所有调用点同时受益（不在每个 print 上各加一处 flush，避免漏点）。
    """
    path = _script(script)
    if not os.path.isfile(path):
        print(f"ERROR  门禁脚本缺失: scripts/{script}（安装态不完整？请重装或"
              f"校验安装态: python3 scripts/install_state_check.py）", file=sys.stderr)
        return 3
    cmd = [sys.executable, path, *args]
    env = dict(os.environ)
    if expert_dir:
        env["EXPERT_DIR"] = expert_dir
    sys.stdout.flush()
    sys.stderr.flush()
    return subprocess.call(cmd, env=env)


def _chapter_dir(work_root: str, chapter: str) -> str:
    return os.path.join(work_root, "章节", chapter)


# ── 各相位门禁的脚本映射（SSOT：team-lead 全局路径约定 + pipeline 门禁定义）──
# design   → check_gate_design.py    （门禁 1：知识域均有检索计划 / 时数≥1 / 含知识块锚点）
# retrieve → check_gate_retrieval.py （门禁 2：覆盖率/冲突率/时效性）
# produce  → count_net_words.py + check_gate_produce.py
#            （门禁 3.2 净字数 ±5% / 门禁 3.3 角色团声明完整，两条串联执行）
# proofread→ check_manuscript.py     （门禁 4：书稿交付校验 --strict）
# cross    → check_cross_chapter.py  （跨章 6 项）
# consistency → 静态契约 + 相位 + skill frontmatter + 红道登记（聚合）
# governance → check_access_status.py + check_patch.py + term_table_diff.py
#              （C-03 三新门禁 CLI 组，三条串联执行、不短路；非流水线新增相位）


def cmd_env(args: argparse.Namespace) -> int:
    ed = resolve_expert_dir()
    print(f"EXPERT_DIR (resolved) : {ed}")
    print(f"scripts dir          : {_HERE}")
    print(f"assemble_spawn_prompt: {'存在' if os.path.isfile(_script('assemble_spawn_prompt.py')) else '缺失'}")
    print(f"check_gate_design    : {'存在' if os.path.isfile(_script('check_gate_design.py')) else '缺失'}")
    print(f"check_gate_retrieval : {'存在' if os.path.isfile(_script('check_gate_retrieval.py')) else '缺失'}")
    # v2.20.9：produce 相位新增 3.3 执行体 ⇒ 安装态裁剪时先在此看见「缺失」，
    # 而不是等到 gate --phase produce 拿到 rc=3 才发现（诊断提前一步）
    print(f"check_gate_produce   : {'存在' if os.path.isfile(_script('check_gate_produce.py')) else '缺失'}")
    print(f"check_redlane_registry: {'存在' if os.path.isfile(_script('check_redlane_registry.py')) else '缺失'}")
    # C-03：三新门禁此前只在 pytest 出现；安装态裁剪时也要能在此先看见「缺失」
    for name in ("check_access_status.py", "check_patch.py", "term_table_diff.py"):
        print(f"{name.replace('.py', ''):24s}: "
              f"{'存在' if os.path.isfile(_script(name)) else '缺失'}")
    return 0


def _run_consistency(root: str) -> int:
    """consistency 与 verify 共用的静态一致性检查集合（消除逐字重复实现）。"""
    rc = 0
    for s, a in (
        ("check_doc_consistency.py", ["--root", root]),
        ("check_phase_consistency.py", ["--root", root]),
        ("check_skill_frontmatter.py", ["--root", root]),
        ("check_redlane_registry.py", ["--root", root]),
    ):
        print(f"\n=== {s} ===")
        c = _run(s, a)
        rc = _merge_rc(rc, c)
    return rc


def cmd_gate(args: argparse.Namespace) -> int:
    phase = args.phase.lower()
    strict = not args.no_strict
    work_root = args.work_root
    chapter = args.chapter

    if phase in ("design", "specify"):
        if not work_root or not chapter:
            sys.stderr.write("[gate:design] 需要 --work-root 与 --chapter\n")
            return 2
        design = os.path.join(_chapter_dir(work_root, chapter), "chapter_design.md")
        return _run("check_gate_design.py", ["--design", design])

    if phase in ("retrieve", "retrieval"):
        if not work_root or not chapter:
            sys.stderr.write("[gate:retrieve] 需要 --work-root 与 --chapter\n")
            return 2
        retrieval_dir = os.path.join(work_root, "知识库", "retrieval")
        design = os.path.join(_chapter_dir(work_root, chapter), "chapter_design.md")
        # 门禁 2 的冲突项恒为 WARN 交人工裁决，不设严格模式（原 --strict 为死参数）
        return _run("check_gate_retrieval.py",
                    ["--design", design, "--retrieval-dir", retrieval_dir])

    if phase == "produce":
        if not args.target or not args.file:
            sys.stderr.write("[gate:produce] 需要 --target <目标字数> 与 --file <draft.md>\n")
            return 2
        # ★v2.20.9：produce 相位是**两条**判据——3.2 净字数 ±5% 与 3.3 角色团声明完整。
        #   此前只派发 count_net_words.py（3.2），check_gate_produce.py 虽已存在、
        #   虽已接入 CI 与 run_all，但**真实流水线主入口不校验 3.3** ⇒ 脚本等于
        #   没生效。这正是本仓记载过的老病（CHANGELOG：agent_ci_gate.py「脚本存在
        #   但零执行点」；同源判据「只有测试引用、无生产执行点」）。
        #   串联而非短路（与同文件 _run_consistency() 同范式）：
        #   前一条红了仍跑后一条，否则 writer 修完字数再撞角色团，白多一轮返修。
        #   ⚠️ 保持两行式（先 _run 存 c 再合并），让每条判据执行点可见。
        #   历史实现曾把旧式 `or` 与 `_run(...)` 写在同一行，命中 Python
        #   **短路求值**：rc 已为 1 时 _run 根本不执行 ⇒ 3.3 永远不在
        #   3.2 失败时运行，正是本条改动要消灭的「脚本存在但没生效」。
        #   本轮由 test_stt_gate_produce_32_fail_still_runs_33 卡住该缺陷。
        #   NEW-03（2026-12-04）：合并改走 _merge_rc（取数值最大），
        #   2（判据未执行）不再被前一条的 1（内容不合规）掩盖。
        rc = 0
        print("\n=== count_net_words.py（门禁 3.2 净字数 ±5%）===")
        c = _run("count_net_words.py", ["--target", str(args.target), args.file])
        rc = _merge_rc(rc, c)
        print("\n=== check_gate_produce.py（门禁 3.3 角色团声明完整）===")
        c = _run("check_gate_produce.py", ["--draft", args.file])
        rc = _merge_rc(rc, c)
        return rc

    if phase in ("proofread", "deliver"):
        if not work_root or not chapter:
            sys.stderr.write("[gate:proofread] 需要 --work-root 与 --chapter\n")
            return 2
        extra = ["--strict"] if strict else []
        # ★P0-4（2026-12-11）：把当前相位透传给门禁 4。
        #   deliver 相位 = 终审，全部判据按 FAIL 语义；
        #   proofread 相位 = 中途跑，「尚未发生的交付态缺项」（docx 未出、
        #   溯源表未转写…）降级 WARN，避免中途诊断恒假红。
        #   ★ 口径不写死：proofread 用真实相位名 PROOFREAD-R4（相位 SSOT 见
        #   progress.PHASE_ORDER），deliver 用 DELIVER。
        crit_phase = "DELIVER" if phase == "deliver" else "PROOFREAD-R4"
        return _run("check_manuscript.py",
                    ["--work-root", work_root, "--chapter", chapter,
                     "--phase", crit_phase, *extra])

    if phase == "cross":
        affected = args.affected_from or chapter
        if not work_root or not affected:
            sys.stderr.write("[gate:cross] 需要 --work-root 与 --chapter/--affected-from\n")
            return 2
        extra = ["--strict"] if strict else []
        return _run("check_cross_chapter.py",
                    ["--work-root", work_root, "--affected-from", affected, *extra])

    if phase == "learn":
        # ★P2-2（方案改动③）：check_gate 增「候补文件名合规」轻判据。
        #   病灶：learn-protocol 只规定了写入路径，**没有任何机械执行点**
        #   ⇒ 候补文件名不含 ch## 时无人拦截（与本仓老病同源：
        #   「脚本存在但零执行点」）。
        #   本相位把候选池合规检查接进生产 CLI，使门禁有真实触发路径。
        if not work_root:
            sys.stderr.write("[gate:learn] 需要 --work-root\n")
            return 2
        return _run("check_candidate_pool.py", ["--work-root", work_root])

    if phase == "consistency":
        return _run_consistency(args.root or ".")

    if phase == "governance":
        # C-03：三新门禁此前只在 pytest 出现，生产 CLI 零执行点。此处按
        # produce 的 3.2+3.3 范式串联：先 _run 存 c 再 _merge_rc 合并，
        # 前一条红了右侧仍执行（NEW-03 教训：禁止 `rc = rc or _run(...)` 短路）。
        required = (
            ("--access-draft", args.access_draft),
            ("--patch", args.patch),
            ("--writer", args.writer),
            ("--old", args.old),
            ("--new", args.new),
            ("--work-root", args.work_root),
            ("--term-writer", args.term_writer),
        )
        missing = [flag for flag, value in required if not value]
        if missing:
            sys.stderr.write(
                f"[gate:governance] 需要 {' '.join(missing)}（输入缺失不得当成门禁通过）\n")
            return 2
        access_args = ["--draft", args.access_draft]
        if args.restricted_list:
            access_args += ["--restricted-list", args.restricted_list]
        patch_args = ["--patch", args.patch, "--writer", args.writer]
        if args.term_table:
            patch_args += ["--term-table", args.term_table]
        if args.max_bytes is not None:
            patch_args += ["--max-bytes", str(args.max_bytes)]
        term_args = ["--old", args.old, "--new", args.new,
                     "--work-root", args.work_root, "--writer", args.term_writer]
        if args.signoff:
            term_args += ["--signoff", args.signoff]
        rc = 0
        print("\n=== check_access_status.py（引用访问状态 AS-0～AS-4）===")
        c = _run("check_access_status.py", access_args)
        rc = _merge_rc(rc, c)
        print("\n=== check_patch.py（门禁 3.6 patch 边界 P3.6-1～5）===")
        c = _run("check_patch.py", patch_args)
        rc = _merge_rc(rc, c)
        print("\n=== term_table_diff.py（术语表变更影响面 TT-1～TT-4）===")
        c = _run("term_table_diff.py", term_args)
        rc = _merge_rc(rc, c)
        return rc

    sys.stderr.write(
        f"[gate] 未知相位：{phase}"
        "（支持 design/retrieve/produce/proofread/cross/learn/consistency/governance）\n")
    return 2


def _check_advisory_gate(work_root: str, chapter: str, phase: str) -> int:
    """★P1-5 派单前 advisory 强制消费检查（方案 P1-5 改动② / 验证方法②）。

    病灶：R1 报告 advisory-4 要求「R2 前派 gap-retrieval」，但 R2 任务包未派，
    R2 = 纯扩写。主理人未消费 advisory，**也无任何机制提示**。

    本函数把「派单前必须读台账；有未处置 advisory ⇒ 强制说明处置结论」
    变成**可执行拦截**：未处置 ⇒ 非零退出，spawn 不执行（不产出任务包）。
    有未处置时按方案要求打印派单指令模板，让主理人照抄处置结论。

    返回：0 = 可派单；1 = 有未处置 advisory（已阻断）；2 = 输入缺失。
    """
    if not work_root or not chapter:
        # 拿不到 work-root/chapter ⇒ 无法判定；**不静默放行**（fail-closed），
        # 但这是调用方没给上下文，按 usage 错误处理（2），不当作「无 advisory」。
        sys.stderr.write(
            "[spawn:advisory] 需要 --work-root 与 --chapter 才能做派单前"
            "advisory 检查（方案 P1-5：派单前必须读台账）\n")
        return 2
    return _run("check_advisory_disposition.py",
                ["--work-root", work_root, "--chapter", chapter,
                 "--phase", phase or ""])


def _write_injected_task(task_file: str, task_text: str, clause: str) -> str:
    """把 NEED_INPUT 条款追加到任务包副本（不改原文件），返回临时文件路径。

    ★ 原任务包**不被修改**——注入只发生在本次派单的临时副本上，
      避免「派一次单就把任务包永久改掉」的副作用。
    """
    import tempfile
    fd, tmp = tempfile.mkstemp(prefix='stt_taskpkg_', suffix='.md')
    with os.fdopen(fd, 'w', encoding='utf-8') as fh:
        fh.write(task_text.rstrip() + "\n" + clause + "\n")
    return tmp


def cmd_spawn(args: argparse.Namespace) -> int:
    """封装 assemble_spawn_prompt.py（其自身会解析联邦 shared-core / vendor 兜底）。

    ★P1-5：派单前**强制** advisory 检查 —— 有未处置 advisory ⇒ 阻断，
    不产出任务包。逃生阀 `--advisory-override`（须同时给 `--advisory-reason`），
    用于主理人显式判断「本轮不消费」的例外场景，且必留理由。
    """
    # ── P1-5 派单前闸门（先于 assemble） ──
    if args.work_root and args.chapter:
        if args.advisory_override:
            if not args.advisory_reason:
                sys.stderr.write(
                    "[spawn:advisory] --advisory-override 必须同时给"
                    "--advisory-reason（例外放行必留理由，方案 P1-5）\n")
                return 2
            print(f"[spawn:advisory] 例外放行（override）：{args.advisory_reason}")
        else:
            print("\n=== P1-5 派单前 advisory 检查 ===")
            rc = _check_advisory_gate(args.work_root, args.chapter,
                                      args.phase or "")
            if rc != 0:
                print("\n❌ 派单被阻断：存在未处置 advisory（方案 P1-5 改动②）")
                print("   请先处置（record_trace.py --advisory-disposition）"
                      "或显式 --advisory-override --advisory-reason 说明例外。")
                return 1 if rc == 1 else 2

    # ── ★P2-4 改动③：任务包 5 项输入检查 + NEED_INPUT 条款注入 ──────────
    #   协议 SSOT：references/clarification-protocol.md（人读）
    #   机械 SSOT：scripts/_clarification.py（唯一机器可读副本）
    task_file = args.task_file
    tmp_injected = None
    try:
        task_text = ""
        if task_file and os.path.isfile(task_file):
            with open(task_file, encoding='utf-8') as fh:
                task_text = fh.read()
        if task_text.strip():
            sys.path.insert(0, _HERE)
            from _clarification import (  # noqa: E402 — 同目录 SSOT
                build_need_input_clause, check_task_inputs,
            )
            _ci = check_task_inputs(task_text)
            if not _ci['ok']:
                _clause = build_need_input_clause(_ci['missing'])
                print(f"\n=== P2-4 需求澄清前置检查 ===")
                print(f"5 项输入缺 {len(_ci['missing'])} 项：{_ci['missing']}")
                print("→ 已在任务包尾部注入 NEED_INPUT 条款（成员不得猜测式开工）")
                tmp_injected = _write_injected_task(task_file, task_text, _clause)
                task_file = tmp_injected
            else:
                print(f"\n=== P2-4 需求澄清前置检查 ===")
                print(f"5 项输入齐备：{_ci['declared']}（跳过澄清，按协议 §2）")
    except Exception as e:      # noqa: BLE001 — 闸门自身失效不得阻断派单
        print(f"[spawn:clarification] 5 项输入检查未能执行（{type(e).__name__}: {e}）"
              f"——按协议 §4 不猜测，但也不阻断派单（提示主理人人工确认）",
              file=sys.stderr)

    base = ["--member", args.member, "--task-id", args.task_id, "--task-file", task_file]
    if args.run_dir:
        base += ["--run-dir", args.run_dir]
    if args.check_task_package:
        base += ["--check-task-package"]
    if args.out:
        base += ["--out", args.out]
    try:
        return _run("assemble_spawn_prompt.py", base)
    finally:
        if tmp_injected and os.path.isfile(tmp_injected):
            try:
                os.unlink(tmp_injected)
            except OSError:
                pass


def cmd_net_words(args: argparse.Namespace) -> int:
    return _run("count_net_words.py", ["--target", str(args.target), args.file])


def cmd_verify(args: argparse.Namespace) -> int:
    return _run_consistency(args.root or ".")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="stt", description="智能教材编写天团 统一 CLI 入口")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("env", help="打印解析到的包根与关键路径").set_defaults(func=cmd_env)

    g = sub.add_parser("gate", help="按相位调用对应门禁脚本")
    g.add_argument("--phase", required=True,
                   help="design/retrieve/produce/proofread/cross/learn/consistency/governance")
    g.add_argument("--work-root", help="WORK_ROOT 工作根目录")
    g.add_argument("--chapter", help="章节号，如 ch01")
    g.add_argument("--target", type=int, help="produce 门禁的目标净字数")
    g.add_argument("--file", help="produce 门禁的 draft.md 路径（与 --work-root/--chapter 二选一）")
    g.add_argument("--strict", action="store_true",
                   help="（兼容保留）严格模式现为默认；存在 FAIL 即非零退出")
    g.add_argument("--no-strict", action="store_true",
                   help="关闭默认严格模式，仅报告不阻塞（调试用）")
    g.add_argument("--affected-from", help="cross 相位修订起始章；缺省回退 --chapter")
    g.add_argument("--root", help="consistency 的包根（默认 .）")
    # governance 门禁组（C-03）：三新门禁必填输入 + 可选增强；与 produce 的
    # --file/--target 分离，避免两个相位对同一 flag 赋予不同语义。
    g.add_argument("--access-draft", help="governance：引用访问状态门禁的 draft.md")
    g.add_argument("--restricted-list", help="governance：可选的书末受限文献清单")
    g.add_argument("--patch", help="governance：门禁 3.6 的 patch 文件路径")
    g.add_argument("--writer", help="governance：patch 写者成员 ID（patches/** 归属判定）")
    g.add_argument("--term-table", help="governance：可选的 patch 术语表（给了才判 P3.6-4）")
    g.add_argument("--max-bytes", type=int, help="governance：patch 体积上限（默认 4096）")
    g.add_argument("--old", help="governance：旧术语表路径")
    g.add_argument("--new", help="governance：新术语表路径")
    g.add_argument("--term-writer", help="governance：术语表写者（TT-1 须为 team-lead）")
    g.add_argument("--signoff", help="governance：定义性红道的人工签字")
    g.set_defaults(func=cmd_gate)

    s = sub.add_parser("spawn", help="封装 assemble_spawn_prompt.py（成员人设注入）")
    s.add_argument("--member", required=True)
    s.add_argument("--task-id", required=True)
    s.add_argument("--task-file", required=True)
    s.add_argument("--run-dir", default=None)
    s.add_argument("--check-task-package", action="store_true")
    s.add_argument("--out", default=None)
    # ── ★P1-5 派单前 advisory 闸门参数 ──
    s.add_argument("--work-root", default=None,
                   help="WORK_ROOT 根目录（给了则启用 P1-5 派单前 advisory 检查）")
    s.add_argument("--chapter", default=None,
                   help="章节号，如 ch08（P1-5 检查需要）")
    s.add_argument("--phase", default=None,
                   help="下一轮轮次（如 PRODUCE-R2），用于 gap-retrieval 提示")
    s.add_argument("--advisory-override", action="store_true",
                   help="例外放行：跳过 advisory 阻断（须同时给 --advisory-reason）")
    s.add_argument("--advisory-reason", default=None,
                   help="例外放行理由（--advisory-override 时必填）")
    s.set_defaults(func=cmd_spawn)

    n = sub.add_parser("net-words", help="封装 count_net_words.py（门禁 3.2）")
    n.add_argument("--target", type=int, required=True, help="目标净字数")
    n.add_argument("file", help="draft.md 路径")
    n.set_defaults(func=cmd_net_words)

    v = sub.add_parser("verify", help="跑全量静态契约 + 门禁一致性 + 红道登记")
    v.add_argument("--root", default=".", help="包根（默认 .）")
    v.set_defaults(func=cmd_verify)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
