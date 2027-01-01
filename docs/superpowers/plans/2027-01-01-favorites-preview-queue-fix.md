# 收藏夹预览队列快速滚动阻塞修复实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 快速滚过收藏夹列表时，只让停留在视口内的磁贴触发 `/api/v1/favorites/{id}/preview`；滚走的排队请求被丢弃，不再阻塞当前可见磁贴的预览数据和后续图片懒加载。

**Architecture:** `FolderTile` 对视口可见做 150ms 稳定判定，并上报 `visible` / `hidden`；`FolderGrid` 转发事件；`Gallery` 维护当前可见 folder 集合，预览队列出队时跳过并清理已不可见任务，隐藏后重新可见可重新入队。后端接口、响应结构、UI 文案均不变。

**Tech Stack:** Vue 3 `<script setup>`、IntersectionObserver、Vitest + `@vue/test-utils`；后端 FastAPI 无需修改。

**Spec:** `docs/superpowers/specs/2026-08-20-favorites-mode-design.md` §4.2（逐 folder 预览）与 2027-01-01 正式服只读评估结论。

## Global Constraints

- 不修改 `/api/v1/favorites/{id}/preview` 的接口契约、参数和响应结构。
- 不修改预览图 UI、对话框文案、收藏夹计数展示逻辑。
- 保持预览列表请求并发上限 `PREVIEW_MAX_CONCURRENT = 3`，不放大并发。
- 保持 `previewOrder`、`includeOnline`、`tileSize` 的配置语义不变。
- 按 `AGENTS.md`：未经用户审核不得 commit / push；本计划不包含自动提交步骤。
- 本计划只改前端；若前端修复后正式服热缓存下最终可见磁贴仍超过 2s，再另开计划评估后端计数刷新降载。

## Review Focus

- 磁贴只在视口内短暂停留（快速滚动中 <150ms）：不得发出 `visible`，也不得触发预览列表请求。
- 已进入视口、但请求还在队列中未开始时滚走：该排队任务必须被丢弃，且必须清掉 `previewRequested`，不能占并发槽。
- 滚走后再次滚回视口：必须能够重新入队并请求预览，不能因为旧的去重 key 永远跳过。
- 请求已 in-flight 时滚走：不取消请求；响应仍可写回 `folder.preview_images` 作为缓存，最多只占当前 3 个并发槽。
- 预览配置重置（`previewGeneration` / `previewEpoch`）：旧代际任务全部丢弃，仍在视口内的磁贴重新上报并请求。
- 关键字过滤或列表替换导致磁贴卸载：可见集合要清理，不能为已不在当前列表的 folder 继续发请求。

---

### Task 1: FolderTile 视口稳定判定与 hidden 事件

**Files:**
- Modify: `frontend/src/components/FolderTile.vue:99`（defineEmits）、`:265-312`（观察器与 previewEpoch watcher）、`:327-334`（onUnmounted）
- Test: `frontend/src/components/FolderTile.spec.js:552-635`

**Interfaces:**
- Consumes: 既有 `props.observeVisibility`、`props.previewEpoch`、`props.folder`。
- Produces: `emit('visible', folder)` 在磁贴持续可见 150ms 后触发；`emit('hidden', folder)` 在已上报 visible 后离开视口时触发；常量 `VISIBLE_EMIT_DELAY_MS = 150`。

- [ ] **Step 1: 写失败测试**

在 `FolderTile.spec.js` 的 `describe('FolderTile 视口可见回调', ...)` 中改用 fake timers，并补以下断言：

```js
beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

// 进入视口后 150ms 内不 emit visible，150ms 后才 emit
observer.cb([{ isIntersecting: true, target: wrapper.element }])
await flushPromises()
expect(wrapper.emitted('visible')).toBeUndefined()
vi.advanceTimersByTime(149)
await flushPromises()
expect(wrapper.emitted('visible')).toBeUndefined()
vi.advanceTimersByTime(1)
await flushPromises()
expect(wrapper.emitted('visible')).toHaveLength(1)

// 150ms 内离开：不 emit visible，也不 emit hidden
observer.cb([{ isIntersecting: true, target: wrapper.element }])
vi.advanceTimersByTime(100)
observer.cb([{ isIntersecting: false, target: wrapper.element }])
vi.advanceTimersByTime(200)
await flushPromises()
expect(wrapper.emitted('visible')).toBeUndefined()
expect(wrapper.emitted('hidden')).toBeUndefined()

// 已上报 visible 后离开：emit hidden(folder)
observer.cb([{ isIntersecting: true, target: wrapper.element }])
vi.advanceTimersByTime(150)
await flushPromises()
observer.cb([{ isIntersecting: false, target: wrapper.element }])
await flushPromises()
expect(wrapper.emitted('hidden')).toHaveLength(1)
expect(wrapper.emitted('hidden')[0][0]).toMatchObject({ id: 7 })
```

同步修改现有可见性用例：在 `observer.cb([{ isIntersecting: true, ... }])` 之后、断言 `visible` 之前加 `vi.advanceTimersByTime(150); await flushPromises()`。`previewEpoch` 重新上报和「无 IntersectionObserver 降级」仍保持立即 emit，不做延迟。

- [ ] **Step 2: 运行测试确认失败**

Run: `cd frontend && npx vitest run src/components/FolderTile.spec.js`
Expected: 新断言失败——当前进入视口立即 emit visible，且没有 hidden 事件。

- [ ] **Step 3: 实现 FolderTile 可见性生命周期**

在 `FolderTile.vue`：
1. `defineEmits` 增加 `'hidden'`。
2. 增加 `const VISIBLE_EMIT_DELAY_MS = 150`、`let visibleTimer = null`、`let announcedVisible = false`。
3. `setupVisibilityObserver` 的回调改为：进入视口时置 `isVisible.value = true`，若 `!announcedVisible && !visibleTimer` 则 `setTimeout(..., VISIBLE_EMIT_DELAY_MS)`，计时结束时仍 `isVisible.value` 才置 `announcedVisible = true` 并 `emit('visible', props.folder)`；离开视口时置 `isVisible.value = false`，清除 `visibleTimer`，若 `announcedVisible` 则置 false 并 `emit('hidden', props.folder)`。
4. `watch(() => props.previewEpoch, ...)`：若 `isVisible.value`，清除挂起的 `visibleTimer`，置 `announcedVisible = true`，立即 `emit('visible', props.folder)`。
5. 无 `IntersectionObserver` 的降级分支：保持挂载即 `announcedVisible = true; emit('visible', props.folder)`。
6. `onUnmounted` 清除 `visibleTimer`。

- [ ] **Step 4: 运行测试确认通过**

Run: `cd frontend && npx vitest run src/components/FolderTile.spec.js`
Expected: PASS。

---

### Task 2: FolderGrid 转发 hidden 事件

**Files:**
- Modify: `frontend/src/components/FolderGrid.vue:19-28`（FolderTile 绑定）、`:95`（defineEmits）
- Test: `frontend/src/components/FolderGrid.spec.js:40-61`（stub 与新增用例）

**Interfaces:**
- Consumes: `FolderTile` 的 `hidden` 事件。
- Produces: `FolderGrid` 对外 `emit('hidden', folder)`。

- [ ] **Step 1: 写失败测试**

在 `FolderGrid.spec.js` 的 FolderTile stub 中把 `emits` 改为 `['click', 'visible', 'hidden']`，新增：

```js
it('FolderTile 发出 hidden → FolderGrid 向上转发', async () => {
  const folder = mkFolder(1)
  const wrapper = factory({ folders: [folder] })
  wrapper.findComponent({ name: 'FolderTile' }).vm.$emit('hidden', folder)
  expect(wrapper.emitted('hidden')[0][0]).toMatchObject({ id: 1 })
})
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd frontend && npx vitest run src/components/FolderGrid.spec.js`
Expected: FAIL——`FolderGrid` 未声明/转发 `hidden`。

- [ ] **Step 3: 实现转发**

`FolderGrid.vue`：`defineEmits` 增加 `'hidden'`；`FolderTile` 上增加 `@hidden="$emit('hidden', f)"`。

- [ ] **Step 4: 运行测试确认通过**

Run: `cd frontend && npx vitest run src/components/FolderGrid.spec.js`
Expected: PASS。

---

### Task 3: Gallery 可见集合与预览队列清理

**Files:**
- Modify: `frontend/src/views/Gallery.vue:127-142`（FolderGrid 绑定）、`:453-461`（队列状态）、`:582-592`（resliceFolders）、`:596-658`（重置/入队/出队）、`:986-1018`（loadFolders）
- Test: `frontend/src/views/Gallery.spec.js:230-240`（stub 声明）、`:3122-3415`（收藏夹预览 describe）

**Interfaces:**
- Consumes: `FolderGrid` 的 `@visible` / `@hidden`；既有 `previewFolder(folder.id, { limit, previewOrder, includeOnline })`。
- Produces: `visibleFolderIds: Set<number>`、`handleFolderTileHidden(folder)`、`dropQueuedPreview(folderId)`、`takeNextPreviewTask(): {folder, gen} | null`。

- [ ] **Step 1: 写失败测试**

先把 Gallery.spec 的 FolderGrid stub `emits` 加上 `'hidden'`，再在 `describe('Gallery.vue 收藏夹列表/预览拆分', ...)` 新增三个用例。第一个用例用一个会挂起的 `previewFolderMock` 占满 3 个并发槽：

```js
it('滚出视口的排队预览请求被丢弃，不占用并发槽', async () => {
  const folders = mkFolders(4)
  getAllFoldersMock.mockResolvedValue({ data: folders })
  const resolvers = []
  previewFolderMock.mockImplementation(() => new Promise((resolve) => {
    resolvers.push(() => resolve({ data: { total: 1, preview_images: [] } }))
  }))
  const wrapper = factory()
  await flushPromises()
  await enterFavorites(wrapper)
  await flushPromises()
  folders.forEach((f) => wrapper.vm.handleFolderTileVisible(f))
  await flushPromises()
  expect(previewFolderMock).toHaveBeenCalledTimes(3)
  wrapper.vm.handleFolderTileHidden(folders[3])
  resolvers.shift()()
  await flushPromises()
  expect(previewFolderMock.mock.calls.map((c) => c[0])).not.toContain(4)
  resolvers.forEach((fn) => fn())
  await flushPromises()
})
```

第二个用例验证隐藏后重新进入视口能重新请求：占满 3 槽 → 第 4 个 folder visible 入队 → hidden 丢弃 → 释放一个槽 → 再次 visible → 必须请求 folder 4。

第三个用例验证列数变化缩短列表时清理可见集合：60 个 folder 加载到第 2 页（24 条）→ 占满 3 槽后让末尾 folder 24 入队 → 触发 `columns-change=3` 使列表缩到 18 条 → 释放一个槽后不得再请求 folder 24。

- [ ] **Step 2: 运行测试确认失败**

Run: `cd frontend && npx vitest run src/views/Gallery.spec.js`
Expected: FAIL——当前 `handleFolderTileHidden` 不存在，且第 4 个排队任务在释放槽后仍会发出请求。

- [ ] **Step 3: 实现可见集合与队列清理**

在 `Gallery.vue`：
1. `FolderGrid` 绑定 `@hidden="handleFolderTileHidden"`。
2. 增加 `const visibleFolderIds = new Set()`。
3. `handleFolderTileVisible(folder)`：忽略 `folder.isVirtual`；`visibleFolderIds.add(folder.id)` 后调用 `enqueueFolderPreview(folder)`。
4. `handleFolderTileHidden(folder)`：`visibleFolderIds.delete(folder.id)`，并调用 `dropQueuedPreview(folder.id)`。
5. `dropQueuedPreview(folderId)`：倒序遍历 `previewQueue`，删除 `task.gen === previewGeneration.value && task.folder.id === folderId` 的任务，并 `previewRequested.delete(`${task.gen}|${folderId}`)`。
6. 新增 `takeNextPreviewTask()`：循环 `previewQueue.shift()`；`task.gen !== previewGeneration.value` 则跳过；`!visibleFolderIds.has(task.folder.id)` 则删除对应 `previewRequested` key 后跳过；否则返回该任务。
7. `pumpPreviewQueue()` 改为循环调用 `takeNextPreviewTask()`，取不到任务即结束。
8. `resetFolderPreviews()` 中额外 `visibleFolderIds.clear()`（旧代际队列与去重 key 原本已清）。
9. `loadFolders()` 设置 `currentFolders.value = items` 后，以及 `resliceFolders()` 设置 `currentFolders.value = items` 后，都调用 `pruneVisibleFolders(items)`，清理可见集合中不在 `items` 里的 id 并对被清理的 id 调 `dropQueuedPreview`，避免过滤/列数变化切片后残留幽灵请求。

- [ ] **Step 4: 运行测试确认通过**

Run: `cd frontend && npx vitest run src/views/Gallery.spec.js`
Expected: PASS；现有「进入一级页不主动请求 preview」「同一 folder 只请求一次」「配置重置 preview-epoch」等用例继续通过。

---

### Task 4: 全量回归与验收

**Files:** 无生产代码变更。

- [ ] **Step 1: 运行前端全量测试**

Run: `cd frontend && npx vitest run`
Expected: 全部 PASS（新增用例与既有 FolderTile/FolderGrid/Gallery 用例均通过）。

- [ ] **Step 2: 构建前端**

Run: `cd frontend && npm run build`
Expected: 构建成功。

- [ ] **Step 3: 部署后只读验收**

部署到测试/正式环境后，用浏览器打开收藏夹 tab 并快速滚到底，观察 Network：
- 快速滚动过程中不再出现为中间页全部 folder 发起的预览列表请求；
- `/api/v1/favorites/{id}/preview` 的请求数接近最终视口内磁贴数（1280×800 下首屏/末屏约 9~12 个），不是全部 103 个；
- 停止滚动后，末屏可见磁贴的预览列表请求在 1~2 秒内（热缓存）完成，后续图片懒加载不再等待几十秒队列；
- 滚回上方已滚过的 folder 时，仍能重新请求并显示预览。

---

## 方案说明

- **不做请求中止（AbortController）**：已 in-flight 的请求最多 3 个，取消需要改 `previewFolder` 签名与 axios signal 透传，且服务端同步 DB 线程未必能真正中断查询；收益小于改动成本。
- **不改后端**：本次阻塞的主要放大因素是前端把中间经过的 103 个 folder 全部入队并 FIFO 串行消费。前端去抖 + 丢弃后，只有最终可见磁贴触发请求；冷缓存最坏情况下也只剩约 9~12 个请求 × 约 0.9s ÷ 并发 3 的尾部等待。
- **后续可选**：若部署后仍观察到末屏等待超过 2s，再单独评估 `preview_folder` 的 `local_count` 同步刷新降载（TTL 或批量刷新），不在本计划范围内。
