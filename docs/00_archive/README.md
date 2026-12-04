# 00_archive — 归档资产（非活跃，不进分发包正链）

## expert.png / team.png（2026-11-16 归档）
- 来源：`avatars/`（876KB），2026-08-28 与首批 6 成员头像一同生成
- 冗余定性：`plugin.json` 仅引用 6 个成员头像；全仓配置/测试/脚本零功能引用
  （11-12 报告 §四·16 首判，11-15b 勘误更正「8 个全有效」的误判）
- 处置：用户 2026-11-16 指令「清理历史备份和冗余文件」→ 移出 avatars/ 归档至此
  （不物理删除，git 历史与归档均可恢复）
- 影响：install.sh 整目录复制 avatars/，包体 -876KB；M14a/b 门禁只断言目录存在，
  不断言具体文件，删除后全门禁绿（已复验）

## CHANGELOG-历史Unreleased归档.md（2026-11-30 归档）
- 来源：`CHANGELOG.md` 中重复的历史 Unreleased 段（v2.20.3 C1 合并版本历史时移出）
- 冗余定性：内容已被现行 `CHANGELOG.md` 的正式版本段覆盖；保留原文仅为溯源
- 处置：不物理删除，随 `docs/00_archive/` 整目录由 `package_release.sh` 排除，不进分发包
- 影响：`check_phase_consistency.py` / `check_md_links.py` 均把 `00_archive` 列为历史豁免扫描面，
  归档原文中的旧措辞不参与活资产校验
