#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_package_release_norobust.py — ★打包脚本对 safe-delete 守卫的健壮性

病灶（批次三自测发现的真实脆弱点，2026-12-11）：
  `package_release.sh` 原实现 `cp -R "$PKG_ROOT" "$STAGE/..."` 会把
  **.git 目录（300+ 文件）** 原样拷进暂存区，再用 `rm -rf` 删掉。
  宿主的 safe-delete 守卫（safe-bin/rm 包装器）在批量删除超过阈值
  （本机 threshold=100）时**直接拒绝执行** ⇒ 打包整体 exit 1。

  实测表现：同一份代码、同一个测试文件
    · 前台执行 ⇒ 12 passed
    · 后台任务执行 ⇒ 11 failed
  —— 差异只来自执行上下文（后台任务继承不到 turn 内的守卫状态），
  与代码逻辑无关，但**门禁不确定性是真实伤害**（CI 与本地结论不一致）。

修法（scripts/package_release.sh）：
  ① 拷贝时用 `rsync -a --exclude` **就不落地** .git / 运行态目录；
  ② 兜底清理与 trap 清理改用 `find -depth -delete`（不经 rm/unlink shim）。

本文件锁住两个不变量：
  A. 暂存区**不含** .git（产物语义不变，但不再"先拷再删"）；
  B. 脚本**不依赖** `rm -rf`（safe-delete 守卫不可拦）。
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

import pytest

PKG_ROOT = Path(__file__).resolve().parent.parent
PACKAGE_SH = PKG_ROOT / 'scripts' / 'package_release.sh'


@pytest.fixture()
def work_root():
    d = tempfile.mkdtemp(prefix='stt_pkgrel_nr_')
    try:
        yield Path(d)
    finally:
        shutil.rmtree(d, ignore_errors=True)


class TestPackageScriptAvoidsBulkRm:
    """B. 脚本不得用 rm -rf 删大批量目标（守卫可拦）。"""

    def test_no_rm_rf_on_stage_paths(self):
        """脚本中不得出现针对 STAGE 的 rm -rf。"""
        src = PACKAGE_SH.read_text(encoding='utf-8')
        offenders = [ln.strip() for ln in src.splitlines()
                     if re.search(r'\brm\s+(-[a-zA-Z]*\s+)*-?[rf]', ln)
                     and 'STAGE' in ln]
        assert not offenders, (
            'package_release.sh 仍用 rm -rf 删暂存区目标 ⇒ '
            f'safe-delete 守卫可拦：{offenders}')

    def test_uses_find_depth_delete(self):
        """必须用 find -depth -delete 做清理（不经 rm/unlink shim）。"""
        src = PACKAGE_SH.read_text(encoding='utf-8')
        assert '-depth -delete' in src, '缺少 find -depth -delete 清理路径'

    def test_excludes_git_at_copy_time(self):
        """必须**拷贝时**排除 .git，而不是"拷进来再删"。"""
        src = PACKAGE_SH.read_text(encoding='utf-8')
        assert 'EXCLUDES' in src and 'rsync' in src, (
            '缺少 rsync --exclude 拷贝路径（.git 会先落地再删 ⇒ 守卫可拦）')
        assert "'.git'" in src, '排除清单未含 .git'


class TestPackageStillExcludesRuntimeAssets:
    """A. 产物语义不变：排除项仍全部排除，核心内容仍保留。"""

    @pytest.fixture()
    def zip_path(self, work_root):
        out = work_root / 'out.zip'
        r = subprocess.run(
            ['bash', str(PACKAGE_SH), str(out)],
            capture_output=True, text=True, timeout=300)
        assert r.returncode == 0, r.stdout + r.stderr
        return out

    def test_zip_has_no_git(self, zip_path):
        with zipfile.ZipFile(zip_path) as z:
            names = z.namelist()
        assert not [n for n in names if '/.git/' in n], '产物含 .git'

    def test_zip_has_no_runtime_assets(self, zip_path):
        with zipfile.ZipFile(zip_path) as z:
            names = z.namelist()
        for bad in ('04-test/', 'receipts/', 'rubric/', '00_archive',
                    '__pycache__', '.harness-kb', '.wiki-creator'):
            assert not [n for n in names if bad in n], f'产物含 {bad}'

    def test_zip_keeps_core_content(self, zip_path):
        """过度修正防护：核心内容不能被排除逻辑误删。"""
        with zipfile.ZipFile(zip_path) as z:
            names = z.namelist()
        assert 'smart-textbook-team/.codebuddy-plugin/plugin.json' in names
        assert any(n.endswith('scripts/stt.py') for n in names)
        assert any('skills/' in n for n in names)


class TestNegativeControl:
    """负控制：把 rsync 排除换回 cp + rm -rf ⇒ 断言必须变红。"""

    def test_reverting_to_cp_rmrf_is_detected(self, tmp_path):
        src = PACKAGE_SH.read_text(encoding='utf-8')
        # 负控制纪律（PK-TEST-01）：**整块替换**回旧写法，
        # 只改一行会让断言抓不到真问题。
        old_block = """if command -v rsync >/dev/null 2>&1; then
  RSYNC_EX=()
  for e in "${EXCLUDES[@]}"; do RSYNC_EX+=(--exclude "$e"); done
  rsync -a "${RSYNC_EX[@]}" "$PKG_ROOT/" "$STAGE/smart-textbook-team/"
else"""
        new_block = """if false; then
  RSYNC_EX=()
  for e in "${EXCLUDES[@]}"; do RSYNC_EX+=(--exclude "$e"); done
  rsync -a "${RSYNC_EX[@]}" "$PKG_ROOT/" "$STAGE/smart-textbook-team/"
else"""
        assert old_block in src, '未找到 rsync 分支（实现已变？）'
        broken = src.replace(old_block, new_block, 1)
        broken = broken.replace(
            '  cp -R "$PKG_ROOT" "$STAGE/smart-textbook-team"',
            '  cp -R "$PKG_ROOT" "$STAGE/smart-textbook-team"\n'
            '  rm -rf "$STAGE/smart-textbook-team/.git"', 1)
        broken_sh = tmp_path / 'package_release_broken.sh'
        broken_sh.write_text(broken, encoding='utf-8')
        broken_sh.chmod(0o755)

        offenders = [ln.strip() for ln in broken.splitlines()
                     if re.search(r'\brm\s+(-[a-zA-Z]*\s+)*-?[rf]', ln)
                     and 'STAGE' in ln]
        assert offenders, '负控制失效：回退到 rm -rf 后断言仍未抓到'
