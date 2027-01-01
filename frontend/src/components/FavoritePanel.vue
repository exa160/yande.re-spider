<template>
  <div class="favorite-panel">
    <template v-if="mode === 'list'">
      <!-- 虚拟磁贴区：我的最爱 / 随机浏览 / 最近下载（前端 prepend，受 useFavoritesConfig 开关控制） -->
      <div v-if="virtualTiles.length > 0" class="virtual-tiles-row">
        <div
          v-for="tile in virtualTiles"
          :key="tile.id"
          class="virtual-tile-wrapper"
          @click="handleVirtualTileClick(tile)"
        >
          <!-- compact-mode：panel 弹窗场景下虚拟磁贴无预览图时不渲染 grid 容器
               （消除 virtual-tile-wrapper 内的空白占位）
               超过 2 个磁贴时单行等分宽度不足，隐藏名称文字，只留图标 + 数量角标
               （图标自带 title tooltip，悬停可见完整名称） -->
          <FolderTile
            :folder="tile"
            :compact-mode="true"
            :hide-name="virtualTiles.length > 2"
          />
        </div>
      </div>
      <div class="folder-list">
        <div
          v-for="folder in filteredFolders"
          :key="folder.id"
          class="folder-item"
          @click="handleSelect(folder)"
          @mousedown="handlePressStart(folder, $event)"
          @mouseup="handlePressEnd(folder)"
          @mouseleave="handlePressEnd(folder)"
          @touchstart.passive="handlePressStart(folder, $event)"
          @touchend="handlePressEnd(folder)"
          @touchcancel="handlePressEnd(folder)"
        >
          <div class="folder-icon" :style="{ backgroundColor: folder.color }">
            <el-icon><Star v-if="folder.icon === 'star'" /><Folder v-else /></el-icon>
          </div>
          <div class="folder-info">
            <div class="folder-name">{{ folder.name }}</div>
            <div class="folder-tags">{{ folder.tags || '无标签' }}</div>
          </div>
          <div class="folder-meta">
            <!-- 两个徽章都与 schedule_enabled 解绑：定时任务只是触发方式之一，
                 游标与上次执行时间属于「同步进度」，手动「立即执行」同样会写入。
                 时间徽章的图标区分触发来源：Clock = 定时任务，Timer = 手动执行。 -->
            <el-tag
              v-if="folder.last_synced_id != null"
              type="info"
              size="small"
              effect="plain"
              class="cursor-badge"
              :title="`同步游标：上次实际处理到的图片 ID #${folder.last_synced_id}`"
            >
              <el-icon><Aim /></el-icon>
              #{{ folder.last_synced_id }}
            </el-tag>
            <el-tag
              v-if="folder.last_scheduled_at != null"
              :type="scheduleStatusType(folder.last_schedule_status)"
              size="small"
              effect="light"
              class="schedule-badge"
            >
              <el-icon>
                <Clock v-if="folder.schedule_enabled" />
                <Timer v-else />
              </el-icon>
              {{ formatLastScheduled(folder.last_scheduled_at) }}
            </el-tag>
            <el-button
              v-if="folder.tags && folder.tags.trim()"
              link
              size="small"
              :loading="triggeringSet.has(folder.id)"
              class="folder-trigger-btn"
              :title="`立即执行：${folder.name}`"
              @click.stop="handleTrigger(folder)"
            >
              <el-icon><VideoPlay /></el-icon>
            </el-button>
            <!-- 只有在线模式展示 online_count；本地 / 收藏夹 / 虚拟视图
                 （我的最爱、随机浏览、最近下载）一律展示本地数量。 -->
            <span class="folder-count">
              {{ sourceMode === 'yande' ? (folder.online_count || 0) : (folder.local_count || 0) }}
            </span>
          </div>
        </div>
        <div v-if="foldersProp.length === 0" class="empty-state">
          <el-icon class="empty-icon"><FolderOpened /></el-icon>
          <div class="empty-text">暂无收藏夹</div>
        </div>
        <div v-else-if="filteredFolders.length === 0 && folderSearchKeyword" class="empty-state">
          <el-icon class="empty-icon"><Search /></el-icon>
          <div class="empty-text">无匹配收藏夹</div>
        </div>
      </div>
      <div v-if="foldersProp.length > 0" class="tag-search-bar">
        <el-input
          v-model="folderSearchKeyword"
          placeholder="搜索收藏夹..."
          size="small"
          clearable
        >
          <template #prefix>
            <el-icon><Search /></el-icon>
          </template>
        </el-input>
      </div>
    </template>

    <div v-else class="inline-form">
      <div class="inline-form-header">
        <el-icon class="form-mode-icon"><Folder v-if="mode === 'create'" /><Edit v-else /></el-icon>
        <span class="form-mode-title">{{ mode === 'create' ? '新建收藏夹' : '编辑收藏夹' }}</span>
        <el-button text size="small" class="back-btn" @click="cancelForm">
          <el-icon><ArrowLeft /></el-icon> 返回
        </el-button>
      </div>
      <el-form :model="form" label-width="80px" class="form-body" size="small">
        <el-form-item label="名称">
          <el-input v-model="form.name" placeholder="收藏夹名称" maxlength="50" />
        </el-form-item>
        <el-form-item label="标签">
          <div class="tags-display">
            <template v-if="parsedFormTags.length">
              <el-tag
                v-for="tag in parsedFormTags"
                :key="tag"
                size="small"
                effect="plain"
                type="info"
                class="tag-chip"
              >
                {{ tag }}
              </el-tag>
            </template>
            <span v-else class="empty-tags">无标签</span>
          </div>
        </el-form-item>
        <el-form-item label="颜色">
          <div class="color-picker">
            <div
              v-for="color in colorOptions"
              :key="color"
              class="color-option"
              :class="{ active: form.color === color }"
              :style="{ backgroundColor: color }"
              @click="form.color = color"
            />
          </div>
        </el-form-item>
        <el-form-item label="定时任务">
          <el-switch
            v-model="form.schedule_enabled"
            active-text="启用"
            inactive-text="关闭"
          />
        </el-form-item>
        <template v-if="form.schedule_enabled">
          <el-form-item label="频率">
            <el-radio-group v-model="form.schedule_freq" size="small" class="freq-group">
              <el-radio value="daily">每天</el-radio>
              <el-radio value="weekly">每周</el-radio>
              <el-radio value="monthly">每月</el-radio>
              <el-radio value="custom">自定义</el-radio>
            </el-radio-group>
          </el-form-item>
          <el-form-item v-if="form.schedule_freq !== 'custom'" label="时间">
            <el-time-picker
              v-model="form.schedule_time"
              format="HH:mm"
              value-format="HH:mm"
              placeholder="选择时间"
              size="small"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item v-if="form.schedule_freq === 'weekly'" label="星期">
            <el-checkbox-group v-model="form.schedule_weekdays" size="small">
              <el-checkbox :value="1">一</el-checkbox>
              <el-checkbox :value="2">二</el-checkbox>
              <el-checkbox :value="3">三</el-checkbox>
              <el-checkbox :value="4">四</el-checkbox>
              <el-checkbox :value="5">五</el-checkbox>
              <el-checkbox :value="6">六</el-checkbox>
              <el-checkbox :value="0">日</el-checkbox>
            </el-checkbox-group>
          </el-form-item>
          <el-form-item v-if="form.schedule_freq === 'monthly'" label="日期">
            <el-input-number
              v-model="form.schedule_day"
              :min="1"
              :max="31"
              size="small"
              style="width: 100%"
            />
            <div class="form-tip">1-31 号</div>
          </el-form-item>
          <el-form-item v-if="form.schedule_freq === 'custom'" label="Cron">
            <el-input
              v-model="form.schedule_cron"
              placeholder="如 '0 3 * * *' 表示每天凌晨 3 点"
            />
            <div class="form-tip">
              5 字段：分 时 日 月 周 ·
              <a href="https://crontab.guru/" target="_blank" rel="noopener">语法参考</a>
            </div>
          </el-form-item>
        </template>
        <!-- 游标展示与 schedule_enabled 解绑：本次调度简化后游标语义是「同步进度」
             （NULL=无起点，下次从最早全量重扫），已与定时任务开关无关 —— 关掉定时
             任务后游标仍在推进且仍被「立即执行」使用，不该在这里被藏起来。
             「重置游标」按钮的操作也只对游标生效，与定时任务无关。 -->
        <el-form-item v-if="currentEditingFolder" label="同步游标" class="sync-cursor-form-item">
          <div class="sync-cursor-row">
            <span
              class="sync-cursor-value"
              :class="{ 'is-editing': cursorEditing }"
              :title="cursorEditing ? '' : '点击编辑同步游标'"
              @click="startCursorEdit"
            >
              <template v-if="cursorEditing">
                <template v-if="currentEditingFolder.last_synced_id != null">
                  上次同步至
                </template>
                <span class="sync-cursor-hash">#</span>
                <el-input
                  ref="cursorInputRef"
                  v-model="cursorDraft"
                  class="sync-cursor-input"
                  size="small"
                  inputmode="numeric"
                  maxlength="12"
                  placeholder="未初始化"
                  @input="sanitizeCursorDraft"
                  @keydown.enter="handleConfirmEdit"
                  @click.stop
                />
              </template>
              <template v-else>
                <template v-if="currentEditingFolder.last_synced_id != null">
                  上次同步至 <strong>#{{ currentEditingFolder.last_synced_id }}</strong>
                </template>
                <template v-else>
                  <em>未初始化</em>
                </template>
              </template>
            </span>
            <div v-if="cursorEditing" class="sync-cursor-actions">
              <el-button
                size="small"
                circle
                text
                class="sync-cursor-btn"
                title="获取本地最新并填入确定"
                :loading="fetchingLatest"
                :disabled="!currentEditingFolder.tags || !currentEditingFolder.tags.trim()"
                @click.stop="handleFetchLocalLatest"
              >M</el-button>
              <el-button
                size="small"
                circle
                text
                class="sync-cursor-btn"
                title="确认编辑"
                :disabled="!cursorEditing"
                @click.stop="handleConfirmEdit"
              >
                <el-icon><Check /></el-icon>
              </el-button>
              <el-button
                size="small"
                circle
                text
                class="sync-cursor-btn"
                title="取消编辑"
                :disabled="!cursorEditing"
                @click.stop="handleCancelEdit"
              >
                <el-icon><Close /></el-icon>
              </el-button>
              <el-button
                size="small"
                circle
                text
                class="sync-cursor-btn"
                :type="resetConfirmPending ? 'danger' : 'warning'"
                :title="resetConfirmTitle"
                @click.stop="handleClearCursor($event)"
              >
                <el-icon><RefreshRight /></el-icon>
              </el-button>
            </div>
          </div>
        </el-form-item>
      </el-form>
      <div class="inline-form-footer">
        <el-popconfirm
          v-if="mode === 'edit'"
          title="确定删除该收藏夹？"
          confirm-button-text="删除"
          cancel-button-text="取消"
          @confirm="handleDeleteConfirm"
        >
          <template #reference>
            <el-button size="small" type="danger" plain>
              <el-icon><Delete /></el-icon> 删除
            </el-button>
          </template>
        </el-popconfirm>
        <div class="footer-spacer" />
        <el-button size="small" @click="cancelForm">取消</el-button>
        <el-button size="small" type="primary" @click="handleSubmit">
          {{ mode === 'create' ? '创建' : '保存' }}
        </el-button>
      </div>
    </div>
    <Teleport to="body">
      <div
        v-if="resetHint.visible"
        class="cursor-reset-hint"
        :class="{ 'is-below': resetHint.below }"
        :style="{ left: `${resetHint.x}px`, top: `${resetHint.y}px` }"
        role="status"
        aria-live="polite"
      >
        再次点击确认清除
      </div>
    </Teleport>
  </div>
</template>

<script setup>
import { computed, nextTick, onUnmounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Aim, ArrowLeft, Check, Clock, Close, Delete, Edit, Folder, FolderOpened, RefreshRight, Search, Star, Timer, VideoPlay } from '@element-plus/icons-vue'
import { previewFolder, triggerFolderSchedule } from '@/api/favorites'
import { useFavoriteFoldersList } from '@/composables/useFavoriteFoldersList'
import { useDownloadState } from '@/composables/useDownloadState'
import FolderTile from './FolderTile.vue'

const { wake: wakeDownloadState } = useDownloadState()

const props = defineProps({
  // 真实收藏夹列表（与 AdvancedQuery 保持兼容：原 prop 名 `folders` 仍可作为 fallback，
  // 新代码推荐传 `realFolders`，与设计文档契约一致）
  realFolders: { type: Array, default: null },
  folders: { type: Array, default: null },
  colorOptions: { type: Array, required: true },
  sourceMode: { type: String, default: 'local' },
})

const emit = defineEmits(['select', 'longPress', 'create', 'update', 'delete', 'reset-sync', 'update-cursor', 'mode-change', 'triggered', 'virtual-tile-click', 'virtual-tile-navigate'])

// 统一 prop 读取：优先 realFolders（新契约），fallback 到 folders（AdvancedQuery 老传法）
const foldersProp = computed(() => props.realFolders ?? props.folders ?? [])

// 虚拟磁贴 prepend：复用 useFavoriteFoldersList composable（Task 19 重构消除重复实现）
// 面板列表场景不需要 API 调（与 Gallery folders 视图不同），因此 fetchPreview=false
// displayFolders 直接绑给模板，保持原行为不变
const { displayFolders: displayFoldersList } = useFavoriteFoldersList({
  realFolders: foldersProp,
  fetchPreview: false,
})
// 兼容模板中既有的 `virtualTiles` 引用：从合并列表里筛出虚拟磁贴
const virtualTiles = computed(() => displayFoldersList.value.filter(f => f.isVirtual))

// 点击虚拟磁贴 → 让 Gallery 直接调 handleSourceChange 强制刷新。
// 真实磁贴走原有 handleSelect（emit 'select'），行为不变。
//
// 关键设计（修复问题 5、9）：
// 1. emit 'virtual-tile-click' 让 AdvancedQuery 主动关闭弹窗（showFavoritePanel=false），
//    否则弹窗仍遮罩在 Gallery 之上，用户看不到主界面的瀑布流变化。
// 2. emit 'virtual-tile-navigate' 让 Gallery 直接 handleSourceChange 强制刷新：
//    - 绕过 vue-router 对同 url push 不发 navigation 事件的限制（重复点击失效）
//    - 不污染 URL：之前 router.push 写 ?querySource=my-favorites 后，用户切回 favorites
//      再点我的收藏 → URL 仍带旧 querySource → vue-router 检测到同 url 不发事件 →
//      失效。新设计只 emit，URL 保持干净（state 由 localStorage 持久化 + URL 仅初始入口）
function handleVirtualTileClick(tile) {
  emit('virtual-tile-click', tile)
  if (tile.id === 'my-favorites') {
    emit('virtual-tile-navigate', 'my-favorites')
  } else if (tile.id === 'random') {
    emit('virtual-tile-navigate', 'random')
  } else if (tile.id === 'recent-downloads') {
    emit('virtual-tile-navigate', 'recent-downloads')
  }
}

const mode = ref('list')
const editingFolder = ref(null)
// 同步游标输入框草稿（字符串）；未初始化时为空串，placeholder 显示「未初始化」。
const cursorDraft = ref('')
const cursorEditing = ref(false)
const cursorInputRef = ref(null)
const fetchingLatest = ref(false)
const resetConfirmPending = ref(false)
const resetHint = ref({ visible: false, x: 0, y: 0, below: false })
let resetConfirmTimer = null

// 编辑模式：从 foldersProp 派生最新的 folder 对象（按 id 匹配）。
// 这样父组件刷新 favoriteFolders 后，编辑面板上的 last_synced_id 等字段自动同步，
// 避免持久的旧引用导致"重置游标后仍显示未初始化"的问题。
const currentEditingFolder = computed(() => {
  if (!editingFolder.value) return null
  return foldersProp.value.find(f => f.id === editingFolder.value.id) || editingFolder.value
})

const resetConfirmTitle = computed(() => (
  resetConfirmPending.value
    ? '再次点击确认：游标清除，将全量重扫获取缺漏图片。'
    : '游标清除，将全量重扫获取缺漏图片。'
))

const updateResetHintPosition = (clientX, clientY) => {
  const halfWidth = 64
  const edge = 8
  const maxX = Math.max(halfWidth + edge, window.innerWidth - halfWidth - edge)
  resetHint.value.x = Math.min(Math.max(clientX, halfWidth + edge), maxX)
  resetHint.value.y = clientY
  resetHint.value.below = clientY < 48
}

const handleResetHintMouseMove = (event) => {
  if (!resetHint.value.visible) return
  updateResetHintPosition(event.clientX, event.clientY)
}

const hideResetHint = () => {
  resetHint.value.visible = false
  window.removeEventListener('mousemove', handleResetHintMouseMove)
}

const showResetHint = (event) => {
  const rect = event?.currentTarget?.getBoundingClientRect?.()
  const hasPointerPosition = typeof event?.clientX === 'number'
    && typeof event?.clientY === 'number'
    && (event.clientX !== 0 || event.clientY !== 0)
  if (hasPointerPosition) {
    updateResetHintPosition(event.clientX, event.clientY)
  } else if (rect) {
    updateResetHintPosition(rect.left + rect.width / 2, rect.top)
  } else {
    return
  }
  resetHint.value.visible = true
  window.addEventListener('mousemove', handleResetHintMouseMove, { passive: true })
}

const clearResetConfirm = () => {
  if (resetConfirmTimer) {
    clearTimeout(resetConfirmTimer)
    resetConfirmTimer = null
  }
  resetConfirmPending.value = false
  hideResetHint()
}

// 父组件刷新 folder 后（重置 / 更新游标 / 切换编辑对象）同步输入框草稿并退出编辑。
watch(
  () => currentEditingFolder.value,
  (folder) => {
    cursorDraft.value = folder?.last_synced_id == null ? '' : String(folder.last_synced_id)
    cursorEditing.value = false
    clearResetConfirm()
  },
  { immediate: true }
)

// 通知父组件 mode 变化 (父组件用此隐藏 panel-header 等装饰性头部)
watch(mode, (newMode) => emit('mode-change', newMode), { immediate: true })

const form = reactive({
  name: '',
  tags: '',
  color: '#409EFF',
  schedule_enabled: false,
  schedule_freq: 'daily',
  schedule_time: '03:00',
  schedule_weekdays: [1, 2, 3, 4, 5],
  schedule_day: 1,
  schedule_cron: '',
})

// 搜索状态
const folderSearchKeyword = ref('')

// 触发中状态：正在触发的 folder.id 集合（用于按钮 loading 防重复点击）
const triggeringSet = ref(new Set())

const pad2 = (n) => String(n).padStart(2, '0')

const parsedFormTags = computed(() => {
  if (!form.tags) return []
  return form.tags.split(/\s+/).filter(Boolean)
})

const effectiveCron = computed(() => {
  const [hh = '0', mm = '0'] = (form.schedule_time || '00:00').split(':')
  const m = pad2(parseInt(mm, 10) || 0)
  const h = pad2(parseInt(hh, 10) || 0)
  if (form.schedule_freq === 'daily') return `${m} ${h} * * *`
  if (form.schedule_freq === 'weekly') {
    const days = (form.schedule_weekdays || []).slice().sort()
    return `${m} ${h} * * ${days.length ? days.join(',') : '*'}`
  }
  if (form.schedule_freq === 'monthly') {
    const d = Math.max(1, Math.min(31, parseInt(form.schedule_day, 10) || 1))
    return `${m} ${h} ${d} * *`
  }
  return form.schedule_cron || ''
})

const parseCron = (cron) => {
  if (!cron) {
    return { freq: 'daily', time: '03:00', weekdays: [1, 2, 3, 4, 5], day: 1, cron: '' }
  }
  const parts = cron.trim().split(/\s+/)
  if (parts.length !== 5) {
    return { freq: 'custom', time: '03:00', weekdays: [1, 2, 3, 4, 5], day: 1, cron }
  }
  const [mm, hh, dom, , dow] = parts
  const isStar = (s) => s === '*' || s === '?'
  const isWeekdayList = /^[0-6](,[0-6])*$/.test(dow)
  const isDomNum = /^[0-9]+$/.test(dom)
  const isDomList = /^[0-9]+(,[0-9]+)*$/.test(dom)

  let freq = 'custom'
  let weekdays = []
  let day = 1
  if (isStar(dom) && isStar(dow)) {
    freq = 'daily'
  } else if (isStar(dom) && isWeekdayList) {
    freq = 'weekly'
    weekdays = dow.split(',').map((s) => parseInt(s, 10))
  } else if ((isDomNum || isDomList) && isStar(dow)) {
    freq = 'monthly'
    day = parseInt(dom.split(',')[0], 10) || 1
  }

  return {
    freq,
    time: `${pad2(parseInt(hh, 10) || 0)}:${pad2(parseInt(mm, 10) || 0)}`,
    weekdays: weekdays.length ? weekdays : [1, 2, 3, 4, 5],
    day,
    cron,
  }
}

const LONG_PRESS_MS = 700
let pressTimer = null
let pressTarget = null
let pressMoved = false
let pressStartX = 0
let pressStartY = 0
const MOVE_THRESHOLD_PX = 10

const resetPressState = () => {
  if (pressTimer) {
    clearTimeout(pressTimer)
    pressTimer = null
  }
  pressTarget = null
  pressMoved = false
}

const handlePressStart = (folder, event) => {
  if (mode.value !== 'list') return
  resetPressState()
  pressTarget = folder
  pressMoved = false
  const point = event.touches ? event.touches[0] : event
  pressStartX = point.clientX
  pressStartY = point.clientY

  const onMove = (e) => {
    const p = e.touches ? e.touches[0] : e
    const dx = Math.abs(p.clientX - pressStartX)
    const dy = Math.abs(p.clientY - pressStartY)
    if (dx > MOVE_THRESHOLD_PX || dy > MOVE_THRESHOLD_PX) {
      pressMoved = true
      resetPressState()
      cleanup()
    }
  }
  const onUp = () => cleanup()

  const cleanup = () => {
    document.removeEventListener('mousemove', onMove)
    document.removeEventListener('mouseup', onUp)
    document.removeEventListener('touchmove', onMove)
    document.removeEventListener('touchend', onUp)
  }

  document.addEventListener('mousemove', onMove)
  document.addEventListener('mouseup', onUp)
  document.addEventListener('touchmove', onMove, { passive: true })
  document.addEventListener('touchend', onUp)

  pressTimer = setTimeout(() => {
    pressTimer = null
    if (pressTarget && !pressMoved) {
      emit('longPress', pressTarget)
    }
    cleanup()
  }, LONG_PRESS_MS)
}

const handlePressEnd = () => {
  if (pressTimer) {
    clearTimeout(pressTimer)
    pressTimer = null
  }
}

const handleSelect = (folder) => {
  if (pressMoved) return
  emit('select', folder)
}

const scheduleStatusType = (status) => ({
  success: 'success',
  failed: 'danger',
  running: 'warning',
}[status] || 'info')

const formatLastScheduled = (dt) => {
  if (!dt) return '未运行'
  const d = new Date(dt)
  const diffMs = Date.now() - d.getTime()
  if (diffMs < 60000) return '刚刚'
  if (diffMs < 3600000) return `${Math.floor(diffMs / 60000)} 分钟前`
  if (diffMs < 86400000) return `${Math.floor(diffMs / 3600000)} 小时前`
  return d.toLocaleDateString('zh-CN')
}

// 按 name / tags 过滤收藏夹（纯前端，零后端调用）
const filteredFolders = computed(() => {
  const list = foldersProp.value || []
  const kw = folderSearchKeyword.value.trim().toLowerCase()
  if (!kw) return list
  return list.filter(f =>
    (f.name || '').toLowerCase().includes(kw) ||
    (f.tags || '').toLowerCase().includes(kw)
  )
})

// 立即执行：手动触发指定 folder 的调度抓取
const handleTrigger = async (folder) => {
  if (triggeringSet.value.has(folder.id)) return  // 防重复点击
  triggeringSet.value.add(folder.id)
  try {
    await triggerFolderSchedule(folder.id)
    // 立即执行不经过 markQueued：唤醒下载状态轮询，避免右上角入口错过后端新建的任务。
    wakeDownloadState()
    ElMessage.success(`后台更新中：${folder.name}`)
    emit('triggered', folder)
  } catch (e) {
    const msg = e?.message || '未知错误'
    ElMessage.error(`触发失败：${msg}`)
  } finally {
    triggeringSet.value.delete(folder.id)
  }
}

const resetForm = () => {
  form.name = ''
  form.tags = ''
  form.color = '#409EFF'
  form.schedule_enabled = false
  form.schedule_freq = 'daily'
  form.schedule_time = '03:00'
  form.schedule_weekdays = [1, 2, 3, 4, 5]
  form.schedule_day = 1
  form.schedule_cron = ''
}

const openCreate = (payload = {}) => {
  resetForm()
  editingFolder.value = null
  form.tags = payload.tags || ''
  if (payload.name) form.name = payload.name
  if (payload.color) form.color = payload.color
  mode.value = 'create'
}

const openEdit = (folder) => {
  resetForm()
  editingFolder.value = folder
  form.name = folder.name
  form.tags = folder.tags || ''
  form.color = folder.color
  form.schedule_enabled = folder.schedule_enabled || false
  const parsed = parseCron(folder.schedule_cron || '')
  form.schedule_freq = parsed.freq
  form.schedule_time = parsed.time
  form.schedule_weekdays = parsed.weekdays
  form.schedule_day = parsed.day
  form.schedule_cron = parsed.cron
  mode.value = 'edit'
}

const cancelForm = () => {
  mode.value = 'list'
  editingFolder.value = null
  resetForm()
}

const handleDeleteConfirm = () => {
  if (editingFolder.value) {
    emit('delete', editingFolder.value)
  }
  cancelForm()
}

const sanitizeCursorDraft = () => {
  cursorDraft.value = String(cursorDraft.value ?? '').replace(/\D+/g, '')
}

const startCursorEdit = () => {
  const folder = currentEditingFolder.value
  if (!folder || mode.value !== 'edit') return
  if (cursorEditing.value) return
  clearResetConfirm()
  cursorDraft.value = folder.last_synced_id == null ? '' : String(folder.last_synced_id)
  cursorEditing.value = true
  nextTick(() => cursorInputRef.value?.focus?.())
}

const handleCancelEdit = () => {
  const folder = currentEditingFolder.value
  if (!folder) return
  cursorEditing.value = false
  cursorDraft.value = folder.last_synced_id == null ? '' : String(folder.last_synced_id)
  clearResetConfirm()
}

const handleConfirmEdit = () => {
  const folder = currentEditingFolder.value
  if (!folder) return
  if (!cursorEditing.value) return
  const raw = String(cursorDraft.value ?? '').trim()
  const saved = folder.last_synced_id
  if (!raw) {
    if (saved == null) {
      cursorEditing.value = false
      return
    }
    ElMessage.warning('请输入同步游标数字；如需清除请使用清除按钮')
    return
  }
  const value = Number(raw)
  if (!Number.isSafeInteger(value) || value < 0) {
    ElMessage.warning('同步游标需为非负整数')
    return
  }
  cursorEditing.value = false
  clearResetConfirm()
  if (saved != null && value === saved) {
    cursorDraft.value = String(saved)
    return
  }
  emit('update-cursor', { folder, value })
}

// M：从本地已下载且匹配当前 tags 的图片中取最大 ID，填入并直接确认。
const handleFetchLocalLatest = async () => {
  const folder = currentEditingFolder.value
  if (!folder || fetchingLatest.value) return
  fetchingLatest.value = true
  try {
    const res = await previewFolder(folder.id, { limit: 1, previewOrder: 'desc' })
    if (currentEditingFolder.value?.id !== folder.id) return
    const latestId = res?.data?.preview_images?.[0]?.id
    if (latestId == null) {
      ElMessage.info('本地暂无匹配的已下载图片')
      return
    }
    cursorDraft.value = String(latestId)
    cursorEditing.value = false
    clearResetConfirm()
    emit('update-cursor', { folder, value: latestId })
  } catch (error) {
    ElMessage.error('获取本地最新失败')
  } finally {
    fetchingLatest.value = false
  }
}

// R：两次点击确认清除游标（第二次点击才真正提交）。
const handleClearCursor = (event) => {
  const folder = currentEditingFolder.value
  if (!folder) return
  if (!resetConfirmPending.value) {
    resetConfirmPending.value = true
    if (resetConfirmTimer) clearTimeout(resetConfirmTimer)
    resetConfirmTimer = setTimeout(() => {
      resetConfirmTimer = null
      clearResetConfirm()
    }, 3000)
    showResetHint(event)
    return
  }
  clearResetConfirm()
  cursorEditing.value = false
  cursorDraft.value = ''
  emit('reset-sync', folder)
}

onUnmounted(() => {
  if (resetConfirmTimer) {
    clearTimeout(resetConfirmTimer)
    resetConfirmTimer = null
  }
  hideResetHint()
})

const handleSubmit = () => {
  if (!form.name.trim()) {
    ElMessage.warning('请输入收藏夹名称')
    return
  }
  const cronExpr = effectiveCron.value
  if (form.schedule_enabled && !cronExpr.trim()) {
    ElMessage.warning('启用调度时必须配置时间')
    return
  }
  const payload = {
    name: form.name.trim(),
    tags: form.tags,
    color: form.color,
    schedule_enabled: form.schedule_enabled,
    schedule_cron: cronExpr,
  }
  if (mode.value === 'create') {
    emit('create', payload)
  } else if (editingFolder.value) {
    emit('update', { id: editingFolder.value.id, ...payload })
  }
  mode.value = 'list'
}

defineExpose({ openCreate, openEdit, cancelForm })
</script>

<style scoped>
.favorite-panel {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.folder-list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 4px 0;
}

/* 虚拟磁贴（我的最爱 / 随机浏览 / 最近下载）横排，紧贴列表上方
   自适应单行：最多 3 个磁贴等分整行宽度，不换行、不留半行。
   FolderTile 内部有 ResizeObserver 按实测宽度调预览图数量，收窄安全。 */
.virtual-tiles-row {
  display: flex;
  flex-wrap: nowrap;
  gap: 8px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--border-color, #ebeef5);
}
.virtual-tile-wrapper {
  flex: 1 1 0;
  min-width: 0; /* 允许在窄面板下收缩，避免撑破容器 */
  cursor: pointer;
}

.folder-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  border-radius: 6px;
  cursor: pointer;
  user-select: none;
  -webkit-user-select: none;
  transition: background-color 0.15s;
}

.folder-item:hover {
  background: var(--bg-tertiary, rgba(0, 0, 0, 0.04));
}

.folder-icon {
  width: 28px;
  height: 28px;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: white;
  font-size: 14px;
  flex-shrink: 0;
}

.folder-info {
  flex: 1;
  min-width: 0;
}

.folder-name {
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.folder-tags {
  font-size: 11px;
  color: var(--text-muted, #999);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin-top: 1px;
}

.folder-meta {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}

.folder-count {
  font-size: 11px;
  color: var(--text-muted, #999);
}

/* 触发按钮：默认透明，hover 显示 */
.folder-trigger-btn {
  opacity: 0;
  transition: opacity 0.15s;
  padding: 2px 4px;
  margin: 0;
  flex-shrink: 0;
}
.folder-item:hover .folder-trigger-btn,
.folder-trigger-btn:focus,
.folder-trigger-btn.is-loading {
  opacity: 1;
}

/* 移动端常驻（hover: none 或粗指针设备） */
@media (hover: none), (pointer: coarse) {
  .folder-trigger-btn {
    opacity: 1;
  }
}

.schedule-badge {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  font-size: 10px;
  padding: 0 4px;
  height: 18px;
}

.cursor-badge {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  font-size: 10px;
  padding: 0 4px;
  height: 18px;
  font-family: ui-monospace, 'SF Mono', Menlo, monospace;
}

.sync-cursor-value {
  font-size: 12px;
  color: var(--text-secondary);
}

.sync-cursor-value.is-editing {
  cursor: default;
}

.sync-cursor-value:not(.is-editing) {
  cursor: pointer;
}

.sync-cursor-value strong {
  color: var(--el-color-primary);
  font-weight: 600;
}

.sync-cursor-value em {
  color: var(--text-muted, #999);
  font-style: italic;
}

.sync-cursor-hash {
  margin: 0 2px 0 4px;
  color: var(--el-color-primary);
  font-weight: 600;
}

/* el-form-item__content 默认是 display:flex，子项会按内容撑开，
   导致我们的 .sync-cursor-row 无法占满整个 content 区域宽度。
   强制改成 block，让 row 自身 width:100% 生效，从而 flex 布局能正确占满空间。 */
:deep(.sync-cursor-form-item .el-form-item__content) {
  display: block;
}

.sync-cursor-row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
}

.sync-cursor-value {
  flex: 1 1 auto;
  min-width: 0;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.sync-cursor-input {
  width: 72px;
}

.sync-cursor-input :deep(.el-input__wrapper) {
  padding: 0 6px;
}

.sync-cursor-input :deep(.el-input__inner) {
  font-family: ui-monospace, 'SF Mono', Menlo, monospace;
  font-weight: 600;
  color: var(--el-color-primary);
  text-align: left;
}

.sync-cursor-actions {
  display: flex;
  align-items: center;
  gap: 2px;
  flex: 0 0 auto;
}

.sync-cursor-btn {
  width: 22px;
  height: 22px;
  padding: 0;
  margin: 0;
  font-size: 11px;
  font-weight: 700;
}

.sync-cursor-btn :deep(.el-icon) {
  font-size: 12px;
}

.sync-cursor-reset {
  flex: 0 0 auto;
}

.cursor-reset-hint {
  position: fixed;
  z-index: 3000;
  padding: 4px 8px;
  border-radius: 6px;
  background: var(--el-color-danger, #f56c6c);
  color: #fff;
  font-size: 12px;
  line-height: 1.35;
  white-space: nowrap;
  pointer-events: none;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.18);
  transform: translate(-50%, calc(-100% - 12px));
}

.cursor-reset-hint.is-below {
  transform: translate(-50%, 12px);
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 32px 16px;
  color: var(--text-muted, #999);
}

.empty-icon {
  font-size: 36px;
  margin-bottom: 8px;
  opacity: 0.5;
}

.empty-text {
  font-size: 12px;
}

.inline-form {
  display: flex;
  flex-direction: column;
  padding: 8px 12px 12px;
  gap: 4px;
}

.inline-form-header {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 0 0 8px;
  border-bottom: 1px solid var(--border-color, #ebeef5);
  margin-bottom: 8px;
}

.form-mode-icon {
  font-size: 16px;
  color: var(--el-color-primary);
}

.form-mode-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
  flex: 1;
}

.back-btn {
  font-size: 12px;
}

.form-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.form-body :deep(.el-form-item) {
  margin-bottom: 0;
}

.form-body :deep(.el-form-item__label) {
  font-size: 12px;
  padding-right: 8px;
  color: var(--text-secondary);
}

.color-picker {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.color-option {
  width: 22px;
  height: 22px;
  border-radius: 4px;
  cursor: pointer;
  border: 2px solid transparent;
  transition: transform 0.15s;
}

.color-option:hover {
  transform: scale(1.1);
}

.color-option.active {
  border-color: var(--text-primary);
  box-shadow: 0 0 0 2px var(--bg-primary, #fff);
}

.form-tip {
  font-size: 11px;
  color: var(--text-muted, #999);
  margin-top: 2px;
  line-height: 1.3;
}

.cron-preview {
  display: inline-block;
  padding: 2px 8px;
  font-size: 12px;
  font-family: ui-monospace, 'SF Mono', Menlo, monospace;
  background: var(--bg-tertiary, rgba(0, 0, 0, 0.05));
  border-radius: 4px;
  color: var(--el-color-primary);
}

.freq-group :deep(.el-radio) {
  margin-right: 8px;
}
.freq-group :deep(.el-radio:last-child) {
  margin-right: 0;
}

.tags-display {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  align-items: center;
  min-height: 24px;
}

.tag-chip {
  margin: 0;
  cursor: default;
}

.empty-tags {
  font-size: 12px;
  color: var(--text-muted, #999);
  font-style: italic;
}

.inline-form-footer {
  display: flex;
  align-items: center;
  gap: 8px;
  padding-top: 12px;
  margin-top: 8px;
  border-top: 1px solid var(--border-color, #ebeef5);
}

.footer-spacer {
  flex: 1;
}

/* 搜索栏：与 AdvancedQuery.vue 保持一致 */
.tag-search-bar {
  padding: 8px 12px;
  border-top: 1px solid var(--border-color);
}
.tag-search-bar .el-input {
  width: 100%;
}
</style>
