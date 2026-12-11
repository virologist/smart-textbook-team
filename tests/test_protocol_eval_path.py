#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""protocol_eval 路径自注入回归（★v2.23.0，CI 实测暴露）。

病灶：`scripts/protocol_eval.py` 的 `routing-scale-consistency` 组件内
`from trace_schema import ...`，但模块自身**未**把 scripts/ 注入 sys.path。
本地 pytest 因收集路径巧合能过；CI 严格环境 ⇒
  ModuleNotFoundError: No module named 'trace_schema'
  ⇒ 4 个 PE-RS-* 用例全部「评测执行异常」⇒ 协议评测门禁红。

★为什么必须用 subprocess：在 pytest 进程内 `scripts/` 早已进了 sys.path
（被其它测试 import 过），直接调 `pe.run_cases()` 一定通过 ——
那测的是「本地巧合」，不是「模块自洽」。只有在**干净解释器**里跑，
才能复现 CI 的真实条件。
"""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

PKG_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = PKG_ROOT / 'scripts'


class TestProtocolEvalSelfContainedPath:
    """纯净解释器下 protocol_eval 必须能自行解析依赖。"""

    def test_runs_in_clean_interpreter(self, tmp_path):
        """cwd=/tmp + 无 PYTHONPATH ⇒ 仍须 42/42 全绿。"""
        probe = tmp_path / 'probe.py'
        probe.write_text(textwrap.dedent(f"""
            import importlib.util, sys
            from pathlib import Path
            SCRIPTS = Path({str(SCRIPTS)!r})
            # 起点校验：trace_schema 此刻必须不可导入（否则测的不是干净环境）
            try:
                import trace_schema  # noqa: F401
                print("ENV_DIRTY"); sys.exit(9)
            except ModuleNotFoundError:
                pass
            spec = importlib.util.spec_from_file_location(
                'pe_probe', SCRIPTS / 'protocol_eval.py')
            pe = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(pe)
            report = pe.run_cases(pe.builtin_cases())
            print(f"total={{report['total']}} failed={{report['failed']}}")
            for f in report['failures']:
                print("FAIL", f['id'], f['detail'])
            sys.exit(0 if report['failed'] == 0 else 1)
        """), encoding='utf-8')

        env = dict(os.environ)
        env.pop('PYTHONPATH', None)          # 清空路径注入
        env['PYTHONSAFEPATH'] = '1'          # 禁止 cwd 自动入 path
        r = subprocess.run([sys.executable, str(probe)],
                           cwd=str(tmp_path), env=env,
                           capture_output=True, text=True, timeout=180)
        out = (r.stdout or '') + (r.stderr or '')
        assert 'ENV_DIRTY' not in out, (
            '探针起点不干净（trace_schema 本不该可导入）⇒ 测的不是 CI 条件')
        assert r.returncode == 0, f'纯净解释器下 protocol_eval 自检失败：\n{out[-2500:]}'
        assert 'failed=0' in out, f'内置用例集有失败：\n{out[-2500:]}'

    def test_module_injects_scripts_dir(self):
        """源码层断言：模块导入期就把 scripts/ 注入 sys.path。"""
        src = (SCRIPTS / 'protocol_eval.py').read_text(encoding='utf-8')
        assert 'sys.path.insert' in src, (
            'protocol_eval.py 未做 sys.path 自注入 ⇒ CI 会 ModuleNotFoundError')
        # 注入必须发生在 SCRIPT_DIR 定义之后
        i_dir = src.index('SCRIPT_DIR = Path(__file__).resolve().parent')
        i_ins = src.index('sys.path.insert')
        assert i_ins > i_dir, 'sys.path 注入位置在 SCRIPT_DIR 定义之前（无效）'


class TestNegativeControl:
    """PK-TEST-01：摘掉 sys.path 注入 ⇒ 纯净解释器下必须红。"""

    def test_negative_control_without_path_injection(self, tmp_path):
        src = (SCRIPTS / 'protocol_eval.py').read_text(encoding='utf-8')
        anchor = ('if str(SCRIPT_DIR) not in sys.path:\n'
                  '    sys.path.insert(0, str(SCRIPT_DIR))\n')
        assert anchor in src, '注入块锚点未命中（实现已变，负控制需同步）'
        broken = src.replace(anchor, '')
        assert broken != src, '负控制未生效'

        broken_path = tmp_path / 'broken_pe.py'
        broken_path.write_text(broken, encoding='utf-8')

        probe = tmp_path / 'probe2.py'
        probe.write_text(textwrap.dedent(f"""
            import importlib.util, sys
            from pathlib import Path
            spec = importlib.util.spec_from_file_location(
                'pe_broken', Path({str(broken_path)!r}))
            pe = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(pe)
            report = pe.run_cases(pe.builtin_cases())
            print(f"failed={{report['failed']}}")
            # ★必须打印每条失败详情：否则无法断言「失败原因确实是 trace_schema」
            for f in report['failures']:
                print("FAIL", f['id'], f['detail'])
            sys.exit(0 if report['failed'] == 0 else 1)
        """), encoding='utf-8')

        env = dict(os.environ)
        env.pop('PYTHONPATH', None)
        env['PYTHONSAFEPATH'] = '1'
        r = subprocess.run([sys.executable, str(probe)],
                           cwd=str(tmp_path), env=env,
                           capture_output=True, text=True, timeout=180)
        out = (r.stdout or '') + (r.stderr or '')
        assert r.returncode != 0, (
            f'摘掉 path 注入后仍全绿 ⇒ 负控制无效（该注入可能已是死代码）：\n{out[-1500:]}')
        assert "trace_schema" in out, (
            f'负控制失败原因不是 trace_schema 导入 —— 测的不是目标缺陷：\n{out[-1500:]}')
