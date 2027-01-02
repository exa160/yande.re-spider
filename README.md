# Yande.re Spider Next

[![License: MITNC-1.1](https://img.shields.io/badge/License-MITNC--1.1-red.svg)](https://github.com/the-shop/mitnc/blob/v1.1/LICENSE)

基于 FastAPI + Vue3 的 yande.re **图片下载管理工具**，支持图片批量下载、标签管理、本地浏览等功能。

## 功能预览

<details>
<summary>点击展开查看截图</summary>

| 首页瀑布流 | NSFW友好模式 | 暗黑模式 |
|:---:|:---:|:---:|
| ![首页](docs/pic/homepage.png) | ![NSFW友好模式](docs/pic/nsfwmode.png) | ![暗黑模式](docs/pic/darkmode.png) |

| 详情页 | 标签分类 | 标签缓存 |
|:---:|:---:|:---:|
| ![详情页](docs/pic/detail_view.png) | ![标签功能](docs/pic/tag_cache.png) | ![标签缓存](docs/pic/tag_update.png) |

| 标签搜索订阅 | 批量下载 | 下载管理 |
|:---:|:---:|:---:|
| ![标签搜索订阅](docs/pic/tag_search_subscribe.png) | ![批量下载](docs/pic/download_select.png) | ![下载](docs/pic/download.png) |

| 高级查询 | 收藏夹详情 | 移动端适配 |
|:---:|:---:|:---:|
| ![高级查询](docs/pic/advanced_query.png) | ![收藏夹详情](docs/pic/folder_detail.png) | ![移动端](docs/pic/download_mobile.png) |

</details>

## 主要功能

### 浏览

- **三种图库视图**：在线（yande.re 实时拉取）/ 本地（仅已下载）/ 收藏夹（tag 与目录）
- **瀑布流 + 视口懒加载**：只有滚动到视口内的图片才会请求预览图，并发上限可配
- **统一的骨架屏**：未触发加载 / 加载中 / 加载失败三态视觉统一，失败可一键重试
- **高级查询**：按评分、分辨率、比例、格式、文件大小、像素量、tag 等组合筛选
  （本地 tag 默认精确匹配，支持 `pan*` 前缀通配、`p*n` 中间通配，与 yande.re DSL 一致）
- **大图详情页**：原图浏览、上一张/下一张、展开详情、tag 一键检索

### 收藏与整理

- **收藏夹**：按 tag 或本地目录组织，磁贴内嵌随机预览图，缓存在线/本地数量
- **定时调度**：按 cron 表达式自动拉取新图入下载队列，支持增量 / 最大两种模式，可立即执行
- **我的最爱**：图片级收藏，所有图片右下角展示爱心；收藏非本地图会自动进入下载队列
- **随机浏览 / 最近下载**：以虚拟磁贴形式插入收藏夹一级页，随机抽样已下载图片

### 下载

- **批量下载**：并发队列、断点续传、失败自动重试、可选 MD5 校验
- **任务管理页**：按「全部 / 下载中 / 已完成 / 错误 / 已取消」分组，实时进度与速度、失败重试、记录清理
- **预览图三级链**：命中缓存 → 由本地原图生成 → 远端下载并缓存；任一环节失败自动回退并提示重试
- **数据库缓存**：根据 tag 下载时相同 ID 不会重复下载

### 体验

- **夜间模式**：全局 Element Plus 暗色适配，含组件级配色、故障速查表与新增适配流程
- **NSFW 友好模式（安全模式）**：非 Safe 评级图片自动模糊
- **省流模式**：不主动加载预览图，滚动到才拉取，节省流量与磁盘 IO
- **移动端适配**：单列瀑布流 + 圆点菜单 + 详情弹窗方向自适应
- **统一滚动位置策略**：返回收藏夹 / 切换视图回到顶部，不再"闪一下"与上下位移

### 部署与配置

- **Docker 一键部署**（多阶段构建），数据库可选 **SQLite / MariaDB**
- **代理三态**：关闭 / 自定义（http、socks5）/ 系统代理（后端进程环境变量）
- **请求头可视化编辑**：图形化配置 yande.re 请求头
- **Windows 桌面客户端**：NSIS 安装器，配置与数据保存在用户目录

**使用注意**：
- 无法直连 yande 站时，需要自行准备梯子（见 [代理配置说明](docs/proxy-config.md)）
- 未对文件名做 uuid 转换，请勿直接将该服务放至外网

## 最近更新（v1.2 → v1.4.2）

| 领域 | 更新内容 |
|------|---------|
| DLNA | 新增收藏夹分类 DLNA 服务，只读虚拟目录；默认关闭、默认仅 Safe 评级，仅建议可信局域网使用 |
| 依赖 | 前后端依赖升级到最新版；前端升级 Vue Router 5 / Pinia 4 / TypeScript 7 / Vite 8 / Vitest 5，构建使用 Node 24 |
| 文档 | 新增 DLNA 配置说明与开源项目致谢/许可证说明 |
| 收藏夹 | 同步游标支持点击编辑 / 获取本地最新 / 二次确认清除；预览图数量支持 4/6/8 档位（兼容旧值） |
| 修复 | 手动立即执行后下载轮询未唤醒；大屏切图 tag 配色不刷新；夜间模式 radio 白边/亮蓝/圆角问题 |
| 配置 | 各分区重置只重置当前分区；配置页暗色模式补齐 |
| 协议 | 许可证切换为 MITNC-1.1（source-available） |
| 瀑布流 | 列数只由容器宽度决定，不再随图片数量折叠（末行不满不再整体缩放） |
| 瀑布流 | 预览图加载动效统一：idle / loading / failed 三态骨架 + 主题化刷动（夜间改用微弱提亮，避免刺眼频闪） |
| 收藏夹 | 一级页改为等宽 CSS Grid（磁贴等高、末行不参差）；详情弹窗方向自适应；超宽屏/窄屏统一列数策略 |
| 收藏夹 | 列表与逐 folder 预览拆分、预览按视口懒加载、返回一级页定位到当前文件夹 |
| 体验 | 统一滚动位置策略：返回收藏夹 / 切换视图回到顶部，不再"闪一下"与上下位移 |
| 收藏 | 我的最爱 v2（图片级收藏 + 虚拟磁贴 + 自动下载）、随机浏览、最近下载 |
| 调度 | 收藏夹定时调度（cron）+ 立即执行 + 搜索；修复保存收藏夹误清游标 |
| 下载 | 新增 MD5 校验开关（修复部分图片永久重试失败）；任务并发 / 重启恢复 / 取消 |
| 主题 | 全局 Element Plus 2.13 暗色适配（[夜间模式方案](docs/dark-mode.md)）、骨架刷动色主题化 |
| 配置 | 代理三态模式、请求头可视化编辑、标签缓存与定时配置完善 |
| 数据 | 本地标签统计批量 upsert + 空闲门禁，SQLite 开启 WAL；tagme 图片标签可从 yande.re 更新 |

## 代理配置

UI 提供 **三态代理模式**：

- **关闭** — 不使用任何代理（强制不受环境变量影响）
- **自定义** — 使用下方填写的代理 URL（支持 `http://` / `socks5://`）
- **系统代理** — 读取后端进程环境变量 `HTTP_PROXY` / `HTTPS_PROXY`

> ⚠️ **「系统代理」指后端进程环境变量**，不是浏览器用户电脑的系统设置。
> Windows 用户请先阅读 [docs/proxy-config.md](docs/proxy-config.md#windows-注意事项)，否则可能误以为选了「系统代理」就走 Windows 网络设置里的代理（不会）。

Docker 部署时 `docker-compose.yml` 已默认透传 `HTTP_PROXY` 等环境变量（仅在 UI 选「系统代理」时生效）。

详见 [docs/proxy-config.md](docs/proxy-config.md)。

## 快速开始

### 开发环境（本地热重载）

适合修改代码、需要前后端热重载的开发场景。前端独立运行在 3000 端口，通过 Vite proxy 转发 `/api` 到后端 8000。

```bash
# 1. 安装依赖
uv sync                                  # 后端（推荐使用 uv）
# 或：cd backend && pip install -e .

cd frontend && npm install && cd ..      # 前端

# 2. 启动后端（监听 8000，--reload 自动重载）
cd backend
uvicorn service:main_app --port 8000 --reload --reload-dir ./src

# 3. 启动前端开发服务器（新终端）
cd frontend
npm run dev
```

访问：
- 前端（带热重载）：http://localhost:3000
- 后端 API：http://localhost:8000
- API 文档：http://localhost:8000/docs

### 生产环境

适合对外提供服务。前端构建后由后端 `frontend_static` 中间件直接托管，**单端口同时服务前端与 API**。

#### 方式 A：Docker（推荐）

```bash
# 拉取预构建的 latest 镜像并启动
docker compose -f docker-compose.yml up -d
```

#### 方式 B：手动部署

```bash
# 1. 构建前端（产物在 frontend/dist）
cd frontend
npm install
npm run build
cd ..

# 2. 安装后端依赖
uv sync

# 3. 启动后端（去掉 --reload，单进程服务前端 + API）
cd backend
uvicorn service:main_app --host 0.0.0.0 --port 8000 --workers 2
```

访问：
- 全部入口（前端 + API）：http://localhost:8000
- API 文档：http://localhost:8000/docs

### 部署模式与配置路径

| 部署模式 | 安装目录 | 用户配置目录 |
|----------|----------|--------------|
| 开发模式（`uvicorn ... --reload`） | 仓库根 | `~/.config/yande-spider`（POSIX）/ `%APPDATA%\yande-spider`（Windows） |
| PyInstaller 客户端 | `sys._MEIPASS` 父目录 | `%APPDATA%\yande-spider` |
| Docker 服务 | `/app` | 由 `YANDE_USER_CONFIG_DIR=/app` 覆盖 |

> `config.yaml` 跟随**用户配置目录**，`downloads/` `data/` `logs/` 跟随**安装目录**。
> 启动日志里的 `Config:` 行会打印实际生效的配置文件路径，便于一眼确认路径解析正确。

## 架构设计

- 后端分层：`api/` → `services/` → `dao/`，统一响应 `BaseResponse` + `APIException` + `ErrMsg`
- 前端：Vue 3 `<script setup>` + Element Plus + Pinia，路由 `/`（图库）、`/download`（下载）、`/config`（配置）
- 数据库：SQLite / MariaDB，图片文件按 yande.re ID 命名存放，数据库只做索引与去重
- 详见 [docs/design.md](docs/design.md)、[docs/structure.md](docs/structure.md)

## 开发计划

### 已完成（近期）

- [x] 收藏夹定时调度 UI（立即执行 + 搜索）
- [x] 请求头可视化编辑
- [x] 全局夜间模式适配（Element Plus 2.13）
- [x] 代理三态模式
- [x] 本地 tag 精确匹配 + 通配兼容
- [x] 我的最爱 v2 / 随机浏览 / 最近下载
- [x] 收藏夹一级页网格化 + 详情弹窗方向自适应
- [x] 统一滚动位置策略
- [x] 瀑布流列数固定
- [x] 瀑布流预览图骨架三态统一 + 主题化刷动

### 进行中

- [ ] 本地模式 tag 分组展示
- [ ] 点击详情页中的 tag 快速跳转查询
- [ ] 下载历史在数据库中记录

### 架构与存储

- [ ] 多机部署优化：OBS 模式存储，Celery 托管下载器 / 定时任务
- [ ] moebooru / danbooru 平台兼容
- [ ] 本地图片空间压缩（HEIF / AVIF 自动转换）
- [ ] 跨平台桌面客户端（macOS / Linux，二期）

### 已知问题

- [ ] 省流模式下本地预览仍有冗余请求
- [ ] 本地 tag 数量刷新较慢

## 文档索引

| 文档 | 内容 |
|------|------|
| [docs/design.md](docs/design.md) | 架构设计详解 |
| [docs/structure.md](docs/structure.md) | 目录结构与分层职责 |
| [docs/dark-mode.md](docs/dark-mode.md) | 夜间模式适配方案与故障速查表 |
| [docs/proxy-config.md](docs/proxy-config.md) | 代理配置说明 |
| [docs/release.md](docs/release.md) | 版本与发布流程 |
| [docs/superpowers/specs/](docs/superpowers/specs/) | 各项功能的设计文档 |

## 开源项目与致谢

本项目的 DLNA 功能在实现与兼容性调研阶段参考了以下开源项目，在此向各项目的作者与维护者致谢。

### 运行时依赖

| 项目 | 用途 | 许可证 |
|------|------|--------|
| [async-upnp-client](https://github.com/StevenLooman/async_upnp_client) | 提供 UPnP/SSDP/SOAP 协议骨架（`async-upnp-client>=0.49.3,<0.50`，当前锁定 0.49.3） | Apache-2.0 |

### 设计与兼容性参考

以下项目仅用于协议行为与兼容性调研，不是本项目的运行时依赖，也未将其源代码并入本项目：

| 项目 | 参考内容 | 许可证 |
|------|----------|--------|
| [Gerbera](https://github.com/gerbera/gerbera) | DLNA 目录组织与 Samsung `xmlns:sec` 命名空间兼容性 | GPLv2 |
| [immich-dlna-proxy](https://github.com/jastBytes/immich-dlna-proxy) | DLNA/Samsung 协议兼容性参考 | MIT |
| [Cohen3](https://github.com/opacam/Cohen3) | UPnP/DLNA 协议实现与生态调研 | MIT |
| [ZeroConfigDLNA](https://github.com/richstokes/ZeroConfigDLNA) | DLNA 发现与使用场景调研 | MIT |

各项目的许可证以其仓库原文为准；本项目自身的许可证见下节。

## 许可证

本项目采用 [MIT + No Capture License (MITNC-1.1)](LICENSE)（SPDX: `LicenseRef-MITNC-1.1`）。

MITNC-1.1 是基于 MIT 条款的 **source-available** 许可证，并非 OSI 开源许可证。除协议定义的排除主体外，使用、复制、修改、分发与商用均免费；具体排除条件、安全港条款与免责声明以 [LICENSE](LICENSE) 原文为准。

协议原文与说明：[the-shop/mitnc](https://github.com/the-shop/mitnc)。
