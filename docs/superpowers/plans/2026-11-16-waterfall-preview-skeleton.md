# 瀑布流预览图加载动效统一 — 实施计划（方案 A）

日期：2026-11-16
设计文档：[docs/superpowers/specs/2026-11-16-waterfall-preview-skeleton-design.md](../specs/2026-11-16-waterfall-preview-skeleton-design.md)
范围：`frontend/src/components/WaterfallGallery.vue`、`frontend/src/components/WaterfallGallery.spec.js`
执行方式：**子代理串行执行**（S1 → S2 → S3 → S4，每步完成并自检通过后才启动下一步）
进度巡检：**每 5 小时**（从 2026-11-16 00:00 起算，Asia/Shanghai）自动检查一次计划进度并推进

---

## 一、目标与验收（摘自设计文档 §1.2）

| 状态 | 期望观感 |
|---|---|
| 未触发加载（idle） | 灰底 + 左右整图刷动骨架，**无任何图标**，无重试按钮 |
| 加载中（loading） | 与 idle **像素级一致**的灰底 + 刷动骨架 |
| 真实失败（failed） | 骨架停止刷动 + 居中错误图标 + 重试按钮（行为不变） |
| 已加载（loaded） | 图片 0.4s 淡入，骨架消失，无闪烁 |

硬性要求：

- 日/夜模式骨架底色取 `--skeleton-bg`（`#e8e8e8` / `#3d3d3d`）
- 省流模式（`saveDataMode=true`）全部 tile 静态骨架、不刷动、不发请求
- 骨架动画只改 `transform`（GPU 合成），不触发布局重排
- `frontend` 全量 vitest 绿；`WaterfallGallery.spec.js` 新增三态用例全绿

---

## 二、执行纪律（所有子代理必须遵守）

1. **只改自己步骤授权的文件**，不越界修改其他组件 / 后端 / 配置。
2. **不执行任何 git 提交、切分支、stash**（当前工作区分支为 `next`，提交需由 Lead 走
   `feature/*` → `next_dev` 流程，见 AGENTS.md）。
3. 不升级依赖、不动 `package.json` / `package-lock.json`。
4. 改动前先 `read` 目标文件的现状（禁止凭设计文档里的行号盲改）。
5. 每次改动后跑一次定向测试：
   `cd frontend && npx vitest run src/components/WaterfallGallery.spec.js`
6. 子代理结束后必须在结果里报告：改了哪些文件/行、测试输出摘要、遗留问题。

---

## 三、步骤清单（串行）

### S0 — 基线确认（Lead 执行，不占子代理）

- [x] 跑 `cd frontend && npx vitest run src/components/WaterfallGallery.spec.js`，记录基线（应为绿）
- [x] 记录 `git status --short` 基线，确认 `uv.lock` 的改动是**改动前就存在**的、与本任务无关
- [x] 确认 Element Plus 版本 `2.13.6`（`frontend/node_modules/element-plus/package.json`）

**验收**：基线测试通过，或明确记录已知失败用例。

---

### S1 — 组件脚本层 + 模板层改造（子代理 A）

授权写入范围：`frontend/src/components/WaterfallGallery.vue`（仅 `<template>` 与 `<script setup>` 部分）

任务：

1. 新增状态判定函数（放在 `<script setup>` 内，靠近 `getPreviewUrl`）：

   ```js
   const imageState = (image) => {
     if (loadedImages.value.has(image.id)) return 'loaded'
     if (failedImages.value.has(image.id)) return 'failed'
     if (srcEnabled.value.has(image.id)) return 'loading'
     return 'idle'
   }
   ```

2. 模板：把 `<el-image>` 包进新的 `.waterfall-media` 容器，容器承载 inline 高度：

   - 新增 `<div class="waterfall-media" :style="{ height: getPlaceholderHeight(image) + 'px' }">`
   - `<el-image>` **仅在 `imageState(image) !== 'idle'` 时渲染**（`v-if`），
     从 el-image 上移除 inline `:style="{ height: ... }"`（高度已迁移到容器）
   - `<el-image>` 的 `:class` 中 `'fade-in'` 改为 `imageState(image) === 'loaded'`
   - **删除 `<template #placeholder>` 整块**（骨架改由自有层承载）
   - **清空 `<template #error>` 内容**（错误图标移入骨架层）
   - 新增骨架层：`<div v-if="imageState(image) !== 'loaded'" class="tile-skeleton"
     :class="{ 'is-failed': imageState(image) === 'failed', 'is-static': saveDataMode }">`
     内含 `<el-icon v-if="imageState(image) === 'failed'" class="tile-skeleton-icon"><Picture /></el-icon>`

3. 保持 `.retry-button` / `.image-info-overlay` / `.selection-indicator` 在 `.waterfall-item` 内的**相对位置不变**
   （它们必须在 `.waterfall-media` 之后，才能压住骨架层）。

4. `handleImageError` 的空 URL 早退逻辑**保留不动**（兜底）。

验收：

- 模板中不再出现 `loadingImages.has(image.id)` 的展示判断（`loadingImages` 仅保留并发计数用途）
- `<template #placeholder>` 已删除
- 组件能正常编译（`npx vitest run src/components/WaterfallGallery.spec.js` 至少不出现语法/编译错误；
  此时旧断言可能因选择器改名而红，属预期，S3 修复）

---

### S2 — 样式层改造（子代理 B，必须在 S1 完成后启动）

授权写入范围：`frontend/src/components/WaterfallGallery.vue`（仅 `<style scoped>` 部分）

任务：

1. **淡入下移**（解决现象 1）：

   ```css
   .waterfall-image { opacity: 1; }                       /* 容器不再整体透明 */
   .waterfall-image :deep(.el-image__inner) { opacity: 0; transition: opacity 0.4s ease-in-out; }
   .waterfall-image.fade-in :deep(.el-image__inner) { opacity: 1; }
   ```

2. **新增 `.waterfall-media`**：`position: relative; width: 100%; overflow: hidden; border-radius: 8px;`

3. **`.waterfall-item .el-image` 改为** `position: absolute; inset: 0; width: 100%; height: 100%;`
   （保留原有的 `display: block` / `touch-action` / `-webkit-touch-callout` 声明）

4. **新增 `.tile-skeleton`**：`position: absolute; inset: 0; background: var(--skeleton-bg, #e8e8e8);`
   `overflow: hidden; display: flex; align-items: center; justify-content: center;`
   **禁止设置 `z-index`**（`.image-info-overlay` 没有 z-index，骨架一旦提层会盖住信息层）

   - `.tile-skeleton::after`：`linear-gradient(90deg, transparent 0%, rgba(255,255,255,.5) 50%, transparent 100%)`
     + `animation: shimmer 1.5s infinite`（复用本文件已有 `@keyframes shimmer`）
   - `.tile-skeleton.is-failed::after { animation: none; }` + `.tile-skeleton.is-failed { filter: brightness(0.94); }`
   - `.tile-skeleton.is-static::after { animation: none; }`
   - `.tile-skeleton-icon`：`position: relative; color: var(--text-muted, #909399); font-size: 20px; opacity: .6;`

5. **删除死代码 / 冲突规则**：

   | 删除对象 | 原因 |
   |---|---|
   | `.waterfall-item .el-image__placeholder` 及其渐变声明 | EP 2.13 类名已改 `el-image__wrapper`；scoped 未加 `:deep()` → 从未生效 |
   | `@keyframes placeholder-shimmer` | 仅被上面两条死规则引用 |
   | `.image-placeholder` / `.image-error` 规则块 | 职责已并入 `.tile-skeleton` / `.tile-skeleton-icon` |
   | `.waterfall-item .el-image__placeholder, .waterfall-item .el-image__error` 合并规则 | 同上 |

   **保留**：`.skeleton-shimmer`、`@keyframes shimmer`（页面级骨架仍在用）。

6. 自查层叠顺序（写入代码注释）：骨架层无 z-index，靠 DOM 顺序保证
   `el-image` < `.tile-skeleton` < `.retry-button`(z-index 20) < `.image-info-overlay` < `.selection-indicator`(z-index 10)。

验收：

- 样式表中不再出现 `placeholder-shimmer` / `.image-placeholder` / `.image-error`
- `.tile-skeleton` 无 `z-index` 声明
- 组件编译通过

---

### S3 — 单测更新与新增（子代理 C，必须在 S2 完成后启动）

授权写入范围：`frontend/src/components/WaterfallGallery.spec.js`（只读 `WaterfallGallery.vue`）

任务：

1. 现有用例选择器语义等价替换：`.image-placeholder` → `.tile-skeleton`（T1/T2/T3/T4/T5/T6/T8）
2. T3 追加断言：失败态存在 `.tile-skeleton.is-failed` 与 `.tile-skeleton-icon`
3. 新增用例（设计文档 §6.2）：

   | # | 用例 | 断言 |
   |---|---|---|
   | N1 | 未进入 `srcEnabled`（未触发） | 有 `.tile-skeleton`；无 `.tile-skeleton-icon`；无 `.retry-button`；`findAllComponents({name:'ElImage'}).length === 0` |
   | N2 | 进入 `srcEnabled`（加载中） | 有 `.tile-skeleton`；ElImage 已渲染；无 `.tile-skeleton-icon` |
   | N3 | idle 与 loading 骨架结构一致 | 两态 `.tile-skeleton` 的 class 集合一致（除 `is-static`） |
   | N4 | 真实 `@error` | 出现 `.tile-skeleton.is-failed` + `.tile-skeleton-icon` + `.retry-button`；`.tile-skeleton` 仍在 |
   | N5 | `@load` 成功 | `.tile-skeleton` 消失；`.waterfall-media` 高度仍等于 `getPlaceholderHeight` |
   | N6 | 省流模式 | 全部 tile 为 `.tile-skeleton.is-static`，无 ElImage 渲染，无网络请求 |
   | N7 | 高度稳定性 | idle → loading → loaded 全程 `.waterfall-media` 的 inline height 不变 |

   > 注意：spec 里的 `ElImage` stub 模板是
   > `'<div class="el-image-stub"><slot name="error"/><slot name="placeholder"/></div>'`。
   > 组件已删除 `#placeholder` 插槽，stub 保留即可（slot 不存在时 Vue 渲染为空），无需改 stub 结构。

验收：`cd frontend && npx vitest run src/components/WaterfallGallery.spec.js` 全绿。

---

### S4 — 全量回归 + 修复 + 走查（子代理 D，必须在 S3 完成后启动）

授权写入范围：`frontend/src/components/WaterfallGallery.vue`、`frontend/src/components/WaterfallGallery.spec.js`
（仅允许修复回归问题，不得引入新功能）

任务：

1. `cd frontend && npx vitest run` 全量回归，逐条修复因本次改动而失败的用例
2. `cd frontend && npm run build` 确认生产构建通过
3. 对照设计文档 §4.4 的层叠顺序表自查一遍 DOM 顺序与 z-index
4. 自查设计文档 §9「不做的事」：确认没有误改 FolderTile / FolderGrid / 后端 / 依赖

验收：全量 vitest 绿 + `npm run build` 成功 + 自查清单无遗留。

---

## 四、进度巡检协议（每 5 小时）

定时任务：`RRULE:FREQ=HOURLY;INTERVAL=5`，`DTSTART;TZID=Asia/Shanghai:20261116T000000`
（起算点 00:00 → 触发点 05:00 / 10:00 / 15:00 / 20:00 / 次日 00:00 …）

每次触发时执行：

1. 读本计划文件，检查 §3 中 S0–S4 的勾选状态
2. 对照仓库实际状态（`git status --short` + 文件内容 + 测试结果）确认真实进度，
   **以仓库实际状态为准**，勾选状态可能滞后
3. 若仍有未完成步骤 → 按 §3 顺序启动对应子代理继续推进（保持串行）
4. 若全部步骤完成且全量测试绿 → **删除该定时任务**并输出最终总结
5. 若遇到阻塞（如测试无法通过且原因不在授权范围内）→ 在本文件追加「阻塞记录」小节说明现象与已尝试手段

---

## 五、状态追踪

| 步骤 | 负责人 | 状态 | 备注 |
|---|---|---|---|
| S0 基线确认 | Lead | ✅ | 33 tests 全绿；`uv.lock` 为既存改动 | |
| S1 脚本 + 模板 | 子代理 A | ✅ | 45+/24-；仅模板+脚本 | |
| S2 样式 | 子代理 B | ✅ | 死规则 4 处清零；无新失败 | |
| S3 单测 | 子代理 C | ✅ | 40 passed / 0 failed；全量 515 tests 绿 | |
| S4 回归 + 走查 | 子代理 D | ✅ | 全量 515 tests（1 例既存 flaky，见 §六）；`npm run build` 成功；走查全项通过 | |

---

## 六、阻塞记录 / 已知问题

### 6.1 既存 flaky 用例（与本次改动无关，未处理）

- 现象：`src/composables/useFavoriteFoldersList.spec.js` 在**全量并发**跑时偶发失败
  （两次跑失败的用例不同），单跑该文件 18/18 全绿。
- 判定依据：
  1. 该 spec 不 import `WaterfallGallery`，与本次改动无依赖关系；
  2. 用 `git worktree add --detach /tmp/dsh-base HEAD`（未提交、未切分支、未 stash）在
     **不含本次改动**的 HEAD(c78ce16) 上跑全量 → 同样 1 failed | 507 passed(508)，
     失败的是同一 spec 的同一用例 → 改动前既已存在；
  3. 疑似定时器/并发时序问题 → 建议**另开任务**排查。
- 处置：按执行纪律，本次**未触碰**该 spec。

### 6.1b 追加改动：骨架刷动色 + 日间页面底微降（2026-11-16，Lead 直接执行，最终版）

**统一规则：刷动统一白色高光（不做反相）—— 日间 0.5，夜间 0.08 微弱提亮；占位块保持不透明底。**

| 变量 | 日间 | 夜间 |
|------|------|------|
| `--skeleton-sweep` | `rgba(255,255,255,.5)` | `rgba(255,255,255,.08)` |
| `--skeleton-sweep-soft` | `rgba(255,255,255,.28)` | `rgba(255,255,255,.08)` |
| `--skeleton-bg` | `#f0f2f5`（由 `#f5f7fa` 微降） | `#3d3d3d` |
| `--bg-primary` | `#f5f7fa`（**不改动**） | `#1a1a1a` |

- 解决的问题：① 夜间 50% 白高光刺眼频闪（降到 0.08 微弱提亮）；
  ② 磁贴骨架夜间白闪（`--bg-primary-rgb` 从未定义 → 恒为白色）。
  已知残留：日间白高光叠浅底动效微弱（Δ≈7/255）；磁贴骨架日间白底白带仍不可见（保持现状）。
- 过程中试过并**撤销**的方案：透明底 + 虚线轮廓（`--skeleton-bg: transparent`）——
  加载中的卡片只剩一圈虚线，观感偏空，且与整页首屏骨架（需不透明底）冲突 → 恢复不透明底。
- 日间**骨架卡片底色** `#e8e8e8` → `#f0f2f5`（从网页页面底 `#f5f7fa` 起略微调低）：
  占位卡片与网页底同属一档浅灰，只留一档明度差的轮廓感；**网页页面底色 `#f5f7fa` 不改动**。
- 应用点：`WaterfallGallery.vue`（`.skeleton-shimmer` / `.skeleton-item` / `.tile-skeleton`）、
  `FolderTile.vue`、`FolderGrid.vue`、`App.vue`（主题变量）。
- 文档同步：`docs/dark-mode.md` §1.2 / §4.9 / §6 故障速查表；设计文档 §4.7。
- 对比素材（方案比选期间生成，**定稿后已清理**：属过程存档，未纳入版本库）：
  `docs/pic/skeleton-final-candidates.*`、`docs/pic/skeleton-implemented.*`、
  交互 demo `docs/demos/skeleton-sweep-demo.html`。

### 6.2 待人工验证（浏览器观感）

设计文档 §7 的清单需在真实页面走一遍：慢网（DevTools Slow 3G）/ 断网 / 日夜模式 /
省流模式切换 / 100+ 张滚动。自动化测试只能保证 DOM 结构与状态机，
**像素级观感（刷动方向、底色、淡入过渡）需人工确认**。

### 6.3 提交与分支

- 当前分支仍为 `next`，HEAD = c78ce16，**全程无 commit / 无切分支 / 无 stash**。
- 按 AGENTS.md：提交需从 `next_dev` 切 `feature/waterfall-preview-skeleton`，
  再 squash 合入 `next_dev`；**未经用户审核不 commit / 不 push**。

---

*最后更新：2026-11-16 初始版本 → S0–S4 全部完成（子代理串行执行），待人工视觉验证与提交*
