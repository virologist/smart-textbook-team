#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_stt_exit_code_merge.py — 退出码合并语义回归（NEW-03 / R-3，2026-12-04）

病灶
----
`stt.py` 三处串联用 `rc = rc or c` 合并退出码。`or` 保留的是**首个**非零码：
前一条判据内容不合规 (1)、后一条判据自身没跑 (2) 时返回 1，
把 fail-closed 信号「判据未执行」掩盖成普通内容失败，下游据此重试只会追错方向。

修复口径：引入 `_merge_rc(rc, c)` 取数值最大者（0 < 1 < 2 < 3），
即「最严重的码胜出」；保持两行式调用（先 `_run` 存 c，再合并），
**不得**改回 `rc = rc or c` 或任何带短路的形式。

运行：python3 -m pytest tests/test_stt_exit_code_merge.py -q
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / 'scripts'
STT_PY = SCRIPTS / 'stt.py'


def _load_stt():
    """加载 stt.py 模块（顶层无副作用，仅常量与函数定义）。"""
    spec = importlib.util.spec_from_file_location('stt_under_test', STT_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_merge_rc_exists():
    """helper 必须存在——缺失时下面的语义断言会变成 AttributeError 假红。"""
    assert hasattr(_load_stt(), '_merge_rc'), (
        'stt.py 未实现 _merge_rc——退出码合并仍是 `rc = rc or c` 旧语义')


def test_merge_rc_semantics():
    """2（判据未执行）必须优先于 1（内容不合规）：这是 NEW-03 的核心断言。"""
    merge = _load_stt()._merge_rc
    assert merge(1, 2) == 2, '1 后接 2 被旧 `or` 掩盖——fail-closed 信号丢失'
    assert merge(2, 1) == 2, '2 后接 1 也不得被降格'
    assert merge(0, 1) == 1
    assert merge(0, 2) == 2
    assert merge(1, 0) == 1
    assert merge(2, 0) == 2
    assert merge(0, 0) == 0
    assert merge(1, 1) == 1


def test_no_short_circuit_merge_remains():
    """源码级守卫：六处串联点不得回流 `rc = rc or c`。

    C-03（2026-12-08）把三个新门禁挂进 governance 门禁组，新增 3 个合并点：
    _run_consistency 1 + produce 2 + governance 3 = 6。新增/删除串联点必须同步
    本断言，否则「串联不短路」守卫会空转（PK-TEST-01）。
    """
    src = STT_PY.read_text(encoding='utf-8')
    assert 'rc = rc or c' not in src, '仍有 `rc = rc or c` 串联点'
    # 只数真实代码行（8 空格缩进、无 docstring 反引号），避免把 helper
    # docstring 里的示例行误计为调用点——第一版用 src.count() 就踩了这个坑。
    n = sum(1 for ln in src.splitlines()
            if ln == '        rc = _merge_rc(rc, c)')
    assert n == 6, (
        f'合并点应为 6 处（_run_consistency 1 + produce 2 + governance 3），实测 {n}')
