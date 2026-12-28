<template>
  <!-- 全屏查看器 -->
  <el-image-viewer
    v-if="viewerVisible"
    :url-list="imageUrlList"
    :initial-index="currentImageIndex"
    @close="viewerVisible = false"
    @switch="onViewerSwitch"
  />
  <!-- 图片预览弹窗 - 自定义浮层 -->
  <teleport to="body">
    <transition name="preview-fade">
      <div
        v-if="visible && currentImage && !viewerVisible"
        class="image-preview-overlay"
        :class="`detail-layout-${detailLayout}`"
        :data-chrome-tone="chromeTone"
        :style="overlayStyle"
        @click.self="closeOverlay"
      >
        <div
          class="float-image-wrapper"
          :class="{ 'float-image-wrapper--detail-open': infoPanelExpanded }"
          :style="wrapperStyle"
        >
          <!-- 左侧导航按钮 -->
          <el-button
            v-if="images.length > 1"
            class="image-nav-btn image-nav-btn-left"
            circle
            @click.stop="goToPrevImage"
            :disabled="currentImageIndex <= 0"
          >
            <el-icon><ArrowLeft /></el-icon>
          </el-button>

          <el-image
            :src="getDetailUrl(currentImage)"
            fit="contain"
            class="float-main-image"
            :preview-teleported="true"
            @click.stop="viewerVisible = true"
            @load="onDetailImageLoad"
            @error="onDetailImageError"
          />

          <!-- 右侧导航按钮 -->
          <el-button
            v-if="images.length > 1"
            class="image-nav-btn image-nav-btn-right"
            circle
            @click.stop="goToNextImage"
            :disabled="currentImageIndex >= images.length - 1"
          >
            <el-icon><ArrowRight /></el-icon>
          </el-button>

          <div class="float-header">
            <div class="float-header-left">
              <span class="float-id">ID: {{ currentImage.id }}</span>
              <span class="float-size">{{ currentImage.width }} × {{ currentImage.height }}</span>
              <el-tag
                :type="getRatingType(currentImage.rating)"
                size="small"
                class="float-rating-tag"
              >
                {{ currentImage.rating }}
              </el-tag>
            </div>
            <el-button circle @click="closeOverlay" class="float-close-btn">
              <el-icon><Close /></el-icon>
            </el-button>
          </div>

          <div class="float-footer">
            <div class="float-footer-left">
              <!-- 三态：下载中（后端队列里有任务）/ 已下载（down_flag 或本次会话下载完成）/ 未下载。
                   任务下发即打上 queued 态（useDownloadState），因此「点下载 → 看到下载中」
                   无网络等待；收藏自动下载由轮询对账兜住。 -->
              <template v-if="currentDownState === 'downloading'">
                <el-button
                  type="primary"
                  disabled
                  class="float-download-btn"
                >
                  <span class="download-loading">
                    <el-icon class="is-loading"><Loading /></el-icon>
                    下载中...
                  </span>
                </el-button>
              </template>
              <template v-else-if="currentDownState === 'downloaded'">
                <el-button
                  @click.stop="handleDownload"
                  :disabled="downloading"
                  class="float-redownload-btn"
                  title="重新下载"
                >
                  <el-icon><Download /></el-icon>
                </el-button>
                <span class="float-downloaded-status">
                  <el-icon><Check /></el-icon>
                  已下载
                </span>
              </template>
              <template v-else>
                <el-button
                  type="primary"
                  @click.stop="handleDownload"
                  :disabled="downloading"
                  class="float-download-btn"
                >
                  <span v-if="downloading" class="download-loading">
                    <el-icon class="is-loading"><Loading /></el-icon>
                    下载中...
                  </span>
                  <template v-else>
                    <el-icon><Download /></el-icon>
                    下载原图
                  </template>
                </el-button>
              </template>
              <HeartOverlay
                v-if="enableMyFavorites"
                class="float-heart"
                :image-id="currentImage.id"
                :initial-favorited="currentImage.is_favorited === true"
                :show-heart="true"
                @changed="onFavoriteChanged"
              />
            </div>

            <div
              class="float-footer-right"
              :data-arrow="isDetailRail ? (infoPanelExpanded ? 'left' : 'right') : (infoPanelExpanded ? 'up' : 'down')"
              @click="toggleInfoPanel"
            >
              <span class="float-expand-text">{{ infoPanelExpanded ? '收起详情' : '展开详情' }}</span>
              <el-icon class="float-expand-icon">
                <template v-if="isDetailRail">
                  <ArrowLeft v-if="infoPanelExpanded" />
                  <ArrowRight v-else />
                </template>
                <template v-else>
                  <ArrowUp v-if="infoPanelExpanded" />
                  <ArrowDown v-else />
                </template>
              </el-icon>
            </div>
          </div>

        </div>

        <!-- 详情：桌面为右侧玻璃侧栏，窄屏为图片下方坞。
             两种形态共用 ImageDetail 的字段/标签数据；header/footer 与详情
             统一为固定透明玻璃，不再按图片采样遮罩。 -->
        <div
          ref="detailHostRef"
          class="detail-host"
          :class="{ 'detail-host--open': infoPanelExpanded }"
          :style="detailHostStyle"
        >
          <transition name="detail-surface">
            <ImageDetail
              v-if="infoPanelExpanded"
              :layout="detailLayout"
              :title="'详情'"
              :subtitle="detailSubtitle"
              :rating="currentImage.rating"
              :sections="detailSections"
              :tags="detailTags"
              :height="detailRailHeight"
              :ambient-src="getDetailAmbientUrl(currentImage)"
              :can-refresh-tags="canRefreshTags"
              :refreshing-tags="refreshingTags"
              :post-url="detailPostUrl"
              @close="closeInfoPanel"
              @refresh-tags="refreshCurrentImageTags"
              @copy-link="copyDetailLink"
            />
          </transition>
        </div>
      </div>
    </transition>
  </teleport>
</template>

<script setup>
// =============================================================================
// ImagePreviewOverlay —— Gallery 的大图预览浮层（从 Gallery.vue 拆分而来）
//
// 内容：el-image-viewer 全屏查看器 + .image-preview-overlay 自定义浮层
// （左右导航 / 主图 / chrome header-footer / detail-host ImageDetail 挂载点）。
//
// 父子契约：
//   - visible / currentImage 双向绑定（v-model）：「开没开 / 看哪张」的状态
//     归 Gallery 所有（handleImageClick、onFavoriteChanged 等仍需要它），
//     本组件只负责发 update 事件；
//   - currentImage 与 Gallery 的 images[] 共享同一对象引用
//     （refreshCurrentImageTags 依赖这一点），v-model 透传同一引用；
//   - HeartOverlay 的 changed payload 经 favorite-changed 原样转发，
//     角标刷新 / markQueued 仍由 Gallery 的 onFavoriteChanged 处理；
//   - useDownloadState 是模块级单例：本组件只消费状态与 markQueued/sync，
//     轮询的 start/stop 生命周期仍归 Gallery（这里**不要**调 start/stop）。
// =============================================================================
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import { ElImageViewer } from 'element-plus'
import { ElMessage } from 'element-plus'
import { ArrowLeft, ArrowRight, ArrowUp, ArrowDown, Close, Download, Check, Loading } from '@element-plus/icons-vue'
import HeartOverlay from '@/components/HeartOverlay.vue'
import ImageDetail from '@/components/ImageDetail.vue'
import api from '@/api'
import { tagCacheApi } from '@/api/tagCache'
import { useDownloadState } from '@/composables/useDownloadState'
import { useImageTone } from '@/composables/useImageTone'

const props = defineProps({
  // 当前瀑布流图片列表（导航 + viewer 的 url-list 来源）
  images: { type: Array, default: () => [] },
  // 当前预览的图片；与 Gallery 的 images[] 共享对象引用，勿替换成副本
  currentImage: { type: Object, default: null },
  visible: { type: Boolean, default: false },
  // 我的最爱总开关：getDetailUrl 的 include_favorite_status 参数、HeartOverlay 显隐
  enableMyFavorites: { type: Boolean, default: false },
  // canRefreshTags 判定用（querySource !== 'yande' 才允许更新标签）
  querySource: { type: String, default: '' },
})

const emit = defineEmits(['update:visible', 'update:currentImage', 'close', 'favorite-changed'])

// prop 的读取别名：原本对着 Gallery 的 currentImage ref 写的逻辑
// （.value 读取 / watch / computed）全部保持原样；写入（上一张/下一张/viewer
// 切换）改走 emit('update:currentImage')，由 Gallery 落回同一个对象引用。
const currentImage = computed(() => props.currentImage)

const closeOverlay = () => {
  emit('update:visible', false)
  emit('close')
}

// HeartOverlay 的 changed payload 原样转发：角标实时刷新 + downloadStarted
// 的 markQueued 归 Gallery 的 onFavoriteChanged（瀑布流卡片红心也走同一入口）
const onFavoriteChanged = (payload) => emit('favorite-changed', payload)

// ---- 全屏查看器 ----
const viewerVisible = ref(false)

// 图片导航
const currentImageIndex = computed(() => {
  if (!currentImage.value) return -1
  return props.images.findIndex((img) => img.id === currentImage.value.id)
})

// 计算所有图片的 URL 列表（用于 el-image-viewer）
const imageUrlList = computed(() => {
  return props.images.map((img) => getDetailUrl(img))
})

const goToPrevImage = () => {
  const idx = currentImageIndex.value
  if (idx > 0) {
    emit('update:currentImage', props.images[idx - 1])
  }
}

const goToNextImage = () => {
  const idx = currentImageIndex.value
  if (idx >= 0 && idx < props.images.length - 1) {
    emit('update:currentImage', props.images[idx + 1])
  }
}

// viewer 切换时同步 currentImage
const onViewerSwitch = (index) => {
  if (props.images[index]) {
    emit('update:currentImage', props.images[index])
  }
}

// ---- 详情面板状态 ----
const infoPanelExpanded = ref(false)
const refreshingTags = ref(false)
const previewContainerStyle = ref({})
// 移动端展开详情时用整体上移给坞让位：--detail-shift 由坞的实际高度算出
const detailHostRef = ref(null)
const detailShift = ref(0)
// 详情形态断点：**按屏幕方向**决定（横屏 → 右侧栏；竖屏 → 下方坞）。
//
// 为什么按方向而不是宽度：
//   手机横屏（如 844×390）宽度不足 980px，但横向空间其实很富裕、纵向空间极窄；
//   若按宽度判定会走「下方坞」→ 展开后坞几乎占满 390px 的高度、图片被挤没，
//   详情基本没法用。横屏时右侧栏是唯一合理形态。
//   同理，竖屏的窗口（哪怕很宽，如大屏上的 1100×1800 竖窗）横向虽宽但纵向更长，
//   下方坞能把图片完整展示 → 也应走 dock。
// 宽度门槛只兜底「横屏但太窄」：侧栏 280 + 间距 16 + 留白 24 + 图片至少 240
//   ≈ 560px，低于此宽度侧栏会把图片挤没 → 退回 dock。
const DETAIL_RAIL_MIN_VIEWPORT = 600
const DETAIL_RAIL_WIDTH_DESKTOP = 340
const DETAIL_RAIL_WIDTH_COMPACT = 280 // 手机横屏：侧栏更窄，给图片让出更多空间
const DETAIL_RAIL_GAP = 16

const getDetailLayout = () => {
  const w = window.innerWidth
  const h = window.innerHeight
  if (w > h && w >= DETAIL_RAIL_MIN_VIEWPORT) return 'rail'
  return 'dock'
}

// 当前详情形态：'rail'（右侧栏，向右展开）| 'dock'（下方坞，向下展开）
const detailLayout = ref(getDetailLayout())
const isDetailRail = computed(() => detailLayout.value === 'rail')

// 响应式视口宽度：window.innerWidth 不是响应式的，computed 直接读它只会求值一次
// （detailRailWidth 曾因此卡在挂载时的值，resize 跨断点不更新）。由 handleWindowResize 同步。
const viewportWidth = ref(window.innerWidth)

// 侧栏宽度：宽屏 340px；横屏窄屏（手机横屏）收到 280px，避免图片被挤太窄
const detailRailWidth = computed(() =>
  viewportWidth.value >= 1000 ? DETAIL_RAIL_WIDTH_DESKTOP : DETAIL_RAIL_WIDTH_COMPACT
)
// 侧栏与图片之间的留白：窄屏横屏时收紧
const detailLayoutMargin = computed(() =>
  viewportWidth.value >= 1000 ? 48 : 24
)

// overlay 根元素样式：把侧栏宽度下发成 CSS 变量（ImageDetail 的 rail 宽度消费它）
const overlayStyle = computed(() => ({
  '--detail-rail-width': `${detailRailWidth.value}px`,
}))

// ---- 下载（单图）----
// useDownloadState 是模块级单例（Gallery 详情页与 WaterfallGallery 共享）：
// 这里只消费 downStateOf / markQueued / sync；轮询的 start/stop 生命周期
// 仍归 Gallery（onMounted start / onUnmounted stop），本组件**不要**调用。
const downloading = ref(false)
const {
  downStateOf,
  markQueued,
  sync: syncDownloadStates,
} = useDownloadState()
// 当前大图的下载态：'downloading' | 'paused' | 'downloaded' | 'none'
const currentDownState = computed(() => downStateOf(currentImage.value))

// 计算图片预览容器尺寸，保持图片原始比例。
// 右侧栏形态（rail）展开时给侧栏让位；下方坞形态（dock）不缩放图片，展开时整体上移。
const calculatePreviewSize = () => {
  if (!currentImage.value) {
    previewContainerStyle.value = {}
    return
  }

  const imgWidth = currentImage.value.width || 1920
  const imgHeight = currentImage.value.height || 1080
  const imgRatio = imgWidth / imgHeight
  const detailsOpen = infoPanelExpanded.value
  const rail = isDetailRail.value

  let maxHeight = window.innerHeight * (rail ? 0.8 : 0.9)
  let maxWidth = window.innerWidth * (rail ? 0.8 : 0.94)
  if (rail && detailsOpen) {
    maxWidth = Math.min(
      maxWidth,
      window.innerWidth -
        detailRailWidth.value -
        DETAIL_RAIL_GAP -
        detailLayoutMargin.value,
    )
  }
  // 注意：dock（竖屏/移动端）形态**不缩放图片** —— 展开详情时只把图片整体上移
  // 给坞让位（见 updateDetailShift）。早前这里按「视口 - 坞高」给图片高度封顶，
  // 会把图片连同宽度一起缩小，移动端观感很差（图片被压扁、主体变小），已移除。
  maxWidth = Math.max(240, maxWidth)

  let width, height
  if (imgRatio > maxWidth / maxHeight) {
    // 图片更宽，以宽度为准
    width = maxWidth
    height = maxWidth / imgRatio
  } else {
    // 图片更高，以高度为准
    height = maxHeight
    width = maxHeight * imgRatio
  }

  previewContainerStyle.value = {
    width: `${width}px`,
    height: `${height}px`
  }
}

// 侧栏高度跟随图片，极短图保底 480px，最多 80vh
const detailRailHeight = computed(() => {
  const imageHeight = parseFloat(previewContainerStyle.value.height) || 0
  const viewportCap = typeof window !== 'undefined' ? window.innerHeight * 0.8 : 720
  return `${Math.min(viewportCap, Math.max(480, imageHeight || 480))}px`
})

// 移动端整体上移：图片底边与坞顶边保持 8px 间距。
// 只测量坞的高度，图片位置用「居中 + 高度」推算，避免读到已经偏移的 rect。
//
// 关键：**图片本身不缩放**，只是整体上移（transform）。
// 竖屏/移动端展开详情时若按剩余空间缩放图片，主体会被压小、观感很差；
// 这里保持图片原始尺寸，只把它移到坞的上方（图片顶部可能超出视口，属预期）。
const updateDetailShift = () => {
  if (isDetailRail.value || !infoPanelExpanded.value) {
    detailShift.value = 0
    return
  }
  const dock = detailHostRef.value?.querySelector('.image-detail')
  const imageHeight = parseFloat(previewContainerStyle.value.height) || 0
  const dockHeight = dock?.getBoundingClientRect().height || 0
  if (!imageHeight || !dockHeight) {
    detailShift.value = 0
    return
  }
  const imageBottom = (window.innerHeight + imageHeight) / 2
  const dockTop = window.innerHeight - 8 - dockHeight
  detailShift.value = Math.max(0, Math.round(imageBottom + 8 - dockTop))
}

const scheduleDetailShiftUpdate = () => {
  if (!props.visible) return
  nextTick(updateDetailShift)
}

watch([infoPanelExpanded, detailLayout], scheduleDetailShiftUpdate)

// 窗口尺寸变化：更新断点并重算预览尺寸与移动端上移量。
// 命名函数是为了 onUnmounted 能移除（旧实现是匿名监听，卸载后仍会执行）。
const handleWindowResize = () => {
  detailLayout.value = getDetailLayout()
  viewportWidth.value = window.innerWidth
  if (props.visible && props.currentImage) {
    calculatePreviewSize()
    scheduleDetailShiftUpdate()
  }
}

// 监听 currentImage 变化，重新计算尺寸
watch(currentImage, (img) => {
  if (props.visible && img) {
    calculatePreviewSize()
    scheduleDetailShiftUpdate()
  }
})

// 包装层的行内 style：尺寸 + 移动端展开详情时的整体上移量。
const wrapperStyle = computed(() => ({
  ...previewContainerStyle.value,
  '--detail-shift': `${detailShift.value}px`,
}))

// 移动端坞与图片同宽；桌面用 host 的宽度过渡给 rail 让位（不再靠 flex 在动画结束瞬间跳变）
const detailHostStyle = computed(() => {
  if (!isDetailRail.value) return { width: previewContainerStyle.value.width || '100%' }
  return { height: detailRailHeight.value }
})

// Tag 类型 → 详情 chip 的半透明底色与圆点
const TAG_TYPE_COLORS = {
  0: { bg: 'rgba(238, 136, 135, 0.10)', border: '#ee8887' },  // 通用
  1: { bg: 'rgba(204, 204, 0, 0.10)', border: '#cccc00' },     // 艺术家
  3: { bg: 'rgba(221, 0, 221, 0.10)', border: '#D0D' },        // 版权
  4: { bg: 'rgba(0, 170, 0, 0.10)', border: '#0A0' },         // 角色
}
const getTagColors = (tagName) => TAG_TYPE_COLORS[tagTypesMap.value[tagName]] || null

// 存储 tag 类型信息
const tagTypesMap = ref({})

// 获取当前图片的 tag 类型（用于标签配色与「作者」推导）。
// 请求竞态防护：by-names 是异步的，连续快速点开两张图时，先发的响应可能后到，
// 把后一张图的 tagTypesMap 覆盖成前一张的（tag 配色会串色，新加的「作者」也会
// 认错人）。用请求瞬间的 image.id 做后到校验，丢弃已过期图片的响应。
const loadTagTypes = async (image) => {
  const requestImageId = image.id
  tagTypesMap.value = {}
  if (!image.tags || image.tags.length === 0) return
  try {
    const response = await tagCacheApi.getTagsByNames(image.tags)
    if (currentImage.value?.id !== requestImageId) return
    // 重构后 BaseResponse.data 是 {tag_name: type} 格式的字典
    if (response?.data && typeof response.data === 'object') {
      Object.assign(tagTypesMap.value, response.data)
    }
  } catch (e) {
    console.warn('获取 tag 类型失败:', e)
  }
}

// 夜间模式（子组件自己读 localStorage：chrome tone 的兜底明暗用）
// 注意：工具栏的日/夜切换在 Gallery，这里只在挂载时读一次 —— 与原实现
// （fallback 在采样/重置那一刻取 isDarkMode.value）语义一致：浮层打开期间
// 主题切换不会重新采样，下一张图 load/error 时自然刷新。
const isDarkMode = ref(localStorage.getItem('dark_mode') === 'true')

// header/footer 的明暗跟随图片顶部/底部条带，而不是应用主题：
// 亮图用浅 band + 深字，暗图用暗 band + 白字；详情面板仍跟随日/夜主题。
const fallbackChromeTone = () => (isDarkMode.value ? 'dark' : 'light')
const {
  tone: chromeTone,
  analyze: analyzeChromeTone,
  reset: resetChromeTone,
} = useImageTone(fallbackChromeTone())
const onDetailImageLoad = (e) => {
  analyzeChromeTone(e && e.target, fallbackChromeTone())
}
const onDetailImageError = () => resetChromeTone(fallbackChromeTone())
watch(currentImage, () => {
  resetChromeTone(fallbackChromeTone())
})

const toggleInfoPanel = () => {
  infoPanelExpanded.value = !infoPanelExpanded.value
  calculatePreviewSize()
}

const closeInfoPanel = () => {
  if (!infoPanelExpanded.value) return
  infoPanelExpanded.value = false
  calculatePreviewSize()
}

const handleDownload = async () => {
  if (!currentImage.value) return
  // 「下载中」期间禁止重复下发（重新下载同样走这里）
  if (downStateOf(currentImage.value) === 'downloading') return

  const imageId = currentImage.value.id
  downloading.value = true
  try {
    await api.post('/download/task', {
      image_id: imageId
    })
    // 不再乐观写 down_flag —— DB 要等下载完成才更新，那样会标出「假已下载」。
    // 改为标记 queued，由 useDownloadState 轮询后端队列收敛为已下载/失败。
    markQueued([imageId])
    syncDownloadStates()
    ElMessage.success('下载任务已创建')
  } catch (error) {
    ElMessage.error('创建下载任务失败')
  } finally {
    downloading.value = false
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

// ---------------------------------------------------------------------------
// 大图详情面板：作者 / 上传用户 / 来源
// ---------------------------------------------------------------------------

// 标签类型常量：1 = 艺术家（artist），见 TAG_TYPE_COLORS 的注释
const TAG_TYPE_ARTIST = 1

/**
 * 「作者」= 当前图片中类型为 artist(1) 的标签名。
 *
 * 数据来自打开大图时已发起的 /tag_cache/tags/by-names 请求
 * （见打开浮层时的 loadTagTypes），响应形如 { tag_name: type }。
 * 该图没有 artist 标签（或标签尚未进缓存）时返回空串，模板回退显示 '-'。
 */
const detailAuthor = computed(() => {
  const tags = currentImage.value?.tags || []
  // Number() 兜底：后端 type 来自 Integer 列，但若某天改成字符串 "1" 也能命中
  return tags.find(tag => Number(tagTypesMap.value[tag]) === TAG_TYPE_ARTIST) || ''
})

/** 「来源」= 原始 source URL，无值时为空串（模板显示 '-'） */
const detailSource = computed(() => (currentImage.value?.source || '').trim())

/**
 * 从 source URL 摘取「一级域名去掉后缀」的部分作为超链接的显示标记：
 *   https://www.pixiv.net/artworks/1  → www.pixiv.net     → pixiv.net → pixiv
 *   http://danbooru.donmai.us/posts/1 → danbooru.donmai.us → donmai.us → donmai
 *   https://twitter.com/u/status/1    → twitter.com       → twitter.com → twitter
 *
 * 规则：去掉 www. 前缀 → 切分 → 取最后两段（一级域名）→ 再丢掉其中的后缀，
 * 最终得到「次级域名」。两步都不可省：
 * - 只取一级域名 → 保留后缀（pixiv.net）
 * - 只丢掉后缀 → danbooru.donmai.us 会退化成 danbooru.donmai（错，主站是 donmai）
 *
 * URL 解析失败时返回空串，由 detailSourceLabel 回退成原始 URL 文本。
 */
const extractSourceLabel = (url) => {
  if (!url) return ''
  let hostname = ''
  try {
    hostname = new URL(url).hostname
  } catch {
    return ''
  }
  const segments = hostname.replace(/^www\./i, '').split('.').filter(Boolean)
  if (segments.length === 0) return ''
  // 单段（如 localhost）既无子域也无后缀，整段即标记
  if (segments.length === 1) return segments[0]
  // slice(-2, -1)：取一级域名的两段，再切掉末段后缀 → 只剩次级域名
  return segments.slice(-2, -1).join('.')
}

/** 超链接显示文本：优先次级域名，解析不出时退回完整 URL */
const detailSourceLabel = computed(
  () => extractSourceLabel(detailSource.value) || detailSource.value
)

const formatFileSize = (bytes) => {
  if (!bytes) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(2)} KB`
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(2)} MB`
  return `${(bytes / 1024 / 1024 / 1024).toFixed(2)} GB`
}

// 详情副标题：ID + 尺寸（侧栏/坞头部显示，也是复制文本的一部分）
const detailSubtitle = computed(() => {
  const image = currentImage.value
  if (!image) return ''
  const dimensions = image.width && image.height ? `${image.width} × ${image.height}` : ''
  return [`#${image.id}`, dimensions].filter(Boolean).join(' · ')
})

// 详情字段分组：侧栏按「文件 / 来源」分区，窄屏坞拍平成两列网格。
// 只描述展示结构，不包含任何布局/样式判断。
const detailSections = computed(() => {
  const image = currentImage.value
  if (!image) return []
  return [
    {
      label: '文件',
      fields: [
        { label: '大小', value: formatFileSize(image.file_size) },
        { label: 'MD5', value: image.md5 || '-', mono: true, wide: true },
        { label: '时间', value: image.created_at || '-' },
      ],
    },
    {
      label: '来源',
      fields: [
        {
          label: '来源',
          value: detailSourceLabel.value || '-',
          href: detailSource.value || '',
          wide: true,
        },
        { label: '作者', value: detailAuthor.value || '-' },
        { label: '上传用户', value: image.author || '-' },
      ],
    },
  ]
})

const detailTags = computed(() => (
  (currentImage.value?.tags || []).map((tag) => {
    const colors = getTagColors(tag)
    return {
      text: tag,
      dot: colors?.border || 'rgba(255, 255, 255, 0.45)',
      bg: colors?.bg || '',
      border: colors?.border || '',
    }
  })
))

// 「更新标签」只对本地库里有 tagme 的图片开放；在线直连视图不保证有本地记录
const canRefreshTags = computed(() => (
  props.querySource !== 'yande'
  && Array.isArray(currentImage.value?.tags)
  && currentImage.value.tags.includes('tagme')
))

const detailPostUrl = computed(() => (
  currentImage.value ? `https://yande.re/post/show/${currentImage.value.id}` : ''
))

const copyDetailLink = async (url) => {
  if (!url) return
  try {
    await navigator.clipboard.writeText(url)
    ElMessage.success('链接已复制')
  } catch {
    ElMessage.error('复制失败，请手动复制')
  }
}

const refreshCurrentImageTags = async () => {
  const image = currentImage.value
  if (!image || refreshingTags.value) return
  refreshingTags.value = true
  try {
    const response = await api.post(`/gallery/image/${image.id}/refresh-tags`)
    const data = response?.data || {}
    if (!Array.isArray(data.tags)) {
      ElMessage.error('更新失败：响应缺少标签数据')
      return
    }

    // currentImage 与瀑布流 images[] 共享同一对象引用；仍按 id 兜底同步
    image.tags = data.tags
    const listImage = props.images.find((item) => item.id === image.id)
    if (listImage && listImage !== image) listImage.tags = data.tags
    await loadTagTypes(image)

    if (data.changed) {
      const summary = []
      if (data.added?.length) summary.push(`新增 ${data.added.length}`)
      if (data.removed?.length) summary.push(`移除 ${data.removed.length}`)
      const message = `标签已更新${summary.length ? '：' + summary.join('，') : ''}`
      if (data.still_tagme) ElMessage.warning(`${message}（远端仍是 tagme）`)
      else ElMessage.success(message)
    } else if (data.still_tagme) {
      ElMessage.warning('yande.re 上仍标记为 tagme，暂无可更新的标签')
    } else {
      ElMessage.info('标签已是最新')
    }
  } catch (e) {
    ElMessage.error(e?.message || '更新标签失败')
  } finally {
    refreshingTags.value = false
  }
}

// 环境色用预览图而不是原图：同一张图已在瀑布流里加载/缓存，
// 且侧栏/坞只需要一层模糊色，没必要再解码一张几千像素的原图。
const getDetailAmbientUrl = (image) => (
  image ? `/api/v1/gallery/cache/preview/${image.id}` : ''
)

const getDetailUrl = (image) => {
  if (!image) return ''
  const favStatusParam = props.enableMyFavorites
    ? `?include_favorite_status=${props.enableMyFavorites}`
    : ''
  // file_url 是本地原图路径，preview_url 是本地预览图路径
  // file_url 不以 http 开头则是本地原图
  if (image.file_url && !image.file_url.startsWith('http')) {
    return `/api/v1/gallery/cache/original/${image.file_url}${favStatusParam}`
  }
  // 在线模式：使用 fetch 缓存原图（避免直接访问远程URL导致CORS）
  return `/api/v1/gallery/cache/preview/fetch/${image.id}${favStatusParam}`
}

// ---- 生命周期：窗口监听 ----
// 键盘左右箭头切换图片（仅浮层打开时生效）
const handleKeydown = (e) => {
  if (!props.visible || !props.currentImage) return
  if (e.key === 'ArrowLeft') {
    goToPrevImage()
    e.preventDefault()
  } else if (e.key === 'ArrowRight') {
    goToNextImage()
    e.preventDefault()
  }
}

// 打开浮层（visible false→true）：重置详情面板 → 计算图片尺寸。
// 对应拆分前 Gallery.handleImageClick 的序列（set currentImage → 重置面板 →
// 显示 → calculatePreviewSize → loadTagTypes）：拆分后 Gallery 只置两个 prop，
// 其余在这里自消化。
watch(
  () => props.visible,
  (visible) => {
    if (!visible) return
    infoPanelExpanded.value = false
    calculatePreviewSize()
  }
)

// 浮层打开或左右切图（currentImage 变化）时，按当前图片重新拉 tag 类型。
// 必须跟随 currentImage：否则 tagTypesMap 会停留在第一张图，新图 tags 查不到配色。
watch(
  [() => props.visible, currentImage],
  ([visible, image]) => {
    if (!visible || !image) return
    loadTagTypes(image)
  }
)

onMounted(() => {
  // 窗口尺寸变化时重新计算预览尺寸
  window.addEventListener('resize', handleWindowResize)
  // 键盘左右箭头切换图片
  window.addEventListener('keydown', handleKeydown)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleWindowResize)
  window.removeEventListener('keydown', handleKeydown)
})
</script>

<style scoped>
/* 图片预览弹窗 - 自定义浮层 */
.image-preview-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 2000;
  background: rgba(0, 0, 0, 0.75);
  display: flex;
  align-items: center;
  justify-content: center;
}

/* 下方坞形态：overlay 不再是 flex 居中（图片走绝对定位），并裁掉溢出。
   注意：detail-layout-dock 与 image-preview-overlay 在**同一根元素**上
   （template 里 class + :class 合并），必须用复合选择器（无空格）匹配自身；
   原先误写为后代选择器 `.detail-layout-dock .image-preview-overlay`，
   永远匹配不到 → 此规则一直是死规则，dock 形态的 overflow:hidden 从未生效。 */
.image-preview-overlay.detail-layout-dock {
  display: block;
  padding: 0;
  overflow: hidden;
}

/* 详情宿主：
   桌面是第三个 flex 项，宽度 0↔340、margin 0↔16 可过渡，收起时不再占位到动画结束；
   窄屏绝对定位到底部，宽度由图片宽度内联下发。 */
.detail-host {
  flex: 0 0 auto;
  width: 0;
  margin-left: 0;
  align-self: center;
  overflow: hidden;
  transition: width 0.32s cubic-bezier(0.2, 0.8, 0.2, 1),
    margin-left 0.32s cubic-bezier(0.2, 0.8, 0.2, 1);
}

/* 详情形态由 JS 判定（detail-layout-rail / detail-layout-dock），
   CSS 只消费结果 —— 不再各自维护一套 media query 断点，避免两处判定漂移。 */

/* 右侧栏形态：横向展开，宽度由 --detail-rail-width 下发（宽屏 340 / 窄屏横屏 280） */
.detail-layout-rail .detail-host--open {
  width: var(--detail-rail-width, 340px);
  margin-left: 16px;
}

/* 下方坞形态：绝对定位到图片下方，宽度跟随图片 */
.detail-layout-dock .detail-host {
  position: absolute;
  left: 50%;
  bottom: 8px;
  transform: translateX(-50%);
  width: auto;
  height: auto;
  margin: 0;
  overflow: visible;
  transition: none;
}

/* 图片容器 - 动态尺寸（由JS计算保持图片比例），图片自适应缩放 */
.float-image-wrapper {
  position: relative;
  border-radius: 12px;
  overflow: hidden;
  background: rgba(0, 0, 0, 0.9);
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  transition: width 0.32s cubic-bezier(0.2, 0.8, 0.2, 1),
    height 0.32s cubic-bezier(0.2, 0.8, 0.2, 1),
    transform 0.32s cubic-bezier(0.2, 0.8, 0.2, 1);
}

/* 下方坞形态：图片绝对定位居中，展开详情时整体上移给坞让位。
   （原先这段挂在 @media (max-width: 979px) 上，而形态已改为按方向判定 →
     大屏上的竖向窗口（宽 > 979px）拿不到上移样式 → 图片与坞重叠。） */
.detail-layout-dock .float-image-wrapper {
  position: absolute;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
}

.detail-layout-dock .float-image-wrapper--detail-open {
  transform: translate(-50%, calc(-50% - var(--detail-shift, 0px)));
}

/* 坞形态的展开动画：从上到下「展开」出现 / 从上到下「遮住」消失。
   与右侧栏的横向展开（宽度 0→340px）对称 —— 右侧栏是"从右往左撑开"，
   坞则是"从上往下展开"。

   实现用 clip-path 的 inset（基值同为 inset + round，保证进出场都能插值）：
   - 出现：bottom inset 从 100% 收到 0 → 可见区自上而下逐步显现
   - 消失：top inset 从 0 涨到 100%  → 内容自上而下被遮住
   圆角用 round 保留，避免动画期间变成直角。

   投影从 ImageDetail 挪到宿主：clip-path 会裁掉元素自身的投影，
   挪到宿主（未被裁）后动画期间投影不会突然消失。 */
.detail-layout-dock .image-detail {
  clip-path: inset(0 0 0 0 round 18px);
  box-shadow: none;
}

.detail-layout-dock .detail-host {
  box-shadow: 0 18px 48px rgba(0, 0, 0, 0.20);
}

.detail-layout-dock .detail-surface-enter-from {
  clip-path: inset(0 0 100% 0 round 18px);
}

.detail-layout-dock .detail-surface-leave-to {
  clip-path: inset(100% 0 0 0 round 18px);
}

/* 图片 - 适应容器 */
.float-main-image {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
}

.float-main-image :deep(.el-image__inner) {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}

.float-main-image :deep(.el-image__error) {
  background: transparent;
}

/* 左右导航按钮 */
.image-nav-btn {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  z-index: 20;
  width: 40px;
  height: 40px;
  opacity: 0.6;
  transition: opacity 0.2s, transform 0.2s;
}

.image-nav-btn:hover {
  opacity: 1;
  transform: translateY(-50%) scale(1.1);
}

.image-nav-btn-left {
  left: 16px;
}

.image-nav-btn-right {
  right: 16px;
}

.image-nav-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

/* header/footer 的明暗跟随图片顶部/底部条带（useImageTone）：
   亮图 → 浅 band + 深字；暗图 → 暗 band + 白字。 */
.image-preview-overlay[data-chrome-tone='light'] .float-header,
.image-preview-overlay[data-chrome-tone='light'] .float-footer {
  --chrome-band-from: rgba(245, 247, 250, 0.72);
  --chrome-band-to: rgba(232, 236, 242, 0.62);
  --chrome-text: #1f2329;
  --chrome-muted: #4a5058;
  --chrome-icon: #303133;
  --chrome-hover: rgba(0, 0, 0, 0.06);
  --chrome-heart: #41464f;
  --chrome-heart-active: #d03050;
  --chrome-success: #2e7d32;
  --chrome-primary: #2f7fd9;
  --chrome-text-shadow: none;
  --chrome-band-strong: rgba(255, 255, 255, 0.96);
  --rating-success: #2e7d32;
  --rating-warning: #8a5a00;
  --rating-danger: #b42318;
  --rating-info: #4a5058;
}

.image-preview-overlay[data-chrome-tone='dark'] .float-header,
.image-preview-overlay[data-chrome-tone='dark'] .float-footer {
  --chrome-band-from: rgba(16, 18, 22, 0.56);
  --chrome-band-to: rgba(16, 18, 22, 0.42);
  --chrome-text: rgba(255, 255, 255, 0.98);
  --chrome-muted: rgba(255, 255, 255, 0.90);
  --chrome-icon: rgba(255, 255, 255, 0.92);
  --chrome-hover: rgba(255, 255, 255, 0.12);
  --chrome-heart: rgba(255, 255, 255, 0.88);
  --chrome-heart-active: #ffa39e;
  --chrome-success: #8fd3a8;
  --chrome-primary: #79b8ff;
  --chrome-text-shadow: 0 1px 2px rgba(0, 0, 0, 0.70), 0 0 8px rgba(0, 0, 0, 0.35);
  --chrome-band-strong: rgba(0, 0, 0, 0.80);
  --rating-success: #b7f08a;
  --rating-warning: #ffd28f;
  --rating-danger: #ffb3b3;
  --rating-info: rgba(255, 255, 255, 0.82);
}

/* 顶部信息栏：不再使用信息 pill，文字直接压在 band 上 */
.float-header {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  background: linear-gradient(180deg, var(--chrome-band-from), var(--chrome-band-to));
}

.float-header-left {
  display: flex;
  align-items: center;
  gap: 8px;
  height: 32px;
}

.float-id {
  font-weight: bold;
  color: var(--chrome-text);
  font-size: 14px;
}

.float-size {
  color: var(--chrome-muted);
  font-size: 13px;
}

/* 评级：唯一保留的描边徽章；透明填充 + 类型色边框/文字 */
.float-header .float-rating-tag {
  background: transparent !important;
  --el-tag-bg-color: transparent !important;
  box-shadow: none !important;
  border-width: 1px !important;
}

.float-header .float-rating-tag.el-tag--success {
  color: var(--rating-success) !important;
  border-color: var(--rating-success) !important;
}

.float-header .float-rating-tag.el-tag--warning {
  color: var(--rating-warning) !important;
  border-color: var(--rating-warning) !important;
}

.float-header .float-rating-tag.el-tag--danger {
  color: var(--rating-danger) !important;
  border-color: var(--rating-danger) !important;
}

.float-header .float-rating-tag.el-tag--info {
  color: var(--rating-info) !important;
  border-color: var(--rating-info) !important;
}

.float-close-btn {
  background: transparent !important;
  border-color: transparent !important;
  color: var(--chrome-icon) !important;
  box-shadow: none !important;
}

.float-close-btn:hover {
  background: var(--chrome-hover) !important;
}

/* 底部操作栏 */
.float-footer {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 16px;
  background: linear-gradient(0deg, var(--chrome-band-from), var(--chrome-band-to));
}

.float-footer-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

/* 收藏：无框，仅保留 32px 命中区和 hover 背景 */
.float-heart {
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  padding: 4px;
  border-radius: 50%;
  background: transparent;
  color: var(--chrome-heart);
}

.float-heart:hover {
  background: var(--chrome-hover);
}

.float-footer .float-heart.active {
  color: var(--chrome-heart-active);
}

.float-footer-right {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 32px;
  padding: 6px 10px;
  border-radius: 10px;
  background: transparent;
  cursor: pointer;
  transition: background 0.2s;
}

.float-footer-right:hover {
  background: var(--chrome-hover);
}

.float-expand-text {
  font-size: 13px;
  color: var(--chrome-muted);
}

.float-expand-icon {
  color: var(--chrome-muted);
}

/* 下载：无框主操作，用颜色表达 primary */
.float-download-btn {
  background: transparent !important;
  border-color: transparent !important;
  color: var(--chrome-primary) !important;
  box-shadow: none !important;
  padding: 0 6px !important;
}

.float-download-btn:hover:not(:disabled) {
  background: var(--chrome-hover) !important;
}

.float-download-btn:disabled {
  opacity: 0.65 !important;
  cursor: not-allowed !important;
}

.download-loading {
  display: flex;
  align-items: center;
  gap: 6px;
}

.float-redownload-btn {
  width: 32px;
  height: 32px;
  padding: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: transparent !important;
  border-color: transparent !important;
  color: var(--chrome-icon) !important;
  box-shadow: none !important;
}

.float-redownload-btn:hover {
  background: var(--chrome-hover) !important;
}

/* 「已下载」不再是 el-tag，而是裸的绿色 check + 文本 */
.float-downloaded-status {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 32px;
  color: var(--chrome-success);
  font-size: 12px;
  white-space: nowrap;
}

/* 图片预览浮层淡入淡出 */
.preview-fade-enter-active,
.preview-fade-leave-active {
  transition: opacity 0.25s ease;
}
.preview-fade-enter-from,
.preview-fade-leave-to {
  opacity: 0;
}

/* 详情表面过渡：右侧栏形态从右侧滑入，下方坞形态从上到下展开（方向由形态类决定） */
.detail-surface-enter-active,
.detail-surface-leave-active {
  transition: opacity 0.26s ease, transform 0.30s cubic-bezier(0.2, 0.8, 0.2, 1),
    clip-path 0.30s cubic-bezier(0.2, 0.8, 0.2, 1);
}

.detail-surface-enter-from,
.detail-surface-leave-to {
  opacity: 0;
  transform: translateX(14px);
}

.detail-layout-dock .detail-surface-enter-from,
.detail-layout-dock .detail-surface-leave-to {
  transform: none;
}

/* 深色模式适配 */
html.dark-mode .image-preview-overlay {
  background: rgba(0, 0, 0, 0.86);
}

/* 固定玻璃上的白字：一层轻阴影，让复杂/亮图上的笔画更分离 */
.float-id,
.float-size,
.float-expand-text,
.float-expand-icon {
  text-shadow: var(--chrome-text-shadow);
}

/* 系统「增加对比度」时提高 band 的不透明度 */
@media (prefers-contrast: more) {
  .float-header,
  .float-footer {
    background: var(--chrome-band-strong);
  }
}
</style>
