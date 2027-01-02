# Changelog

本项目的主要变更记录在此文件。历史版本可查看
[GitHub Releases](https://github.com/exa160/yande.re-spider/releases)。

## [v1.4.2] - 2027-01-02

### 新增

- 收藏夹分类 DLNA 服务：将收藏夹、我的最爱、随机浏览、最近下载以只读虚拟目录暴露给局域网 DLNA/UPnP 客户端；默认关闭、默认仅 Safe 评级，仅建议在可信局域网内使用。

### 依赖与工具链

- 前端依赖升级到最新版：Vue 3.5.48、Vue Router 5.7.7、Pinia 4.1.1、Element Plus 2.14.10、Axios 1.23.0；开发链升级 Vite 8.4.6、Vitest 5.1.2、happy-dom 21.0.4、TypeScript 7.1.2，并移除与 TS7 不兼容且未使用的 vue-tsc。
- 后端依赖升级到最新版：FastAPI 0.170.9、Starlette 1.11.2、SQLAlchemy 2.1.10、SQLModel 0.0.69、Pydantic 2.14.4、Pillow 13.1.0、Filelock 4.7.0 等；TestClient 开发依赖改为 httpx2。
- Dockerfile 前端构建镜像升级到 Node 24 LTS；锁文件保留官方 npm / PyPI 源以兼容 GitHub CI。

### 修复

- 修复后端自动路由加载在 Pydantic 2.14 下未登记动态模块导致部分 `BaseResponse[...]` 路由注册失败的问题。

### 文档

- README 增加 DLNA 配置说明与开源项目致谢、许可证说明。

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
