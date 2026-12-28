<template>
  <div class="advanced-query-container">
    <!-- 收缩状态：右下角圆形按钮 -->
    <div v-if="collapsed" class="collapsed-button" @click="expand">
      <el-icon :size="20"><Search /></el-icon>
    </div>

    <!-- 展开状态 -->
    <div v-else class="search-panel" :class="{ 'panel-expanded': showAdvanced }" ref="searchPanelRef">
      <!-- 一级搜索栏 -->
      <div class="search-bar">
        <!-- 搜索输入框 + chips（虚拟 favorite / 收藏夹 / 标签）：
             自包含 UI 块，已提取为 SearchInputBar 子组件；
             searchText / selectedTags / selectedFavorite 状态与输入动作仍在本组件 -->
        <SearchInputBar
          v-model:search-text="searchText"
          :selected-tags="selectedTags"
          :selected-favorite="selectedFavorite"
          :virtual-favorite="virtualFavorite"
          :lock-favorite-chip="lockFavoriteChip"
          :placeholder="searchPlaceholder"
          @tag-input="handleTagInput"
          @remove-tag="removeInputTag"
          @clear-favorite="clearSelectedFavorite"
          @input-change="handleSearchInputChange"
        />
        <div class="search-actions">
          <el-button circle size="small" title="收藏夹" @click="toggleFavoritePanel">
            <el-icon><Folder /></el-icon>
          </el-button>
          <!-- 高级面板触发器：mode=favorites-folders 时隐藏（保持 Setting 按钮不渲染） -->
          <el-button v-if="mode !== 'favorites-folders'" circle size="small" title="Setting" @click="toggleAdvanced">
            <el-icon><Setting /></el-icon>
          </el-button>
          <el-button circle size="small" title="Collapse" @click="collapse">
            <el-icon><Minus /></el-icon>
          </el-button>
        </div>

        <!-- 收藏夹/Tags 面板 -->
        <transition name="el-fade-in-linear">
          <!-- 下拉外壳（容器 + 底部 header）已提取为 FavoriteDropdownShell；
               FavoritePanel / TagBrowsePanel 经 slot 留在本组件（ref/事件绑定不变） -->
          <FavoriteDropdownShell
            v-if="showFavoritePanel"
            :width="favoriteDropdownWidth"
            :active-tab="activePanelTab"
            :is-inline-form="isFavoriteInlineForm"
            @set-tab="handleSetPanelTab"
            @subscribe="subscribeCurrentSearch"
          >
            <!-- 收藏夹内容 -->
            <div v-if="activePanelTab === 'favorites'" class="panel-content">
              <FavoritePanel
                ref="favoritePanelRef"
                :folders="favoriteFolders"
                :color-options="colorOptions"
                :source-mode="sourceMode"
                @select="selectFavorite"
                @longPress="handleLongPress"
                @create="handleCreateFolder"
                @update="handleUpdateFolder"
                @delete="handleDeleteFolder"
                @reset-sync="handleResetFolderSync"
                @update-cursor="handleUpdateFolderCursor"
                @triggered="handleFolderTriggered"
                @mode-change="handleFavoriteModeChange"
                @virtual-tile-click="handleVirtualTileClick"
                @virtual-tile-navigate="handleVirtualTileNavigate"
              />
            </div>

            <!-- 标签浏览内容 - 倒装顺序 -->
            <div v-if="activePanelTab === 'tags'" class="panel-content">
              <!-- tag-list + 类型 tabs + 关键字搜索：已提取为 TagBrowsePanel 子组件；
                   数据加载（loadTags / 本地统计重算）仍在本组件 -->
              <TagBrowsePanel
                :tag-list="tagList"
                :selected-tags="selectedTags"
                :selected-tag-type="selectedTagType"
                v-model:tag-search-keyword="tagSearchKeyword"
                :source-mode="sourceMode"
                :favorite-folders="favoriteFolders"
                @select-tag="selectTag"
                @favorite-tag="favoriteTag"
                @select-tag-type="selectTagType"
                @tag-search="handleTagSearch"
              />
            </div>
          </FavoriteDropdownShell>
        </transition>
      </div>

      <!-- 高级筛选面板：各行（评分/范围/排序/日期/格式等）已提取为
           AdvancedFilterPanel 子组件；queryParams / showAdvanced / resetParams /
           applyAndSearch 等状态与动作仍在本组件 -->
      <AdvancedFilterPanel
        :show-advanced="showAdvanced"
        :mode="mode"
        :source-mode="sourceMode"
        :query-params="queryParams"
        :include-online="includeOnline"
        @reset="resetParams"
        @apply="applyAndSearch"
        @include-online-change="handleIncludeOnlineChange"
      />
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onUnmounted, watch } from 'vue'
import { Search, Setting, Minus, Folder } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getAllFolders, createFolder, updateFolder, deleteFolder, resetFolderSync, getFolderScheduleStatus } from '@/api/favorites'
import { tagCacheApi } from '@/api/tagCache'
import { useFavoritesConfig } from '@/composables/useFavoritesConfig'
import FavoritePanel from './FavoritePanel.vue'
// AdvancedQuery 自包含 UI 块拆分出的子组件（纯展示；状态/动作仍由本组件持有）
import SearchInputBar from './advanced-query/SearchInputBar.vue'
import TagBrowsePanel from './advanced-query/TagBrowsePanel.vue'
import AdvancedFilterPanel from './advanced-query/AdvancedFilterPanel.vue'
import FavoriteDropdownShell from './advanced-query/FavoriteDropdownShell.vue'

const props = defineProps({
  sourceMode: {
    type: String,
    default: 'local'
  },
  // 三态模式：
  //   'gallery'                  → 原行为（保留 advanced-panel trigger）
  //   'favorites-folders'        → 隐藏 advanced-panel trigger；一级搜索 emit 'favorites-filter'
  //   'favorites-folder-detail'  → 保留 advanced-panel + 顶部"在线内容"开关；folder chip 锁定
  mode: {
    type: String,
    default: 'gallery',
    validator: (v) => ['gallery', 'favorites-folders', 'favorites-folder-detail'].includes(v),
  },
  // folder chip 是否锁定（二级页面入口时为 true，替换 X 关闭按钮为 🔒）
  lockFavoriteChip: {
    type: Boolean,
    default: false,
  },
  // 虚拟 favorite chip（我的最爱 / 随机浏览）—— 由 Gallery.vue 根据 querySource 派生：
  //   - null                          → 不显示 chip（普通 gallery / favorites-folders 视图）
  //   - { id: 'my-favorites', name }  → 显示 "★ 我的最爱" chip，X 触发 'virtual-favorite-remove'
  //   - { id: 'random', name }        → 显示 "★ 随机浏览" chip，X 触发 'virtual-favorite-remove'
  // 与 selectedFavorite 互斥：querySource='my-favorites'|'random' 时 selectedFavorite 必为 null
  // （handleSourceChange 在 favorites → 虚拟视图路径已 _clearSelectedFavoriteNoSearch）
  virtualFavorite: {
    type: Object,
    default: null,
    validator: (v) => v === null || (typeof v === 'object' && typeof v.id === 'string' && typeof v.name === 'string'),
  },
})

const emit = defineEmits(['search', 'favorites-filter', 'favorite-enter-folder-detail'])

// 收藏夹相关
const showFavoritePanel = ref(false)
const favoriteFolders = ref([])
const favoritePanelRef = ref(null)
const searchPanelRef = ref(null)
const panelWidthTrigger = ref(0)
// 收藏夹子组件当前模式 ('list' | 'create' | 'edit'), inline-form 时隐藏 panel-header
const favoritePanelMode = ref('list')
const isFavoriteInlineForm = computed(() => favoritePanelMode.value !== 'list')

// 动态宽度：当 search-panel 变窄时，favorite-dropdown 也同步缩小
const favoriteDropdownWidth = computed(() => {
  const panel = searchPanelRef.value
  if (!panel) return 360

  // 引用 trigger 强制依赖响应式变化
  void panelWidthTrigger.value

  const panelWidth = panel.offsetWidth
  const minWidth = 280
  const maxWidth = 360

  return Math.min(maxWidth, Math.max(minWidth, panelWidth))
})

// 监听 panel 宽度变化
onMounted(() => {
  const panel = searchPanelRef.value
  if (panel) {
    const resizeObserver = new ResizeObserver(() => {
      panelWidthTrigger.value++
    })
    resizeObserver.observe(panel)
  }
})

// 标签浏览相关
const activePanelTab = ref('favorites')
const tagSearchKeyword = ref('')
const selectedTagType = ref(0)
const tagList = ref([])

// 全量本地统计是「数万行扫描 + 聚合」，后端要求下载队列空闲 ≥5 分钟才执行。
// 前端只负责发起与重试，不能阻塞标签列表渲染：
//   1. 先 loadTags() 用现有数据渲染
//   2. 后台请求重算；calculated=true → 再刷一次列表
//   3. skipped=download_busy → 按后端返回的剩余空闲时间安排重试（有上限）
//   4. skipped=up_to_date → 后端只做两次轻量查询就返回，无需前端记状态
const TAG_STATS_RETRY_LIMIT = 3
const tagStatsRefreshing = ref(false)
let tagStatsRetryTimer = null
let tagStatsRetryCount = 0

const clearTagStatsRetry = () => {
  if (tagStatsRetryTimer) {
    clearTimeout(tagStatsRetryTimer)
    tagStatsRetryTimer = null
  }
}

const scheduleTagStatsRetry = (data) => {
  if (tagStatsRetryCount >= TAG_STATS_RETRY_LIMIT) return
  const minIdle = Number(data?.min_idle_seconds ?? 300)
  const idle = Number(data?.idle_seconds ?? 0)
  // 等到队列达到空闲门槛再试；下限 15s 避免立即打转，上限 5 分钟
  const waitMs = Math.max(15_000, Math.min(300_000, (minIdle - idle) * 1000))
  clearTagStatsRetry()
  tagStatsRetryTimer = setTimeout(() => {
    tagStatsRetryTimer = null
    if (activePanelTab.value !== 'tags') return
    tagStatsRetryCount += 1
    refreshLocalStats()
  }, waitMs)
}

const refreshLocalStats = async () => {
  if (tagStatsRefreshing.value) return
  tagStatsRefreshing.value = true
  try {
    const res = await tagCacheApi.calculateLocalStats()
    const data = res?.data || {}
    if (data.calculated) {
      tagStatsRetryCount = 0
      await loadTags()
    } else if (data.skipped === 'download_busy') {
      scheduleTagStatsRetry(data)
    }
    // skipped=up_to_date：后端已确认无新下载，无需刷新列表
  } catch (error) {
    console.error('计算本地统计失败:', error)
  } finally {
    tagStatsRefreshing.value = false
  }
}

const switchToTagsTab = async () => {
  activePanelTab.value = 'tags'
  await loadFavoriteFolders()
  // 先渲染现有统计，重算/检查在后台进行。
  // 每次进入都检查一次：up_to_date 时后端只做两次轻量查询，开销可忽略。
  loadTags()
  if (!tagStatsRefreshing.value) {
    tagStatsRetryCount = 0
    refreshLocalStats()
  }
}

// 下拉面板底部分段切换（FavoriteDropdownShell @set-tab）：
// favorites 直接切；tags 走 switchToTagsTab（含收藏夹/标签数据加载与统计重算）
const handleSetPanelTab = (tab) => {
  if (tab === 'tags') {
    switchToTagsTab()
  } else {
    activePanelTab.value = 'favorites'
  }
}

const selectTagType = (type) => {
  selectedTagType.value = type
  loadTags()
}

const handleTagSearch = () => {
  loadTags()
}

const loadTags = async () => {
  try {
    const params = {
      limit: 100,
    }
    // -1 表示全部类型，不传 type 参数
    if (selectedTagType.value !== -1) {
      params.type = selectedTagType.value
    }
    if (tagSearchKeyword.value) {
      params.search = tagSearchKeyword.value
    }
    if (props.sourceMode === 'local') {
      params.has_local_only = true
    }
    const res = await tagCacheApi.getTagsWithStats(params)
    tagList.value = res.data?.tags || []
  } catch (error) {
    console.error('加载标签失败:', error)
    tagList.value = []
  }
}

// 点击标签列表项时切换选中状态
const selectTag = (tag) => {
  // 如果已有相同标签则移除，否则添加
  const index = selectedTags.value.indexOf(tag.name)
  if (index >= 0) {
    selectedTags.value.splice(index, 1)
  } else {
    selectedTags.value.push(tag.name)
  }
  // searchText 由用户输入，不同步
  // 触发搜索
  handleSearch()
}

// 移除输入框中的标签
const removeInputTag = (tag) => {
  const index = selectedTags.value.indexOf(tag)
  if (index >= 0) {
    selectedTags.value.splice(index, 1)
    handleSearch()
  }
}

// 处理标签输入（回车时将输入内容转为标签）
const handleTagInput = () => {
  const text = searchText.value.trim()
  if (text && !selectedTags.value.includes(text)) {
    selectedTags.value.push(text)
    searchText.value = ''  // 清空输入框准备下一个标签
    handleSearch()
  }
}

const favoriteTag = async (tag) => {
  const existingFolder = favoriteFolders.value.find(folder =>
    folder.tags === tag.name || folder.tags === `#${tag.name}`
  )

  if (existingFolder) {
    try {
      await deleteFolder(existingFolder.id)
      ElMessage.success('已取消收藏')
      loadFavoriteFolders()
    } catch (error) {
      ElMessage.error('取消收藏失败')
    }
    return
  }

  try {
    await createFolder({
      name: `#${tag.name}`,
      tags: tag.name,
      color: '#E6A23C',
      icon: 'star',
      sort_order: favoriteFolders.value.length,
    })
    ElMessage.success('已收藏标签')
    loadFavoriteFolders()
  } catch (error) {
    ElMessage.error('收藏失败')
  }
}

const loadFavoriteFolders = async () => {
  try {
    const res = await getAllFolders()
    favoriteFolders.value = res.data || []
  } catch (error) {
    console.error('加载收藏夹失败:', error)
  }
}

const toggleFavoritePanel = () => {
  showFavoritePanel.value = !showFavoritePanel.value
  if (showFavoritePanel.value) {
    loadFavoriteFolders()
    document.addEventListener('click', handleClickOutside)
  } else {
    document.removeEventListener('click', handleClickOutside)
  }
}

const handleLongPress = (folder) => {
  favoritePanelRef.value?.openEdit(folder)
}

// FavoritePanel 虚拟磁贴（我的最爱 / 随机浏览）点击：FavoritePanel 自行 router.push 切换
// querySource，但弹窗仍遮罩在 Gallery 之上，用户看不到主界面瀑布流变化。
// 这里关闭弹窗让用户感知跳转已完成（路由变化在 router.push 处已触发）。
const handleVirtualTileClick = (_tile) => {
  showFavoritePanel.value = false
  // 关闭弹窗时同步移除外部 click 监听器（toggleFavoritePanel 才会 add；
  // 这里直接移除避免监听器泄漏）
  document.removeEventListener('click', handleClickOutside)
}

// FavoritePanel 转发：让 Gallery 直接强制刷新（绕过 vue-router 同 url push 不发事件的限制）
const handleVirtualTileNavigate = (source) => {
  // 转发给父组件 Gallery.vue，由 Gallery 调 handleSourceChange(source) 强制 loadImages
  emit('virtual-tile-navigate', source)
}

const handleFavoriteModeChange = (newMode) => {
  favoritePanelMode.value = newMode
}

const handleCreateFolder = async (payload) => {
  try {
    await createFolder({
      ...payload,
      icon: 'folder',
      sort_order: favoriteFolders.value.length,
    })
    ElMessage.success('订阅成功')
    await loadFavoriteFolders()
  } catch (error) {
    ElMessage.error('订阅失败')
  }
}

const handleUpdateFolder = async ({ id, ...payload }) => {
  try {
    await updateFolder(id, payload)
    ElMessage.success('保存成功')
    await loadFavoriteFolders()
  } catch (error) {
    ElMessage.error('保存失败')
  }
}

const handleDeleteFolder = async (folder) => {
  try {
    await deleteFolder(folder.id)
    ElMessage.success('已删除')
    await loadFavoriteFolders()
  } catch (error) {
    ElMessage.error('删除失败')
  }
}

const handleResetFolderSync = async (folder) => {
  try {
    await resetFolderSync(folder.id, null)
    ElMessage.success(`已重置「${folder.name}」同步游标`)
    await loadFavoriteFolders()
  } catch (error) {
    ElMessage.error('重置同步游标失败')
  }
}

const handleUpdateFolderCursor = async ({ folder, value }) => {
  if (!folder || value == null) return
  try {
    await resetFolderSync(folder.id, value)
    ElMessage.success(`已更新「${folder.name}」同步游标为 #${value}`)
  } catch (error) {
    ElMessage.error('更新同步游标失败')
  } finally {
    await loadFavoriteFolders()
  }
}

// 手动执行：触发接口只负责把任务丢进后台，last_scheduled_at / status 是任务
// 真正启动后才写入的。轮询状态端点等到时间戳变化，再刷新列表让徽章上屏。
const handleFolderTriggered = async (folder) => {
  const before = folder.last_scheduled_at || null
  for (let i = 0; i < 10; i += 1) {
    await new Promise((resolve) => setTimeout(resolve, 500))
    try {
      const res = await getFolderScheduleStatus(folder.id)
      if ((res.data?.last_scheduled_at || null) !== before) break
    } catch (error) {
      break
    }
  }
  await loadFavoriteFolders()
}

const handleClickOutside = (e) => {
  const container = document.querySelector('.advanced-query-container')
  if (!container) return
  if (container.contains(e.target)) return
  if (e.target.closest('.el-popper')) return
  showFavoritePanel.value = false
  document.removeEventListener('click', handleClickOutside)
}

onUnmounted(() => {
  document.removeEventListener('click', handleClickOutside)
  clearTagStatsRetry()
})

// 一键订阅当前搜索
const subscribeCurrentSearch = () => {
  const tagsStr = buildCurrentTagsString()
  favoritePanelRef.value?.openCreate({ tags: tagsStr })
}

// 构建当前搜索的 tags 字符串
const buildCurrentTagsString = () => {
  const parts = []

  // 收藏夹标签
  if (selectedFavorite.value?.tags) {
    const favTags = parseFavoriteTagsToParts(selectedFavorite.value.tags)
    parts.push(...favTags)
  }

  // 基础标签 - 使用 selectedTags
  if (selectedTags.value.length > 0) {
    parts.push(...selectedTags.value)
  }

  // 评分
  if (queryParams.rating && queryParams.rating.length > 0) {
    queryParams.rating.forEach(r => {
      parts.push(`rating:${r}`)
    })
  }

  // 排序 (在线模式)
  if (props.sourceMode === 'yande') {
    const orderVal = queryParams.sortOrder === 'asc' 
      ? `${queryParams.sortBy}_asc` 
      : queryParams.sortBy
    if (orderVal !== 'id') {
      parts.push(`order:${orderVal}`)
    }
  }

  // 文件格式
  if (props.sourceMode === 'local' && queryParams.fileType && queryParams.fileType.length > 0) {
    queryParams.fileType.forEach(ext => {
      parts.push(`ext:${ext}`)
    })
  } else if (props.sourceMode === 'yande' && queryParams.fileTypeSingle) {
    parts.push(`ext:${queryParams.fileTypeSingle}`)
  }

  // 尺寸
  if (queryParams.minWidth) {
    parts.push(`width:>=${queryParams.minWidth}`)
  }
  if (queryParams.maxWidth) {
    parts.push(`width:<=${queryParams.maxWidth}`)
  }
  if (queryParams.minHeight) {
    parts.push(`height:>=${queryParams.minHeight}`)
  }
  if (queryParams.maxHeight) {
    parts.push(`height:<=${queryParams.maxHeight}`)
  }

  // ID范围 (在线模式)
  if (props.sourceMode === 'yande') {
    if (queryParams.minId) {
      parts.push(`id:>=${queryParams.minId}`)
    }
    if (queryParams.maxId) {
      parts.push(`id:<=${queryParams.maxId}`)
    }
    if (queryParams.minMpixels) {
      parts.push(`mpixels:>=${queryParams.minMpixels}`)
    }
    if (queryParams.maxMpixels) {
      parts.push(`mpixels:<=${queryParams.maxMpixels}`)
    }
    if (queryParams.ratio) {
      parts.push(`ratio:${queryParams.ratio}`)
    }
    if (queryParams.minDate) {
      parts.push(`date:>=${queryParams.minDate}`)
    }
    if (queryParams.maxDate) {
      parts.push(`date:<=${queryParams.maxDate}`)
    }
  }

  return parts.join(' ')
}

// 虚拟 favorite chip（我的最爱 / 随机浏览）的锁图标 🔒：只读标识，不可点击关闭。
// 返回由 Gallery.vue 的 BackButton 触发（BackButton 已在虚拟视图也显示）。
// 旧版本曾用 emit 'virtual-favorite-remove' 通过 chip X 返回，已废弃。
//
// 选择收藏夹
//
// mode 三态下语义不同：
//   - 'favorites-folders'（收藏夹 tab 的一级页）：从 favorite-dropdown 选收藏夹
//     等价于「从文件夹列表点进去」——必须 emit 'favorite-enter-folder-detail'
//     让 Gallery 切 favoritesView='folder-detail'，Gallery 才会传 lockFavoriteChip=true
//     把 chip 锁成 🔒 且让 BackButton 出现。此前缺这一步，导致下拉入口停在列表页、
//     chip 带 X 可直接关、无返回按钮，与列表入口行为不一致。
//   - 'favorites-folder-detail' / 'gallery'：文件夹列表入口由 Gallery.handleFolderClick
//     先切好视图再回调本函数（此时 props.mode 已是 detail），无需重复 emit；
//     gallery 模式则是普通筛选，chip 保持可关闭。
const selectFavorite = (folder) => {
  // 必须在 emit 之前取：emit 同步触发父组件改 favoritesView → modeProp 随之变化，
  // 之后再读 props.mode 会被改成 'favorites-folder-detail' 而漏判。
  const isFoldersListView = props.mode === 'favorites-folders'

  selectedFavorite.value = folder
  // 解析收藏夹的特殊参数（rating, score 等）
  if (folder.tags) {
    const favParams = parseFavoriteTagsToParams(folder.tags)
    queryParams.rating = favParams.rating || []
    queryParams.minScore = favParams.min_score || null
    queryParams.maxScore = favParams.max_score || null
    queryParams.sortBy = favParams.sort_by || queryParams.sortBy
    queryParams.sortOrder = favParams.sort_order || queryParams.sortOrder
    queryParams.minWidth = favParams.min_width || null
    queryParams.maxWidth = favParams.max_width || null
    queryParams.minHeight = favParams.min_height || null
    queryParams.maxHeight = favParams.max_height || null
    queryParams.fileTypeSingle = favParams.file_types?.[0] || ''
    queryParams.minId = favParams.min_id || null
    queryParams.maxId = favParams.max_id || null
    queryParams.minMpixels = favParams.min_mpixels || null
    queryParams.maxMpixels = favParams.max_mpixels || null
    queryParams.ratio = favParams.ratio || ''
    queryParams.minDate = favParams.min_date || ''
    queryParams.maxDate = favParams.max_date || ''
  }
  showFavoritePanel.value = false
  // 先切视图再搜索：handleSearch 同步 emit('search') → Gallery.handleSearch 会读
  // favoritesView 决定渲染分支，必须保证此刻已是 folder-detail（瀑布流）而非列表页。
  if (isFoldersListView) {
    emit('favorite-enter-folder-detail', folder)
  }
  handleSearch()
}

const clearSelectedFavorite = () => {
  selectedFavorite.value = null
  handleSearch()
}

// 解析收藏夹的 tags 字符串为查询参数
const parseFavoriteTagsToParams = (tagsStr) => {
  const params = {}
  if (!tagsStr) return params

  const parts = tagsStr.split(/\s+/)
  for (const part of parts) {
    if (part.startsWith('rating:')) {
      if (!params.rating) {
        params.rating = []
      }
      params.rating.push(part.split(':')[1])
    } else if (part.startsWith('score:>=')) {
      params.min_score = parseInt(part.split(':')[1])
    } else if (part.startsWith('score:<=')) {
      params.max_score = parseInt(part.split(':')[1])
    } else if (part.startsWith('sort_by:')) {
      params.sort_by = part.split(':')[1]
    } else if (part.startsWith('sort_order:')) {
      params.sort_order = part.split(':')[1]
    } else if (part.startsWith('width:>=')) {
      params.min_width = parseInt(part.split(':')[1])
    } else if (part.startsWith('width:<=')) {
      params.max_width = parseInt(part.split(':')[1])
    } else if (part.startsWith('height:>=')) {
      params.min_height = parseInt(part.split(':')[1])
    } else if (part.startsWith('height:<=')) {
      params.max_height = parseInt(part.split(':')[1])
    } else if (part.startsWith('ext:')) {
      params.file_types = [part.split(':')[1]]
    } else if (part.startsWith('id:>=')) {
      params.min_id = parseInt(part.split(':')[1])
    } else if (part.startsWith('id:<=')) {
      params.max_id = parseInt(part.split(':')[1])
    } else if (part.startsWith('mpixels:>=')) {
      params.min_mpixels = parseFloat(part.split(':')[1])
    } else if (part.startsWith('mpixels:<=')) {
      params.max_mpixels = parseFloat(part.split(':')[1])
    } else if (part.startsWith('ratio:')) {
      params.ratio = part.split(':')[1]
    } else if (part.startsWith('date:>=')) {
      params.min_date = part.split(':')[1]
    } else if (part.startsWith('date:<=')) {
      params.max_date = part.split(':')[1]
    } else if (!part.startsWith('-')) {
      if (!params.tags) {
        params.tags = part
      } else {
        params.tags += ' ' + part
      }
    }
  }
  return params
}

// 解析收藏夹的 tags 字符串为标签数组（用于显示）
const parseFavoriteTagsToParts = (tagsStr) => {
  if (!tagsStr) return []
  return tagsStr.split(/\s+/).filter(part => {
    return !part.startsWith('rating:') &&
           !part.startsWith('score:>=') &&
           !part.startsWith('score:<=') &&
           !part.startsWith('order:') &&
           !part.startsWith('width:>=') &&
           !part.startsWith('width:<=') &&
           !part.startsWith('height:>=') &&
           !part.startsWith('height:<=') &&
           !part.startsWith('ext:') &&
           !part.startsWith('id:>=') &&
           !part.startsWith('id:<=') &&
           !part.startsWith('mpixels:>=') &&
           !part.startsWith('mpixels:<=') &&
           !part.startsWith('ratio:') &&
           !part.startsWith('date:>=') &&
           !part.startsWith('date:<=')
  })
}

// 颜色选项
const colorOptions = [
  '#409EFF', // 蓝色
  '#67C23A', // 绿色
  '#E6A23C', // 橙色
  '#F56C6C', // 红色
  '#909399', // 灰色
  '#BD35EF', // 紫色
  '#00BCD4', // 青色
  '#FF69B4', // 粉色
]

// 状态
const collapsed = ref(false)
const showAdvanced = ref(false)
const searchText = ref('')

// 选中的标签列表（多标签搜索）
const selectedTags = ref([])

// 选中的收藏夹
const selectedFavorite = ref(null)

// 二级页面（favorites-folder-detail）专用：是否合并在线内容
// includeOnline 是全局用户偏好，从 useFavoritesConfig composable 读取。
// Config.vue 高级功能同样可以切换，Gallery folder-list 也会读到同一份状态。
const { includeOnline } = useFavoritesConfig()

// 查询参数
const queryParams = reactive({
  author: '',
  rating: [],
  fileType: [],
  fileTypeSingle: '',
  minWidth: null,
  maxWidth: null,
  minHeight: null,
  maxHeight: null,
  minFileSize: null,
  maxFileSize: null,
  minScore: null,
  maxScore: null,
  sortBy: 'id',
  sortOrder: 'desc',
  minMpixels: null,
  maxMpixels: null,
  ratio: '',
  minDate: '',
  maxDate: '',
  minId: null,
  maxId: null,
})

// 收缩/展开
const collapse = () => {
  if (showAdvanced.value) {
    // 如果高级搜索展开，先收起高级搜索
    showAdvanced.value = false
  } else {
    // 否则收起整个搜索栏
    collapsed.value = true
  }
}

const expand = () => {
  collapsed.value = false
}

// 切换高级面板
const toggleAdvanced = () => {
  showAdvanced.value = !showAdvanced.value
}

// 重置参数
const resetParams = () => {
  queryParams.author = ''
  queryParams.rating = []
  queryParams.fileType = []
  queryParams.fileTypeSingle = ''
  queryParams.minWidth = null
  queryParams.maxWidth = null
  queryParams.minHeight = null
  queryParams.maxHeight = null
  queryParams.minFileSize = null
  queryParams.maxFileSize = null
  queryParams.minScore = null
  queryParams.maxScore = null
  queryParams.sortBy = 'id'
  queryParams.sortOrder = 'desc'
  queryParams.minMpixels = null
  queryParams.maxMpixels = null
  queryParams.ratio = ''
  queryParams.minDate = ''
  queryParams.maxDate = ''
  queryParams.minId = null
  queryParams.maxId = null
}

// 构建搜索参数字符串（用于本地模式）
// 构建本地模式搜索参数
const buildLocalParams = () => {
  // 合并收藏夹标签和用户选择的标签
  const favTags = selectedFavorite.value?.tags
    ? parseFavoriteTagsToParts(selectedFavorite.value.tags)
    : []
  const allTags = [...favTags, ...selectedTags.value]
  const tags = allTags.join(' ')

  return {
    tags: tags || undefined,
    author: queryParams.author || undefined,
    rating: queryParams.rating.length > 0 ? queryParams.rating : undefined,
    file_types: queryParams.fileType.length > 0 ? queryParams.fileType : undefined,
    min_width: queryParams.minWidth || undefined,
    max_width: queryParams.maxWidth || undefined,
    min_height: queryParams.minHeight || undefined,
    max_height: queryParams.maxHeight || undefined,
    min_file_size: queryParams.minFileSize || undefined,
    max_file_size: queryParams.maxFileSize || undefined,
    sort_by: queryParams.sortBy,
    sort_order: queryParams.sortOrder,
    page: 1,
    page_size: 20,
  }
}

// 构建在线模式搜索参数（后端 search_trans 转换）
const buildOnlineParams = () => {
  // 合并收藏夹标签和用户选择的标签
  const favTags = selectedFavorite.value?.tags
    ? parseFavoriteTagsToParts(selectedFavorite.value.tags)
    : []
  const allTags = [...favTags, ...selectedTags.value]
  const tags = allTags.join(' ')

  return {
    tags: tags || undefined,
    author: queryParams.author || undefined,
    rating: queryParams.rating,
    file_types: queryParams.fileTypeSingle ? [queryParams.fileTypeSingle] : undefined,
    min_width: queryParams.minWidth || undefined,
    max_width: queryParams.maxWidth || undefined,
    min_height: queryParams.minHeight || undefined,
    max_height: queryParams.maxHeight || undefined,
    min_file_size: queryParams.minFileSize || undefined,
    max_file_size: queryParams.maxFileSize || undefined,
    min_score: queryParams.minScore || undefined,
    max_score: queryParams.maxScore || undefined,
    min_mpixels: queryParams.minMpixels || undefined,
    max_mpixels: queryParams.maxMpixels || undefined,
    ratio: queryParams.ratio || undefined,
    min_date: queryParams.minDate || undefined,
    max_date: queryParams.maxDate || undefined,
    min_id: queryParams.minId || undefined,
    max_id: queryParams.maxId || undefined,
    sort_by: queryParams.sortBy,
    sort_order: queryParams.sortOrder,
    page: 1,
    page_size: 20,
  }
}

// 执行搜索
const handleSearch = () => {
  // sourceMode='favorites' 但未选中具体收藏夹时，参数毫无意义（后端 source='favorites'
  // 分支依赖 favorite_id 定位 folder，缺 favorite_id 必然返回空）。降级为 'local'，
  // 至少把当前选中的标签/评分/排序应用到本地 DB，避免误触发空 /gallery/load。
  const rawMode = props.sourceMode || 'local'
  const mode = rawMode === 'favorites' && !selectedFavorite.value ? 'local' : rawMode
  const params = mode === 'local' ? buildLocalParams() : buildOnlineParams()
  // 二级页面 includeOnline 时把标志位传给父组件 / 后端
  if (rawMode === 'favorites' && selectedFavorite.value) {
    params.include_online = includeOnline.value
  }
  emit('search', { mode, params, favorite: selectedFavorite.value })
}

// 搜索框 placeholder —— favorites-folders 模式改为"搜索收藏夹名称或标签"
const searchPlaceholder = computed(() => {
  if (props.mode === 'favorites-folders') {
    return '搜索收藏夹名称或标签'
  }
  if (selectedTags.value.length > 0) {
    return '继续输入标签...'
  }
  return '输入标签搜索（用空格分隔，-tag排除，*通配）'
})

// 搜索框 input 事件 —— favorites-folders 一级搜索走 emit 'favorites-filter'
const handleSearchInputChange = (value) => {
  if (props.mode === 'favorites-folders') {
    emit('favorites-filter', value)
  }
}

// 是否展示在线内容 switch 变更 —— 触发搜索
const handleIncludeOnlineChange = (val) => {
  includeOnline.value = val
  handleSearch()
}

// 应用并搜索
const applyAndSearch = () => {
  showAdvanced.value = false
  handleSearch()
}

// 暴露方法供父组件调用
defineExpose({
  // 完全重置（含 selectedFavorite）—— 父组件切 tab 时调用
  // 注意：includeOnline 现在是 useFavoritesConfig composable 里的全局 ref，
  // 这里不再重置（切走 favorites 时由 handleSourceChange 的 queryParams.value={} 处理）
  reset: () => {
    searchText.value = ''
    selectedTags.value = []
    selectedFavorite.value = null
    resetParams()
    showAdvanced.value = false
  },
  // 只重置 queryParams + 关闭 advanced-panel —— 父组件切收藏夹详情/FolderID 变更时用，
  // 保留 selectedFavorite 不变（用户仍在二级详情中）
  resetAdvancedPanel: () => {
    resetParams()
    showAdvanced.value = false
  },
  // 只重置 queryParams，**不关闭** advanced-panel —— 返回收藏夹一级页时用。
  //
  // 为什么需要它：关闭 advanced-panel 会走 <el-collapse-transition>（约 300ms 高度动画），
  // 面板下方的整个列表在这段时间里持续上移 → 用户看到"文件夹有上下位移"，
  // 而返回时的滚动定位也会被这段动画带偏。保持面板原来的开合状态（用户自己开的）
  // 则没有任何高度动画，返回后的定位一次到位。
  _resetAdvancedParamsNoClose: () => {
    resetParams()
  },
  // 静默清空 selectedFavorite —— handleBackToFolders 专用，避免触发空搜索请求
  // （普通 clearSelectedFavorite 会 handleSearch()，但返回 folder-list 时不需要再搜一次）
  _clearSelectedFavoriteNoSearch: () => {
    selectedFavorite.value = null
  },
  // 设置 includeOnline 并触发搜索 —— 父组件可调用
  // includeOnline 是 useFavoritesConfig 里的全局 ref（与 Config.vue 共享同一份偏好）
  setIncludeOnline: (val) => {
    includeOnline.value = !!val
    handleSearch()
  },
  selectFavorite,  // 供 Gallery.vue 在 folder-detail 视图调用
})
</script>

<style scoped>
.advanced-query-container {
  position: fixed;
  bottom: 20px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 1000;
  width: 90%;
  max-width: 900px;
}

/* 收缩状态按钮 */
.collapsed-button {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: var(--bg-secondary);
  border: 1px solid var(--border-color);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: var(--text-primary);
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.2);
  transition: all 0.2s ease;
}

.collapsed-button:hover {
  background: var(--bg-primary);
  transform: scale(1.05);
}

/* 搜索面板 */
.search-panel {
  background: rgba(var(--bg-secondary-rgb, 255, 255, 255), 0.8);
  backdrop-filter: blur(20px);
  -webkit-backdrop-filter: blur(20px);
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 12px;
  padding: 8px 12px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.12);
  transition: all 0.3s ease;
}

/* 深色模式 */
html.dark-mode .search-panel {
  background: rgba(var(--bg-secondary-rgb, 45, 45, 45), 0.8);
  border: 1px solid rgba(255, 255, 255, 0.1);
}

/* 一级搜索栏 */
.search-bar {
  display: flex;
  align-items: center;
  gap: 12px;
}

.search-actions {
  display: flex;
  gap: 8px;
}

.search-actions :deep(.el-button) {
  background: var(--bg-primary);
  border: 1px solid var(--border-color);
  color: var(--text-primary);
}

.search-actions :deep(.el-button:hover) {
  background: var(--bg-tertiary);
  border-color: #409EFF;
  color: #409EFF;
}

.panel-content {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  /* 滚动条样式应用到 panel-content */
}

.panel-content::-webkit-scrollbar {
  width: 6px;
  height: 6px;
}

.panel-content::-webkit-scrollbar-track {
  background: transparent;
}

.panel-content::-webkit-scrollbar-thumb {
  background: rgba(128, 128, 128, 0.3);
  border-radius: 3px;
}

.panel-content::-webkit-scrollbar-thumb:hover {
  background: rgba(128, 128, 128, 0.5);
}

.panel-content::-webkit-scrollbar-button {
  height: 0;
  display: block;
}

.panel-content::-webkit-scrollbar-track-piece {
  background: transparent;
}

</style>
