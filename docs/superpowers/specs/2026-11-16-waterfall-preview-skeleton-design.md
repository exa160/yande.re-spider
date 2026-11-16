# 瀑布流预览图加载动效统一（方案 A）— 设计文档

**状态**：Draft（待实施）
**日期**：2026-11-16
**类型**：缺陷修复 + 状态机收敛（不新增用户可见功能）
**影响面**：仅 `frontend/src/components/WaterfallGallery.vue` + 其单测
**分支策略**：从 `next_dev` 切 `feature/waterfall-preview-skeleton`（禁止直接改 `next` / `next_dev`）

---

## 1. 目标

修复在线模式下瀑布流预览图的三个加载态缺陷，让「未触发加载」与「加载中」两种状态
**视觉完全一致**（灰底 + 左右整图刷动骨架），只有**真实失败**才显示错误标识与重试按钮。

### 1.1 用户报告的三个现象 → 本方案逐条对应

| # | 现象 | 本方案对应措施 | 章节 |
|---|------|---------------|------|
| 1 | 加载中的预览图没有加载动效，仅显示透明底占位 | 淡入从「容器 opacity」下移到「`<img>` 本身」（§4.2），骨架层不再被容器透明度吃掉 | §4.2 / §4.3 |
| 2 | 未触发加载的预览图显示「灰底 + 中间小图片」，与加载中不统一 | 未触发时**不渲染 `<el-image>`**（消除 `<img src="">` 的 error 通道），改为渲染与加载中同一套骨架层 | §4.3 / §4.4 |
| 3 | 骨架屏的「左右整图占位刷动」配置未生效，实际透明底 | 消除同元素双 class 的样式互相覆盖，骨架层改为单一职责类 + `::after` 刷动（复用页面级 `shimmer` 关键帧） | §4.4 |

### 1.2 验收标准（硬指标）

| 对象 | 指标 |
|------|------|
| 未触发加载的 tile | 显示灰底骨架 + 左右整图刷动；**不出现**小图片图标；**不出现**重试按钮 |
| 加载中的 tile | 显示与上一条**像素级一致**的灰底骨架 + 刷动 |
| 真实失败的 tile | 骨架停止刷动 + 居中错误标识 + 重试按钮（可点，行为不变） |
| 已加载的 tile | 图片 0.4s 淡入，骨架消失，无闪烁 |
| 日间 / 夜间模式 | 骨架底色分别取 `--skeleton-bg`（`#e8e8e8` / `#3d3d3d`），无「白底白块」 |
| 刷动高光随主题切换 | 刷动带取 `var(--skeleton-sweep)`：日间白色 `rgba(255,255,255,.5)`、**夜间深色 `rgba(0,0,0,.42)`**（避免 50% 白高光在深底上形成刺眼白闪）；收藏夹磁贴/网格用 `var(--skeleton-sweep-soft)` |
| 省流模式（`saveDataMode=true`） | 所有 tile 显示静态骨架（不刷动），不发起任何预览请求 |
| 性能 | 骨架动画只改 `transform`（GPU 合成），不触发布局 / 重排 |
| 回归 | `frontend` 现有 vitest 全绿；新增断言覆盖上表前三行 |

---

## 2. 现状与根因

### 2.1 Element Plus 2.13.6 的 `el-image` 真实语义

依据 `frontend/node_modules/element-plus/es/components/image/src/image.vue_vue_type_script_setup_true_lang.mjs`：

```js
const hasLoadError = ref(false)
const isLoading = ref(true)

onMounted(() => { loadImage() })          // imageSrc = props.src（即使是空串）
watch(() => props.src, ...)               // src 变化 → 重置 isLoading / hasLoadError
```

渲染分支：

| EP 内部状态 | 渲染内容 | 类名 |
|---|---|---|
| `hasLoadError === true` | **error 插槽**（此时 placeholder 插槽**不再渲染**） | `el-image__error` |
| `isLoading === true` | wrapper + **placeholder 插槽** | `el-image__wrapper` |
| 加载成功 | `<img class="el-image__inner">` | `el-image__inner` |

关键点：

1. `props.src === ''` 时，EP **仍然渲染** `<img src="">`，浏览器随即抛 `@error`
   → EP 内部 `hasLoadError = true` → 走 **error 插槽**。
   （仓库既有注释已佐证：`WaterfallGallery.vue:814` 「el-image 在 src='' 时也会触发 @error 事件」）
2. EP 2.13 中承载 placeholder 插槽的容器类名是 **`el-image__wrapper`**，
   `el-image__placeholder` 只是「未提供 placeholder 插槽时」的默认占位 div。
3. `theme-chalk/src/image.scss` 中 `.el-image__inner.is-loading { opacity: 0 }`——
   **只隐藏 `<img>`**，不影响 wrapper。

### 2.2 现象 2 根因：未触发的图被当成「加载失败」

- `getPreviewUrl()`（`WaterfallGallery.vue:763-780`）在未进入 `srcEnabled` 门控时返回 `''`；
- EP 用 `''` 渲染 `<img>` → 浏览器 error → `hasLoadError = true` → 渲染 **error 插槽**；
- 我们的 error 插槽内容是 `<div class="image-error"><el-icon><Picture/></el-icon></div>`
  （`WaterfallGallery.vue:67-71` + `:1149-1168`）→ **灰底 + 中间小图片**；
- 我们的 `handleImageError` 虽对空 URL 早退（不触发 fallback 链，这部分逻辑正确），
  但**拦不住 EP 内部把状态置成 error** → 「还没开始加载」被渲染成「加载失败」。

### 2.3 现象 1 根因：容器整体 `opacity: 0` 把骨架一起藏了

```css
/* WaterfallGallery.vue:1089-1097 */
.waterfall-image { opacity: 0; transition: opacity .4s ease-in-out; }
.waterfall-image.fade-in { opacity: 1; }
```
```js
/* WaterfallGallery.vue:60-63 */
'fade-in': !loadingImages.has(image.id) || loadedImages.has(image.id)
```

「加载中」时：`loadingImages.has = true` 且 `loadedImages.has = false`
→ `fade-in` **不加** → 整个 `<el-image>`（连同其 wrapper 里的骨架层）`opacity: 0`
→ 骨架动画其实在跑，但跑在**不可见容器**里 → 用户看到「透明底、无动效」。

> 副作用：「未触发」的图反而可见（`!loadingImages.has` 为 true → `fade-in` 加上 → opacity 1）
> → 于是 error 插槽的灰底小图标被完整暴露出来（现象 2）。

### 2.4 现象 3 根因：同元素双 class 的样式互相覆盖 + 一段死 CSS

插槽内容（`WaterfallGallery.vue:72-74`）：

```html
<div v-if="loadingImages.has(image.id)" class="image-placeholder skeleton-shimmer"></div>
```

两个类作用在**同一元素**上，同优先级时**后定义者胜**：

| 规则 | 位置 | 声明 | 冲突结果 |
|---|---|---|---|
| `.skeleton-shimmer` | `:981-994` | `background: linear-gradient(90deg, transparent, rgba(255,255,255,.5), transparent)`；`animation: shimmer`（translateX 整图刷动）；`position: absolute` | 全部被覆盖 |
| `.image-placeholder` | `:1149-1157`、`:1170-1174` | `background: var(--skeleton-bg)`（**简写 → 冲掉渐变**）；`animation: placeholder-shimmer`（background-position 位移，作用在纯色上 = 不可见）；`position: relative` | **最终生效** |

另有专门写给 el-image 的骨架渐变规则（`:1068-1087`）是**死代码**：

```css
.waterfall-item .el-image__placeholder { background: linear-gradient(...); animation: placeholder-shimmer ...; }
```

两个原因：① 类名在 EP 2.13 已改为 `el-image__wrapper`；② `<style scoped>` 下不带 `:deep()`
的选择器**匹配不到子组件内部元素**（子组件只有根元素会继承父组件的 scope id）。

### 2.5 现状三态错位总表

| 逻辑状态 | 我们传的 src | EP 渲染 | 现状观感 | 本方案目标观感 |
|---|---|---|---|---|
| 未触发（未进 `srcEnabled`） | `''` | error 插槽 | 灰底 + 小图片图标 | 灰底 + 整图刷动骨架 |
| 加载中 | 真实 URL | placeholder 插槽 | 透明底（opacity 0） | 灰底 + 整图刷动骨架 |
| 已加载 | 真实 URL | `<img>` | 淡入 ✅ | 淡入 ✅（保持） |
| 真实失败 | 真实 URL | error 插槽 | 灰底小图标 + 重试按钮 | 骨架停刷 + 错误标识 + 重试按钮 |

---

## 3. 方案总览

核心思路：**把「占位」从 `el-image` 的内部插槽语义里拿出来，由组件自己渲染一个骨架覆盖层**，
不再让「EP 是否 error」来决定我们长什么样。

```
┌─ .waterfall-item  (position: relative) ────────────────┐
│  .waterfall-media (position: relative; height = 计算值) │
│    ├─ <el-image>      仅当 state !== 'idle' 时渲染       │
│    └─ .tile-skeleton  当 state ∈ {idle, loading, failed}│
│  .retry-button   (绝对定位，位于骨架之上)                │
│  .image-info-overlay (绝对定位，位于最上层)              │
└─────────────────────────────────────────────────────────┘
```

三件事：

1. **状态收敛**：用 `imageState(image)` 统一推导 `idle / loading / loaded / failed`，
   模板不再直接读 `loadingImages` 做展示判断（`loadingImages` 退回它本来的职责：并发计数）。
2. **骨架自有**：骨架层是 `.waterfall-item` 里的一个绝对定位层，**与 EP 内部状态解耦**，
   无论 EP 处于 loading 还是 error，骨架都在。
3. **淡入下移**：`opacity` 从容器移到 `<img>`（`:deep(.el-image__inner)`），
   容器永远可见 → 骨架可见；图片仍旧淡入。

---

## 4. 详细设计

### 4.1 状态判定（新增计算逻辑）

```js
// 单一真相源：UI 展示状态一律由它推导
const imageState = (image) => {
  if (loadedImages.value.has(image.id)) return 'loaded'
  if (failedImages.value.has(image.id)) return 'failed'
  if (srcEnabled.value.has(image.id)) return 'loading'   // 已发起、尚未 settle
  return 'idle'                                            // 还没轮到（未进视口 / 省流模式）
}
```

| 集合 | 职责 | 本方案是否改语义 |
|---|---|---|
| `srcEnabled` | 「已放行真实 URL」的集合（懒加载门控） | **提升为 UI 状态的主要依据**（原来只用 `loadingImages`） |
| `loadingImages` | 并发槽位计数（`MAX_PREVIEW_CONCURRENT = 10`） | **不改**，只从模板展示判断中移除 |
| `loadedImages` | 加载成功 | 不改 |
| `failedImages` | 真实失败 | 不改 |

> 为何用 `srcEnabled` 而不是 `loadingImages` 判「加载中」：
> `loadingImages` 在 `@load` / `@error` 时会被删除，而 `srcEnabled` 会保留「已放行」语义；
> `loadingImages` 只剩「此刻正在飞」这层含义，恰好并发计数需要的也是这层。两者解耦后，
> 「放行但尚未 settle」这一窗口也有明确归属。

### 4.2 淡入下移（解决现象 1）

```diff
 /* 图片淡入效果 */
 .waterfall-image {
-  opacity: 0;
-  transition: opacity 0.4s ease-in-out;
+  /* 容器不再整体透明：否则会把骨架层一起藏掉（现象 1） */
+  opacity: 1;
 }
 
-.waterfall-image.fade-in {
-  opacity: 1;
+/* 只对真正的 <img> 做淡入，placeholder wrapper 不受影响 */
+.waterfall-image :deep(.el-image__inner) {
+  opacity: 0;
+  transition: opacity 0.4s ease-in-out;
+}
+
+.waterfall-image.fade-in :deep(.el-image__inner) {
+  opacity: 1;
 }
```

模板侧 `fade-in` 绑定改为「已加载」：

```diff
 :class="{
-  'fade-in': !loadingImages.has(image.id) || loadedImages.has(image.id),
+  'fade-in': imageState(image) === 'loaded',
   'safe-blur': safeMode && image.rating !== 'Safe'
 }"
```

> 兼容性：EP 自身 `.el-image__inner.is-loading { opacity: 0 }` 与我们的规则同向，
> 加载完成后 EP 摘掉 `is-loading`，由我们的 `.fade-in` 接管 0→1 的过渡，观感与现状一致。

### 4.3 模板改造（解决现象 2）

```diff
 <div class="waterfall-item" ...>
   ...
-  <!-- 图片 -->
-  <el-image
-    :key="image.id"
-    :src="getPreviewUrl(image)"
-    :alt="image.id.toString()"
-    fit="cover"
-    class="waterfall-image"
-    :style="{ height: getPlaceholderHeight(image) + 'px' }"
-    :class="{ 'fade-in': ..., 'safe-blur': ... }"
-    @error="handleImageError(image)"
-    @load="handleImageLoad(image)"
-  >
-    <template #error>
-      <div class="image-error">
-        <el-icon><Picture /></el-icon>
-      </div>
-    </template>
-    <template #placeholder>
-      <div v-if="loadingImages.has(image.id)" class="image-placeholder skeleton-shimmer"></div>
-    </template>
-  </el-image>
+  <!-- 图片容器：高度由这里统一控制，el-image / 骨架层都绝对定位铺满 -->
+  <div class="waterfall-media" :style="{ height: getPlaceholderHeight(image) + 'px' }">
+    <!-- idle 时不渲染 el-image：避免 <img src=""> 触发 EP 的 error 通道，
+         把「还没开始加载」误渲染成「加载失败」 -->
+    <el-image
+      v-if="imageState(image) !== 'idle'"
+      :key="image.id"
+      :src="getPreviewUrl(image)"
+      :alt="image.id.toString()"
+      fit="cover"
+      class="waterfall-image"
+      :class="{ 'fade-in': imageState(image) === 'loaded', 'safe-blur': safeMode && image.rating !== 'Safe' }"
+      @error="handleImageError(image)"
+      @load="handleImageLoad(image)"
+    >
+      <!-- error 插槽留空：错误标识统一由下面的骨架层承载（避免两层叠加、避免重复背景） -->
+    </el-image>
+
+    <!-- 自有骨架层：idle / loading / failed 都盖在这里，视觉统一 -->
+    <div
+      v-if="imageState(image) !== 'loaded'"
+      class="tile-skeleton"
+      :class="{ 'is-failed': imageState(image) === 'failed', 'is-static': saveDataMode }"
+    >
+      <!-- 仅失败态显示错误标识；idle / loading 态不显示任何图标 -->
+      <el-icon v-if="imageState(image) === 'failed'" class="tile-skeleton-icon">
+        <Picture />
+      </el-icon>
+    </div>
+  </div>
```

要点：

- **错误标识收敛到骨架层**：EP 的 error 插槽内容置空，`<Picture/>` 图标移入 `.tile-skeleton`。
  真实失败时 EP 会切到 error 插槽（此时 `<img>` 不渲染），但视觉由骨架层统一承载：
  底色不变、刷动停止、居中一个错误图标——**「失败」也仍然是一张占位卡**，与前两态同构。
- **重试按钮保持不变**：`.retry-button`（`z-index: 20`）仍在 `.waterfall-item` 内、
  位于 `.waterfall-media` 之后 → 永远压在骨架层之上，可点击行为不变。
- **`.waterfall-media` 承载高度**：`el-image` 原来承担的 inline `height` 迁移到这一层，
  保证 idle 时（不渲染 el-image）**高度仍在**，瀑布流不会塌陷 / 跳版。
- **`el-image` 的 `position`**：EP 根样式是 `position: relative`，本方案在
  `.waterfall-media` 内改为 `position: absolute; inset: 0`（见 §4.4），
  保证与骨架层完全重合。

### 4.4 样式（解决现象 3 + 统一骨架观感）

```diff
+.waterfall-media {
+  position: relative;
+  width: 100%;
+  overflow: hidden;
+  border-radius: 8px;
+}
+
+/* el-image 铺满 media 容器（原来靠 inline height + 100% 宽） */
+.waterfall-item .el-image {
+  position: absolute;
+  inset: 0;
+  width: 100%;
+  height: 100%;
+  display: block;
+  -webkit-touch-callout: none;
+  touch-action: pan-y pinch-zoom;
+}
+
+/* 骨架层：单一职责类，不再与 .skeleton-shimmer 同元素叠加 */
+.tile-skeleton {
+  position: absolute;
+  inset: 0;
+  background: var(--skeleton-bg, #e8e8e8);
+  overflow: hidden;
+  display: flex;
+  align-items: center;
+  justify-content: center;
+  /* 不设 z-index：靠 DOM 顺序保证「骨架 < 重试按钮(20) / 信息层」，
+     一旦给骨架设 z-index:1，反而会盖住没有 z-index 的 .image-info-overlay */
+}
+
+/* 整图左右刷动（与页面级骨架 .skeleton-shimmer 同一套关键帧与观感） */
+.tile-skeleton::after {
+  content: '';
+  position: absolute;
+  inset: 0;
+  background: linear-gradient(
+    90deg,
+    transparent 0%,
+    var(--skeleton-sweep, rgba(255, 255, 255, 0.5)) 50%,
+    transparent 100%
+  );
+  animation: shimmer 1.5s infinite;
+}
+
+/* 失败：停止刷动，底色压暗，居中错误标识 */
+.tile-skeleton.is-failed {
+  filter: brightness(0.94);
+}
+.tile-skeleton.is-failed::after {
+  animation: none;
+}
+.tile-skeleton-icon {
+  position: relative;   /* 高于 ::after 刷动层 */
+  color: var(--text-muted, #909399);
+  font-size: 20px;
+  opacity: 0.6;
+}
+
+/* 省流模式：不刷动（用户明确不要流量，静态底色即可） */
+.tile-skeleton.is-static::after {
+  animation: none;
+}
```

**层叠顺序复核**（`.waterfall-item` 内）：

| 元素 | 定位 | z-index | 相对骨架层 |
|---|---|---|---|
| `.waterfall-media` | relative | auto | 容器 |
| `el-image`（根） | absolute（§4.4 覆盖 EP 的 relative） | auto | 在骨架层**之下**（DOM 在前） |
| `.tile-skeleton` | absolute | auto | — |
| `.retry-button` | absolute | **20** | 在骨架层**之上** ✅ |
| `.image-info-overlay` | absolute | auto，但 DOM 在 `.waterfall-media` 之后 | 在骨架层**之上** ✅ |
| `.selection-indicator` | absolute | **10** | 在骨架层**之上** ✅ |

> ⚠️ 因此 `.tile-skeleton` **禁止**设置 `z-index`（哪怕是 1）：
> `.image-info-overlay` 没有 z-index，一旦骨架层提升到 `z-index:1`，
> 信息层（ID / 尺寸 / 评级 / 爱心）会被骨架盖住 —— 这正是「整图刷动」把整张卡糊住的典型坑。

同时**删除**以下死代码 / 冲突规则：

| 待删位置 | 内容 | 原因 |
|---|---|---|
| `:1068-1087` | `.waterfall-item .el-image__placeholder { background: linear-gradient(...); animation: placeholder-shimmer }` + `@keyframes placeholder-shimmer` | EP 2.13 类名已改 `el-image__wrapper`；scoped 未加 `:deep()` → 从未生效 |
| `:1149-1157`、`:1170-1174` | `.image-placeholder` / `.image-error` 的旧背景与动画声明 | 与 `.tile-skeleton` 职责重叠；`.image-placeholder` 的 `background` 简写正是冲掉刷动渐变的元凶；`.image-error` 的图标已移入骨架层 |
| `:981-994` | `.skeleton-shimmer` | **保留**（页面级骨架仍在用），但不再与 `.image-placeholder` 同元素叠加 |

> `@keyframes shimmer`（`:996-1003`）保留并被 `.tile-skeleton::after` 复用
> → 页面级骨架与 tile 级骨架**同一套刷动**，满足「左右整图占位刷动」的一致性要求。
> 参照 [FolderTile.vue:429-449](../../../frontend/src/components/FolderTile.vue#L429) 的
> `.folder-preview-cell.is-pending::after` 同款实现（已在收藏夹磁贴中验证可用）。

### 4.7 骨架刷动色与底色的主题化（2026-11-16 实施 + 修订）

**问题一（夜间刺眼）**：`.tile-skeleton::after` 与页面级 `.skeleton-shimmer` 的高光带写死
`rgba(255, 255, 255, 0.5)` → 夜间叠加在深色底上形成**刺眼白闪**（整屏同时刷动时尤其明显）。

**问题二（日间偏弱）**：白高光叠在浅色底（`#f0f2f5`）上对比度低（Δ≈7/255），动效很微弱；
收藏夹磁贴骨架（底色 `#fff` + 白 0.28）**白天仍完全不可见**（保持现状，不引入反相）。

**统一规则**：**刷动统一用白色高光**（不做反相）—— 日间 `0.5`，夜间 `0.08` 微弱提亮。

**统一后的变量表**（`App.vue`，最终版）：

| 变量 | 日间 | 夜间 | 用途 |
|------|------|------|------|
| `--skeleton-sweep` | `rgba(255,255,255,0.5)`（白高光） | `rgba(255,255,255,0.08)`（微弱提亮） | 瀑布流 tile 骨架 + 整页骨架 |
| `--skeleton-sweep-soft` | `rgba(255,255,255,0.28)` | `rgba(255,255,255,0.08)` | 收藏夹磁贴 + 磁贴网格 |
| `--skeleton-bg` | `#f0f2f5` | `#3d3d3d` | 占位块底色（**不透明**）；日间从页面底 `#f5f7fa` 起略微调低 → 与网页底同属一档浅灰 |
| `--bg-primary` | `#f5f7fa` | `#1a1a1a` | 网页页面底色（**不改动**） |

> **透明底方案已撤销**：曾尝试 `--skeleton-bg: transparent` + 虚线轮廓，
> 实测「加载中的卡片只剩一圈虚线」观感偏空，且与首屏整页骨架（需不透明底）冲突 → 恢复不透明底。

**顺带修复的历史坑**：`FolderTile.vue` / `FolderGrid.vue` 原用
`rgba(var(--bg-primary-rgb, 255,255,255), X)`，而 `--bg-primary-rgb` **从未在 `App.vue` 定义**
→ 永远回退为白色 → 夜间白闪 + 日间无动效。已一并改用 `--skeleton-sweep-soft`。

**回退方式**：`App.vue` 内改 `--skeleton-sweep` / `--skeleton-sweep-soft` 的日夜取值即可。

详见 [docs/dark-mode.md §4.9](../../../docs/dark-mode.md)。

### 4.5 `handleImageError` 微调

```diff
 const handleImageError = async (image) => {
   // 关键修复：el-image 在 src='' 时也会触发 @error 事件
   // （本方案已让 idle 态不渲染 el-image，这里保留为兜底）
   if (!getPreviewUrl(image)) {
     loadingImages.value.delete(image.id)
     return
   }
   loadingImages.value.delete(image.id)
   ...
 }
```

- 语义不变（空 URL 不触发 fallback 链）；
- 真实失败时：`failedImages.add` → `imageState` 变 `'failed'` → 骨架 `is-failed` + 重试按钮出现。

### 4.6 省流模式（`saveDataMode = true`）

- `processQueue` 直接 return → `srcEnabled` 恒空 → 全部 tile 为 `'idle'` → 全部显示骨架；
- 骨架加 `is-static` → 不刷动（省流模式下满屏动画是噪声）；
- 切回非省流时，现有 watch（`:258-262`）调 `processQueue()` 正常起流。

---

## 5. 改动文件清单

| 文件 | 改动 | 预估行数 |
|---|---|---|
| `frontend/src/components/WaterfallGallery.vue` | 模板（新增 `.waterfall-media` 包裹层、骨架层、`v-if` 门控）、新增 `imageState()`、样式（淡入下移、新增 `.tile-skeleton`、删死规则） | +80 / −45 |
| `frontend/src/components/WaterfallGallery.spec.js` | 选择器与断言更新 + 新增三态用例 | +40 / −15 |
| `docs/superpowers/specs/2026-11-16-waterfall-preview-skeleton-design.md` | 本文档（新增） | — |

**明确不改**：后端、API、Gallery.vue、FolderTile.vue、FolderGrid.vue、EP 版本。

---

## 6. 测试计划

### 6.1 现有测试的兼容处理

现有断言依赖 `.image-placeholder`（`WaterfallGallery.spec.js` T1/T2/T3/T4/T5/T6/T8）：
骨架层类名改为 `.tile-skeleton` 后，这些断言的**语义仍然成立**（占位存在 / 消失），
只需把选择器换成 `.tile-skeleton`。

| 现有用例 | 改动 |
|---|---|
| T1「入列后默认 LOADING：所有图片占位」 | `.image-placeholder` → `.tile-skeleton` |
| T2「@load 后当前图占位消失」 | 同上 |
| T3「@error 后 fallback 失败：retry 按钮 +1」 | ⚠️ **不能机械替换**（实施中已修正，见下方注） |
| T4/T5「30s / 60s 未 load：占位持续、无 reload」 | 同上 |
| T6「retry 后占位重新出现」 | 同上 |
| T8「images 清空 → 占位消失」 | 同上 |

> **T3 的语义修正（2026-11-16 实施中修正，文档同步）**：
> 旧实现的骨架只在 `loadingImages.has(id)` 时渲染 → `@error` 之后失败图的占位**消失**，
> `.image-placeholder` 计数 = 1（只剩另一张在加载）。
> 新实现的骨架在 `state !== 'loaded'` 时渲染 → **失败态仍保留骨架卡**（并加 `is-failed`），
> `.tile-skeleton` 计数 = 2。
> 因此 T3 不能机械替换，否则会丢掉「失败图不再以普通加载占位呈现」这一断言语义。
> 实施时拆解为：
> ```js
> expect(wrapper.findAll('.tile-skeleton').length).toBe(2)                          // 失败态仍是骨架卡
> expect(wrapper.findAll('.tile-skeleton:not(.is-failed)').length).toBe(1)         // 普通加载占位只剩 1 张
> expect(wrapper.findAll('.tile-skeleton.is-failed').length).toBe(1)               // 失败态有独立标记
> expect(wrapper.findAll('.tile-skeleton-icon').length).toBe(1)                    // 居中错误标识
> expect(wrapper.findAll('.retry-button').length).toBe(1)                          // 重试按钮
> ```
>
> **N3 的能力边界**：idle 与 loading 两态的骨架 class 集合都是 `['tile-skeleton']`
> （`is-failed` / `is-static` 均为 false），DOM 层只能断言到这一层；
> 「两态像素级一致」由样式层保证（同一 `.tile-skeleton` 类 + 同一 `::after` 刷动）。

### 6.2 新增用例

| # | 用例 | 断言 |
|---|---|---|
| N1 | 未进入 `srcEnabled`（未触发） | 存在 `.tile-skeleton`；**不存在** `.tile-skeleton-icon`（无错误图标）；**不存在** `.retry-button`；`findAllComponents({name:'ElImage'}).length === 0` |
| N2 | 进入 `srcEnabled`（加载中） | 存在 `.tile-skeleton`；`ElImage` 已渲染；无 `.tile-skeleton-icon` |
| N3 | idle 与 loading 骨架**结构一致** | 两态下 `.tile-skeleton` 的 class 集合一致（除 `is-static`） |
| N4 | 真实 `@error` | 出现 `.tile-skeleton.is-failed` + `.tile-skeleton-icon` + `.retry-button`；`.tile-skeleton` 仍在（不塌陷） |
| N5 | `@load` 成功 | `.tile-skeleton` 消失；`.waterfall-media` 高度仍等于 `getPlaceholderHeight` |
| N6 | 省流模式 | 全部 tile 为 `.tile-skeleton.is-static`，无 `ElImage` 渲染，无网络请求 |
| N7 | 高度稳定性 | idle → loading → loaded 全过程中 `.waterfall-media` 的 inline height 不变（不跳版） |

### 6.3 执行

```bash
cd frontend && npx vitest run src/components/WaterfallGallery.spec.js
cd frontend && npx vitest run          # 全量回归
```

---

## 7. 人工验证清单

| 场景 | 期望 |
|---|---|
| 在线模式 + 慢网络（DevTools Slow 3G） | 首屏 tile 全部灰底 + 左右刷动；图片到达后逐张淡入，骨架消失 |
| 在线模式 + 快速滚动到底 | 未进视口的 tile 保持灰底刷动；进入视口后开始加载，**不出现小图片图标** |
| 断网 / 后端 500 | tile 出现错误标识 + 重试按钮，点击可恢复 |
| 省流模式开关来回切 | 切换后骨架/图片状态正确重置，无残留 |
| 日间 / 夜间模式 | 骨架底色分别为 `#e8e8e8` / `#3d3d3d`，刷动高光可见 |
| 收藏夹二级页 / 我的最爱 / 随机浏览 | 复用同一组件，表现一致 |
| 100+ 张滚动 | 无掉帧（骨架动画仅 `transform`）、无高度跳变 |

---

## 8. 风险与回滚

| 风险 | 评估 | 缓解 |
|---|---|---|
| 新增 `.waterfall-media` 包裹层改变 DOM 层级 | 低 | 现有 CSS 用的是后代选择器（`.waterfall-item .el-image`），不受层级变化影响；需复核 `.waterfall-item` 的 `position: relative` 与 `overflow: hidden` 仍生效 |
| 高度从 `el-image` 迁移到 `.waterfall-media` | 中 | `getPlaceholderHeight()` 逻辑不动；新增 N5/N7 断言锁定高度不变 |
| `imageState` 与 `loadingImages` 语义拆分 | 中 | `loadingImages` 仍只服务于并发计数；`processQueue` 逻辑不动 |
| error 插槽与骨架层叠加导致图标不可见 | 中 | 图标移入骨架层内部（§4.3 备注），失败态由骨架层承载 |
| 单测选择器批量替换 | 低 | 语义等价替换，6.1 已逐条列出 |

**回滚**：改动集中在单个组件文件，`git revert` 单个 commit 即可，无数据/接口副作用。

---

## 9. 不做的事 / 后续项

- ❌ 不重构为 Pinia store（当前组件内 `ref(Set)` 已够用，见 2026-07-14 设计文档 §4.3「最小改动」原则）
- ❌ 不改 EP 版本、不自研 `<img>` 懒加载
- ❌ 不动 `FolderTile.vue` / `FolderGrid.vue` 的骨架实现（本次只保证**观感一致**，不强行抽公共组件）
- 📌 后续可选：把三处骨架（页面级 / tile 级 / 磁贴级）抽成统一的 `<SkeletonTile>` 组件或全局 CSS 类，消除重复

---

## 10. 实施顺序（建议）

1. 步骤 1：CSS 层 —— 淡入下移 + 新增 `.tile-skeleton` + 删死规则（不动模板，先让「加载中」可见）
2. 步骤 2：模板层 —— 引入 `.waterfall-media` 包裹层 + 骨架层 + `v-if` 门控 + `imageState()`
3. 步骤 3：测试 —— 6.1 选择器替换 + 6.2 新增用例
4. 步骤 4：人工验证清单逐条走查（§7）
5. 步骤 5：提交（feature 分支 → `next_dev`，squash 合入）

---

*最后更新：2026-11-16 初始版本（方案 A 落地设计）*
