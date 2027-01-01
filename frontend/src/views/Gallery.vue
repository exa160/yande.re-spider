<template>
  <div ref="pageRootRef" class="gallery-page">
    <!-- 顶部工具栏 -->
    <div ref="topToolbarRef" class="top-toolbar">
      <!-- 搜索框 + 模式按钮 -->
      <div class="toolbar-left" ref="toolbarLeftRef">
        <el-button-group class="mode-buttons">
          <el-button
            :type="querySource === 'yande' ? 'primary' : ''"
            @click="handleSourceChange('yande')"
          >
            在线
          </el-button>
          <el-button
            :type="querySource === 'local' ? 'primary' : ''"
            @click="handleSourceChange('local')"
          >
            本地
          </el-button>
          <el-button
            v-if="buttonMode !== 'hidden' && querySource !== 'yande'"
            :type="isFavoritesActive ? 'primary' : ''"
            @click="handleSourceChange('favorites')"
          >
            收藏夹
          </el-button>
        </el-button-group>
        <el-tooltip content="省流模式" :effect="isDarkMode ? 'dark' : 'light'" :trigger="isTouchDevice ? 'click' : 'hover'" :auto-close="isTouchDevice ? 1000 : 0" :show-after="isTouchDevice ? 0 : 100" :enterable="false">
          <el-button
            :type="saveDataMode ? 'warning' : ''"
            circle
            @click="saveDataMode = !saveDataMode"
          >
            <el-icon><Connection /></el-icon>
          </el-button>
        </el-tooltip>
        <el-tooltip content="安全模式" :effect="isDarkMode ? 'dark' : 'light'" :trigger="isTouchDevice ? 'click' : 'hover'" :auto-close="isTouchDevice ? 1000 : 0" :show-after="isTouchDevice ? 0 : 100" :enterable="false">
          <el-button
            :type="safeMode ? 'danger' : ''"
            circle
            class="safe-mode-btn"
            @click="safeMode = !safeMode"
          >
            <el-icon><MagicStick /></el-icon>
          </el-button>
        </el-tooltip>
      </div>
      <!-- 右侧工具按钮 -->
      <div class="toolbar-right" ref="toolbarRightRef">
        <!-- 移动端圆点菜单 -->
        <template v-if="useMobileMenu">
          <el-button circle class="mobile-menu-btn" @click="mobileMenuExpanded = !mobileMenuExpanded">
            <span class="menu-dots">···</span>
          </el-button>
          <transition name="menu-expand">
            <div v-if="mobileMenuExpanded" class="mobile-expand-menu">
              <el-button circle @click="toggleDarkMode(); mobileMenuExpanded = false">
                <el-icon v-if="isDarkMode"><Sunny /></el-icon>
                <el-icon v-else><Moon /></el-icon>
              </el-button>
              <DownloadIndicator
                :count="activeDownloadCount"
                @click="showDownloadDialog = true; mobileMenuExpanded = false"
              />
              <el-button circle @click="showConfigDialog = true; mobileMenuExpanded = false">
                <el-icon><Setting /></el-icon>
              </el-button>
            </div>
          </transition>
        </template>
        <!-- 桌面端显示完整按钮 -->
        <template v-else>
          <el-tooltip content="夜间模式" :effect="isDarkMode ? 'dark' : 'light'" :trigger="isTouchDevice ? 'click' : 'hover'" :auto-close="isTouchDevice ? 1000 : 0" :show-after="isTouchDevice ? 0 : 100" :enterable="false">
            <el-button circle @click="toggleDarkMode">
              <el-icon v-if="isDarkMode"><Sunny /></el-icon>
              <el-icon v-else><Moon /></el-icon>
            </el-button>
          </el-tooltip>
          <el-tooltip :content="downloadTooltipText" :effect="isDarkMode ? 'dark' : 'light'" :trigger="isTouchDevice ? 'click' : 'hover'" :auto-close="isTouchDevice ? 1000 : 0" :show-after="isTouchDevice ? 0 : 100" :enterable="false">
            <DownloadIndicator
              :count="activeDownloadCount"
              @click="showDownloadDialog = true"
            />
          </el-tooltip>
          <el-tooltip content="配置" :effect="isDarkMode ? 'dark' : 'light'" :trigger="isTouchDevice ? 'click' : 'hover'" :auto-close="isTouchDevice ? 1000 : 0" :show-after="isTouchDevice ? 0 : 100" :enterable="false">
            <el-button circle @click="showConfigDialog = true">
              <el-icon><Setting /></el-icon>
            </el-button>
          </el-tooltip>
        </template>
      </div>
    </div>

    <!-- 搜索组件（独立于 toolbar） -->
    <BackButton
      :visible="isBackVisible"
      @click="handleBackClick"
    />

    <AdvancedQuery
      @search="handleSearch"
      @favorites-filter="handleFavoritesFilter"
      @virtual-tile-navigate="handleVirtualTileNavigate"
      @favorite-enter-folder-detail="handleEnterFavoriteFolderDetail"
      ref="queryRef"
      :source-mode="querySource"
      :mode="modeProp"
      :lock-favorite-chip="favoritesView === 'folder-detail'"
      :virtual-favorite="virtualSelectedFavorite"
    />

    <!-- 瀑布流图库组件 -->
    <div class="gallery-content">
      <!--
        收藏夹文件夹列表：用 v-show 保持挂载（进入二级页时只是隐藏，不销毁）。
        原因：返回一级页时若整棵 DOM 被销毁重建 →
          1) 每个 FolderTile 重新创建，组件内 srcEnabled 清空 → 预览图全部丢 src
             → 磁贴先空白再逐批重新出现 = "闪一下"；
          2) 列分布/高度全部重算 → 恢复位置时出现上下位移。
        保持挂载后 DOM / 图片 src / 列分布原样保留 → 既不闪也不位移。

        D 改造：folder 模式不再复用 WaterfallGallery（瀑布流），改用独立的
        FolderGrid（等宽 CSS Grid）。磁贴等高时瀑布流没有收益，且分页条数与列数
        不对齐时最后一行必然缺几块。FolderGrid 内部用 auto-fill 自适应列数，
        并把实际列数通过 columns-change 上报 → Gallery 据此对齐分页条数。
      -->
      <FolderGrid
        v-show="querySource === 'favorites' && favoritesView === 'folders'"
        :folders="displayFolders"
        :loading="folderLoading"
        :has-more="folderHasMore"
        :is-loading-more="isLoadingMore"
        :load-error="false"
        :tile-size="tileSize"
        :save-data-mode="saveDataMode"
        :safe-mode="safeMode"
        :preview-epoch="previewGeneration"
        @folder-click="handleFolderClick"
        @visible="handleFolderTileVisible"
        @hidden="handleFolderTileHidden"
        @load-more="loadMoreFolders"
        @columns-change="onFolderColumnsChange"
      />

      <!-- 普通瀑布流（在线 / 本地 / 文件夹图片） -->
      <WaterfallGallery
        v-show="!(querySource === 'favorites' && favoritesView === 'folders')"
        :images="images"
        :loading="loading"
        :has-more="hasMore"
        :is-loading-more="isLoadingMore"
        :load-error="loadError"
        :selected-images="selectedImages"
        :selectable="querySource === 'yande'"
        :source-mode="waterfallSourceMode"
        :save-data-mode="saveDataMode"
        :safe-mode="safeMode"
        :show-heart="showHeart"
        @image-click="handleImageClick"
        @image-select="handleImageSelect"
        @load-more="loadMore"
        @load-error="handleLoadError"
        @multi-select-start="handleMultiSelectStart"
        @favorite-toggled="onFavoriteChanged"
      />
    </div>

    <!-- 左下角多选操作栏 -->
    <transition name="el-fade-in-linear">
      <div v-if="selectedImages.length > 0" class="multi-select-actions">
        <div class="action-column">
          <el-button type="primary" circle @click="batchDownload" class="action-btn download-btn-large">
            <el-icon><Download /></el-icon>
          </el-button>
          <div class="selection-count">{{ selectedImages.length }}</div>
        </div>
        <div class="action-buttons-vertical">
          <el-button circle @click="handleSelectAll" class="action-btn">
            <el-icon><Select /></el-icon>
          </el-button>
          <el-button circle @click="selectedImages = []" class="action-btn">
            <el-icon><Close /></el-icon>
          </el-button>
        </div>
      </div>
    </transition>

    <!-- 图片预览浮层：全屏查看器 + 自定义浮层（导航 / chrome header-footer /
         详情 rail-dock / 下载三态 / 收藏同步）。拆分后 Gallery 只持有
         currentImage + previewVisible 两个状态（v-model 下发），其余逻辑与
         样式自包含在 ImagePreviewOverlay 内；favorite-changed 仍由 Gallery
         的 onFavoriteChanged 处理（角标刷新 + markQueued）。 -->
    <ImagePreviewOverlay
      v-model:visible="previewVisible"
      v-model:current-image="currentImage"
      :images="images"
      :enable-my-favorites="enableMyFavorites"
      :query-source="querySource"
      @favorite-changed="onFavoriteChanged"
    />

    <!-- 下载管理对话框 -->
    <!-- destroy-on-close 必要：DownloadManager 内部有 setInterval 轮询，
         el-dialog 默认关闭时只隐藏不销毁内部组件，会导致 onUnmounted 不触发
         → stopPolling 不调用 → 轮询 timer 残留持续请求后端 -->
    <el-dialog
      v-model="showDownloadDialog"
      title="下载管理"
      width="80%"
      destroy-on-close
      class="center-dialog"
    >
      <DownloadManager />
    </el-dialog>

    <!-- 配置对话框 -->
    <el-dialog
      v-model="showConfigDialog"
      title="配置"
      width="80%"
      destroy-on-close
      class="center-dialog"
    >
      <ConfigPanel />
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch, onUnmounted, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import { Download, Connection, Setting, Sunny, Moon, Close, Select, MagicStick } from '@element-plus/icons-vue'
import { useRoute } from 'vue-router'
import AdvancedQuery from '@/components/AdvancedQuery.vue'
import WaterfallGallery from '@/components/WaterfallGallery.vue'
import FolderGrid from '@/components/FolderGrid.vue'
import BackButton from '@/components/BackButton.vue'
import DownloadIndicator from '@/components/DownloadIndicator.vue'
import ImagePreviewOverlay from '@/components/ImagePreviewOverlay.vue'
import DownloadManager from '@/views/Download.vue'
import ConfigPanel from '@/views/Config.vue'
import api from '@/api'
import { createRandomSeed } from '@/api/randomBrowse'
import { myFavoritesApi } from '@/api/myFavorites'
// 注意：updateLocalCount 打的是 /favorites/{id}/refresh（后端重跑 COUNT，昂贵），
// 本文件的角标写入一律走 setLocalCount（O(1) 的 /local-count）
// refreshOnlineCount 打的是 yande.re 远程 API —— 后端已加 600s TTL 兜底，
// 重复调用直接命中缓存，不会真的打远端
import { setLocalCount, refreshOnlineCount, getAllFolders, previewFolder } from '@/api/favorites'
import {
  useFavoritesConfig,
  whenFavoritesConfigReady,
  fetchMyFavoritesCount,
  fetchRecentDownloadsCount,
} from '@/composables/useFavoritesConfig'
import { useFavoriteFoldersList } from '@/composables/useFavoriteFoldersList'
import { useDownloadState } from '@/composables/useDownloadState'
import { getFolderPageSizes } from '@/composables/columnLayout'

const images = ref([])
const loading = ref(false)
const hasMore = ref(false)
const isLoadingMore = ref(false)
const loadError = ref(false)
const currentPage = ref(1)
const queryParams = ref({})
const currentFavorite = ref(null)
const queryRef = ref(null)  // template ref 绑定 AdvancedQuery 暴露的 selectFavorite/reset

// 收藏夹模式状态机
const favoritesView = ref(null)  // null | 'folders' | 'folder-detail'
const selectedFavoriteFolder = ref(null)
const currentFolders = ref([])
const folderLoading = ref(false)
const folderHasMore = ref(false)
const folderPage = ref(1)
// 收藏夹一级搜索关键字（受 AdvancedQuery 的 favorites-filter emit 驱动）。
// 拆分后列表一次取回全量，过滤在客户端完成（复刻后端多 token OR 语义）。
const folderKeyword = ref('')
let folderSearchDebounce = null
// GET /favorites 一次取回的全量收藏夹；null = 尚未加载
const allFolders = ref(null)
// 收藏夹一级页当前列数（由 FolderGrid 通过 columns-change 事件上报）。
// 分页条数必须按列数对齐，否则每页最后一行填不满（见 sliceFoldersForPage 注释）。
// 初值 4 = 改造前的默认列数，保证未测量前行为与旧版一致。
const folderColumnCount = ref(4)
const onFolderColumnsChange = (count) => {
  if (typeof count === 'number' && count > 0 && count !== folderColumnCount.value) {
    folderColumnCount.value = count
  }
}
// 进入二级页时保存的一级页快照（滚动位置 + 配置签名）
let folderListSnapshot = null

// 页面滚动容器因布局/内嵌浏览器差异可能是 window / html / body，统一取最大值并全部写回
const getPageScrollTop = () =>
  Math.max(
    window.scrollY || 0,
    document.documentElement?.scrollTop || 0,
    document.body?.scrollTop || 0
  )
const setPageScrollTop = (top) => {
  if (typeof window.scrollTo === 'function') {
    window.scrollTo(0, top)
  }
  for (const el of [document.scrollingElement, document.documentElement, document.body]) {
    if (el) el.scrollTop = top
  }
}

// ---- 滚动位置策略（统一入口）----
// 收藏夹一级列表 / 收藏夹二级瀑布流 / 普通瀑布流共用同一个 window 滚动条，
// 所以任何视图切换都必须显式复位，否则会沿用上一个视图的 scrollY
// —— 表现为"点开收藏夹不在顶端 / 切页面不在顶端"。
//
// 统一策略：
//   1) 进入新视图（二级页 / 切 source / 新搜索 / 切路由）→ 回到顶部
//   2) 从二级页返回收藏夹一级页 → 恢复进入前的位置（唯一保留的"位置记忆"）
//   3) 自动定位过程中用户主动滚动 → 立即停止干预
//
// 定位方式（applyScrollPosition）：
//   - **一次性写入**：定位在 nextTick 里同步完成 → 浏览器首帧就是目标位置，
//     不会出现"先错位再纠正"的可见跳动。
//   - **偏差补写**：之后只在"实际位置偏离目标"时补写（且目标可达时），
//     用于吸收高级面板收起动画、列数重算等布局变化；
//     锚点可用时按锚点重算目标 → 同一批磁贴始终停在视口同一位置。
//   - 用户一旦自己滚动（isTrusted 事件或位置被外部改动）→ 立即停止干预。

// 定位意图令牌：新的定位会作废上一次未完成的定位，避免"回顶"与"定位"互相打架
let scrollIntentId = 0
// 用户滚动序号：用户每滚动一次 +1。用来判断"用户是否已经接管滚动"以及
// "这次定位是不是已经过期"（触发定位之后用户又滚过 → 不该再写回）。
let userScrollSeq = 0
const handleWindowScroll = (e) => {
  // isTrusted === true 表示用户真实滚动了（程序化滚动派发的事件为 false）。
  // 注意：部分内嵌浏览器（WebView / 应用内浏览器）合成的事件可能不带 isTrusted，
  // 因此下面还有一层"位置被外部改动"的兜底判据，不单靠 isTrusted。
  if (e && e.isTrusted) userScrollSeq += 1
}

// 定位保护标记：在触发定位的那一刻取当前序号
const captureScrollGuard = () => userScrollSeq
// 标记是否还有效：用户之后没有自己滚动过
const isScrollGuardValid = (guard) =>
  guard === null || guard === undefined || guard === userScrollSeq

// 目标位置当前是否可达（可达 = 文档够高，不会被浏览器钳制）
const isScrollTargetReachable = (target) => {
  if (typeof document === 'undefined') return false
  const doc = document.documentElement || document.body
  const maxScroll = Math.max(0, (doc?.scrollHeight || 0) - (window.innerHeight || 0))
  return target <= maxScroll + 1
}

// 计算目标滚动位置：
//   有锚点 → 让锚点磁贴停在进入时相同的视口偏移（免疫列表高度/列分布变化）
//   无锚点 → 回退到进入时记录的像素位置
const getScrollTarget = (anchor, pixelTarget) => {
  if (anchor) {
    const tile = findFolderTileEl({ id: anchor.id })
    if (tile) {
      const rect = tile.getBoundingClientRect()
      // 没有布局信息（高度恒为 0，如测试环境）→ 锚点不可用
      if (rect && rect.height) {
        return getPageScrollTop() + (rect.top - anchor.offset)
      }
    }
  }
  return Math.max(0, Number(pixelTarget) || 0)
}

/**
 * 统一定位执行器。
 * @param {object|null} anchor      锚点磁贴（进入时记录的视口偏移）
 * @param {number}      pixelTarget  锚点不可用时的像素目标
 * @param {number|null} guard        定位保护标记（用户滚动过 → 放弃定位）
 * @param {number}      duration     偏差补写窗口时长（ms）
 * @param {number}      interval     补写检查间隔（ms）
 * @param {number}      threshold    偏差阈值（px），小于它不补写，避免抖动
 */
const applyScrollPosition = ({
  anchor = null,
  pixelTarget = 0,
  guard = null,
  duration = 1500,
  interval = 100,
  threshold = 2,
} = {}) => {
  // 过期保护：触发这次定位之后用户已经自己滚过 → 不再写回，
  // 否则会出现"迟到的回顶把用户从当前位置拽回顶部"。
  if (!isScrollGuardValid(guard)) return
  const intent = ++scrollIntentId
  const seqAtStart = userScrollSeq
  const write = (target) => {
    // 组件已卸载 / 环境销毁 → 停止（避免测试卸载后仍写 DOM）
    if (typeof window === 'undefined' || typeof document === 'undefined') return
    setPageScrollTop(target)
  }
  // 一次性写入：首帧即为目标位置
  const initialTarget = getScrollTarget(anchor, pixelTarget)
  write(initialTarget)
  // 首次写入是否被浏览器钳制（文档太短，目标位置够不到）
  // → 用于区分"位置偏低是因为钳制"和"位置被外部改动（用户自己滚了）"
  let wasClamped = !isScrollTargetReachable(initialTarget)
  if (typeof requestAnimationFrame !== 'function' || duration <= 0) return
  const start = Date.now()
  let lastCheck = start
  const step = () => {
    // 已被新的定位取代 → 停止
    if (intent !== scrollIntentId) return
    // 用户接管了滚动 → 立即停止（不能只看"最近 300ms"，用户滚完停下后
    // 循环若继续写回就会把页面拽回顶部）
    if (userScrollSeq !== seqAtStart) return
    const now = Date.now()
    if (now - lastCheck >= interval) {
      lastCheck = now
      // 目标按锚点重算 → 布局变化时同一批磁贴仍应停在视口同一位置
      const target = getScrollTarget(anchor, pixelTarget)
      const current = getPageScrollTop()
      const deviated = Math.abs(current - target) > threshold
      if (deviated) {
        if (isScrollTargetReachable(target)) {
          if (wasClamped) {
            // 之前是浏览器钳制导致位置偏低，现在目标可达了（内容长高了）→ 补写一次
            write(target)
            wasClamped = false
          } else {
            // 目标可达却已经偏离 → 位置被外部改动（用户自己滚了，
            // 或 WebView 里 isTrusted 不可靠）→ 停止干预，不跟用户抢滚动条
            return
          }
        } else {
          // 目标不可达 → 是浏览器钳制（文档太短）→ 记下来，等内容长高后补写
          wasClamped = true
        }
      }
    }
    if (now - start < duration) requestAnimationFrame(step)
  }
  requestAnimationFrame(step)
}

// 作废进行中的自动定位（改用其它方式定位时调用）
const cancelScrollIntent = () => {
  scrollIntentId += 1
}

// 进入新视图 → 回到顶部
// guard：触发这次回顶时捕获的保护标记，过期则跳过（见 applyScrollPosition）
const resetPageScrollToTop = ({ guard = null } = {}) => {
  applyScrollPosition({ pixelTarget: 0, guard })
}

// 逐 folder 预览：前端限并发，避免 8 个请求同时压 MariaDB
const PREVIEW_LIMIT_BY_TILE_SIZE = { adaptive: 8, '4': 4, '6': 6, '8': 8 }
const PREVIEW_MAX_CONCURRENT = 3
// 预览缓存代际（ref：同时透传给 FolderTile 的 preview-epoch，让仍在视口内的磁贴在
// 预览被重置后重新上报 visible）
const previewGeneration = ref(0)
const previewRequested = new Set()
const previewQueue = []
const visibleFolderIds = new Set()
const previewControllers = new Set()
let previewActive = 0

// 从 localStorage 读取保存的设置，默认本地模式
// v2 优先级：route.query.querySource 优先（FavoritePanel 虚拟磁点击中后 router.push 会带 query），
// 否则读 localStorage 的 gallery_source，否则默认 'local'
const route = useRoute()
const initialSource = (() => {
  const fromRoute = route?.query?.querySource
  if (typeof fromRoute === 'string' && fromRoute) {
    // 路由 query 覆盖持久化值时同步写一次 localStorage，确保下次刷新保留用户的「我的最爱 / 随机浏览」入口
    localStorage.setItem('gallery_source', fromRoute)
    return fromRoute
  }
  return localStorage.getItem('gallery_source') || 'local'
})()
const querySource = ref(initialSource)
const saveDataMode = ref(localStorage.getItem('gallery_saveData') === 'true')

// 随机浏览 seed：磁贴预览生成后经 preview_seed 传入；其它入口进入随机视图时新建。
// 同一 seed 下后端做确定性排序，保证瀑布流前 N 张 = 磁贴预览的 N 张。
const randomSeed = ref(null)
const ensureRandomSeed = () => {
  if (randomSeed.value == null) {
    randomSeed.value = createRandomSeed()
  }
  return randomSeed.value
}

// 虚拟 favorite chip（搜索栏显示用）—— 基于 querySource 派生：
//   - 'my-favorites'    → 显示 "★ 我的最爱"
//   - 'random'          → 显示 "★ 随机浏览"
//   - 'recent-downloads' → 显示 "★ 最近下载"
//   - 其它              → null（不显示 chip）
// 与 selectedFavorite（真实收藏夹 chip）互斥：favorites → 虚拟视图时 handleSourceChange
// 已 _clearSelectedFavoriteNoSearch 清空 selectedFavorite；favorites folder-detail 时
// virtualSelectedFavorite 必为 null（querySource='favorites'）。
const VIRTUAL_FAVORITES = {
  'my-favorites': { id: 'my-favorites', name: '我的最爱' },
  'random': { id: 'random', name: '随机浏览' },
  'recent-downloads': { id: 'recent-downloads', name: '最近下载' },
}
const virtualSelectedFavorite = computed(() => VIRTUAL_FAVORITES[querySource.value] || null)

// 收藏夹 UI 配置（singleton composable，跨组件共享 + localStorage 持久化）
// - buttonMode: 'hidden' / 'shown' / 'default'（default → 进首页直接跳 favorites）
// - tileSize:   'adaptive' / '4' / '6' / '8'
// - previewOrder: 'random' / 'desc' / 'asc'（控制逐 folder 预览图的顺序）
// - includeOnline: bool（控制逐 folder 预览是否包含未下载图片；Config.vue 高级功能开关）
// - enableMyFavorites: 我的最爱功能总开关（v2）
// 持久化 + 旧 key `gallery_tile_size` 向后兼容由 composable 内部处理
const {
  buttonMode,
  tileSize,
  previewOrder,
  includeOnline,
  enableMyFavorites,
  enableRandomBrowse,
  enableRecentDownloads,
  myFavoritesCount,
  recentDownloadsCount,
} = useFavoritesConfig()

// Task 19 修复：favorites-folders 视图 prepend 虚拟磁贴（我的最爱 / 随机浏览）
// 仅在第 1 页 prepend — 分页时真实 folder 列表继续 push，虚拟磁贴不重复
// fetchPreview=true → 「我的最爱」磁贴通过 GET /my-favorites/preview 拉缩略图；
//   「随机浏览」磁贴无预览（preview_images 始终空）
// displayFolders 直接绑给 WaterfallGallery 的 :images
const { displayFolders } = useFavoriteFoldersList({
  realFolders: currentFolders,
  fetchPreview: true,
})

// 虚拟磁贴占用第一页名额：pageSize 是「磁贴总数」，不是「真实 folder 数」。
// pageSize=8 + 2 个虚拟磁贴 → 第一页 6 个真实 folder，第二页起每页 8 个。
const enabledVirtualCount = computed(() => {
  let count = 0
  if (enableMyFavorites.value) count += 1
  if (enableRandomBrowse.value) count += 1
  if (enableRecentDownloads.value) count += 1
  return count
})

const filterFoldersByKeyword = (folders, keyword) => {
  const tokens = String(keyword || '')
    .trim()
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean)
  if (!tokens.length) return folders
  return folders.filter((folder) => {
    const name = String(folder.name || '').toLowerCase()
    const tags = String(folder.tags || '').toLowerCase()
    return tokens.some((token) => name.includes(token) || tags.includes(token))
  })
}

// 收藏夹一级页的分页切片。
//
// 关键点：**每页磁贴总数必须是列数的整数倍**，否则最后一行的列必然缺几块。
// 收藏夹磁贴高度固定（预览区 4:3 + 固定信息栏）→ 瀑布流的「最短列优先」退化为
// 严格轮流分配 → 总数 % 列数 != 0 时，最后一行就是残缺的。
// 用户配置的「每页收藏夹个数」（8/12/20）与列数（宽度推导，3~6）原本互不相关，
// 所以每翻一页都会出现一次残缺行。现在按列数向下取整到整数倍，每页都填满。
const sliceFoldersForPage = (filtered, page) => {
  const { firstPage, laterPage } = getFolderPageSizes(
    folderColumnCount.value,
    enabledVirtualCount.value
  )
  // 累计切片（第 N 页 = 前 N 页的全部真实收藏夹）→ 直接整体替换 currentFolders，
  // 既能追加也能在列数变化时原地重算，无需额外的 push 逻辑。
  const total = firstPage + Math.max(0, page - 1) * laterPage
  return {
    items: filtered.slice(0, total),
    end: Math.min(total, filtered.length),
  }
}

// 列数变化（窗口 resize / 布局变化）时按新列数重新切片 —— 不发网络请求，
// 因为后端是一次性返回全部收藏夹的，分页纯前端切片。
const resliceFolders = () => {
  if (allFolders.value === null) return
  const filtered = filterFoldersByKeyword(allFolders.value || [], folderKeyword.value)
  const { items, end } = sliceFoldersForPage(filtered, folderPage.value)
  currentFolders.value = items
  folderHasMore.value = end < filtered.length
  pruneVisibleFolders(items)
}

watch(folderColumnCount, () => {
  resliceFolders()
})

const previewLimit = computed(
  () => PREVIEW_LIMIT_BY_TILE_SIZE[tileSize.value] ?? 8
)

const resetFolderPreviews = () => {
  previewGeneration.value += 1
  for (const controller of previewControllers) controller.abort()
  previewControllers.clear()
  previewQueue.length = 0
  previewRequested.clear()
  visibleFolderIds.clear()
  for (const folder of allFolders.value || []) {
    folder.preview_images = []
  }
}

const fetchFolderPreview = async ({ folder, gen }, signal) => {
  const startCount = folder.local_count
  try {
    const res = await previewFolder(folder.id, {
      limit: previewLimit.value,
      previewOrder: previewOrder.value,
      includeOnline: includeOnline.value,
      signal,
    })
    // 切 tab / 改预览配置后迟到的响应直接丢弃
    if (gen !== previewGeneration.value) return
    const data = res?.data || {}
    folder.preview_images = Array.isArray(data.preview_images)
      ? data.preview_images
      : []
    // compare-and-set：期间若二级页下载完成已 +N，不用旧 total 覆盖
    if (typeof data.total === 'number' && folder.local_count === startCount) {
      folder.local_count = data.total
    }
  } catch (e) {
    if (gen === previewGeneration.value) {
      folder.preview_images = []
      // 失败不缓存 key，下次进入该页/重新加载时重试
      previewRequested.delete(`${gen}|${folder.id}`)
    }
  }
}

const dropQueuedPreview = (folderId) => {
  for (let i = previewQueue.length - 1; i >= 0; i--) {
    const task = previewQueue[i]
    if (task.gen !== previewGeneration.value) continue
    if (task.folder.id !== folderId) continue
    previewQueue.splice(i, 1)
    previewRequested.delete(`${task.gen}|${folderId}`)
  }
}

const takeNextPreviewTask = () => {
  while (previewQueue.length) {
    const task = previewQueue.shift()
    if (task.gen !== previewGeneration.value) continue
    if (!visibleFolderIds.has(task.folder.id)) {
      previewRequested.delete(`${task.gen}|${task.folder.id}`)
      continue
    }
    return task
  }
  return null
}

const pumpPreviewQueue = () => {
  while (previewActive < PREVIEW_MAX_CONCURRENT) {
    const task = takeNextPreviewTask()
    if (!task) break
    const controller = new AbortController()
    previewControllers.add(controller)
    previewActive += 1
    fetchFolderPreview(task, controller.signal).finally(() => {
      previewControllers.delete(controller)
      previewActive -= 1
      pumpPreviewQueue()
    })
  }
}

// 只给「进入视口」的磁贴入队。按页全量入队会让列表跳到/恢复到靠后页时，
// 可见磁贴的请求排在第一个 folder 之后（表现为从头开始请求预览）。
const enqueueFolderPreview = (folder) => {
  if (!folder || folder.isVirtual || !String(folder.tags || '').trim()) return
  const key = `${previewGeneration.value}|${folder.id}`
  if (previewRequested.has(key)) return
  previewRequested.add(key)
  previewQueue.push({ folder, gen: previewGeneration.value })
  pumpPreviewQueue()
}

// FolderTile 的 @visible：磁贴进入视口附近 → 请求该 folder 的预览元数据
const handleFolderTileVisible = (folder) => {
  if (!folder || folder.isVirtual) return
  visibleFolderIds.add(folder.id)
  enqueueFolderPreview(folder)
}

// FolderTile 的 @hidden：磁贴滚出视口 → 丢弃尚未开始的排队请求；
// 已在 in-flight 的请求不取消，继续占用并发槽直到 settle
const handleFolderTileHidden = (folder) => {
  if (!folder || folder.isVirtual) return
  visibleFolderIds.delete(folder.id)
  dropQueuedPreview(folder.id)
}

// 列表过滤/切片替换后，清掉已不在当前列表中的可见 folder，避免幽灵请求
const pruneVisibleFolders = (folders) => {
  const ids = new Set((folders || []).map((f) => f.id))
  for (const id of [...visibleFolderIds]) {
    if (ids.has(id)) continue
    visibleFolderIds.delete(id)
    dropQueuedPreview(id)
  }
}

const folderListConfigSignature = () =>
  `${previewOrder.value}|${includeOnline.value}|${tileSize.value}`

// v2 我的最爱 / 随机浏览：是否在 WaterfallGallery 显示 HeartOverlay
//   - showHeart=true → 渲染 HeartOverlay，并在 showHeart && enableMyFavorites 时调 /gallery/load 加 include_favorite_status
//   - showHeart=false → 不渲染 HeartOverlay，也不加参数（保持旧 querySource 行为不变）
const showHeart = computed(() => {
  return enableMyFavorites.value === true
})

// AdvancedQuery mode 计算属性
//   querySource='favorites' → favorites-folders / favorites-folder-detail
//   其它 → 'gallery'
const modeProp = computed(() => {
  if (querySource.value === 'favorites') {
    return favoritesView.value === 'folder-detail'
      ? 'favorites-folder-detail'
      : 'favorites-folders'
  }
  return 'gallery'
})

// 「后端 source 已被映射为 local」的 querySource 集合：
//   random          —— loadImages 把 source 映射为 'local' + random=true
//   recent-downloads —— loadImages 把 source 映射为 'local' + sort_by=downloaded_at
// 两者都是 downloaded_only=True 的纯本地图列表，列表内每张图都有本地原图。
const LOCAL_BACKED_SOURCES = new Set(['random', 'recent-downloads'])

// WaterfallGallery 实际加载策略 sourceMode
//   - favorites-folder-detail → 'local'
//     复用本地瀑布流的 L1 静态缓存 / L2 本地生成路径；
//     远端下载由 WaterfallGallery.runFallbackChain（步骤 2 /cache/preview/fetch/）
//     在本地两步都失败时兜底，无需按 includeOnline 分流。
//   - random / recent-downloads → 'local'（同上一条理由）
//     这两个虚拟视图的数据源本就是本地已下载图，此前被原样透传，
//     导致 getPreviewUrl 直接落 /cache/preview/fetch/{id}（在线下载），
//     跳过 /cache/preview/{id} 的 L1 探测与 /cache/preview/local/{id} 的
//     原图生成；preview 缓存一冷就必然联网重下图（originals/ 里明明有），
//     断网时还要先失败一轮才 fallback 回来。
//   - 其他场景 → 透传 querySource
//     注意 'my-favorites' 不在此列：/my_favorites/images 无 down_flag 过滤，
//     确实可能混入未下载图，保持 /fetch/ 直连（统一链本身也能兼容混合场景，
//     属后续优化项，不在本 PR 范围内）。
const waterfallSourceMode = computed(() => {
  if (querySource.value === 'favorites' && favoritesView.value === 'folder-detail') {
    return 'local'
  }
  if (LOCAL_BACKED_SOURCES.has(querySource.value)) {
    return 'local'
  }
  return querySource.value
})

// previewVisible / currentImage 经 v-model 下发给 ImagePreviewOverlay：
// 「开没开 / 看哪张」的状态归 Gallery（onFavoriteChanged、handleImageClick
// 等仍需要 currentImage），浮层内部的详情布局 / 尺寸计算 / tag / tone /
// 下载态等自消化逻辑都在子组件里。
const previewVisible = ref(false)
const currentImage = ref(null)
// 批量下载的任务下发在途标记（防重复点击）；单图下载的 downloading 在
// ImagePreviewOverlay 内部。「下载中」的权威来源是 useDownloadState（单例）
const downloading = ref(false)
const {
  activeCount: activeDownloadCount,
  markQueued,
  sync: syncDownloadStates,
  start: startDownloadSync,
  stop: stopDownloadSync,
  onCompleted: onDownloadCompleted,
} = useDownloadState()
// 工具栏下载入口的 tooltip：有任务在跑时把数量说清楚，否则用户点进去才知道
const downloadTooltipText = computed(() => {
  const n = activeDownloadCount.value
  return n > 0 ? `下载管理（${n} 个下载中）` : '下载管理'
})
// 下载完成订阅的退订句柄（onMounted 注册 / onUnmounted 注销）
let unsubscribeDownloadCompleted = null
const safeMode = ref(localStorage.getItem('safe_mode') !== 'false')
const mobileMenuExpanded = ref(false)
const toolbarLeftRef = ref(null)
const topToolbarRef = ref(null)

// 右侧按钮是否收进圆点菜单。
//
// 由 measureToolbarOverflow() 决定：该函数读取一次真实布局（offsetWidth）后写回本 ref。
// 它**不是** computed —— 旧实现在 computed getter 内写 mobileMenuActive（副作用），
// 又靠 triggerUpdate + ResizeObserver 间接触发重算，属于「副作用 computed + layout
// thrashing」反模式；现改为显式 ref + 离散时机测量，滞回逻辑内聚在函数里，可读且无反馈环。
const useMobileMenu = ref(false)

// 右侧「完整按钮组」（夜间模式 + 下载入口 + 配置 + 间距）的估算宽度。
// 用固定估算值而非实测，避免「测量 → 折叠 → 宽度变化 → 再测量」的反馈循环。
const RIGHT_FULL_WIDTH = 112
// 滞回带半宽（px）：折叠阈值与展开阈值相差 2× 此值，避免容器宽度在临界点反复横跳。
const OVERLAP_THRESHOLD = 20

/**
 * 测量工具栏左右按钮是否重叠，决定右侧是否收进圆点菜单。
 *
 * 滞回（避免临界点抖动）：
 *   - 未折叠 → 仅当「左侧内容 + 完整右侧」放不下（>= 容器 + 阈值）才折叠
 *   - 已折叠 → 仅当「左侧内容 + 完整右侧」明显放得下（< 容器 - 阈值）才展开
 *   - 之间 → 维持当前状态
 *
 * 读取 offsetWidth 会触发同步布局，故只在「挂载 / 工具栏尺寸变化」这类离散时机调用，
 * 绝不放进响应式 computed。
 */
const measureToolbarOverflow = () => {
  const leftEl = toolbarLeftRef.value
  const toolbar = topToolbarRef.value
  if (!leftEl || !toolbar) return

  // 左侧内容宽度：各子元素实际宽度 + 间距之和
  let leftWidth = 0
  for (const child of leftEl.children) {
    leftWidth += child.offsetWidth + 12
  }
  // 可用宽度：工具栏宽度减去左右内边距（各 20px）
  const containerWidth = toolbar.offsetWidth - 40

  if (useMobileMenu.value) {
    // 已折叠：完整右侧按钮明显放得下时才展开（滞回下界）
    if (leftWidth + RIGHT_FULL_WIDTH < containerWidth - OVERLAP_THRESHOLD) {
      useMobileMenu.value = false
    }
  } else if (leftWidth + RIGHT_FULL_WIDTH >= containerWidth + OVERLAP_THRESHOLD) {
    // 未折叠：放不下时收进圆点菜单（滞回上界）
    useMobileMenu.value = true
  }
}

// 工具栏尺寸变化（窗口 resize 等）时由 ResizeObserver 触发重测。
// observe 的回调只负责「调用测量函数」，不再有 triggerUpdate 这层间接触发。
let toolbarResizeObserver = null
onMounted(() => {
  // 首次测量：挂载后 template ref 已就绪，直接测一次
  measureToolbarOverflow()
  const toolbar = topToolbarRef.value
  if (toolbar && typeof ResizeObserver !== 'undefined') {
    toolbarResizeObserver = new ResizeObserver(() => measureToolbarOverflow())
    toolbarResizeObserver.observe(toolbar)
  }
})

// v2 我的最爱 / 随机浏览：HeartOverlay 切换后乐观更新 currentImage.is_favorited
// 详情页浮层与 WaterfallGallery 共享同一份 image 数据源（来自 /gallery/load + include_favorite_status），
// 直接写入当前 currentImage，避免再发一次 /gallery/{id} 拉详情
//
// 两个触发源都走这里：详情页 HeartOverlay 的 @changed，以及**瀑布流卡片**红心的
// @favorite-toggled（WaterfallGallery 把卡片上的 changed 透传成 favorite-toggled）。
// 早期只接了详情页，导致卡片上收藏时这里完全不执行 —— 收藏自动下载被后端触发后
// 前端无感知，没有「下载中」，只等得到轮询对账后的「已下载」小绿点。
//
// payload.downloadStarted：开启收藏自动下载时后端顺带建了下载任务，立即标记「下载中」
// （后端触发、前端无感知，是「收藏自动下载打开时标识不变」的根因修复）
const onFavoriteChanged = (payload) => {
  if (!payload) return
  if (currentImage.value && currentImage.value.id === payload.imageId) {
    currentImage.value.is_favorited = payload.favorited
  }
  // 角标实时性：加/取消收藏后刷新「我的最爱」总数（否则磁贴数字停留在首屏值）
  fetchMyFavoritesCount().catch(() => {})
  if (payload.downloadStarted) {
    markQueued([payload.imageId])
    syncDownloadStates()
  }
}

// 多选相关
const selectedImages = ref([])

// 弹框状态
const showDownloadDialog = ref(false)
const showConfigDialog = ref(false)

// 夜间模式
const isDarkMode = ref(localStorage.getItem('dark_mode') === 'true')

const toggleDarkMode = () => {
  isDarkMode.value = !isDarkMode.value
  localStorage.setItem('dark_mode', isDarkMode.value ? 'true' : 'false')
  document.documentElement.classList.toggle('dark-mode', isDarkMode.value)
}

// 检测触摸设备 - 优先使用 CSS media query（更可靠，避免虚拟机误判）
const isTouchDevice = computed(() => {
  // 媒体查询能更准确反映设备能力
  const hasCoarsePointer = window.matchMedia('(pointer: coarse)').matches
  const hasNoHover = window.matchMedia('(hover: none)').matches
  return hasCoarsePointer && hasNoHover
})

// 监听模式变化，保存到 localStorage
watch(querySource, (val) => {
  localStorage.setItem('gallery_source', val)
})

// v2 我的最爱 / 随机浏览入口：FavoritePanel 点击虚拟磁贴 → router.push({query:{querySource:'my-favorites'|'random'}})
// → 这里把 route.query.querySource 同步进 Gallery 的 querySource ref，触发持久化 watch 与 loadImages。
// 仅在路由上出现 querySource 时才覆盖 localStorage 默认值（与 FavoritePanel 契约一致）；
// 用户手动切 source 按钮时不写入路由（避免污染浏览器历史）。
watch(() => route?.query?.querySource, (val) => {
  if (typeof val === 'string' && val && val !== querySource.value) {
    const guard = captureScrollGuard()
    querySource.value = val
    // 路由入口没有磁贴 provider 的 seed，随机视图这里新开一批
    randomSeed.value = val === 'random' ? createRandomSeed() : null
    // 虚拟磁贴跳转后必须重新触发 loadImages（onMounted 已跑过，仅靠 ref 变化不重 fetch）
    currentPage.value = 1
    images.value = []
    selectedImages.value = []
    // 切走 favorites 时清空 currentFavorite（防止 stale string id 进 favorites 端点 422）
    if (val !== 'favorites') {
      currentFavorite.value = null
    }
    loadImages()
    // 路由入口换了视图 → 回到顶部
    resetPageScrollToTop({ guard })
  }
})

watch(saveDataMode, (val) => {
  localStorage.setItem('gallery_saveData', val ? 'true' : 'false')
})

watch(safeMode, (val) => {
  localStorage.setItem('safe_mode', val ? 'true' : 'false')
})

// 收藏夹配置由 composable 全局共享：buttonMode 切到 'default' 时跳转到 favorites 视图
// （取代原 AdvancedQuery 的 @favorites-config-change 回调，触发源迁到 Config.vue）
watch(buttonMode, (newMode, oldMode) => {
  if (newMode === 'default' && oldMode !== 'default' && querySource.value !== 'favorites') {
    handleSourceChange('favorites')
  }
})

const reloadFolderList = ({ resetPreviews = false } = {}) => {
  if (querySource.value !== 'favorites' || favoritesView.value !== 'folders') return
  if (resetPreviews) resetFolderPreviews()
  folderPage.value = 1
  currentFolders.value = []
  folderHasMore.value = false
  // 磁贴尺寸/预览配置变了 → 列表整体重排，旧滚动位置失效，回到顶部
  resetPageScrollToTop({ guard: captureScrollGuard() })
  loadFolders(1)
}

// 预览顺序 / 是否含在线图 / 磁贴尺寸变化 → 已加载预览失效，重取第一页
watch(previewOrder, () => reloadFolderList({ resetPreviews: true }))
watch(includeOnline, () => reloadFolderList({ resetPreviews: true }))
watch(tileSize, () => reloadFolderList({ resetPreviews: true }))

// 分页大小 / 虚拟磁贴数量变化 → 第一页真实 folder 名额变化，重新切片（预览仍可复用）
watch(enabledVirtualCount, () => reloadFolderList())

// 图片预览


const handleSearch = async (searchData) => {
  // 定位保护标记：在触发这一刻捕获。若本次搜索期间用户自己滚动过，
  // 由此触发的回顶就作废（否则迟到的回顶会把用户拽回顶部）。
  const guard = captureScrollGuard()
  // 防御性解析 favorite_id：仅当是合法正整数才注入，避免后端 Pydantic int 校验失败（422）。
  // v2 路径里 searchData.favorite?.id 可能是 undefined（mode 路径）/ 整数 / 字符串占位符
  // （如虚拟磁贴点击经 handleSearch({favorite:{id:'random'}, ...}) 等场景）。
  const favoriteIdNum = Number(searchData.favorite?.id)
  const hasValidFavoriteId =
    Number.isInteger(favoriteIdNum) && favoriteIdNum > 0 && String(favoriteIdNum) === String(searchData.favorite.id)
  const injectedFavoriteId = hasValidFavoriteId ? favoriteIdNum : undefined

  // 模式降级：searchData.mode='favorites' 但未传有效 favorite_id（用户在收藏夹 tab
  // 没选具体 folder 就点了搜索）→ 后端 favorites 分支必然返回空。降级为 'local'
  // 至少用当前 tags/评分/排序拉本地 DB，避免误发 /gallery/load source='favorites' 无效请求。
  const requestedMode = searchData.mode
  const effectiveMode =
    requestedMode === 'favorites' && injectedFavoriteId === undefined ? 'local' : requestedMode

  let params
  if (effectiveMode) {
    // 模式分支：effectiveMode 是 AdvancedQuery 内部传入的 source 候选值
    // （'local' / 'yande' / 'favorites' / 'random' / 'recent-downloads'）
    // 同 loadImages 防护：'random' / 'recent-downloads' 映射到 'local'
    // （随机浏览走本地随机抽样由 random=true 触发；最近下载由 sort_by=downloaded_at 触发）
    params = {
      ...searchData.params,
      source: (effectiveMode === 'random' || effectiveMode === 'recent-downloads') ? 'local' : effectiveMode,
    }
    // source='favorites' 时注入 favorite_id（后端用其定位 folder → 取其 tags）
    if (effectiveMode === 'favorites' && injectedFavoriteId !== undefined) {
      params.favorite_id = injectedFavoriteId
    }
  } else {
    // 仅当 source 解析为 favorites 且 favorite_id 合法时才注入，避免切 querySource 时
    // 残留的 favorite/搜索组合把脏 favorite_id 写进 queryParams（后续 loadImages 会带出去 → 422）
    // 'random' / 'recent-downloads' 同 loadImages 映射到 'local'
    const resolvedSource = (querySource.value === 'random' || querySource.value === 'recent-downloads')
      ? 'local'
      : querySource.value
    const shouldInjectFavorite = resolvedSource === 'favorites' && injectedFavoriteId !== undefined
    params = { ...searchData, source: resolvedSource }
    if (shouldInjectFavorite) {
      params.favorite_id = injectedFavoriteId
    } else {
      // 非合法情况显式剔除，避免从上级 spread 透传脏 favorite_id
      delete params.favorite_id
    }
  }
  queryParams.value = params
  currentPage.value = 1
  images.value = []
  selectedImages.value = []
  currentFavorite.value = searchData.favorite || null
  // 新结果集 → 回到顶部。
  //
  // 必须在 await loadImages() **之前**复位：
  //   放在之后的话，本次搜索的网络延迟会让"回顶"迟到执行 ——
  //   用户可能已经滚动了、甚至已经退出并进入了另一个收藏夹，
  //   这时迟到的回顶会把当前视图从当前位置硬拽回顶部
  //   （现象："反复进出不同收藏夹，第二次进入某个收藏夹时向下滚动一点突然回顶"）。
  //
  // guard：复位意图在触发这一刻就已确定；期间用户自己滚过 → 这次复位作废。
  resetPageScrollToTop({ guard })
  await loadImages()
}

const loadFolders = async (page, options = {}) => {
  const { refresh = false } = options
  // 仅「首次/强制刷新」需要拉 GET /favorites；后续过滤、翻页都在内存完成
  const showLoading = page === 1 && (refresh || allFolders.value === null)
  if (showLoading) {
    folderLoading.value = true
  }
  try {
    if (refresh || allFolders.value === null) {
      if (refresh) resetFolderPreviews()
      const res = await getAllFolders()
      allFolders.value = Array.isArray(res?.data) ? res.data : []
    }

    const filtered = filterFoldersByKeyword(
      allFolders.value || [],
      folderKeyword.value
    )
    const { items, end } = sliceFoldersForPage(filtered, page)
    // 累计切片 → 整体替换（append 语义已由「累计到第 N 页」保证）
    currentFolders.value = items
    folderHasMore.value = end < filtered.length
    folderPage.value = page
    pruneVisibleFolders(items)
    // 预览由 FolderTile 进入视口时按需触发（handleFolderTileVisible）
  } catch (e) {
    ElMessage.error('加载收藏夹失败：' + (e?.message || '未知错误'))
    throw e  // 让 loadMoreFolders 能 catch 回退 folderPage
  } finally {
    if (showLoading) {
      folderLoading.value = false
    }
  }
}

// 与 image 模式 loadMore 对称：先自增 page，再调 loadFolders；
// loadFolders 在 isFirstPage=false 时不会 set folderLoading=true → 不会触发 skeleton 全刷
// 复用 image 模式共享的 isLoadingMore ref（两个 WaterfallGallery 实例 v-if/v-else 互斥渲染，无冲突）
const loadMoreFolders = async () => {
  if (isLoadingMore.value) return
  isLoadingMore.value = true
  folderPage.value++
  try {
    await loadFolders(folderPage.value)
  } catch {
    folderPage.value--
  }
  isLoadingMore.value = false
}

// AdvancedQuery 在 mode='favorites-folders' 输入框变化时 emit 'favorites-filter'
// 200ms debounce 后在客户端过滤已加载的全量列表，重置分页到第 1 页。
const handleFavoritesFilter = (value) => {
  const keyword = (value || '').trim()
  // 过滤是用户主动输入触发的 → 这一刻捕获保护标记
  const guard = captureScrollGuard()
  if (folderSearchDebounce) clearTimeout(folderSearchDebounce)
  folderSearchDebounce = setTimeout(() => {
    folderKeyword.value = keyword
    folderPage.value = 1
    currentFolders.value = []
    folderHasMore.value = false
    // 过滤后的列表整体换了内容 → 旧滚动位置失效，回到顶部
    // （否则浏览器会把 scrollTop 钳制到新列表的最大值，落在随机位置）
    resetPageScrollToTop({ guard })
    loadFolders(1)
  }, 200)
}

// AdvancedQuery 转发 FavoritePanel 虚拟磁贴点击 → 直接 handleSourceChange 强制刷新。
// 绕过 vue-router 对同 url push 不发 navigation 事件的限制（修复问题 5：弹窗内
// 「我的收藏」重复点击失效，必须先点别的虚拟磁贴切走再点回来才能 reload）。
const handleVirtualTileNavigate = (source) => {
  if (source === 'my-favorites' || source === 'random' || source === 'recent-downloads') {
    handleSourceChange(source)
  }
}

// BackButton 可见性：favorites folder-detail（真实收藏夹二级）+ 虚拟视图（我的最爱 / 随机浏览 / 最近下载）
// 虚拟视图的 chip 显示 🔒 锁定，返回只能通过 BackButton（与 favorites folder-detail 一致）
const isBackVisible = computed(() => {
  if (querySource.value === 'favorites' && favoritesView.value === 'folder-detail') return true
  if (
    querySource.value === 'my-favorites' ||
    querySource.value === 'random' ||
    querySource.value === 'recent-downloads'
  ) return true
  return false
})

// BackButton click 调度：根据当前视图分发
// - folder-detail → handleBackToFolders（保留 selectedFavorite 等状态精确清理）
// - 虚拟视图 → handleSourceChange('favorites')（统一走 favorites tab 入口）
const handleBackClick = () => {
  if (querySource.value === 'favorites' && favoritesView.value === 'folder-detail') {
    handleBackToFolders()
  } else {
    handleSourceChange('favorites')
  }
}

// toolbar "收藏夹" 按钮高亮条件：扩展到虚拟视图（my-favorites / random / recent-downloads 也属于收藏夹上下文）
// 修复问题 8：进入虚拟视图后 toolbar 收藏夹 tab 焦点消失
const isFavoritesActive = computed(() => {
  return (
    querySource.value === 'favorites' ||
    querySource.value === 'my-favorites' ||
    querySource.value === 'random' ||
    querySource.value === 'recent-downloads'
  )
})

const handleFolderClick = (folder) => {
  // 虚拟磁贴（我的最爱 / 随机浏览 / 最近下载）：直接 handleSourceChange 切换 querySource，
  // 让 loadImages 走对应端点（my-favorites → /my_favorites/images；
  //   random → /gallery/load?random=true；recent-downloads → /gallery/load?sort_by=downloaded_at），
  //   避免误入 favorites folder-detail 触发防御性拦截清空 images（修复问题 4）。
  //
  // 不 router.push：之前写 ?querySource=my-favorites 到 URL 后，用户切回 favorites
  // 再点我的收藏 → URL 仍带旧 querySource → vue-router 同 url 不发事件 → 失效。
  // 新设计只走 Gallery 内部 handleSourceChange，URL 保持干净（state 由 localStorage
  // 持久化 + URL 仅作为分享链接初始入口使用）。
  if (folder?.isVirtual) {
    if (folder.id === 'my-favorites') {
      handleSourceChange('my-favorites')
    } else if (folder.id === 'random') {
      // 复用磁贴预览的 seed：瀑布流前 N 张与预览缩略图同图同序
      handleSourceChange('random', folder.preview_seed)
    } else if (folder.id === 'recent-downloads') {
      handleSourceChange('recent-downloads')
    }
    return
  }
  // 真实收藏夹：进入 folder-detail 视图（原有逻辑）
  enterFavoriteFolderDetail(folder)
  // 复用 AdvancedQuery 的 selectFavorite 设置搜索栏状态
  queryRef.value?.selectFavorite(folder)
}

/**
 * 进入真实收藏夹二级页的视图切换。
 *
 * 两个入口共用，保证行为完全一致：
 *   1. 文件夹列表（WaterfallGallery）→ handleFolderClick
 *   2. favorite-dropdown（AdvancedQuery.selectFavorite）→ emit
 *      'favorite-enter-folder-detail' → handleEnterFavoriteFolderDetail
 *
 * 入口 2 此前缺失，导致从下拉选收藏夹时停在列表页、chip 带 X 可直接关、
 * BackButton 不出现——与入口 1 不一致（本次修复点）。
 */
const enterFavoriteFolderDetail = (folder) => {
  // 定位保护标记：进入二级页这一刻捕获。若用户随后自己滚动过，
  // 由这次进入触发的回顶就作废（避免把用户从新位置拽回顶部）。
  const guard = captureScrollGuard()
  // 只有从一级页进入才保存快照；从下拉面板进入通常也位于一级页。
  if (favoritesView.value === 'folders') {
    folderListSnapshot = {
      scrollTop: getPageScrollTop(),
      // 锚点：进入时该磁贴在视口中的偏移，返回时恢复到同一偏移（抗预览懒加载的高度漂移）
      anchor: captureScrollAnchor(folder),
      configSig: folderListConfigSignature(),
      page: folderPage.value,
      hasMore: folderHasMore.value,
    }
  }
  selectedFavoriteFolder.value = folder
  favoritesView.value = 'folder-detail'
  // 进入二级页 → 回到顶部。
  // 原来这里什么都不做，一级页的 scrollY 被二级页沿用（文档高度塌缩后还会被浏览器钳制），
  // 表现为"点开收藏夹后不在最顶端"。
  resetPageScrollToTop({ guard })
}

/**
 * favorite-dropdown 入口的处理：AdvancedQuery 仅在 mode='favorites-folders'
 * （收藏夹 tab 的一级页）时 emit，列表入口不会重复触发。
 * 虚拟磁贴走 handleVirtualTileClick → handleSourceChange，不经过本函数。
 */
const handleEnterFavoriteFolderDetail = (folder) => {
  if (!folder || folder.isVirtual) return
  enterFavoriteFolderDetail(folder)
}

// ---- 返回一级页时定位到「刚才进入的 folder」 ----
// 仅靠恢复 scrollTop 只对已渲染的磁贴有效；从收藏夹弹窗直接进入靠后的 folder 时，
// 一级页可能从未翻到它所在页 → 需要先补齐页再滚动过去。
const folderIndexInFilteredList = (folder) => {
  const filtered = filterFoldersByKeyword(allFolders.value || [], folderKeyword.value)
  return filtered.findIndex((f) => String(f.id) === String(folder?.id))
}

const pageOfFolderIndex = (index) => {
  const { firstPage, laterPage } = getFolderPageSizes(
    folderColumnCount.value,
    enabledVirtualCount.value
  )
  if (index < firstPage) return 1
  return 2 + Math.floor((index - firstPage) / laterPage)
}

// 客户端切片，补页不发列表请求；逐页追加保证 currentFolders 顺序完整
const ensureFolderPageLoaded = async (folder) => {
  const index = folderIndexInFilteredList(folder)
  if (index < 0) return false
  const targetPage = pageOfFolderIndex(index)
  try {
    while (folderPage.value < targetPage) {
      await loadFolders(folderPage.value + 1)
    }
  } catch {
    return false
  }
  return true
}

const pageRootRef = ref(null)

// 在一级页 DOM 中找到某个 folder 对应的磁贴元素
const findFolderTileEl = (folder) => {
  const root = pageRootRef.value
  if (!root) return null
  const id = String(folder?.id)
  return (
    Array.from(root.querySelectorAll('[data-folder-id]'))
      .find((el) => el.dataset.folderId === id) || null
  )
}

// ---- 锚点式位置记忆 ----
// 只记 scrollTop 像素值是不够的：收藏夹磁贴的预览图是懒加载的，
// 回来时整体高度可能变了 → 像素落点会漂。
// 改为记录「进入时该 folder 磁贴在视口中的偏移」，返回时把同一个磁贴恢复到同一偏移，
// 对高度变化免疫；磁贴找不到时回退到像素恢复。
const captureScrollAnchor = (folder) => {
  const tile = findFolderTileEl(folder)
  if (!tile) return null
  const rect = tile.getBoundingClientRect()
  // 没有布局信息（高度恒为 0）→ 锚点无意义，返回 null 走像素恢复
  if (!rect || !rect.height) return null
  return {
    id: String(folder?.id),
    offset: rect.top,
  }
}

const scrollToFolderTile = async (folder, guard = null) => {
  await nextTick()
  // 用户在补页/等待期间已经自己滚过 → 放弃定位，别把人拽回目标磁贴
  if (!isScrollGuardValid(guard)) return false
  const tile = findFolderTileEl(folder)
  if (!tile) return false
  // 定位磁贴前作废进行中的"回顶"意图，否则两者会互相拉扯
  cancelScrollIntent()
  if (typeof tile.scrollIntoView === 'function') {
    tile.scrollIntoView({ block: 'center', behavior: 'auto' })
  }
  return true
}

const locateFolderInList = async (folder, guard = null) => {
  if (!folder) return false
  const loaded = await ensureFolderPageLoaded(folder)
  if (!loaded) return false
  return scrollToFolderTile(folder, guard)
}

const handleBackToFolders = () => {
  // 定位保护标记：返回这一刻捕获。用户在补页/等待期间自己滚动过 → 放弃自动定位
  const guard = captureScrollGuard()
  const returnFolder = selectedFavoriteFolder.value
  selectedFavoriteFolder.value = null
  favoritesView.value = 'folders'
  // 不调 reset()（reset 会清 searchText/selectedTags/queryParams，进入 folder-list 不需要这些）
  // 改用更精细的清理：只重置 queryParams（不关闭高级面板），再用静默方法清 selectedFavorite
  // 这样 includeOnline 等全局偏好保留（composable 持久化），且不触发空搜索请求。
  //
  // 关键：不关闭 advanced-panel —— 关闭会触发 <el-collapse-transition> 的高度动画，
  // 面板下方整个列表在 ~300ms 内持续上移 = 用户看到的"文件夹有上下位移"，
  // 也会把刚恢复的滚动位置带偏。保持用户原本的面板开合状态则无动画，定位一次到位。
  queryRef.value?._resetAdvancedParamsNoClose?.()
  queryRef.value?._clearSelectedFavoriteNoSearch?.()
  images.value = []

  const snapshot = folderListSnapshot
  folderListSnapshot = null
  const canRestore =
    snapshot &&
    snapshot.configSig === folderListConfigSignature() &&
    allFolders.value !== null

  if (canRestore) {
    // 保留已加载页与预览，不重新请求
    folderPage.value = snapshot.page
    folderHasMore.value = snapshot.hasMore
    const folderRendered = currentFolders.value.some(
      (f) => String(f.id) === String(returnFolder?.id)
    )
    if (folderRendered) {
      // 目标磁贴已渲染：恢复进入前的位置。
      //   锚点优先（同一磁贴回到同一视口偏移，抗列表高度/列分布变化）
      //   锚点不可用时回退像素恢复
      // 定位在 nextTick 里一次性写入 → 浏览器首帧就是目标位置，不会有"先错位再纠正"。
      // 之后只在位置被外部改动（面板收起动画 / scroll anchoring）时按锚点补写。
      nextTick(() => {
        applyScrollPosition({
          anchor: snapshot.anchor,
          pixelTarget: snapshot.scrollTop,
          guard,
        })
      })
      return
    }
    // 一级页尚未翻到该 folder 所在页：补齐页并定位
    void locateFolderInList(returnFolder, guard)
    return
  }

  // 配置在二级页期间变化 / 没有快照 → 回退为重新加载第一页
  folderPage.value = 1
  currentFolders.value = []
  folderHasMore.value = false
  resetFolderPreviews()
  loadFolders(1)
    .then(() => locateFolderInList(returnFolder, guard))
    .catch(() => {})
}

// 收藏夹配置现由 useFavoritesConfig composable 全局共享，
// Config.vue（高级功能 tab）修改后 Gallery 自动响应
//
// seed：随机磁贴点击时传入 folder.preview_seed，让瀑布流复用预览的顺序；
// 其它入口进入 random 时生成新 seed。离开 random 清空，保证下次进入换一批。
const handleSourceChange = (newSource, seed) => {
  const prevSource = querySource.value
  // 定位保护标记：切换这一刻捕获。
  // 用户在列表加载/补页期间自己滚动过 → 本次回顶与"定位到刚进入的收藏夹"都作废，
  // 避免迟到的自动定位把用户从当前位置拽走。
  const guard = captureScrollGuard()
  // 切换视图 → 回到顶部。
  // 各视图共用同一个 window 滚动条，原来切换时完全不复位，
  // 结果从"本地"滚到中段再切"收藏夹"，新列表仍然停在旧位置。
  // （返回二级页的路径随后会由 locateFolderInList 定位到目标磁贴并作废这里的回顶意图。）
  resetPageScrollToTop({ guard })
  // 从二级页点顶部「收藏夹」tab 返回一级页时，记下刚才进入的 folder；列表加载后定位过去
  const returnFolder =
    newSource === 'favorites' &&
    prevSource === 'favorites' &&
    favoritesView.value === 'folder-detail'
      ? selectedFavoriteFolder.value
      : null
  randomSeed.value = newSource === 'random'
    ? (Number.isInteger(seed) ? seed : createRandomSeed())
    : null

  // favorites ↔ 非 favorites 切换时清理搜索栏 stale state
  if (prevSource !== newSource && (prevSource === 'favorites' || newSource === 'favorites')) {
    if (newSource === 'favorites' && prevSource !== 'favorites') {
      // 从 local/yande 切到 favorites：清空旧 source 的 searchText/selectedTags/selectedFavorite
      // 进入 favorites-folders 视图后 searchText 会被复用为 favorites-filter 输入，
      // 但旧的 selectedFavorite chip 不应保留（已脱离原 favorite 上下文）。
      queryRef.value?.resetAdvancedPanel()
      queryRef.value?._clearSelectedFavoriteNoSearch?.()
      queryParams.value = {}
    } else if (prevSource === 'favorites' && newSource !== 'favorites') {
      // 切走 favorites 时清空 queryRef 状态（避免 stale tags / favorite 残留）
      queryRef.value?.reset()
      queryRef.value?.resetAdvancedPanel()
      // Gallery 自己的 queryParams 也需要清空——folder-detail 期间
      // AdvancedQuery 通过 handleSearch 注入的 favorites tags / favorite_id 不能
      // 残留用于后续 local/yande 搜索（与 AdvancedQuery 内部 queryParams 是两份独立状态）
      queryParams.value = {}
    }
  }

  querySource.value = newSource
  favoritesView.value = null
  selectedFavoriteFolder.value = null
  currentFolders.value = []
  folderKeyword.value = ''
  if (folderSearchDebounce) {
    clearTimeout(folderSearchDebounce)
    folderSearchDebounce = null
  }
  selectedImages.value = []

  if (newSource !== 'favorites') {
    // 切走收藏夹：丢弃快照、全量列表与进行中的预览请求
    folderListSnapshot = null
    resetFolderPreviews()
    allFolders.value = null
  }

  if (newSource === 'favorites') {
    favoritesView.value = 'folders'
    folderPage.value = 1
    folderHasMore.value = false
    allFolders.value = null
    loadFolders(1, { refresh: true })
      .then(() => locateFolderInList(returnFolder, guard))
      .catch(() => {})
    return
  }

  if (Object.keys(queryParams.value).length > 0) {
    queryParams.value.source = newSource
    handleSearch(queryParams.value)
  } else {
    handleSearch({})
  }
}

const loadImages = async (page) => {
  const isFirstPage = page === 1 || currentPage.value === 1
  const targetPage = page !== undefined ? page : currentPage.value
  if (isFirstPage) {
    loading.value = true
  }
  try {
    // v2 我的最爱 / 随机浏览：
    //   - querySource === 'my-favorites'：走独立的 /my_favorites/images 端点
    //     （专门为收藏夹二级瀑布流服务，按收藏时间倒序分页 JOIN yande_data，
    //     响应 shape 与 /gallery/load 对齐，前端无需特殊解析）
    //   - 其它模式走 /gallery/load，按 querySource 注入 random / include_favorite_status
    if (querySource.value === 'my-favorites') {
      const pageSize = queryParams.value.page_size || 20
      const response = await myFavoritesApi.images(targetPage, pageSize)
      // 后端 total 已改为 JOIN yande_data 的可渲染数量，和列表同口径；
      // 顺手对齐磁贴角标，避免「外面 27、里面 11」。
      if (typeof response.total === 'number') {
        myFavoritesCount.value = response.total
      }
      const data = response.data
      const imageList = Array.isArray(data) ? data : []
      if (currentPage.value === 1) {
        images.value = imageList
      } else {
        images.value.push(...imageList)
      }
      hasMore.value = Boolean(response.has_more)
      loadError.value = false
      return true
    }

    // 防御性拦截：querySource='favorites' 但缺少 folder context（currentFavorite 无合法 id
    // 且 queryParams.favorite_id 也不存在）→ 跳过 /gallery/load，避免触发后端空查询。
    // 正常路径只在 selectFavorite(folder) → handleSearch 时注入 favorite_id；其它路径
    // 误发 source='favorites' 都会因后端 favorite_dao.get_by_id(None) 返回空 → 用户看到 0 图。
    if (
      querySource.value === 'favorites' &&
      !(currentFavorite.value && Number.isInteger(currentFavorite.value.id)) &&
      !Number.isInteger(queryParams.value.favorite_id)
    ) {
      images.value = []
      hasMore.value = false
      loadError.value = false
      return true
    }

    // v2 我的最爱 / 随机浏览 / 最近下载（其余模式）：根据当前 querySource 注入额外参数
    //   - random=true + random_seed: 仅在 querySource === 'random' 时追加；
    //     后端按 (id, seed) 稳定排序，磁贴预览用同一个 seed → 前 N 张一致，翻页不重复
    //   - sort_by=downloaded_at + sort_order=desc: 仅在 querySource === 'recent-downloads' 时追加
    //     （后端走 download_task JOIN 子查询按 MAX(completed_at) 倒序）
    //   - include_favorite_status=true: 仅在 showHeart && enableMyFavorites 时追加（双判断见 spec §6.6），
    //     后端仍会再判断一次 config.favorites.enable_my_favorites，关闭时强制不连表
    const extraParams = {}
    if (querySource.value === 'random') {
      extraParams.random = true
      // loadMore 复用同一 seed；只有重新进入随机视图才会生成新 seed
      extraParams.random_seed = ensureRandomSeed()
    }
    if (querySource.value === 'recent-downloads') {
      extraParams.sort_by = 'downloaded_at'
      extraParams.sort_order = 'desc'
    }
    if (enableMyFavorites.value) {
      extraParams.include_favorite_status = true
    }
    // 防御性清理：querySource 切到非 favorites 模式时（前次 favorites folder-detail 残留的
    // queryParams 含 favorite_id / source='favorites'），剔除 favorite_id 并把 source 对齐
    // 当前 querySource。避免 FavoritePanel 虚拟磁贴点击 → router.push({query:{querySource:'random'|'my-favorites'}})
    // 触发 loadImages 时把字符串 favorite_id / 旧 source 发给后端导致 422。
    //
    // querySource='random' / 'recent-downloads' 不直接映射到后端 source（同名字符串）
    // （后端只识别 local/yande/favorites，未知 source 会落到 query_yande_api 在线分支）。
    //   random          → source='local' + random=true → query_local_database(..., random=True) → ORDER BY RANDOM()
    //   recent-downloads → source='local' + sort_by=downloaded_at → download_task JOIN 子查询排序
    const safeBase = { ...queryParams.value }
    if (querySource.value !== 'favorites') {
      delete safeBase.favorite_id
      safeBase.source = (querySource.value === 'random' || querySource.value === 'recent-downloads')
        ? 'local'
        : querySource.value
    }
    const response = await api.post('/gallery/load', {
      ...safeBase,
      ...extraParams,
      page: targetPage
    })
    // 最近下载的 total 与角标同口径（JOIN yande_data + down_flag=1）；
    // 点进去时顺手对齐，避免角标停留在旧值。
    if (
      querySource.value === 'recent-downloads' &&
      typeof response.total === 'number'
    ) {
      recentDownloadsCount.value = response.total
    }
    const data = response.data
    // 重构后 data 直接是图片数组
    const imageList = Array.isArray(data) ? data : []
    if (currentPage.value === 1) {
      images.value = imageList
      const folder = currentFavorite.value
      if (folder && Number.isInteger(folder.id)) {
        if (querySource.value === 'favorites') {
          // 收藏夹二级页：把 local_count 直接对齐成 /gallery/load 返回的 total。
          //
          // 依据：api/v1/gallery.py 的 favorites 分支是「先取 folder.tags → 查本地
          // (downloaded_only=True)」，所以 response.total 恰好等于「匹配该收藏夹标签的
          // 已下载图片数」= local_count 的定义。一条 UPDATE by PK 搞定（O(1)），
          // 不需要 /favorites/{id}/refresh 那种 tags LIKE + COUNT 全表扫描。
          //
          // 收藏夹视图只展示本地数量，不再顺带刷新 online_count（那是在线模式的职责）。
          folder.local_count = response.total
          setLocalCount(folder.id, response.total).catch(() => {})
        } else if (querySource.value === 'yande') {
          // 在线模式：下拉面板展示的是 online_count。选中收藏夹做在线搜索时刷新它，
          // 后端 refresh-online 带 600s TTL（重复调用直接返回缓存，不打 yande.re）。
          // 本地模式不刷新 online_count（面板显示 local_count，由列表加载时重算）。
          refreshOnlineCount(folder.id).catch(() => {})
        }
      }
    } else {
      images.value.push(...imageList)
    }
    hasMore.value = response.has_more
    loadError.value = false
    return true
  } catch (error) {
    if (isFirstPage) {
      // 根据错误码显示不同提示
      const errorCode = error.code || ''
      if (errorCode === '0101') {
        ElMessage.error('网络错误：请检查网络连接')
      } else if (errorCode === '0102') {
        ElMessage.error('代理错误：请检查代理设置')
      } else if (errorCode === '0103') {
        ElMessage.error('请求超时：请稍后重试')
      } else if (error.detail) {
        ElMessage.error(error.detail)
      } else {
        ElMessage.error(error.message || '加载图片失败')
      }
      loadError.value = true
    }
    // 非首页失败不设置 loadError，保持显示"加载更多"
    return false
  } finally {
    if (isFirstPage) {
      loading.value = false
    }
  }
}

const loadMore = async () => {
  if (isLoadingMore.value) return
  isLoadingMore.value = true
  currentPage.value++
  // loadImages 内部消化所有错误（不 rethrow），用返回值判断成败来回退页码，
  // 否则失败的页会被永久跳过（下次 loadMore 直接请求 N+1）。
  const ok = await loadImages()
  if (!ok) {
    currentPage.value--
  }
  isLoadingMore.value = false
}

const handleLoadError = async () => {
  // 重新加载当前页
  loadError.value = false
  isLoadingMore.value = true
  await loadImages()
  isLoadingMore.value = false
}

// 打开大图预览：只置两个 prop（currentImage + visible）传给 ImagePreviewOverlay。
// 拆分后：尺寸计算 / 详情面板重置 / tag 类型加载 / chrome tone 重置均由子组件
// watch(visible / currentImage) 自消化，不再在父子间往返。
const handleImageClick = (image) => {
  currentImage.value = image
  previewVisible.value = true
}

const handleImageSelect = (image, selected) => {
  if (selected) {
    if (!selectedImages.value.find(img => img.id === image.id)) {
      selectedImages.value.push(image)
    }
  } else {
    selectedImages.value = selectedImages.value.filter(img => img.id !== image.id)
  }
}

// 「全选」按钮（el-button @click 传入的是 MouseEvent，无取消全选语义；
// 取消选择走逐项点击或清空按钮）
const handleSelectAll = () => {
  selectedImages.value = [...images.value]
}

const handleMultiSelectStart = () => {
  // 长按开始多选时的回调
}

const batchDownload = async () => {
  if (selectedImages.value.length === 0) {
    ElMessage.warning('请先选择要下载的图片')
    return
  }

  downloading.value = true

  try {
    const tasks = selectedImages.value.map(image => ({
      image_id: image.id
    }))

    const response = await api.post('/download/task/batch', tasks)
    const { data } = response

    // 乐观标记：任务已入队，UI 立刻转「下载中」（原先批量下载完全不改标识）
    markQueued(tasks.map(t => t.image_id))
    syncDownloadStates()

    ElMessage.success(`成功创建 ${data.task_ids?.length || tasks.length} 个下载任务`)
    selectedImages.value = []
  } catch (error) {
    ElMessage.error('批量创建下载任务失败')
  } finally {
    downloading.value = false
  }
}

// 下载完成 → 当前收藏夹角标增量 +N（O(1)，不触发 /favorites/{id}/refresh 的 COUNT 扫描）
//
// 为什么不用 updateLocalCount：那个封装打的是 POST /favorites/{id}/refresh，
// 后端会跑一遍 `tags LIKE ... AND down_flag=1` 的 COUNT（随已下载库线性放大，
// 且路由未走 to_thread 会阻塞事件循环）。这里改走后端已有的
// POST /favorites/{id}/local-count（一条 UPDATE by PK）。
//
// 正确性边界（刻意接受的弱一致）：
//   - 只对「当前收藏夹页里已经加载出来的图」计数，避免给无关收藏夹虚增；
//   - 用户返回收藏夹列表时 handleBackToFolders → loadFolders(1) 会全量重算，
//     任何期间的漂移（漏加/多加）都会在那一步被纠正回真实值。
// 下载完成 → 防抖刷新「最近下载」角标。
// 批量下载会逐张完成，若每张都打一次 /recent_downloads/count 会造成堆积；
// 统一延后 1.2s，只取最终状态（角标与列表同口径，查询本身很轻）。
let recentDownloadsCountTimer = null
const scheduleRecentDownloadsCountRefresh = () => {
  if (recentDownloadsCountTimer) clearTimeout(recentDownloadsCountTimer)
  recentDownloadsCountTimer = setTimeout(() => {
    recentDownloadsCountTimer = null
    fetchRecentDownloadsCount().catch(() => {})
  }, 1200)
}

const handleImagesDownloaded = (ids) => {
  // 无论当前是否在收藏夹视图，下载完成都可能改变「最近下载」角标
  scheduleRecentDownloadsCountRefresh()
  if (!Array.isArray(ids) || ids.length === 0) return
  const folder = currentFavorite.value
  const folderId = Number(folder?.id)
  if (querySource.value !== 'favorites' || !Number.isInteger(folderId)) return

  const visible = new Set(images.value.map((img) => img.id))
  const newly = ids.filter((id) => visible.has(id))
  if (newly.length === 0) return

  folder.local_count = (folder.local_count || 0) + newly.length
  setLocalCount(folderId, folder.local_count).catch(() => {
    // 失败不打扰用户：下次进入收藏夹列表会全量重算
  })
}

// 页面加载时自动查询本地
onMounted(async () => {
  // 行为变更：mount 阶段不再根据 buttonMode 强制覆盖 querySource
  //   之前 buttonMode='default' 会强制 querySource = 'favorites'，无视 gallery_source 持久化值
  //   现统一保持 gallery_source 持久化值（默认 'local'）
  // buttonMode='default' 仍保留运行时切换语义：用户在 Config.vue 改 buttonMode 到 'default' 时
  //   由 Gallery.vue:686-690 的 watch(buttonMode) 触发跳 favorites
  //
  // 修复「刷新页面 vs 点击左上角 tab 收藏夹参数不一致」：
  //   enableMyFavorites 只持久化在后端（GET /config/favorites），localStorage 不含该开关。
  //   之前 mount 立即 handleSearch({})，此时配置尚未返回 → 首屏 /gallery/load 不带
  //   include_favorite_status；用户稍后点击「本地」tab 时配置已就绪 → 同一请求却带
  //   include_favorite_status=true。两条路径参数不一致（刷新后首屏红心状态缺失）。
  //   现等待配置落定再做首屏加载，保证两条路径携带一致的收藏夹参数。
  const startedInFavorites = querySource.value === 'favorites'
  if (startedInFavorites) {
    folderLoading.value = true
  } else {
    loading.value = true
  }
  await whenFavoritesConfigReady()
  if (startedInFavorites) {
    favoritesView.value = 'folders'
    loadFolders(1, { refresh: true })
  } else if (querySource.value === 'favorites') {
    // 等待配置期间 watch(buttonMode='default') 已切到 favorites 并触发过 loadFolders，
    // 不再重复加载；回滚预置的 loading（favorites 视图用的是 folderLoading）
    loading.value = false
  } else {
    handleSearch({})
  }
  // 记录用户主动滚动：自动定位过程中用户一旦自己滚动就停止干预
  window.addEventListener('scroll', handleWindowScroll, { passive: true })
  // 注：预览浮层的 resize（尺寸重算）与 keydown（左右切图）监听已由
  // ImagePreviewOverlay 自行挂载/卸载，这里不再重复注册
  // 启动下载状态轮询（单例，引用计数）：既对账本前端下的任务，
  // 也发现「收藏自动下载」这类后端触发的任务
  startDownloadSync()
  unsubscribeDownloadCompleted = onDownloadCompleted(handleImagesDownloaded)
})

onUnmounted(() => {
  window.removeEventListener('scroll', handleWindowScroll)
  // 作废进行中的自动定位，避免卸载后仍在写滚动位置
  cancelScrollIntent()
  if (toolbarResizeObserver) {
    toolbarResizeObserver.disconnect()
    toolbarResizeObserver = null
  }
  stopDownloadSync()
  unsubscribeDownloadCompleted?.()
  unsubscribeDownloadCompleted = null
  if (recentDownloadsCountTimer) {
    clearTimeout(recentDownloadsCountTimer)
    recentDownloadsCountTimer = null
  }
})
</script>

<style scoped>
.gallery-page {
  min-height: 100vh;
  width: 100vw;
  display: flex;
  flex-direction: column;
  background: var(--bg-primary);
}

.top-toolbar {
  position: sticky;
  top: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 20px;
  background: rgba(var(--bg-secondary-rgb, 255, 255, 255), 0.75);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  border-bottom: 1px solid rgba(255, 255, 255, 0.15);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
  z-index: 100;
}

/* 深色模式 */
html.dark-mode .top-toolbar {
  background: rgba(var(--bg-secondary-rgb, 45, 45, 45), 0.75);
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
}

.toolbar-left {
  display: flex;
  align-items: center;
  gap: 12px;
  flex: 1;
}

.toolbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.toolbar-right :deep(.el-button) {
  background: var(--bg-tertiary);
  border-color: var(--border-color);
  color: var(--text-primary);
}

.toolbar-right :deep(.el-button:hover) {
  background: var(--bg-primary);
  border-color: #409EFF;
  color: #409EFF;
}

/* 移动端圆点菜单 */
.mobile-menu-btn {
  font-size: 18px;
  font-weight: bold;
}

.menu-dots {
  display: inline-block;
  transform: rotate(90deg);
  letter-spacing: 2px;
}

.mobile-expand-menu {
  position: absolute;
  top: 100%;
  right: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  background: var(--bg-secondary);
  border-radius: 12px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.15);
  z-index: 101;
}

/* :deep 必需：DownloadIndicator 内部的 el-button 属于子组件作用域，
   普通的 scoped 选择器匹配不到，暗色模式下会退回 EP 默认白底 */
.mobile-expand-menu :deep(.el-button) {
  background: var(--bg-tertiary);
  border-color: var(--border-color);
}

.menu-expand-enter-active,
.menu-expand-leave-active {
  transition: all 0.2s ease;
}

.menu-expand-enter-from,
.menu-expand-leave-to {
  opacity: 0;
  transform: translateY(-10px);
}

.mode-buttons {
  flex-shrink: 0;
}

.mode-buttons :deep(.el-button) {
  background: var(--bg-tertiary);
  border-color: var(--border-color);
  color: var(--text-secondary);
}

.safe-mode-btn {
  margin-left: 0 !important;
}

/* hover 态只作用于未选中的按钮：
   否则 `:hover`（特异性 0,4,0）会盖过 `.el-button--primary` 的 `color: white`（0,3,0）
   → 鼠标悬停在「已选中」的标签上时变成蓝底蓝字，文字完全看不见。 */
.mode-buttons :deep(.el-button:hover:not(.el-button--primary)) {
  color: #409EFF;
  border-color: #409EFF;
}

.mode-buttons :deep(.el-button--primary),
.mode-buttons :deep(.el-button--primary:hover) {
  background: #409EFF;
  border-color: #409EFF;
  color: white;
}

/* 深色模式下选中按钮 */
html.dark-mode .mode-buttons :deep(.el-button--primary) {
  background: #1a4fc4;
  border-color: #1a4fc4;
  color: white;
}

/* 深色模式下省流按钮 */
html.dark-mode .toolbar-left :deep(.el-button--warning),
html.dark-mode .toolbar-left :deep(.el-button[type="warning"]) {
  background: #993300 !important;
  border-color: #993300 !important;
  color: white !important;
}

html.dark-mode .toolbar-left :deep(.el-button--warning:hover),
html.dark-mode .toolbar-left :deep(.el-button[type="warning"]:hover) {
  background: #AA4400 !important;
  border-color: #AA4400 !important;
  color: white !important;
}

/* 深色模式下省流按钮未选中状态 */
html.dark-mode .toolbar-left :deep(.el-button.is-circle) {
  background: var(--bg-tertiary);
  border-color: var(--border-color);
  color: var(--text-primary);
}

html.dark-mode .toolbar-left :deep(.el-button.is-circle:hover) {
  background: var(--bg-primary);
  border-color: #E6A23C;
  color: #E6A23C;
}

/* 深色模式下安全模式按钮 */
html.dark-mode .toolbar-left :deep(.el-button--danger),
html.dark-mode .toolbar-left :deep(.el-button[type="danger"]) {
  background: #A02020 !important;
  border-color: #A02020 !important;
  color: white !important;
}

html.dark-mode .toolbar-left :deep(.el-button--danger:hover),
html.dark-mode .toolbar-left :deep(.el-button[type="danger"]:hover) {
  background: #B03030 !important;
  border-color: #B03030 !important;
  color: white !important;
}

.gallery-content {
  flex: 1;
  padding: 15px 20px 80px;
  overflow-y: auto;
}

/* 左下角多选操作按钮 */
.multi-select-actions {
  position: fixed;
  left: 20px;
  bottom: 80px;
  display: flex;
  flex-direction: row;
  align-items: flex-end;
  gap: 12px;
  z-index: 1000;
}

.action-column {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.download-btn-large {
  width: 52px;
  height: 52px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.2);
}

.action-buttons-vertical {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.action-btn {
  width: 44px;
  height: 44px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
}

.selection-count {
  background: var(--el-color-primary);
  color: white;
  padding: 4px 12px;
  border-radius: 12px;
  font-size: 12px;
  font-weight: bold;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
}

html.dark-mode .action-btn,
html.dark-mode .download-btn-large {
  background: var(--bg-secondary);
  border-color: var(--border-color);
  color: var(--text-primary);
}

html.dark-mode .action-btn:hover {
  background: var(--bg-tertiary);
  border-color: var(--el-color-primary);
  color: var(--el-color-primary);
}

html.dark-mode .selection-count {
  background: var(--el-color-primary);
}

/* 中心对话框样式 */
.center-dialog {
  border-radius: 12px;
}

.center-dialog :deep(.el-dialog) {
  border-radius: 12px;
  overflow: hidden;
  background: var(--bg-secondary);
}

.center-dialog :deep(.el-dialog__header) {
  padding: 15px 20px;
  border-bottom: 1px solid var(--border-color);
  background: var(--bg-secondary);
}

.center-dialog :deep(.el-dialog__body) {
  padding: 0;
  max-height: 70vh;
  overflow-y: auto;
  background: var(--bg-secondary);
}

.center-dialog :deep(.el-dialog__footer) {
  padding: 15px 20px;
  border-top: 1px solid var(--border-color);
  background: var(--bg-secondary);
}

</style>
