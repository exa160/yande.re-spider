# Changelog

本项目的主要变更记录在此文件。历史版本可查看
[GitHub Releases](https://github.com/exa160/yande.re-spider/releases)。

## [v1.3.2] - 2026-12-29

### 新增

- 收藏夹同步游标支持点击编辑：修改游标、获取本地最新并填入、确认或取消编辑；清除游标需二次确认，并提示将全量重扫获取缺漏图片。
- 收藏夹预览图数量支持 4 / 6 / 8 三档配置，同时兼容旧值 `small` / `medium` / `large`。

### 修复

- 修复收藏夹手动“立即执行”后下载状态轮询未及时唤醒、任务指示不更新的问题。
- 修复本地大屏左右切换图片时详情 tag 配色未刷新的问题。
- 修复夜间模式 radio 选中态白边 / 缺边、选中色与其它控件不一致、首尾圆角丢失的问题。
- 修复 ImagePreviewOverlay dock 形态下溢出裁切选择器失效的问题。
- 配置页各分区重置只重置当前分区，避免误伤其它配置。

### 重构

- 拆分 Gallery / AdvancedQuery / Config 大组件为子组件，降低单文件复杂度。
- 清理 Gallery 工具栏移动端菜单的冗余测量与死代码。
- 统一瀑布流预览图加载动效：idle / loading / failed 三态骨架与主题化刷动。
- 补齐配置页暗色模式适配。

### 文档与协议

- 重写 README，更新全部截图与开发计划。
- 项目许可证切换为 MIT + No Capture License (MITNC-1.1)，同步更新 README、NSIS 安装器与 pyproject 元数据。
