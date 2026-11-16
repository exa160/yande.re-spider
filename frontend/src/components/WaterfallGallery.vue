<template>
  <div class="waterfall-gallery" ref="galleryRef">
    <!-- 骨架屏加载状态 -->
    <div 
      v-if="loading" 
      class="skeleton-container"
      :style="`column-count: ${columnCount}`"
    >
      <div
        v-for="i in skeletonCount"
        :key="i"
        class="skeleton-item"
        :style="{ height: skeletonHeights[i - 1] + 'px' }"
      >
        <div class="skeleton-shimmer"></div>
      </div>
    </div>

    <!-- 瀑布流布局 -->
    <div v-else ref="containerRef" class="waterfall-container">
      <!-- image 模式：保持现有渲染逻辑 -->
      <template v-if="itemType === 'image'">
        <div
          v-for="(column, colIndex) in reorderedColumns"
          :key="`col-${colIndex}`"
          class="waterfall-column"
        >
          <div
            v-for="image in column"
            :key="image.id"
            :data-image-id="image.id"
            class="waterfall-item"
            :class="{
              'selected': isSelected(image),
              'image-loaded': loadedImages.has(image.id) || !image.preview_url?.startsWith('http'),
              'touch-focused': touchFocusedId === image.id || mouseFocusedId === image.id
            }"
            @click="handleImageClick(image)"
            @touchstart="handleTouchStart(image, $event)"
            @touchmove="handleTouchMove($event)"
            @touchend="handleTouchEnd(image, $event)"
            @contextmenu.prevent="handleLongPress(image)"
            @mousedown="handleMouseDown(image, $event)"
            @mouseup="handleMouseUp(image, $event)"
            @mousemove="handleMouseMove(image, $event)"
          >
            <!-- 长按选择提示 -->
            <div v-if="isSelected(image)" class="selection-indicator">
              <el-icon><Check /></el-icon>
            </div>

            <!-- 图片容器：高度由这里统一控制，el-image / 骨架层都绝对定位铺满 -->
            <div class="waterfall-media" :style="{ height: getPlaceholderHeight(image) + 'px' }">
              <!-- idle 时不渲染 el-image：避免 <img src=""> 触发 EP 的 error 通道，
                   把「还没开始加载」误渲染成「加载失败」 -->
              <el-image
                v-if="imageState(image) !== 'idle'"
                :key="image.id"
                :src="getPreviewUrl(image)"
                :alt="image.id.toString()"
                fit="cover"
                class="waterfall-image"
                :class="{
                  'fade-in': imageState(image) === 'loaded',
                  'safe-blur': safeMode && image.rating !== 'Safe'
                }"
                @error="handleImageError(image)"
                @load="handleImageLoad(image)"
              >
                <!-- error 插槽留空：错误标识统一由下面的骨架层承载（避免两层叠加、避免重复背景） -->
              </el-image>

              <!-- 自有骨架层：idle / loading / failed 都盖在这里，视觉统一 -->
              <div
                v-if="imageState(image) !== 'loaded'"
                class="tile-skeleton"
                :class="{ 'is-failed': imageState(image) === 'failed', 'is-static': saveDataMode }"
              >
                <!-- 仅失败态显示错误标识；idle / loading 态不显示任何图标 -->
                <el-icon v-if="imageState(image) === 'failed'" class="tile-skeleton-icon">
                  <Picture />
                </el-icon>
              </div>
            </div>

            <!-- 重试按钮 -->
            <div v-if="shouldShowRetry(image)" class="retry-button" @click="(e) => handleImageRetry(image, e)">
              <el-icon v-if="retryingImages.has(image.id)" class="is-loading"><Loading /></el-icon>
              <el-icon v-else><RefreshRight /></el-icon>
            </div>

            <!-- 图片信息悬浮层 -->
            <div class="image-info-overlay">
              <div class="image-info-content">
                <!-- 左右分栏与大图浏览（.float-header-left / .float-footer-left）保持同一套结构：
                     左组=元数据，右组=操作。不靠 margin-left:auto 隐式吸空间，
                     否则「已下载」dot 的有无会改变收藏按钮的位置。 -->
                <div class="info-group-left">
                  <span class="info-id">ID: {{ image.id }}</span>
                  <span class="info-size">{{ image.width }}x{{ image.height }}</span>
                  <el-tag :type="getRatingType(image.rating)" size="small" class="info-rating">
                    {{ image.rating }}
                  </el-tag>
                  <!-- 下载态：进行中（转圈）/ 已下载（绿点）。
                       状态来自 useDownloadState 单例，后端队列里存在任务即为「进行中」，
                       收藏自动下载也会被轮询对账捕获。
                       两种指示器都留在 .info-group-left 内，收藏按钮位置不受其有无影响。 -->
                  <el-icon
                    v-if="downStateOf(image) === 'downloading'"
                    class="is-loading info-downloading"
                    title="下载中"
                  >
                    <Loading />
                  </el-icon>
                  <div v-else-if="downStateOf(image) === 'downloaded'" class="downloaded-dot"></div>
                </div>
                <div v-if="showHeart" class="info-group-right">
                  <!-- v2 我的最爱：HeartOverlay 渲染在右组内（非 absolute 定位），由右组 flex 自适应 -->
                  <HeartOverlay
                    :image-id="image.id"
                    :initial-favorited="image.is_favorited === true"
                    :show-heart="showHeart"
                    @changed="(payload) => emit('favorite-toggled', payload)"
                  />
                </div>
              </div>
            </div>

            <!-- 选中遮罩 -->
            <div v-if="isSelected(image)" class="selection-overlay"></div>
          </div>
        </div>
      </template>

      <!-- folder 模式：使用 slot -->
      <template v-else>
        <div
          v-for="(column, colIndex) in reorderedColumns"
          :key="`col-${colIndex}`"
          class="waterfall-column"
        >
          <div
            v-for="item in column"
            :key="item.id"
            class="folder-slot-wrapper"
            :data-folder-id="item.id"
          >
            <slot :folder="item" :safe-mode="safeMode" />
          </div>
        </div>
      </template>
    </div>

    <!-- 空状态 -->
    <el-empty v-if="!loading && images.length === 0 && !loadError" description="暂无图片" />

    <!-- 加载更多：v-show 替代 v-if，保证 DOM 节点稳定，让 IntersectionObserver 始终挂在同一个元素上 -->
    <div v-show="(hasMore || loadError) && !loading" ref="loadMoreRef" class="load-more">
      <el-button
        @click="handleLoadMoreClick"
        :disabled="loadingMore"
        class="load-more-btn"
      >
        <span v-if="loadingMore" class="load-more-loading">
          <el-icon class="is-loading"><Loading /></el-icon>
          加载中...
        </span>
        <span v-else-if="loadError">重新加载</span>
        <span v-else>加载更多</span>
      </el-button>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import { Loading, Picture, Check, RefreshRight } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import api from '@/api'
import HeartOverlay from '@/components/HeartOverlay.vue'
import { useFavoritesConfig } from '@/composables/useFavoritesConfig'
import { useDownloadState } from '@/composables/useDownloadState'
import { COLUMN_GAP, getColumnCount as calcColumnCount } from '@/composables/columnLayout'

const props = defineProps({
  images: {
    type: Array,
    default: () => []
  },
  loading: {
    type: Boolean,
    default: false
  },
  hasMore: {
    type: Boolean,
    default: false
  },
  selectable: {
    type: Boolean,
    default: false
  },
  selectedImages: {
    type: Array,
    default: () => []
  },
  sourceMode: {
    type: String,
    default: 'local'
  },
  saveDataMode: {
    type: Boolean,
    default: true
  },
  isLoadingMore: {
    type: Boolean,
    default: false
  },
  loadError: {
    type: Boolean,
    default: false
  },
  safeMode: {
    type: Boolean,
    default: false
  },
  itemType: {
    type: String,
    default: 'image',
    validator: (v) => ['image', 'folder'].includes(v),
  },
  // v2 我的最爱 / 随机浏览：是否在每个图片上显示 HeartOverlay
  // - showHeart=true → 渲染 HeartOverlay，且 loadNewPage() 在 enableMyFavorites=true 时加 include_favorite_status
  // - showHeart=false → 不渲染 HeartOverlay，loadNewPage() 也不加参数
  showHeart: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits([
  'image-click',
  'image-select',
  'load-more',
  'load-error',
  'multi-select-start',
  // v2 我的最爱：HeartOverlay @changed → 重新向上抛出（父级 Gallery.vue 可同步本地状态）
  'favorite-toggled',
  // 列数变化通知（收藏夹一级页按列数对齐分页条数用）
  'columns-change'
])

// v2 我的最爱 / 随机浏览总开关：singleton ref，跨组件共享
const { enableMyFavorites } = useFavoritesConfig()

// 下载态（下载中 / 已下载）：与 Gallery 详情页共用同一单例，本组件只读不轮询，
// 轮询由 Gallery.vue 的 mount/unmount 生命周期驱动（避免多个定时器）
const { downStateOf } = useDownloadState()

// 监听 isLoadingMore prop，当父组件重置时同步状态
watch(() => props.isLoadingMore, (newVal) => {
  if (!newVal) {
    loadingMore.value = false
  }
})

// 省流模式切换：关闭时开始加载队列中的可见图片
watch(() => props.saveDataMode, (newVal) => {
  if (!newVal) {
    nextTick(() => processQueue())
  }
})

const loadingMore = ref(false)
const failedImages = ref(new Set())
const loadingImages = ref(new Set())
const loadedImages = ref(new Set())
const retryingImages = ref(new Set())
const displayedImages = ref([])

// 自动 fallback 链：与 FolderTile.handlePreviewError 一致
// fallbackInFlight：同一 image_id 防重入（多个 trigger 同时触发只跑一次链）
const fallbackInFlight = ref(new Set())
// previewCacheBuster：fallback 写盘后给 URL 加时间戳让 <el-image> 重新请求 /cache/preview/{id}
// 用 Map 而非普通对象，确保 Vue 3 响应式追踪（Map.set 触发 reactivity）
const previewCacheBuster = ref(new Map())

// 懒加载并发控制：限制同时加载的预览图数量，FIFO 顺序
const MAX_PREVIEW_CONCURRENT = 10
const srcEnabled = ref(new Set())       // 已启用 src 的图片 ID（门控：只有在此集合中 getPreviewUrl 才返回真实 URL）
const loadingQueue = ref([])            // FIFO 等待队列（图片 ID 数组，先进先出）

// 长按选择相关
const touchFocusedId = ref(null)
const longPressTimer = ref(null)
const isLongPress = ref(false)
const longPressSelectedId = ref(null) // 长按刚选中的图片 ID，滑动时跳过
const touchMoved = ref(false) // 标记当前触摸是否已移动
const LONG_PRESS_DURATION = 500
const MOVE_THRESHOLD = 10 // 移动阈值，超过则不触发长按
const touchStartPos = ref({ x: 0, y: 0 })
const longPressTriggered = ref(false) // 长按是否已触发
const touchTargetImageId = ref(null) // 触摸目标图片 ID

// 鼠标长按支持
const isMouseDown = ref(false)
const mouseFocusedId = ref(null)
const mouseStartPos = ref({ x: 0, y: 0 })
const LONG_PRESS_DURATION_PC = 400 // PC端长按时长

// 懒加载：追踪已进入可视区的图片
const visibleImages = ref(new Set())
let observer = null
let loadMoreObserver = null
let galleryResizeObserver = null

const containerRef = ref(null)
const galleryRef = ref(null)
const loadMoreRef = ref(null)
const columnCount = ref(4)
const columnHeights = ref([])
const containerWidth = ref(1200)

// 骨架屏数量和宽高比（模拟真实图片比例分布）
// 数量随列数增长：超宽屏 10 列时，20 个骨架只能铺 2 行 → 视觉上过于稀疏
const skeletonCount = computed(() => Math.max(20, columnCount.value * 3))
// 宽高比数组（height/width），模拟不同比例的图片
const skeletonRatios = [
  0.75, 1.2, 0.6, 1.5, 0.8,
  1.33, 0.67, 1.0, 1.4, 0.7,
  0.85, 1.6, 0.9, 1.25, 0.65,
  1.45, 0.72, 1.1, 0.55, 1.35
]

// 根据容器宽度和比例计算骨架屏高度
const getSkeletonWidth = () => {
  // 使用 galleryRef 获取实际容器宽度
  if (galleryRef.value) {
    containerWidth.value = galleryRef.value.offsetWidth
  }
  return (containerWidth.value - COLUMN_GAP * (columnCount.value - 1)) / columnCount.value
}

const skeletonHeights = computed(() => {
  const width = getSkeletonWidth()
  // 循环取比例，保证骨架屏数量 > skeletonRatios.length 时也有有效高度
  return Array.from(
    { length: skeletonCount.value },
    (_, i) => Math.round(width * skeletonRatios[i % skeletonRatios.length])
  )
})

// 监听 loading 状态变化，确保骨架屏显示时宽度正确
watch(() => props.loading, (isLoading) => {
  if (isLoading) {
    // 骨架屏显示时，使用 galleryRef 获取实际宽度
    nextTick(() => {
      if (galleryRef.value) {
        // 隐藏时（v-show）宽度为 0 → 保留旧值，避免列数被误判成 1 列
        const width = galleryRef.value.offsetWidth
        if (!width) return
        containerWidth.value = width
        columnCount.value = getColumnCount(width)
      }
    })
  }
}, { immediate: true })

// 列数计算（纯逻辑见 @/composables/columnLayout）
// image 模式：<480→1，<768→2，<1200→3，≥1200 按最小列宽 289px 反推（4~10 列，上限 10）
// folder 模式（收藏夹一级页磁贴）：最小列宽 380px、上限 6 列 —— 磁贴内还嵌了一层预览网格，
//            列宽过窄会让预览格小到看不清；且该页每页只有 8/12/20 个磁贴，过密会把磁贴摊薄。
const getColumnCount = (width) => {
  containerWidth.value = width
  return calcColumnCount(width, props.itemType)
}

const estimateImageHeight = (image, cols = columnCount.value) => {
  if (image.width && image.height) {
    // image 模式：按比例估算（基准宽度 200）
    // 绝对高度差一个常数倍（200 vs 实际列宽）不影响最短列比较，packing 顺序仍正确
    return (200 / image.width) * image.height
  }
  // folder 模式：FolderTile 实际用固定 aspect-ratio 4/3 + object-fit cover 渲染预览图，
  // 图片区高度 = 列宽 × 0.75，与 preview 图本身宽高比无关。
  // 之前用 preview 宽高比估算产生虚假高度差异 → 短列优先 packing 决策失真 → 各列底部参差。
  const columnWidth = (containerWidth.value - COLUMN_GAP * (cols - 1)) / cols
  // 图片区（4:3）+ 文字区（padding 16 + 单行内容约 20，取 36 留余量）
  return columnWidth * 0.75 + 36
}

// 计算骨架屏占位图高度（基于图片宽高比和列宽）
const getPlaceholderHeight = (image) => {
  if (image.width && image.height) {
    const galleryWidth = galleryRef.value?.offsetWidth || containerWidth.value
    const cols = getColumnCount(galleryWidth)
    const columnWidth = (galleryWidth - COLUMN_GAP * (cols - 1)) / cols
    return (columnWidth / image.width) * image.height
  }
  return 200
}

// 注意：**列数只由容器宽度决定，不随图片数量变化**。
// 早前试过「图片不足一行时折叠空列」（列数 = min(列数上限, 图片数)），
// 副作用是：图片少时每列被拉宽（整图被放大），加载更多后列数一变又整体缩回去 ——
// 瀑布流在加载过程中反复改变缩放，观感很差。
// 现在保持列宽固定，末行不满就是不满（右侧留白），与主流瀑布流一致。
const reorderedColumns = computed(() => {
  const cols = columnCount.value
  const colHeights = Array(cols).fill(0)
  const colArrays = Array.from({ length: cols }, () => [])

  props.images.forEach((img) => {
    let shortestCol = 0
    let minHeight = colHeights[0]
    for (let i = 1; i < cols; i++) {
      if (colHeights[i] < minHeight) {
        minHeight = colHeights[i]
        shortestCol = i
      }
    }
    colArrays[shortestCol].push(img)
    colHeights[shortestCol] += estimateImageHeight(img, cols) + COLUMN_GAP
  })

  // 方案 A：返回二维数组（每列一维），由模板按列渲染（flex 分列）。
  // 算法分列 = 渲染分列，消除之前 flat 后交给 CSS column-count 的"双重分列"矛盾。
  //
  // 注意：**空列也要渲染**（内容为空但占 1/N 宽度）。
  // 若把空列从 DOM 里去掉，剩下的列会被 flex 平分宽度 → 图片被整体放大；
  // 图片不足一行时尤其明显（3 张图 / 5 列 → 3 列各占 1/3，图片涨到 1.7 倍）。
  return colArrays
})

watch(() => props.images.length, () => {
  const newImages = props.images
  if (newImages.length === 0) {
    displayedImages.value = []
    visibleImages.value.clear()
    failedImages.value.clear()
    loadingImages.value.clear()
    loadedImages.value.clear()
    retryingImages.value.clear()
    previewCacheBuster.value.clear()
    srcEnabled.value.clear()
    loadingQueue.value = []
    return
  }
  const existingIds = new Set(displayedImages.value.map(img => img.id))
  const newItems = newImages.filter(img => !existingIds.has(img.id))
  if (newItems.length > 0) {
    displayedImages.value = [...displayedImages.value, ...newItems]
    // 不在此处入队：由 IntersectionObserver 在图片进入视口时加入加载队列
    // 这样只有视口内的图片才会被加载，真正实现懒加载
  }
  // 新图片加入后，重新观察并处理队列
  nextTick(() => {
    observeNewImages()
    processQueue()
  })
}, { immediate: true })

// 懒加载：观察图片是否进入可视区
const observeNewImages = () => {
  if (!observer && typeof IntersectionObserver !== 'undefined') {
    observer = new IntersectionObserver(
      (entries) => {
        entries.forEach(entry => {
          const imageId = parseInt(entry.target.dataset.imageId)
          if (entry.isIntersecting) {
            visibleImages.value.add(imageId)
            // 进入视口 → 加入 FIFO 加载队列（去重）
            if (!loadedImages.value.has(imageId) && !srcEnabled.value.has(imageId) && !loadingQueue.value.includes(imageId)) {
              loadingQueue.value.push(imageId)
              processQueue()
            }
            // 非省流模式下，图片重新进入可视区时清除失败状态让其自动重试
            // 省流模式下需要用户手动点击重试，所以不清除
            if (!props.saveDataMode) {
              failedImages.value.delete(imageId)
            }
          }
        })
      },
      { rootMargin: '200px' }
    )
  }

  if (observer) {
    const items = containerRef.value?.querySelectorAll('.waterfall-item')
    items?.forEach(item => {
      const imageId = parseInt(item.dataset.imageId)
      if (!visibleImages.value.has(imageId)) {
        observer.observe(item)
      }
    })
  }
}

// 按 FIFO 顺序处理加载队列，并发数不超过 MAX_PREVIEW_CONCURRENT
const processQueue = () => {
  if (props.saveDataMode) return
  const currentLoading = loadingImages.value.size
  const available = MAX_PREVIEW_CONCURRENT - currentLoading
  if (available <= 0) return
  const toProcess = Math.min(available, loadingQueue.value.length)
  for (let i = 0; i < toProcess; i++) {
    const imageId = loadingQueue.value.shift()
    srcEnabled.value.add(imageId)
    loadingImages.value.add(imageId)
  }
}

const updateColumnCount = () => {
  if (containerRef.value) {
    const width = containerRef.value.offsetWidth
    // 被 v-show 隐藏时宽度为 0 → 必须保留上一次的测量值。
    // 否则列数会被误判成 1 列，重新显示时整列重新分布（可见的上下位移）。
    if (!width) return
    const newCount = getColumnCount(width)
    if (newCount !== columnCount.value) {
      columnCount.value = newCount
    }
  }
}

// 列数变化通知：收藏夹一级页需要按列数对齐分页条数（否则每页最后一行填不满）
watch(columnCount, (n) => {
  emit('columns-change', n)
})

const isSelected = (image) => {
  return props.selectedImages.some(img => img.id === image.id)
}

const handleImageClick = (image) => {
  // 如果刚完成长按选择，忽略这次点击
  if (longPressTriggered.value && touchTargetImageId.value === image.id) {
    return
  }
  
  // 如果处于多选模式，点击切换选中状态
  if (props.selectedImages.length > 0) {
    handleSelect(image, !isSelected(image))
    return
  }
  
  emit('image-click', image)
}

// 长按处理
const handleLongPress = (image) => {
  if (!props.selectable) return
  emit('multi-select-start')
  handleSelect(image, !isSelected(image))
  
  // 标记刚选中的图片，用于滑动时跳过不取消
  longPressSelectedId.value = image.id
}

// 触控开始
const handleTouchStart = (image, event) => {
  if (!props.selectable) return
  
  isLongPress.value = false
  touchMoved.value = false
  touchFocusedId.value = image.id
  touchTargetImageId.value = image.id
  longPressTriggered.value = false
  
  if (event.touches && event.touches.length > 0) {
    touchStartPos.value = {
      x: event.touches[0].clientX,
      y: event.touches[0].clientY
    }
  }
    
  longPressTimer.value = setTimeout(() => {
    // 阻止后续的 click 事件
    const el = event.currentTarget
    el.addEventListener('click', function once(e) {
      e.stopPropagation()
      el.removeEventListener('click', once, true)
    }, true)
    
    event.preventDefault()
    event.stopPropagation()
    touchMoved.value = true
    longPressTriggered.value = true
    handleLongPress(image)
  }, LONG_PRESS_DURATION)
}

// 触控移动 - 移动时不处理（去除滑动多选功能）
const handleTouchMove = (event) => {
  if (!props.selectable || !event.touches || event.touches.length === 0) return
    
  const touch = event.touches[0]
  const deltaX = Math.abs(touch.clientX - touchStartPos.value.x)
  const deltaY = Math.abs(touch.clientY - touchStartPos.value.y)
   
  if (deltaX > MOVE_THRESHOLD || deltaY > MOVE_THRESHOLD) {
    touchMoved.value = true
    if (longPressTimer.value) {
      clearTimeout(longPressTimer.value)
      longPressTimer.value = null
    }
  }
}

// 触控结束
const handleTouchEnd = (image, event) => {
  if (longPressTimer.value) {
    clearTimeout(longPressTimer.value)
    longPressTimer.value = null
  }
  
  touchFocusedId.value = null
  
  if (touchMoved.value) {
    event.preventDefault()
  } else if (longPressTriggered.value && touchTargetImageId.value === image.id) {
    event.preventDefault()
  }
  
  // 1.5秒后清除长按触发标志
  setTimeout(() => {
    longPressTriggered.value = false
    touchTargetImageId.value = null
  }, 1500)
}

// 根据 ID 查找图片是否选中
const isSelectedById = (imageId) => {
  return props.selectedImages.some(img => img.id === imageId)
}

// 根据 ID 选中/取消
const handleSelectById = (imageId, checked) => {
  const image = props.images.find(img => img.id === imageId)
  if (image) {
    emit('image-select', image, checked)
  }
}

// PC端鼠标长按开始
const handleMouseDown = (image, event) => {
  if (!props.selectable || event.button !== 0) return // 只响应左键
  isMouseDown.value = true
  mouseFocusedId.value = image.id
  touchTargetImageId.value = image.id
  longPressTriggered.value = false
  mouseStartPos.value = { x: event.clientX, y: event.clientY }
  
  longPressTimer.value = setTimeout(() => {
    if (isMouseDown.value && mouseFocusedId.value === image.id) {
      longPressTriggered.value = true
      handleLongPress(image)
      isMouseDown.value = false
    }
  }, LONG_PRESS_DURATION_PC)
}

// PC端鼠标移动
const handleMouseMove = (image, event) => {
  if (!props.selectable || !isMouseDown.value) return
  
  const deltaX = Math.abs(event.clientX - mouseStartPos.value.x)
  const deltaY = Math.abs(event.clientY - mouseStartPos.value.y)
  
  // 移动超过阈值，取消长按计时器
  if (deltaX > MOVE_THRESHOLD || deltaY > MOVE_THRESHOLD) {
    if (longPressTimer.value) {
      clearTimeout(longPressTimer.value)
      longPressTimer.value = null
    }
  }
  
  // 多选模式下，鼠标滑动自动选中（跳过刚长按选中的）
  if (props.selectedImages.length > 0) {
    const target = event.target.closest('.waterfall-item')
    if (target) {
      const imageId = parseInt(target.dataset.imageId)
      if (imageId && imageId !== mouseFocusedId.value && imageId !== longPressSelectedId.value) {
        const isCurrentlySelected = isSelectedById(imageId)
        handleSelectById(imageId, !isCurrentlySelected)
        mouseFocusedId.value = imageId
      }
    }
  }
}

// PC端鼠标释放
const handleMouseUp = (image, event) => {
  if (longPressTimer.value) {
    clearTimeout(longPressTimer.value)
    longPressTimer.value = null
  }
  isMouseDown.value = false
  mouseFocusedId.value = null
  
  // 如果是长按触发，不阻止click（因为mouseup后click自然会被触发）
  // click的阻止由handleImageClick中的检查来处理
  setTimeout(() => {
    longPressTriggered.value = false
    touchTargetImageId.value = null
  }, 1500)
}

const handleSelect = (image, checked) => {
  emit('image-select', image, checked)
}

const loadMore = () => {
  if (loadingMore.value || props.loadError) return
  loadingMore.value = true
  emit('load-more')
}

/**
 * v2 我的最爱 / 随机浏览智能分页加载（双判断）
 *
 * 与 Gallery.vue.loadImages 并存的另一种调用形式。父组件可优先使用本方法获得
 * include_favorite_status 自动注入能力；旧 emit('load-more') + Gallery.vue.loadImages
 * 链路保留作为 fallback（向后兼容）。
 *
 * 双判断（关键约束）：
 *   include_favorite_status=true 仅在 BOTH showHeart=true AND enableMyFavorites.value=true 时才追加
 *   任何一方为 false → params 中**完全不出现** include_favorite_status 键
 *
 * 后端双重判断回顾（Task 7/8 验证）：
 *   前端不传 + config.enable_my_favorites=false → 后端强制不连表，is_favorited=None，无 JOIN 开销
 *   前端传了 + config.enable_my_favorites=false   → 后端同样不连表（防御性）
 *   前端传了 + config.enable_my_favorites=true   → 后端 LEFT JOIN 拿 is_favorited
 *
 * @param {number} [page=1]        请求的页码
 * @param {number} [pageSize=20]    每页大小
 * @param {object} [queryParams={}] 其它查询参数（tags/rating/...），会被合并到请求 body
 * @returns {Promise<{data: Array, has_more: boolean}>}
 */
async function loadNewPage(page = 1, pageSize = 20, queryParams = {}) {
  const params = {
    page,
    page_size: pageSize,
    ...queryParams,
  }
  // 双判断：showHeart 为 UI 入口，enableMyFavorites 为后端契约开关
  if (props.showHeart && enableMyFavorites.value) {
    params.include_favorite_status = true
  }
  return await api.post('/gallery/load', params)
}

const handleLoadMoreClick = () => {
  if (loadingMore.value) return
  loadingMore.value = true
  if (props.loadError) {
    emit('load-error')
  } else {
    emit('load-more')
  }
}

const getRatingType = (rating) => {
  const types = {
    'Safe': 'success',
    'Questionable': 'warning',
    'Explicit': 'danger'
  }
  return types[rating] || 'info'
}

// 单一真相源：UI 展示状态一律由它推导
// idle    = 还没轮到（未进视口 / 省流模式）→ 不渲染 el-image，只显示骨架
// loading = 已放行真实 URL、尚未 settle
// loaded  = 加载成功
// failed  = 真实失败（fallback 链也失败）
const imageState = (image) => {
  if (loadedImages.value.has(image.id)) return 'loaded'
  if (failedImages.value.has(image.id)) return 'failed'
  if (srcEnabled.value.has(image.id)) return 'loading'
  return 'idle'
}

const getPreviewUrl = (image) => {
  // 已加载的图片始终显示，不受省流模式影响
  const isLoaded = loadedImages.value.has(image.id)
  // 未加载的图片：省流模式不加载，非省流模式下由 srcEnabled 门控
  if (!isLoaded && (props.saveDataMode || !srcEnabled.value.has(image.id))) {
    return ''
  }
  const cacheBusterTs = previewCacheBuster.value.get(image.id)
  const tsSuffix = cacheBusterTs ? `?ts=${cacheBusterTs}` : ''

  if (props.sourceMode === 'local') {
    if (image.preview_url) {
      return `/api/v1/gallery/cache/preview/${image.id}${tsSuffix}`
    }
    return `/api/v1/gallery/cache/preview/local/${image.id}${tsSuffix}`
  }
  return `/api/v1/gallery/cache/preview/fetch/${image.id}${tsSuffix}`
}

// 自动 fallback 链：与 FolderTile.handlePreviewError 一致
// 步骤 1：/cache/preview/local/{id}（缓存未命中 + 有本地原图 → 从原图生成）
// 步骤 2：/cache/preview/fetch/{id}（无本地原图 → 远端下载并缓存）
// 成功通过 previewCacheBuster 触发 <el-image> 重新请求 /cache/preview/{id}
const runFallbackChain = async (image) => {
  if (fallbackInFlight.value.has(image.id)) {
    return 'in_flight'
  }
  fallbackInFlight.value.add(image.id)

  try {
    try {
      await api.get(`/gallery/cache/preview/local/${image.id}`)
      previewCacheBuster.value.set(image.id, Date.now())
      return 'success'
    } catch (_) {
      // /local/ 失败（无本地原图或非图片），继续试 /fetch/
    }

    try {
      await api.get(`/gallery/cache/preview/fetch/${image.id}`)
      previewCacheBuster.value.set(image.id, Date.now())
      return 'success'
    } catch (_) {
      return 'failed'
    }
  } finally {
    fallbackInFlight.value.delete(image.id)
  }
}

const handleImageError = async (image) => {
  // === 关键修复：el-image 在 src='' 时也会触发 @error 事件 ===
  // 此时 src 被懒加载门控为空字符串，是预期状态而非真实加载失败。
  // 直接 return，跳过 fallback链，避免对被门控的图片发起 /local + /fetch 请求，
  // 防止 fallback 成功后将图片标记为 loaded，绕过 srcEnabled 门控导致全部加载。
  if (!getPreviewUrl(image)) {
    loadingImages.value.delete(image.id)
    return
  }

  loadingImages.value.delete(image.id)

  // 自动 fallback 链：与 FolderTile.handlePreviewError 一致
  // 步骤 1：/cache/preview/local/{id}（无网络依赖，本地原图生成）
  // 步骤 2：/cache/preview/fetch/{id}（远端下载并缓存）
  // 成功后通过 previewCacheBuster 触发 <el-image> 重新请求 /cache/preview/{id}
  const result = await runFallbackChain(image)

  if (result === 'success') {
    // 链路成功：cache-buster 已写入，等待 <el-image> @load 自动重载
    loadedImages.value.add(image.id)
    failedImages.value.delete(image.id)
  } else if (result === 'failed') {
    failedImages.value.add(image.id)
    loadedImages.value.delete(image.id)
  }
  // 'in_flight'：其他 trigger 已在跑，无需更新状态

  processQueue()  // 释放一个并发槽位，处理队列中下一个
}

const handleImageLoad = (image) => {
  loadingImages.value.delete(image.id)
  loadedImages.value.add(image.id)
  failedImages.value.delete(image.id)
  previewCacheBuster.value.delete(image.id)  // 加载成功后清除 cache-buster
  processQueue()  // 释放一个并发槽位，处理队列中下一个
}

const shouldShowRetry = (image) => {
  return failedImages.value.has(image.id) || retryingImages.value.has(image.id)
}

const handleImageRetry = async (image, event) => {
  if (event) {
    event.stopPropagation()
  }

  retryingImages.value.add(image.id)
  failedImages.value.delete(image.id)
  srcEnabled.value.add(image.id)  // 重试时直接启用 src（绕过队列）
  loadingImages.value.add(image.id)

  // 复用自动 fallback 链：先尝试本地生成，再尝试远端下载
  const result = await runFallbackChain(image)

  retryingImages.value.delete(image.id)

  if (result === 'failed') {
    failedImages.value.add(image.id)
    ElMessage.error('恢复预览图失败')
  } else if (result === 'success') {
    // 链路成功：cache-buster 已写入，等待 <el-image> @load
    loadedImages.value.add(image.id)
    failedImages.value.delete(image.id)
  }
  // 'in_flight'：其他 trigger 已在跑
}

// 使用 IntersectionObserver 监听加载更多元素
const setupLoadMoreObserver = () => {
  if (!loadMoreRef.value || loadMoreObserver) return
  
  loadMoreObserver = new IntersectionObserver(
    (entries) => {
      const entry = entries[0]
      if (entry.isIntersecting && props.hasMore && !props.loading && !loadingMore.value && !props.loadError) {
        loadMore()
      }
    },
    {
      root: null,
      rootMargin: '200px',
      threshold: 0
    }
  )
  
  loadMoreObserver.observe(loadMoreRef.value)
}

// 当 hasMore 或 loading 变化时，尝试设置 observer
watch(() => [props.hasMore, props.loading], ([hasMore, loading]) => {
  if (hasMore && !loading && !loadMoreObserver) {
    nextTick(() => setupLoadMoreObserver())
  }
})

// 监听 loadingMore，当变为 false 时重新设置 observer
watch(loadingMore, (loading) => {
  if (!loading && props.hasMore && !props.loading) {
    // 加载完成后，等待 DOM 更新后重新设置 observer
    nextTick(() => {
      if (loadMoreObserver) {
        loadMoreObserver.disconnect()
        loadMoreObserver = null
      }
      setupLoadMoreObserver()
    })
  }
})

onMounted(() => {
  updateColumnCount()
  window.addEventListener('resize', updateColumnCount)
  // 组件可能在隐藏状态（v-show）下挂载 → 挂载时量不到宽度，列数保持默认值；
  // 用 ResizeObserver 监听容器尺寸，从隐藏变为可见时补测一次。
  // ResizeObserver 在绘制前触发 → 补测后同帧重排，用户看不到列数跳变。
  if (typeof ResizeObserver !== 'undefined' && galleryRef.value) {
    galleryResizeObserver = new ResizeObserver(() => updateColumnCount())
    galleryResizeObserver.observe(galleryRef.value)
  }
  nextTick(() => {
    observeNewImages()
    processQueue()
    // hasMore 在挂载时已为 true（例如收藏夹一级页恢复快照返回）不会被
    // watch(hasMore/loading) 捕获，必须在挂载时补挂，否则滚动到底不会自动翻页
    if (props.hasMore && !props.loading) setupLoadMoreObserver()
  })
})

onUnmounted(() => {
  window.removeEventListener('resize', updateColumnCount)
  if (galleryResizeObserver) {
    galleryResizeObserver.disconnect()
    galleryResizeObserver = null
  }
  if (observer) {
    observer.disconnect()
    observer = null
  }
  if (loadMoreObserver) {
    loadMoreObserver.disconnect()
    loadMoreObserver = null
  }
})
</script>

<style scoped>
.waterfall-gallery {
  min-height: 400px;
  width: 100%;
}

.skeleton-container {
  column-gap: 15px;
  width: 100%;
}

.skeleton-item {
  break-inside: avoid;
  margin-bottom: 15px;
  background: var(--skeleton-bg, #f0f0f0);
  border-radius: 8px;
  overflow: hidden;
  position: relative;
  width: 100%;
}

.skeleton-shimmer {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: linear-gradient(
    90deg,
    transparent 0%,
    var(--skeleton-sweep, rgba(0, 0, 0, 0.08)) 50%,
    transparent 100%
  );
  animation: shimmer 1.5s infinite;
}

@keyframes shimmer {
  0% {
    transform: translateX(-100%);
  }
  100% {
    transform: translateX(100%);
  }
}

.waterfall-container {
  display: flex;
  align-items: flex-start;
  gap: 15px;
}

.waterfall-column {
  flex: 1 1 0;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 15px;
}

.folder-slot-wrapper {
  width: 100%;
}

.waterfall-item {
  width: 100%;
  position: relative;
  cursor: pointer;
  border-radius: 8px;
  overflow: hidden;
  transition: transform 0.3s;
  user-select: none;
  -webkit-user-select: none;
  -webkit-touch-callout: none;
  touch-action: manipulation;
  -webkit-touch-callout: none;
  -webkit-tap-highlight-color: transparent;
}

.waterfall-item:hover {
  transform: scale(1.05);
}

.waterfall-item.selected {
  box-shadow: 0 0 0 3px #409EFF;
}

.waterfall-item.touch-focused {
  transform: scale(1.02);
  z-index: 10;
}

/* 图片容器：承载高度，el-image 与骨架层都绝对定位铺满 */
.waterfall-media {
  position: relative;
  width: 100%;
  overflow: hidden;
  border-radius: 8px;
}

/* el-image 铺满 media 容器（原来靠 inline height + 100% 宽） */
.waterfall-item .el-image {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  display: block;
  -webkit-touch-callout: none;
  touch-action: pan-y pinch-zoom;  /* 允许垂直滚动和双指缩放 */
}

/* 图片淡入效果 */
.waterfall-image {
  /* 容器不再整体透明：否则会把骨架层一起藏掉（加载中透明底无动效） */
  opacity: 1;
}

/* 只对真正的 <img> 做淡入，placeholder wrapper 不受影响 */
.waterfall-image :deep(.el-image__inner) {
  opacity: 0;
  transition: opacity 0.4s ease-in-out;
}

.waterfall-image.fade-in :deep(.el-image__inner) {
  opacity: 1;
}

/* 骨架层：单一职责类，不再与 .skeleton-shimmer 同元素叠加
   层叠顺序（.waterfall-item 内，骨架层不设 z-index，靠 DOM 顺序保证）：
   DOM 顺序 = .selection-indicator → .waterfall-media(el-image → .tile-skeleton) → .retry-button → .image-info-overlay
   即 el-image < .tile-skeleton < .retry-button(z-index 20) / .image-info-overlay / .selection-indicator(z-index 10)
   ⚠️ 禁止给 .tile-skeleton 加 z-index：.image-info-overlay 没有 z-index，骨架提层会盖住信息层 */
.tile-skeleton {
  position: absolute;
  inset: 0;
  background: var(--skeleton-bg, #e8e8e8);
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
}

/* 整图左右刷动（与页面级骨架 .skeleton-shimmer 同一套关键帧与观感） */
.tile-skeleton::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(
    90deg,
    transparent 0%,
    var(--skeleton-sweep, rgba(0, 0, 0, 0.08)) 50%,
    transparent 100%
  );
  animation: shimmer 1.5s infinite;
}

/* 失败：停止刷动，底色压暗，居中错误标识 */
.tile-skeleton.is-failed {
  filter: brightness(0.94);
}

.tile-skeleton.is-failed::after {
  animation: none;
}

.tile-skeleton-icon {
  position: relative;   /* 高于 ::after 刷动层 */
  color: var(--text-muted, #909399);
  font-size: 20px;
  opacity: 0.6;
}

/* 省流模式：不刷动（用户明确不要流量，静态底色即可） */
.tile-skeleton.is-static::after {
  animation: none;
}

/* 安全模式模糊 - 非 Safe 图片 */
.waterfall-image.safe-blur :deep(.el-image__inner) {
  filter: blur(20px) brightness(var(--safe-blur-brightness, 0.7));
  transition: filter 0.3s ease;
}

.waterfall-image.safe-blur:hover :deep(.el-image__inner) {
  filter: blur(15px) brightness(var(--safe-blur-brightness-hover, 0.8));
}

/* 日间模式模糊亮度 */
html:not(.dark-mode) .waterfall-image.safe-blur :deep(.el-image__inner) {
  --safe-blur-brightness: 0.95;
  --safe-blur-brightness-hover: 0.98;
}

/* 黑暗模式模糊亮度 */
html.dark-mode .waterfall-image.safe-blur :deep(.el-image__inner) {
  --safe-blur-brightness: 0.6;
  --safe-blur-brightness-hover: 0.7;
}

/* 选中指示器 - 右上角圆形勾选 */
.selection-indicator {
  position: absolute;
  top: 10px;
  right: 10px;
  z-index: 10;
  width: 24px;
  height: 24px;
  background: rgba(64, 158, 255, 0.85);
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: white;
  font-size: 14px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
}

.selection-overlay {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(64, 158, 255, 0.15);
  pointer-events: none;
}

/* 图片信息悬浮层 - 始终显示。
   信息层本身带半透明遮罩，所以按 app 日/夜主题切换即可，不跟随图片亮度：
   日间 → 深色遮罩 + 白字/亮色评级；夜间 → 浅色遮罩 + 深字/深色评级。 */
.image-info-overlay {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  background: linear-gradient(transparent, rgba(0, 0, 0, 0.5));
  color: var(--info-text);
  padding: 8px;
  --info-text: rgba(255, 255, 255, 0.98);
  --info-muted: rgba(255, 255, 255, 0.8);
  --info-spinner: rgba(255, 255, 255, 0.85);
  --info-dot: #67C23A;
  --info-heart: rgba(255, 255, 255, 0.85);
  --info-heart-hover: #fff;
  --info-heart-active: #F56C6C;
  --info-rating-success: #b7f08a;
  --info-rating-warning: #ffd28f;
  --info-rating-danger: #ffb3b3;
  --info-rating-info: rgba(255, 255, 255, 0.82);
}

html.dark-mode .image-info-overlay {
  background: linear-gradient(transparent, rgba(245, 247, 250, 0.8));
  --info-text: #1f2329;
  --info-muted: #4a5058;
  --info-spinner: #4a5058;
  --info-dot: #2e7d32;
  --info-heart: #41464f;
  --info-heart-hover: #1f2329;
  --info-heart-active: #d03050;
  --info-rating-success: #2e7d32;
  --info-rating-warning: #8a5a00;
  --info-rating-danger: #b42318;
  --info-rating-info: #4a5058;
}

.image-info-content {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 11px;
}

.info-group-left,
.info-group-right {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.info-group-right {
  flex-shrink: 0;
}

.info-id {
  font-weight: bold;
}

.info-size {
  color: var(--info-muted);
}

/* 瀑布流评级：与大图 header 同一套「透明填充 + 类型色描边/文字」，
   颜色由信息层的日/夜主题变量决定；!important 用于压过
   App.vue 里夜间模式的 .dark-mode .el-tag 实底规则。 */
.info-rating {
  font-size: 10px;
  background: transparent !important;
  --el-tag-bg-color: transparent !important;
  border-width: 1px !important;
  box-shadow: none !important;
}

.info-rating.el-tag--success {
  color: var(--info-rating-success) !important;
  border-color: var(--info-rating-success) !important;
}

.info-rating.el-tag--warning {
  color: var(--info-rating-warning) !important;
  border-color: var(--info-rating-warning) !important;
}

.info-rating.el-tag--danger {
  color: var(--info-rating-danger) !important;
  border-color: var(--info-rating-danger) !important;
}

.info-rating.el-tag--info {
  color: var(--info-rating-info) !important;
  border-color: var(--info-rating-info) !important;
}

.downloaded-dot {
  width: 8px;
  height: 8px;
  background: var(--info-dot);
  border-radius: 50%;
}

/* 下载中：与 .downloaded-dot 同尺寸的转圈指示器，保证两种状态下
   元数据组的排版宽度一致（收藏按钮位置不跳动） */
.info-downloading {
  font-size: 11px;
  color: var(--info-spinner);
}

.retry-button {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  z-index: 20;
  width: 40px;
  height: 40px;
  background: rgba(128, 128, 128, 0.8);
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: white;
  font-size: 20px;
}

.retry-button:hover {
  background: rgba(64, 158, 255, 0.9);
}

.load-more {
  text-align: center;
  margin-top: 24px;
  margin-bottom: 24px;
}

.load-more-btn {
  padding: 12px 32px !important;
  font-size: 14px !important;
  border-radius: 20px !important;
  background: var(--bg-tertiary) !important;
  border: 1px solid var(--border-color) !important;
  color: var(--text-primary) !important;
  transition: all 0.3s ease !important;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1) !important;
}

.load-more-btn:hover:not(:disabled) {
  background: var(--el-color-primary) !important;
  border-color: var(--el-color-primary) !important;
  color: white !important;
  transform: translateY(-2px) !important;
  box-shadow: 0 4px 16px rgba(64, 158, 255, 0.3) !important;
}

.load-more-btn:disabled {
  opacity: 0.7 !important;
  cursor: not-allowed !important;
}

.load-more-loading {
  display: flex;
  align-items: center;
  gap: 8px;
}
</style>
