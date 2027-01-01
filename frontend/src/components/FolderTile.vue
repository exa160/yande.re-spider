<template>
  <div
    ref="tileRef"
    class="folder-tile"
    :class="{ 'virtual-tile': folder.isVirtual, [`virtual-${folder.id}`]: folder.isVirtual, 'compact-mode': compactMode }"
    @click="$emit('click', folder)"
  >
    <!-- folder-preview-grid 渲染条件（修复问题 10）：
         - 真实磁贴（!isVirtual）永远渲染（保持瀑布流视觉节奏）
         - 虚拟磁贴：
           - 有预览图 → 渲染（缩略图展示）
           - 无预览图：
             - compactMode=true（FavoritePanel 弹窗）→ 不渲染（消除空白占位，磁贴更紧凑）
             - compactMode=false（Gallery 收藏夹瀑布流）→ 渲染（保留 4:3 占位，与真实磁贴视觉一致）
    -->
    <div
      v-if="!folder.isVirtual || hasPreviewImages || !compactMode"
      class="folder-preview-grid"
      :style="gridStyle"
    >
      <div
        v-for="img in displayedImages"
        :key="img.id"
        :data-image-id="img.id"
        class="folder-preview-cell"
        :class="{
          'is-pending': !saveDataMode && !loadedIds.has(img.id),
          'is-loaded': loadedIds.has(img.id),
        }"
      >
        <img
          v-if="!saveDataMode"
          :src="srcEnabled.has(img.id) ? previewUrl(img) : undefined"
          :alt="img.id.toString()"
          loading="lazy"
          :class="{ 'safe-blur': safeMode && img.rating && img.rating !== 'Safe' }"
          @load="onCellLoaded(img.id)"
          @error="handlePreviewError(img.id)"
        />
        <div v-else class="folder-preview-placeholder">
          <el-icon><Picture /></el-icon>
        </div>
      </div>
    </div>
    <div class="folder-info" :class="{ 'hide-name': hideName }">
      <span class="folder-name">{{ folder.name }}</span>
      <el-icon
        v-if="folder.isVirtual"
        class="virtual-badge"
        :title="VIRTUAL_TILE_TITLES[folder.id] || folder.name"
      >
        <StarFilled v-if="folder.id === 'my-favorites'" />
        <Clock v-else-if="folder.id === 'recent-downloads'" />
        <ShuffleIcon v-else />
      </el-icon>
      <el-tag size="small">{{ folder.local_count || 0 }}</el-tag>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { Clock, Picture, StarFilled } from '@element-plus/icons-vue'
import ShuffleIcon from './ShuffleIcon.vue'
import api from '@/api'

// 虚拟磁贴的角标 tooltip 文案（我的最爱 / 随机浏览 / 最近下载）
const VIRTUAL_TILE_TITLES = {
  'my-favorites': '我的最爱',
  random: '随机浏览',
  'recent-downloads': '最近下载',
}

const props = defineProps({
  folder: { type: Object, required: true },
  saveDataMode: { type: Boolean, default: false },
  safeMode: { type: Boolean, default: false },
  // 紧凑模式（修复问题 10）：
  // - compactMode=true：虚拟磁贴无预览图时不渲染 .folder-preview-grid 容器（消除占位）
  // - compactMode=false（默认）：虚拟磁贴无预览图时仍渲染 grid 容器（保留瀑布流视觉节奏）
  // FavoritePanel 弹窗场景传 true，Gallery 收藏夹瀑布流场景不传（默认 false）
  compactMode: { type: Boolean, default: false },
  // 隐藏磁贴名称文字，仅保留图标 + 数量角标。
  // 用于磁贴较多、横向单行空间不足的场景（FavoritePanel 中 3 个虚拟磁贴等分时）。
  // 图标自带 title tooltip（VIRTUAL_TILE_TITLES），悬停仍可看到完整名称。
  hideName: { type: Boolean, default: false },
  // 后端 tile_size：adaptive / 4 / 6 / 8。
  // adaptive 时按 tile 实际宽度裁剪；显式 4/6/8 时严格显示该张数。
  tileSize: { type: String, default: 'adaptive' },
  // 磁贴进入视口时 emit('visible', folder)，供收藏夹一级页按需请求
  // /favorites/{id}/preview（视口懒加载）。FavoritePanel 等不需要预览元数据的
  // 调用方保持默认 false，避免多余观察器。
  observeVisibility: { type: Boolean, default: false },
  // 预览缓存代际：父组件重置预览（切顺序/尺寸/含在线）时自增。
  // 磁贴仍在视口内时 IntersectionObserver 不会再次回调，需要靠这里重新上报可见。
  previewEpoch: { type: Number, default: 0 },
})

const emit = defineEmits(['click', 'visible', 'hidden'])

// 预览图 URL：统一走同源 /cache/preview/{id}，与 WaterfallGallery.getPreviewUrl 同源。
//
// 为什么不直接用 API 返回的 img.preview_url：
//   yande_data.preview_url 存的是 yande.re 远端缩略图 URL（DB 原值），
//   浏览器直连会跨域 / 防盗链失败；且旧实现在该分支从不追加 cache-buster，
//   handlePreviewError 把缓存写盘后 <img> 的 src 不会变化 → 永久失败占位。
//
// 三步自愈链（与 get_preview_for_local / fetch_and_cache_preview 一致）：
//   1. /cache/preview/{id}      缓存命中直接返回；未命中 404 → @error
//   2. /cache/preview/local/{id} 有本地原图则生成缩略图写盘
//   3. /cache/preview/fetch/{id} 无本地原图则按 DB preview_url 在线下载写盘
// 步骤 2/3 成功后写 previewCacheBuster，让 <img> 带上 ?ts= 重新请求步骤 1。
const previewUrl = (image) => {
  const imageId = image?.id
  const ts = imageId !== undefined ? previewCacheBuster.value.get(imageId) : null
  return `/api/v1/gallery/cache/preview/${imageId}${ts ? `?ts=${ts}` : ''}`
}

// fallback chain 防重入：同一 image_id 多个 <img> 同时失败时只触发一次链
const fallbackInFlight = ref(new Set())
// cache-buster：fallback 写盘后给 URL 加时间戳让浏览器绕过缓存重新请求 /cache/preview/{id}
// 用 Map 而非普通对象，确保 Vue 3 响应式追踪（Map.set 触发 reactivity）
const previewCacheBuster = ref(new Map())

const handlePreviewError = async (imageId) => {
  if (fallbackInFlight.value.has(imageId)) return
  fallbackInFlight.value.add(imageId)
  try {
    // 步骤 1：尝试本地生成（缓存未命中 + 有本地原图）
    try {
      await api.get(`/gallery/cache/preview/local/${imageId}`)
      // /local/ 成功后文件已写盘，加时间戳让 <img> 重新请求 /cache/preview/{id}
      previewCacheBuster.value.set(imageId, Date.now())
      return
    } catch (_) {
      // /local/ 失败（无本地原图），继续试 /fetch/
    }
    // 步骤 2：尝试远端下载（无本地原图 → 远端下载并缓存）
    try {
      await api.get(`/gallery/cache/preview/fetch/${imageId}`)
      previewCacheBuster.value.set(imageId, Date.now())
    } catch (_) {
      // 两步都失败：保持原 broken 图状态，不打扰用户
    }
  } finally {
    fallbackInFlight.value.delete(imageId)
  }
}

// 与 WaterfallGallery.vue 保持一致的并发门控模式：
// srcEnabled 是「真实 URL 准入白名单」，只有 ID 加入此 Set 后 <img> 才会请求真实 URL。
// IntersectionObserver 在图片进入视口时把 ID push 到 loadingQueue（FIFO），
// processQueue 按 MAX_PREVIEW_CONCURRENT 限额把 ID 从队列挪到 srcEnabled。
const MAX_PREVIEW_CONCURRENT = 10
const loadingQueue = ref([])
const srcEnabled = ref(new Set())
const visibleIds = ref(new Set())
const tileRef = ref(null)
let observer = null
let resizeObserver = null

// 后端 tile_size='adaptive' 永远返 8 张，前端按 tile 实际宽度裁剪显示 4 / 6 / 8 张。
// 显式 4/6/8 时后端已经返回对应张数，这里必须原样显示；否则 339px 的 tile 会把
// 用户选的 8 张再次裁成 6 张，看起来像「收藏夹大小不生效」。
const ADAPTIVE_THRESHOLDS = [
  [450, 8],
  [300, 6],
  [0, 4],
]
const fixedDisplayCount = computed(() => {
  if (props.tileSize === 'adaptive') return null
  const count = Number(props.tileSize)
  return Number.isFinite(count) && count > 0 ? count : null
})
const displayCount = ref(8)

const measureTileWidth = () => {
  if (fixedDisplayCount.value !== null) {
    displayCount.value = fixedDisplayCount.value
    return
  }
  if (!tileRef.value) return
  const w = tileRef.value.offsetWidth
  for (const [minW, count] of ADAPTIVE_THRESHOLDS) {
    if (w >= minW) {
      displayCount.value = count
      return
    }
  }
}

const displayedImages = computed(() =>
  (props.folder.preview_images || []).slice(0, displayCount.value)
)

watch(() => props.tileSize, () => {
  nextTick(measureTileWidth)
})

// 虚拟磁贴 + 预览图占位控制：虚拟磁贴无预览图时不应渲染 .folder-preview-grid
// 容器（否则 aspect-ratio: 4/3 会占用空白区域）。仅当「非虚拟磁贴」或「有预览图」才渲染。
// hasPreviewImages 是 grid 容器 v-if 的依据；displayedImages 控制 grid 内部 cells 数量。
const hasPreviewImages = computed(() =>
  (props.folder.preview_images || []).length > 0
)

// 预览网格的列数 / 行数由「预期张数」(displayCount) 决定，**不是**「已到达的张数」。
//
// 为什么要按预期张数：
//   已到达张数会随预览图分批到达而变化（0 → 4 → 8），若按它决定列数，
//   列数会 2 → 4 变一次，格子宽高比随之改变 → 又一次视觉跳变。
//   按预期张数（4/6/8，由磁贴宽度决定）决定后，网格结构在磁贴生命周期内恒定。
const gridCols = computed(() => {
  const n = displayCount.value
  if (n <= 4) return 2
  if (n <= 6) return 3
  return 4  // 8 张 → 4 列
})

// 行数显式固定 → grid 行高由容器高度均分，**与图片是否加载完成无关**。
// 之前行高是内容驱动的（隐式 auto 行）：图片按自然比例撑高行 →
// 懒加载过程中行高在 232 ↔ 385 之间来回跳（实测），图片被裁/被撑，出现明显抖动。
const gridRows = computed(() =>
  Math.max(1, Math.ceil(displayCount.value / gridCols.value))
)

const gridStyle = computed(
  () => `--cols: ${gridCols.value}; --rows: ${gridRows.value};`
)

// 已完成加载的预览图 ID（用于淡入，避免图片"啪"地出现）
const loadedIds = ref(new Set())
const onCellLoaded = (imageId) => {
  if (loadedIds.value.has(imageId)) return
  loadedIds.value = new Set(loadedIds.value).add(imageId)
}

const processQueue = () => {
  if (props.saveDataMode) return
  const available = MAX_PREVIEW_CONCURRENT - srcEnabled.value.size
  if (available <= 0) return
  const toProcess = Math.min(available, loadingQueue.value.length)
  for (let i = 0; i < toProcess; i++) {
    srcEnabled.value.add(loadingQueue.value.shift())
  }
}

// 已注册的 cell（避免重复 observe 同一个 DOM 节点）
// 用 WeakSet 而非 Set：cell 被 v-for 复用/替换后旧引用可被 GC
const observedCells = new WeakSet()

// 注册当前已挂载的所有 cell 到 IntersectionObserver。
// 必须用实例作用域的 template ref（tileRef）而非 document.querySelector，
// 否则多个 FolderTile 共存时只有第一个 tile 的 cells 被 observe（C1 bug）。
const observeCells = () => {
  const root = tileRef.value
  if (!root || !observer) return
  root.querySelectorAll('[data-image-id]').forEach((cell) => {
    if (observedCells.has(cell)) return
    observedCells.add(cell)
    observer.observe(cell)
  })
}

const setupObserver = () => {
  if (typeof IntersectionObserver === 'undefined') return
  observer = new IntersectionObserver(
    (entries) => {
      entries.forEach(entry => {
        const id = parseInt(entry.target.dataset.imageId)
        if (entry.isIntersecting && !visibleIds.value.has(id)) {
          visibleIds.value.add(id)
          if (!srcEnabled.value.has(id) && !loadingQueue.value.includes(id)) {
            loadingQueue.value.push(id)
            processQueue()
          }
        }
      })
    },
    { rootMargin: '200px' }
  )
}

// 磁贴级观察器：只关心「这个 folder 的磁贴是否进入视口」，用于父组件按需请求
// 预览元数据。必须单独于 cell 观察器（cell 观察器只在已有 preview_images 时才有目标）。
let visibilityObserver = null
const isVisible = ref(false)
// 磁贴进入视口后需稳定停留该时长才上报可见，避免快速滚过时逐页触发预览列表请求
const VISIBLE_EMIT_DELAY_MS = 150
let visibleTimer = null
let announcedVisible = false

const setupVisibilityObserver = () => {
  if (!props.observeVisibility) return
  if (typeof IntersectionObserver === 'undefined') {
    // 无 IntersectionObserver：退化为挂载即视为可见，保证预览与数量仍能加载
    isVisible.value = true
    announcedVisible = true
    emit('visible', props.folder)
    return
  }
  visibilityObserver = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        isVisible.value = entry.isIntersecting
        if (entry.isIntersecting) {
          if (!announcedVisible && !visibleTimer) {
            visibleTimer = setTimeout(() => {
              visibleTimer = null
              if (isVisible.value) {
                announcedVisible = true
                emit('visible', props.folder)
              }
            }, VISIBLE_EMIT_DELAY_MS)
          }
        } else {
          if (visibleTimer) {
            clearTimeout(visibleTimer)
            visibleTimer = null
          }
          if (announcedVisible) {
            announcedVisible = false
            emit('hidden', props.folder)
          }
        }
      })
    },
    { rootMargin: '200px' }
  )
  if (tileRef.value) visibilityObserver.observe(tileRef.value)
}

// 预览重置后磁贴可能仍在视口内（observer 不会再回调），按代际重新上报可见
watch(() => props.previewEpoch, () => {
  if (isVisible.value) {
    if (visibleTimer) {
      clearTimeout(visibleTimer)
      visibleTimer = null
    }
    announcedVisible = true
    emit('visible', props.folder)
  }
})

onMounted(() => {
  measureTileWidth()
  setupObserver()
  observeCells()
  setupVisibilityObserver()

  // ResizeObserver 监听 tile 宽度变化，触发重新裁剪
  if (typeof ResizeObserver !== 'undefined' && tileRef.value) {
    resizeObserver = new ResizeObserver(() => measureTileWidth())
    resizeObserver.observe(tileRef.value)
  }
})

onUnmounted(() => {
  if (visibleTimer) {
    clearTimeout(visibleTimer)
    visibleTimer = null
  }
  observer?.disconnect()
  observer = null
  visibilityObserver?.disconnect()
  visibilityObserver = null
  resizeObserver?.disconnect()
  resizeObserver = null
})

// 监听 folder 变化，防御性重置内部状态（虽 folder 一般不会变）
watch(() => props.folder.id, async () => {
  loadingQueue.value = []
  srcEnabled.value = new Set()
  visibleIds.value = new Set()
  if (visibleTimer) {
    clearTimeout(visibleTimer)
    visibleTimer = null
  }
  announcedVisible = false
  isVisible.value = false
  await nextTick()
  if (props.observeVisibility && visibilityObserver && tileRef.value) {
    visibilityObserver.unobserve?.(tileRef.value)
    visibilityObserver.observe(tileRef.value)
  }
})

// 虚拟磁贴的 preview_images 是异步到达的（useFavoriteFoldersList 拉 /random_browse/preview
// 与 /my_favorites/preview），刷新页面时 onMounted 时数组还是空的 → 当时没有任何 cell
// 被 observe；等 cells 渲染出来后再没人 observe 它们 → id 永远进不了 loadingQueue
// → srcEnabled 缺 id → <img> 没有 src（表现为 loading="lazy" 的空图 + 失败占位）。
// 这里在 preview 列表变化后补注册新 cell。签名用 id 列表，避免数组引用变化导致重复触发。
watch(
  () => displayedImages.value.map((img) => img.id).join(','),
  async () => {
    await nextTick()
    observeCells()
  }
)

// 监听 saveDataMode：开启省流时清空已加载状态；
// 关闭省流时，把历史上已可见过的 cell ID 重新入队（IntersectionObserver
// 不会对停留视口内的 cell 重复触发回调，所以必须自己入队）。
watch(() => props.saveDataMode, async (newMode) => {
  await nextTick()
  if (newMode) {
    srcEnabled.value = new Set()
    loadingQueue.value = []
    return
  }
  for (const id of visibleIds.value) {
    if (!srcEnabled.value.has(id) && !loadingQueue.value.includes(id)) {
      loadingQueue.value.push(id)
    }
  }
  processQueue()
})
</script>

<style scoped>
.folder-tile {
  display: block;
  width: 100%;
  border-radius: 12px;
  overflow: hidden;
  background: var(--bg-secondary);
  cursor: pointer;
  transition: transform 0.2s, box-shadow 0.2s;
}
.folder-tile:hover {
  transform: translateY(-2px);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.15);
}

.folder-preview-grid {
  display: grid;
  grid-template-columns: repeat(var(--cols), 1fr);
  /* 显式行高：行高由容器高度均分，与图片加载状态无关 → 懒加载时不再抖动 */
  grid-template-rows: repeat(var(--rows), 1fr);
  gap: 2px;
  aspect-ratio: 4 / 3;
}
.folder-preview-cell {
  background: var(--bg-tertiary);
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  /* grid item 默认 min-height:auto 会被内容（图片自然高度）撑开 → 必须归零 */
  min-height: 0;
  position: relative;
}
.folder-preview-cell img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  opacity: 0;
  transition: opacity 0.25s ease;
}
/* 图片加载完成 → 淡入，避免"啪"地出现 */
.folder-preview-cell.is-loaded img {
  opacity: 1;
}
/* 未加载的格子：骨架微光（替代原来的纯灰块） */
.folder-preview-cell.is-pending::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(
    90deg,
    transparent,
    var(--skeleton-sweep-soft, rgba(255, 255, 255, 0.28)),
    transparent
  );
  animation: folder-tile-shimmer 1.4s infinite;
}
@keyframes folder-tile-shimmer {
  0% {
    transform: translateX(-100%);
  }
  100% {
    transform: translateX(100%);
  }
}
.folder-preview-placeholder {
  color: var(--text-muted);
  font-size: 20px;
  opacity: 0.5;
}

.folder-info {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
}
.folder-name {
  flex: 1;
  font-weight: 500;
  font-size: 13px;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* 隐藏名称（磁贴过多、横向空间不足时）：只留图标 + 数量角标并居中 */
.folder-info.hide-name {
  justify-content: center;
  gap: 6px;
  padding: 8px 6px;
}
.folder-info.hide-name .folder-name {
  display: none;
}

html.dark-mode .folder-tile {
  background: var(--bg-secondary);
}

.folder-preview-cell .safe-blur {
  filter: blur(20px) brightness(var(--safe-blur-brightness, 0.7));
}

/* 虚拟磁贴（我的最爱 / 随机浏览 / 最近下载）
 * 区分两种使用场景：
 * 1. compact-mode（FavoritePanel 弹窗）：无预览图时 grid 不渲染，整体紧凑
 * 2. 非 compact（Gallery 收藏夹网格）：保留 .folder-preview-grid 占位
 *
 * C 修复：虚拟磁贴原先用 min-height: 120px 撑高度，与真实磁贴的 4:3 盒子高度模型
 * 不一致 → 同一行里磁贴高度不齐（瀑布流里表现为底部参差）。
 * 现在统一走 4:3 盒子（aspect-ratio 由 .folder-preview-grid 提供），
 * 虚拟磁贴与真实磁贴高度完全一致；compact 模式仍然不强制占位。
 */
.virtual-tile .folder-preview-grid {
  background: var(--bg-tertiary);
}
.virtual-tile.compact-mode .folder-preview-grid {
  /* compact 模式（FavoritePanel）：由 v-if 控制 grid 是否渲染，此规则仅影响背景色 */
  background: transparent;
}

.virtual-badge {
  font-size: 14px;
  color: var(--el-color-primary, #409EFF);
  flex-shrink: 0;
}
html.dark-mode .virtual-badge {
  color: var(--el-color-primary, #79bbff);
}
</style>
