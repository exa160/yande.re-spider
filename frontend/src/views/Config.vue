<template>
  <div class="config-page">
    <!-- 左侧菜单 -->
    <div class="config-menu">
      <div 
        class="menu-item" 
        :class="{ active: activeMenu === 'api' }"
        @click="activeMenu = 'api'"
      >
        API配置
      </div>
      <div 
        class="menu-item" 
        :class="{ active: activeMenu === 'downloader' }"
        @click="activeMenu = 'downloader'"
      >
        下载器配置
      </div>
      <div 
        class="menu-item" 
        :class="{ active: activeMenu === 'database' }"
        @click="activeMenu = 'database'"
      >
        数据库配置
      </div>
      <!-- Task 19：收藏夹单独分页，置于高级功能之上；3 个新开关 + 5 个迁移偏好全在此 -->
      <div 
        class="menu-item" 
        :class="{ active: activeMenu === 'favorites' }"
        @click="activeMenu = 'favorites'"
      >
        收藏夹配置
      </div>
      <div
        class="menu-item"
        :class="{ active: activeMenu === 'dlna' }"
        @click="activeMenu = 'dlna'"
      >
        DLNA 配置
      </div>
      <div 
        class="menu-item" 
        :class="{ active: activeMenu === 'advanced' }"
        @click="activeMenu = 'advanced'"
      >
        高级功能
      </div>
      <div 
        class="menu-item" 
        :class="{ active: activeMenu === 'about' }"
        @click="activeMenu = 'about'"
      >
        关于
      </div>
    </div>

    <!-- 右侧内容 -->
    <div class="config-content">
      <!-- 六个分区模板已拆分到 ./config/ 子组件；状态与逻辑仍全部保留在本文件，
           子组件通过 props / emits 通信（v-model 直接写父组件传入的共享响应式对象） -->

      <!-- API配置 -->
      <div v-show="activeMenu === 'api'" class="config-section">
        <ApiConfigSection
          :config="apiConfig"
          :saving="saving"
          :segmented-direction="segmentedDirection"
          @save="saveApiConfig"
          @edit-headers="showHeadersDialog = true"
          @reset="resetConfig('api')"
        />
      </div>

      <!-- 下载器配置 -->
      <div v-show="activeMenu === 'downloader'" class="config-section">
        <DownloaderConfigSection
          :config="downloaderConfig"
          :saving="saving"
          @save="saveDownloaderConfig"
          @reset="resetConfig('downloader')"
        />
      </div>

      <!-- 数据库配置 -->
      <div v-show="activeMenu === 'database'" class="config-section">
        <DatabaseConfigSection
          :config="databaseConfig"
          :saving="saving"
          :testing="testing"
          @save="saveDatabaseConfig"
          @test-connection="testConnection"
          @reset="resetConfig('database')"
        />
      </div>

      <!-- 关于 -->
      <div v-show="activeMenu === 'about'" class="config-section about-section">
        <AboutSection :version="appVersion" :tamper-detected="tamperDetected" />
      </div>

      <!-- 高级功能 -->
      <div v-show="activeMenu === 'advanced'" class="config-section">
        <AdvancedFeaturesSection
          :tag-stats="tagStats"
          :artist-stats="artistStats"
          :refreshing-tags="refreshingTags"
          :refreshing-artists="refreshingArtists"
          :refresh-artists-params="refreshArtistsParams"
          :tag-cache-form="tagCacheForm"
          :saving-tag-cache="savingTagCache"
          :tag-cache-summary="tagCacheSummary"
          @refresh-tags="handleRefreshTags"
          @long-press-start="startLongPress"
          @long-press-end="endLongPress"
          @refresh-artists="handleRefreshArtists"
          @open-cleanup="openCleanupDialog"
          @tag-cache-toggle="onTagCacheToggle"
          @tag-cache-freq-change="onTagCacheFreqChange"
          @tag-cache-time-change="onTagCacheTimeChange"
          @tag-cache-weekday-change="onTagCacheWeekdayChange"
          @tag-cache-cron-commit="onTagCacheCronCommit"
        />
      </div>

      <!-- Task 19：收藏夹独立分页（放在高级之上，避免与高级功能混合导致配置散乱） -->
      <div v-show="activeMenu === 'favorites'" class="config-section favorites-section">
        <FavoritesConfigSection
          :form="favoritesForm"
          :saving-favorites="savingFavorites"
          @change="onFavoritesChange"
          @save="saveFavorites"
        />
      </div>

      <!-- DLNA 服务 -->
      <div v-show="activeMenu === 'dlna'" class="config-section dlna-section">
        <DlnaConfigSection
          :config="dlnaConfig"
          :saving="saving"
          @save="saveDlnaConfig"
          @reset="resetConfig('dlna')"
        />
      </div>
    </div>

    <PreviewCleanupDialog v-model="showCleanupDialog" :mode="selectedCleanupMode" />
    <HeadersEditorDialog
      v-model="showHeadersDialog"
      :headers="apiConfig.headers"
      @save="saveHeaders"
    />
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onUnmounted, watch, nextTick } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '@/api'
import { tagCacheApi } from '@/api/tagCache'
import PreviewCleanupDialog from '@/components/PreviewCleanupDialog.vue'
import HeadersEditorDialog from '@/components/HeadersEditorDialog.vue'
import { useFavoritesConfig, submitFavoritesConfig, whenFavoritesConfigReady } from '@/composables/useFavoritesConfig'
// 分区子组件（模板与专属样式已拆出；状态与逻辑保留在本文件）
import ApiConfigSection from './config/ApiConfigSection.vue'
import DownloaderConfigSection from './config/DownloaderConfigSection.vue'
import DatabaseConfigSection from './config/DatabaseConfigSection.vue'
import AboutSection from './config/AboutSection.vue'
import AdvancedFeaturesSection from './config/AdvancedFeaturesSection.vue'
import FavoritesConfigSection from './config/FavoritesConfigSection.vue'
import DlnaConfigSection from './config/DlnaConfigSection.vue'
// 标签缓存频率常量与星期选项：本文件的 cron 解析/生成逻辑与 AdvancedFeaturesSection 模板共用
import { TAG_CACHE_FREQ_DAILY, TAG_CACHE_FREQ_WEEKLY, TAG_CACHE_FREQ_CUSTOM, WEEKDAY_OPTIONS } from './config/tagCacheOptions'
// 跨分区共享的行布局/表单样式（scoped 无法穿透兄弟子组件，集中为全局表）
import './config/config-shared.css'

// 编译时注入的版本号 - 单一来源 (vite.config.js define 替换)
const appVersion = __APP_VERSION__

const apiConfig = ref({
  retry_times: 3,
  timeout: 30,
  proxy_enable: null,
  proxy: '',
  headers: {}
})

const downloaderConfig = ref({
  thread_num: 4,
  max_concurrent_tasks: 3,
  chunk_size: 10,
  split_size: 200,
  retry_times: 3,
  verify_md5: true
})

const databaseConfig = ref({
  enable: false,
  host: 'localhost',
  port: 3306,
  user: 'root',
  password: '',
  schema_name: 'Pictures'
})

// DLNA 配置（独立响应式状态；默认值与后端 DlnaConfig 一致）
const DLNA_DEFAULTS = {
  enabled: false,
  device_name: 'Yande.re Gallery',
  port: 8200,
  advertise_ip: '',
  rating_mode: ['s'],
  media_source: 'auto',
  max_items_per_container: 200,
}

const dlnaConfig = reactive({
  ...DLNA_DEFAULTS,
  rating_mode: [...DLNA_DEFAULTS.rating_mode],
})

const saving = ref(false)
const activeMenu = ref('api')

// 收藏夹 UI 配置（与 Gallery 共享 singleton composable）
const {
  buttonMode,
  tileSize,
  previewOrder,
  includeOnline,
  enableMyFavorites,
  enableRandomBrowse,
  enableFavoriteAutodownload,
  enableRecentDownloads,
  // 后端 PUT 是整对象替换：这个字段虽无 UI 开关，但必须原样带回，
  // 否则每次保存都会把它重置为默认值（见 favoritesPayload 注释）
  enableFavoriteFolder,
} = useFavoritesConfig()
// 本地表单：用 composable 初值初始化，watch 同步回 composable
// （不直接 v-model 到 composable，避免 Gallery 端外部修改造成循环）
const favoritesForm = reactive({
  buttonMode: buttonMode.value,
  tileSize: tileSize.value,
  previewOrder: previewOrder.value,
  includeOnline: includeOnline.value,
  enableMyFavorites: enableMyFavorites.value,
  enableRandomBrowse: enableRandomBrowse.value,
  enableFavoriteAutodownload: enableFavoriteAutodownload.value,
  enableRecentDownloads: enableRecentDownloads.value,
})
watch(favoritesForm, (val) => {
  if (buttonMode.value !== val.buttonMode) {
    buttonMode.value = val.buttonMode
  }
  if (tileSize.value !== val.tileSize) {
    tileSize.value = val.tileSize
  }
  if (previewOrder.value !== val.previewOrder) {
    previewOrder.value = val.previewOrder
  }
  if (includeOnline.value !== val.includeOnline) {
    includeOnline.value = val.includeOnline
  }
  if (enableMyFavorites.value !== val.enableMyFavorites) {
    enableMyFavorites.value = val.enableMyFavorites
  }
  if (enableRandomBrowse.value !== val.enableRandomBrowse) {
    enableRandomBrowse.value = val.enableRandomBrowse
  }
  if (enableFavoriteAutodownload.value !== val.enableFavoriteAutodownload) {
    enableFavoriteAutodownload.value = val.enableFavoriteAutodownload
  }
  if (enableRecentDownloads.value !== val.enableRecentDownloads) {
    enableRecentDownloads.value = val.enableRecentDownloads
  }
})
// 反向同步（A6 修复）：singleton 的后端配置是异步拉取的，favoritesForm 只在
// setup 时用当时的（可能陈旧的）LS 值初始化过一次。后端响应到达或 Gallery 端
// 外部修改后，若不回填表单，用户保存时会把其余未动过的陈旧字段一起 PUT 回后端。
// 两侧 watch 都有 !== 守卫，值相等后互不触发，不会成环。
//
// ⚠️ 脏字段保护：服务端 GET 迟到时（用户已经拨过开关），无条件回填会把用户
// 刚做的改动悄悄改回去 —— 界面上又变回旧值，且下一次保存会把这个改动撤销。
// 因此：**用户动过的字段不接受反向回填**，直到它被成功保存（脏标记清除）。
const FAVORITES_FIELDS = [
  'enableMyFavorites',
  'enableRandomBrowse',
  'enableRecentDownloads',
  'enableFavoriteAutodownload',
  'buttonMode',
  'tileSize',
  'previewOrder',
  'includeOnline',
]

// 用户本次会话改动过的字段（非响应式即可：只在脚本逻辑里用）
const favoritesDirtyFields = new Set()
// 是否有未落盘的改动（决定切 tab / 关弹窗时要不要兜底提交）
const favoritesDirty = ref(false)

// 反向同步时按字段回填；被用户改过的字段跳过
const syncFavoriteField = (field, value) => {
  if (favoritesDirtyFields.has(field)) return
  if (favoritesForm[field] !== value) favoritesForm[field] = value
}

watch(
  [buttonMode, tileSize, previewOrder, includeOnline, enableMyFavorites, enableRandomBrowse, enableFavoriteAutodownload, enableRecentDownloads],
  ([bm, ts, po, io, mf, rb, fa, rd]) => {
    syncFavoriteField('buttonMode', bm)
    syncFavoriteField('tileSize', ts)
    syncFavoriteField('previewOrder', po)
    syncFavoriteField('includeOnline', io)
    syncFavoriteField('enableMyFavorites', mf)
    syncFavoriteField('enableRandomBrowse', rb)
    syncFavoriteField('enableFavoriteAutodownload', fa)
    syncFavoriteField('enableRecentDownloads', rd)
  },
)
// 保存收藏夹配置（8 个开关/偏好 → PUT /config/favorites）
//
// 交互契约（本次改动）：
//   1. radio 切换只标 dirty，**不立即发请求** —— 连点时不会反复全量写 config.yaml；
//   2. 点「保存收藏夹配置」→ 立即提交；
//   3. 切走收藏夹分页 / 关闭配置弹窗（组件卸载）→ 兜底提交一次（有改动才提交）。
//
// 串行化在 useFavoritesConfig.submitFavoritesConfig（**模块级** singleton）：
//   所有组件实例共用一条链，避免「关弹窗 → 重开」两个实例的 PUT 并发，
//   后到的旧快照把新实例保存的新值盖回去。
const savingFavorites = ref(false)
let favoritesDisposed = false

const takeFavoritesSnapshot = () => ({
  enableMyFavorites: favoritesForm.enableMyFavorites,
  enableRandomBrowse: favoritesForm.enableRandomBrowse,
  enableRecentDownloads: favoritesForm.enableRecentDownloads,
  enableFavoriteAutodownload: favoritesForm.enableFavoriteAutodownload,
  buttonMode: favoritesForm.buttonMode,
  tileSize: favoritesForm.tileSize,
  previewOrder: favoritesForm.previewOrder,
  includeOnline: favoritesForm.includeOnline,
})

const favoritesPayload = (s) => ({
  enable_my_favorites: s.enableMyFavorites,
  enable_random_browse: s.enableRandomBrowse,
  enable_recent_downloads: s.enableRecentDownloads,
  enable_favorite_autodownload: s.enableFavoriteAutodownload,
  // 后端 PUT /config/favorites 是**整对象替换**（Pydantic 缺字段 → 取默认值），
  // 不带这个字段会把服务端的 enable_favorite_folder 静默重置为默认 True。
  enable_favorite_folder: enableFavoriteFolder.value,
  button_mode: s.buttonMode,
  tile_size: s.tileSize,
  preview_order: s.previewOrder,
  include_online: s.includeOnline,
})

// 「服务端已确认的那份状态」：保存失败时回滚到这里。
// 初值只是 localStorage 兜底，**必须**等服务端配置到达后刷新（syncFavoritesBaseline），
// 否则回滚到陈旧 LS 值，下一次保存会把服务端的真实值改回去。
let favoritesSynced = takeFavoritesSnapshot()

// 用服务端到达后的表单值刷新回滚基准（用户动过的字段不动：那份还没落盘）
const syncFavoritesBaseline = () => {
  const snap = takeFavoritesSnapshot()
  for (const f of FAVORITES_FIELDS) {
    if (!favoritesDirtyFields.has(f)) favoritesSynced[f] = snap[f]
  }
}

// radio-group @change 统一入口：只标 dirty，**不发请求**
const onFavoritesChange = (field) => {
  favoritesDirtyFields.add(field)
  favoritesDirty.value = true
}

// 提交一次收藏夹配置（走模块级串行链）
const submitFavorites = async () => {
  // 等服务端配置落定：payload 里「用户没动过的字段」必须是服务端的真实值，
  // 而不是 localStorage 兜底 / 默认值 —— 后端是整对象替换，猜错就是静默改配置。
  await whenFavoritesConfigReady()
  const snapshot = takeFavoritesSnapshot()
  const payload = favoritesPayload(snapshot)
  savingFavorites.value = true
  try {
    await submitFavoritesConfig(payload)
    // 成功：更新回滚基准 + 清除「落盘时没有再被改动」的字段
    for (const f of FAVORITES_FIELDS) {
      if (favoritesForm[f] === snapshot[f]) favoritesSynced[f] = snapshot[f]
    }
    for (const f of [...favoritesDirtyFields]) {
      if (favoritesForm[f] === snapshot[f]) favoritesDirtyFields.delete(f)
    }
    favoritesDirty.value = favoritesDirtyFields.size > 0
    ElMessage.success('收藏夹配置已保存')
  } catch (error) {
    // 失败：只回滚「本次请求发出后没有再被改动」的字段（用户的新操作不能被冲掉）
    if (!favoritesDisposed) {
      for (const f of FAVORITES_FIELDS) {
        if (!favoritesDirtyFields.has(f)) continue
        if (favoritesForm[f] !== snapshot[f]) continue // 用户又改了 → 不动
        favoritesForm[f] = favoritesSynced[f]
      }
    }
    // 弹窗已关闭时表单已销毁，回滚无意义，但必须让用户知道没存上
    ElMessage.error('保存收藏夹配置失败')
  } finally {
    savingFavorites.value = false
  }
}

// 「保存收藏夹配置」按钮：显式提交当前表单（无论有没有 dirty）
const saveFavorites = async () => {
  await submitFavorites()
}

// 兜底提交：切走收藏夹分页 / 关闭配置弹窗时把未落盘的改动提交掉
// fire-and-forget：这两个时机都无法 await
const flushFavorites = () => {
  if (!favoritesDirty.value) return
  submitFavorites()
}

// 窄屏下代理模式 segmented 垂直堆叠（<540px）
const SEGMENTED_VERTICAL_BREAKPOINT = 540
const segmentedDirection = ref('horizontal')
const mqlSegmented = window.matchMedia(`(max-width: ${SEGMENTED_VERTICAL_BREAKPOINT - 1}px)`)
const updateSegmentedDirection = (e) => {
  segmentedDirection.value = e.matches ? 'vertical' : 'horizontal'
}
updateSegmentedDirection(mqlSegmented)
if (mqlSegmented.addEventListener) {
  mqlSegmented.addEventListener('change', updateSegmentedDirection)
} else {
  // Safari < 14 fallback
  mqlSegmented.addListener(updateSegmentedDirection)
}
const testing = ref(false)
const tamperDetected = ref(false)
const showCleanupDialog = ref(false)
const selectedCleanupMode = ref(null)
const showHeadersDialog = ref(false)

function openCleanupDialog(mode) {
  selectedCleanupMode.value = mode
  showCleanupDialog.value = true
}

// 高级功能 - 缓存更新
const tagStats = ref({ total: 0, max_id: 0 })
const artistStats = ref({ total: 0 })
const refreshingTags = ref(false)
const refreshingArtists = ref(false)
const refreshArtistsParams = ref({ page: 1, limit: 100, max_pages: 10 })

// 标签缓存定时更新配置（PUT /config/tag-cache，保存后端立即重挂 APScheduler job）
//
// 交互契约：**选择即保存**。这里没有「保存」按钮，任一控件 change 都直接 PUT。
// 唯一真值是 tagCacheForm.refreshCron（后端只认这个 cron 字符串），
// freq / time / weekdays 是它的 UI 投影：改控件 → 重算 cron → 提交；
// 从后端读回 → 解析 cron → 回填控件。两条路共用 parse/build 两个纯函数。
const WEEKDAY_LABEL = Object.fromEntries(WEEKDAY_OPTIONS.map((d) => [d.value, d.label]))

const tagCacheForm = reactive({
  enableDailyRefresh: true,
  freq: TAG_CACHE_FREQ_DAILY,
  // 初值与后端 TagCacheConfig 默认值一致：load 失败时它就是可信的回滚目标
  time: '04:17',
  weekdays: [1],
  refreshCron: '17 4 * * *',
})
const savingTagCache = ref(false)

const pad2 = (n) => String(n).padStart(2, '0')

// cron → 预设。解析不出来时返回 null，调用方必须回退「自定义」原样展示，
// **不能猜**：猜错等于一次无意的自动保存就把用户的 cron 改掉了。
// 刻意只认「每天 / 每周」两种形态：分 时 必须是具体数字、日 月 必须是 *、
// 周字段只能是 0-6 的数字或数字列表；`0 */2 * * *`、`1-5`、带秒的六段等一律 null。
const parseTagCacheCron = (cron) => {
  const parts = String(cron || '').trim().split(/\s+/)
  if (parts.length !== 5) return null
  const [minute, hour, dayOfMonth, month, dayOfWeek] = parts
  if (!/^\d{1,2}$/.test(minute) || !/^\d{1,2}$/.test(hour)) return null
  if (dayOfMonth !== '*' || month !== '*') return null
  const m = Number(minute)
  const h = Number(hour)
  if (m > 59 || h > 23) return null

  if (dayOfWeek === '*') {
    return { freq: TAG_CACHE_FREQ_DAILY, time: `${pad2(h)}:${pad2(m)}`, weekdays: [] }
  }
  const days = dayOfWeek.split(',')
  if (!days.every((d) => /^[0-6]$/.test(d))) return null
  const weekdays = [...new Set(days.map(Number))]
    .sort((a, b) => WEEKDAY_OPTIONS.findIndex((o) => o.value === a)
                  - WEEKDAY_OPTIONS.findIndex((o) => o.value === b))
  if (weekdays.length === 0) return null
  return { freq: TAG_CACHE_FREQ_WEEKLY, time: `${pad2(h)}:${pad2(m)}`, weekdays }
}

// 预设控件 → cron（每周一个都没选时退回每天：空周字段是非法 cron，
// 与其让后端 422 再回滚，不如在生成时就给出合法值）。
// 数字不做补零，与后端默认值「17 4 * * *」及 crontab.guru 惯例一致。
const buildTagCacheCron = () => {
  const [rawHour, rawMinute] = String(tagCacheForm.time || '00:00').split(':')
  const h = Number(rawHour) || 0
  const m = Number(rawMinute) || 0
  const head = `${m} ${h}`
  if (tagCacheForm.freq !== TAG_CACHE_FREQ_WEEKLY) return `${head} * * *`
  const days = [...new Set(tagCacheForm.weekdays)].sort(
    (a, b) => WEEKDAY_OPTIONS.findIndex((o) => o.value === a)
            - WEEKDAY_OPTIONS.findIndex((o) => o.value === b)
  )
  return `${head} * * ${days.length ? days.join(',') : '*'}`
}

// 控件变化后重算 cron（自定义模式下 cron 由输入框直接维护，这里不动它）
const syncCronFromControls = () => {
  if (tagCacheForm.freq === TAG_CACHE_FREQ_CUSTOM) return
  tagCacheForm.refreshCron = buildTagCacheCron()
}

// 后端 cron → UI 控件
const applyTagCacheCron = (cron) => {
  const raw = String(cron || '').trim()
  tagCacheForm.refreshCron = raw
  const parsed = parseTagCacheCron(raw)
  if (!parsed) {
    // 不可解析（如 `0 */2 * * *`）：回退自定义并原样展示，绝不解析成错误的预设
    tagCacheForm.freq = TAG_CACHE_FREQ_CUSTOM
    return
  }
  tagCacheForm.freq = parsed.freq
  tagCacheForm.time = parsed.time
  // 每天形态不携带星期，保留用户此前的星期选择，切到「每周」时才有默认值
  if (parsed.weekdays.length) tagCacheForm.weekdays = [...parsed.weekdays]
}

// 摘要行：随开关 / 频率 / 时间实时变化，避免用户对「到底什么时候会刷」没有预期
const tagCacheSummary = computed(() => {
  if (!tagCacheForm.enableDailyRefresh) return '已关闭'
  if (tagCacheForm.freq === TAG_CACHE_FREQ_CUSTOM) {
    return `自定义 ${tagCacheForm.refreshCron}`
  }
  if (tagCacheForm.freq === TAG_CACHE_FREQ_WEEKLY) {
    const names = [...tagCacheForm.weekdays]
      .sort((a, b) => WEEKDAY_OPTIONS.findIndex((o) => o.value === a)
                    - WEEKDAY_OPTIONS.findIndex((o) => o.value === b))
      .map((d) => WEEKDAY_LABEL[d])
    if (names.length) return `每周${names.join('、')} ${tagCacheForm.time}`
  }
  return `每天 ${tagCacheForm.time}`
})

const loadTagCacheConfig = async () => {
  try {
    const res = await api.get('/config/tag-cache')
    const c = res?.data
    if (!c || typeof c !== 'object') return
    if ('enable_daily_refresh' in c) tagCacheForm.enableDailyRefresh = !!c.enable_daily_refresh
    if (typeof c.refresh_cron === 'string' && c.refresh_cron) applyTagCacheCron(c.refresh_cron)
    // 读回来的这份就是服务端当前状态，记为回滚目标
    tagCacheSynced = takeTagCacheSnapshot()
  } catch (e) {
    console.warn('加载标签缓存配置失败:', e?.message || e)
  }
}

// 自动保存的串行化：
// 1) PUT 成功会触发后端重挂 APScheduler job，并发 PUT 会互相覆盖 → 用 promise 链串行；
// 2) 连续操作合并成「最后一次状态」：每轮真正发请求时读的是**当下**的表单值，
//    中间态不会发出，因此不会出现「先发旧值、后发新值」把结果倒回去；
// 3) 组件卸载后不再回写状态（否则响应回来时组件已销毁，界面与实际配置不符）。
let tagCacheSaveChain = Promise.resolve()
let tagCacheSavePending = false
let tagCacheDisposed = false

const takeTagCacheSnapshot = () => ({
  enableDailyRefresh: tagCacheForm.enableDailyRefresh,
  freq: tagCacheForm.freq,
  time: tagCacheForm.time,
  weekdays: [...tagCacheForm.weekdays],
  refreshCron: tagCacheForm.refreshCron,
})

const restoreTagCacheSnapshot = (s) => {
  tagCacheForm.enableDailyRefresh = s.enableDailyRefresh
  tagCacheForm.freq = s.freq
  tagCacheForm.time = s.time
  tagCacheForm.weekdays = [...s.weekdays]
  tagCacheForm.refreshCron = s.refreshCron
}

// 「服务端已确认的那份状态」：加载成功后 / 每次 PUT 成功后刷新。
// 保存失败要回滚到这里 —— 而不是回滚到本次请求发出去前的表单值
// （那个值正是没存上的坏值，回滚到它等于没回滚）。
let tagCacheSynced = takeTagCacheSnapshot()

const runTagCacheSave = async () => {
  while (tagCacheSavePending) {
    tagCacheSavePending = false
    const snapshot = takeTagCacheSnapshot()
    try {
      await api.put('/config/tag-cache', {
        enable_daily_refresh: snapshot.enableDailyRefresh,
        refresh_cron: snapshot.refreshCron.trim(),
      })
      tagCacheSynced = snapshot
      if (!tagCacheDisposed) ElMessage.success('定时更新配置已保存')
    } catch (error) {
      // cron 非法时后端 Pydantic validator 返回 422，这里把原因透出。
      // 只在「没有更新的意图排队」时回滚：若用户在这期间又改了控件，
      // 回滚会把他的新操作一起冲掉（而新状态本来就会覆盖这次失败的结果）。
      if (!tagCacheDisposed && !tagCacheSavePending) restoreTagCacheSnapshot(tagCacheSynced)
      if (!tagCacheDisposed) {
        ElMessage.error('保存失败：' + (error?.message || 'cron 表达式非法'))
      }
      return // 失败后不再继续合并后续状态，避免连环回滚
    }
  }
}

const saveTagCache = () => {
  tagCacheSavePending = true
  savingTagCache.value = true
  tagCacheSaveChain = tagCacheSaveChain
    .then(runTagCacheSave)
    .catch(() => {})
    .finally(() => { savingTagCache.value = false })
  return tagCacheSaveChain
}

const onTagCacheToggle = () => saveTagCache()

const onTagCacheFreqChange = () => {
  // 从「自定义」切回预设时，用 cron 里能解析出的时间/星期回填控件，
  // 否则控件显示的时间与真正生效的 cron 会各说各话
  if (tagCacheForm.freq !== TAG_CACHE_FREQ_CUSTOM) {
    const parsed = parseTagCacheCron(tagCacheForm.refreshCron)
    if (parsed) {
      tagCacheForm.time = parsed.time
      if (parsed.weekdays.length) tagCacheForm.weekdays = [...parsed.weekdays]
    }
  }
  syncCronFromControls()
  saveTagCache()
}

const onTagCacheTimeChange = (value) => {
  // el-time-picker 的 change 只在确认选择后触发，不是实时输入
  if (value) tagCacheForm.time = value
  syncCronFromControls()
  saveTagCache()
}

const onTagCacheWeekdayChange = () => {
  syncCronFromControls()
  saveTagCache()
}

// 自定义 cron：只在 blur / 回车时保存。挂到 input 上会让半截表达式（如 "0 5"）
// 直接打后端 → validator 422 + 回滚，输入过程被反复打断。
// 用 keydown.enter（ElInput 显式 emit 的 keydown）而不是 keyup，后者要靠冒泡穿透组件根节点。
// 也不在提交时改 freq：用户进「自定义」就是想手写表达式，自动翻回预设反而是惊喜。
const onTagCacheCronCommit = () => {
  tagCacheForm.refreshCron = tagCacheForm.refreshCron.trim()
  saveTagCache()
}

// 长按定时器
const LONG_PRESS_DURATION = 500
let longPressTimer = null

const startLongPress = () => {
  longPressTimer = setTimeout(async () => {
    longPressTimer = null
    try {
      await ElMessageBox.confirm(
        '全量更新将清空现有标签缓存并重新获取所有标签，此操作不可恢复。是否继续？',
        '全量更新确认',
        { confirmButtonText: '确定', cancelButtonText: '取消', type: 'warning' }
      )
    } catch {
      return
    }
    
    refreshingTags.value = true
    try {
      const result = await tagCacheApi.refreshTags({ full_refresh: true, limit: 0 })
      ElMessage.success(`全量刷新已启动，预计获取 ${result.data.total_updated || '大量'} 标签`)
      await loadCacheStats()
    } catch (error) {
      ElMessage.error('全量更新失败')
    } finally {
      refreshingTags.value = false
    }
  }, LONG_PRESS_DURATION)
}

const endLongPress = () => {
  if (longPressTimer) {
    clearTimeout(longPressTimer)
    longPressTimer = null
  }
}

const loadCacheStats = async () => {
  try {
    const [tagsRes, artistsRes] = await Promise.all([
      tagCacheApi.getTagsStats(),
      tagCacheApi.getArtistsStats()
    ])
    tagStats.value = tagsRes.data || {}
    artistStats.value = artistsRes.data || {}
  } catch (error) {
    console.error('Load cache stats error:', error)
  }
}

const handleRefreshTags = async () => {
  // 长按（touch 场景下 touchstart 后未必有 touchend）触发全量更新时，
  // 点击事件可能随后也触发一次增量更新 → 用长按计时器做互斥保护。
  if (longPressTimer) {
    clearTimeout(longPressTimer)
    longPressTimer = null
    return
  }

  refreshingTags.value = true
  try {
    const result = await tagCacheApi.refreshTags({ after_id: tagStats.value.max_id || 0 })
    ElMessage.success(`标签增量更新完成: 更新了 ${result.data.total_updated} 条 (最新ID: ${result.data.last_id})`)
    await loadCacheStats()
  } catch (error) {
    ElMessage.error('标签更新失败')
  } finally {
    refreshingTags.value = false
  }
}

const handleRefreshArtists = async () => {
  refreshingArtists.value = true
  try {
    const result = await tagCacheApi.refreshArtists(refreshArtistsParams.value)
    // 后端异步处理时 data 为 null，显示 message 即可
    if (result.data) {
      ElMessage.success(`艺术家更新完成: 更新了 ${result.data.total_updated} 条 (共 ${result.data.pages_done} 页)`)
    } else {
      ElMessage.success(result.message || '艺术家刷新任务已启动')
    }
    await loadCacheStats()
  } catch (error) {
    ElMessage.error('艺术家更新失败')
  } finally {
    // 必须复位 refreshingArtists（不是 refreshingTags）：
    // refreshingArtists 绑在「更新艺术家」按钮的 :loading 上，不复位会让它永久转圈且 disabled。
    refreshingArtists.value = false
  }
}

// 防修改检测状态
const originalElements = new Map()
let protectionInterval = null
let devToolsOpen = false

// 保存关键元素的原始内容
const saveOriginalContent = () => {
  const elements = document.querySelectorAll('.about-title, .about-version, .about-desc, .github-link')
  elements.forEach((el, index) => {
    originalElements.set(index, {
      content: el.innerHTML,
      attributes: el.getAttribute('class'),
      style: el.getAttribute('style')
    })
  })
}

// 检测开发者工具
// console.log 探针状态：防止 setInterval 周期内重复包裹（旧实现只在 logCalled
// 时还原，探针未被调用就永久挂着一层 wrapper，每个 tick 再套一层 → 无限嵌套泄漏）
let devToolsLogProbe = null
const detectDevTools = () => {
  const threshold = 160
  const widthThreshold = window.outerWidth - window.innerWidth > threshold
  const heightThreshold = window.outerHeight - window.innerHeight > threshold
  
  if (widthThreshold || heightThreshold) {
    return true
  }
  
  // 检测 console.log 劫持（已有探针在探测中则跳过，避免嵌套包裹）
  if (devToolsLogProbe) {
    return false
  }
  const originalLog = console.log
  devToolsLogProbe = originalLog
  console.log = function(...args) {
    return originalLog.apply(console, args)
  }
  setTimeout(() => {
    // 无条件还原（旧实现仅在探针被调用时还原 → 未被调用时 wrapper 永久残留并逐层嵌套）
    if (devToolsLogProbe) {
      console.log = originalLog
      devToolsLogProbe = null
    }
  }, 1000)
  
  return false
}

// 启动防护
const startProtection = () => {
  // 保存初始状态
  saveOriginalContent()
  
  // 定期检测元素变化
  protectionInterval = setInterval(() => {
    // 检测开发者工具
    if (detectDevTools() && !devToolsOpen) {
      devToolsOpen = true
      tamperDetected.value = true
    }
    
    // 检测元素内容变化
    const elements = document.querySelectorAll('.about-title, .about-version, .about-desc, .github-link')
    elements.forEach((el, index) => {
      const original = originalElements.get(index)
      if (original) {
        const currentContent = el.innerHTML
        const currentClass = el.getAttribute('class')
        const currentStyle = el.getAttribute('style')
        
        if (currentContent !== original.content || 
            currentClass !== original.attributes || 
            currentStyle !== original.style) {
          // 恢复原始内容
          el.innerHTML = original.content
          el.setAttribute('class', original.attributes)
          if (original.style) {
            el.setAttribute('style', original.style)
          } else {
            el.removeAttribute('style')
          }
          tamperDetected.value = true
        }
      }
    })
  }, 500)
}

// 停止防护
const stopProtection = () => {
  if (protectionInterval) {
    clearInterval(protectionInterval)
    protectionInterval = null
  }
}

// 禁用右键
const disableContextMenu = (e) => {
  if (activeMenu.value === 'about') {
    e.preventDefault()
    return false
  }
}

// 监听键盘事件
const handleKeyDown = (e) => {
  if (activeMenu.value !== 'about') return
  
  // 禁用 F12
  if (e.key === 'F12') {
    e.preventDefault()
    return false
  }
  
  // 禁用 Ctrl+Shift+I / Ctrl+Shift+J / Ctrl+Shift+C
  if (e.ctrlKey && e.shiftKey && ['I', 'J', 'C'].includes(e.key)) {
    e.preventDefault()
    return false
  }
  
  // 禁用 Ctrl+U (查看源码)
  if (e.ctrlKey && e.key === 'u') {
    e.preventDefault()
    return false
  }
}

const loadConfig = async () => {
  try {
    const response = await api.get('/config')
    const config = response.data
    apiConfig.value = {
      retry_times: config.yande_api.retry,
      timeout: config.yande_api.timeout,
      proxy_enable: config.yande_api.proxy_enable ?? null,
      proxy: config.yande_api.proxies?.http || '',
      headers: config.yande_api.headers || {}
    }
    downloaderConfig.value = {
      thread_num: config.downloader.thread_num,
      max_concurrent_tasks: config.downloader.max_concurrent_tasks,
      chunk_size: Math.round(config.downloader.chunk_size / 1024),  // 字节 -> KB
      split_size: Math.round(config.downloader.split_size / (1024 * 1024)),  // 字节 -> MB
      retry_times: config.downloader.retry_times,
      verify_md5: config.downloader.verify_md5 ?? true
    }
    databaseConfig.value = config.database
    // DLNA 配置：缺失字段用默认值兜底（response.data.dlna 缺失时也回落到默认值）
    const dlna = config.dlna || {}
    dlnaConfig.enabled = dlna.enabled ?? DLNA_DEFAULTS.enabled
    dlnaConfig.device_name = dlna.device_name ?? DLNA_DEFAULTS.device_name
    dlnaConfig.port = dlna.port ?? DLNA_DEFAULTS.port
    dlnaConfig.advertise_ip = dlna.advertise_ip ?? DLNA_DEFAULTS.advertise_ip
    dlnaConfig.rating_mode = Array.isArray(dlna.rating_mode)
      ? [...dlna.rating_mode]
      : [...DLNA_DEFAULTS.rating_mode]
    dlnaConfig.media_source = dlna.media_source ?? DLNA_DEFAULTS.media_source
    dlnaConfig.max_items_per_container = dlna.max_items_per_container ?? DLNA_DEFAULTS.max_items_per_container
  } catch (error) {
    ElMessage.error('加载配置失败')
  }
}

const saveApiConfig = async () => {
  saving.value = true
  try {
    const payload = {
      retry: apiConfig.value.retry_times,
      timeout: apiConfig.value.timeout,
      proxy_enable: apiConfig.value.proxy_enable,
      proxies: {
        http: apiConfig.value.proxy,
        https: apiConfig.value.proxy
      },
      headers: apiConfig.value.headers
    }
    await api.put('/config/api', payload)
    ElMessage.success('API配置保存成功')
  } catch (error) {
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}

async function saveHeaders(newHeaders) {
  saving.value = true
  try {
    await api.put('/config/api', {
      retry: apiConfig.value.retry_times,
      timeout: apiConfig.value.timeout,
      proxy_enable: apiConfig.value.proxy_enable,
      proxies: {
        http: apiConfig.value.proxy,
        https: apiConfig.value.proxy
      },
      headers: newHeaders
    })
    apiConfig.value.headers = newHeaders
    ElMessage.success('请求头已更新')
  } catch (e) {
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}

const saveDownloaderConfig = async () => {
  saving.value = true
  try {
    const payload = {
      thread_num: downloaderConfig.value.thread_num,
      max_concurrent_tasks: downloaderConfig.value.max_concurrent_tasks,
      chunk_size: downloaderConfig.value.chunk_size * 1024,  // KB -> 字节
      split_size: downloaderConfig.value.split_size * 1024 * 1024,  // MB -> 字节
      retry_times: downloaderConfig.value.retry_times,
      verify_md5: downloaderConfig.value.verify_md5
    }
    await api.put('/config/downloader', payload)
    ElMessage.success('下载器配置保存成功')
  } catch (error) {
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}

const saveDatabaseConfig = async () => {
  saving.value = true
  try {
    await api.put('/config/database', databaseConfig.value)
    ElMessage.success('数据库配置保存成功')
  } catch (error) {
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}

const saveDlnaConfig = async () => {
  saving.value = true
  try {
    const payload = {
      enabled: dlnaConfig.enabled,
      device_name: dlnaConfig.device_name,
      port: dlnaConfig.port,
      advertise_ip: dlnaConfig.advertise_ip,
      // 空列表合法：全不选时原样保存 []（后端运行时等价仅 Safe）
      rating_mode: Array.isArray(dlnaConfig.rating_mode) ? [...dlnaConfig.rating_mode] : [],
      media_source: dlnaConfig.media_source,
      max_items_per_container: dlnaConfig.max_items_per_container,
    }
    await api.put('/config/dlna', payload)
    ElMessage.success('DLNA 配置保存成功')
  } catch (error) {
    ElMessage.error('保存失败：' + (error?.message || '未知错误'))
  } finally {
    saving.value = false
  }
}

const testConnection = async () => {
  testing.value = true
  try {
    const response = await api.post('/config/test-connection', databaseConfig.value)
    if (response.data.success) {
      ElMessage.success('数据库连接成功')
    } else {
      ElMessage.error(response.message)
    }
  } catch (error) {
    ElMessage.error('连接测试失败')
  } finally {
    testing.value = false
  }
}

// 分段重置：后端 /config/reset?section=xxx 是**按段**重置的
// （支持 api / downloader / database / favorites / tag_cache / dlna）。
// 每个分区各自提供「重置」入口，只重置本分区，避免在某个分区点重置误伤其它分区。
const RESET_SECTION_LABELS = {
  api: 'API 配置',
  downloader: '下载器配置',
  database: '数据库配置',
  dlna: 'DLNA 配置',
}

const resetConfig = async (section = 'database') => {
  const label = RESET_SECTION_LABELS[section] || '配置'
  try {
    await ElMessageBox.confirm(
      `确定要重置${label}吗？该分区的配置将恢复为默认值。`,
      '确认重置',
      { type: 'warning', confirmButtonText: '重置', cancelButtonText: '取消' }
    )
  } catch {
    // 用户取消
    return
  }
  try {
    await api.post(`/config/reset?section=${section}`)
    ElMessage.success(`${label}已重置`)
    await loadConfig()
  } catch (error) {
    ElMessage.error('重置失败')
  }
}

onMounted(async () => {
  loadConfig()
  // 等服务端配置落定后再刷新「回滚基准」：
  // 之前的初值只是 localStorage 兜底，用它回滚会把服务端的真实值改回去。
  // nextTick：等反向同步 watch 把服务端值回填进表单。
  await whenFavoritesConfigReady()
  await nextTick()
  syncFavoritesBaseline()
})

// 监听切换到高级功能时加载缓存统计
watch(activeMenu, (newVal, oldVal) => {
  if (newVal === 'about') {
    startProtection()
    document.addEventListener('contextmenu', disableContextMenu)
    document.addEventListener('keydown', handleKeyDown)
  } else {
    stopProtection()
    document.removeEventListener('contextmenu', disableContextMenu)
    document.removeEventListener('keydown', handleKeyDown)
  }
  if (newVal === 'advanced') {
    loadCacheStats()
    loadTagCacheConfig()
  }
  // 切走收藏夹分页 → 兜底提交未落盘的改动（离开前把改动存下来）
  if (oldVal === 'favorites' && newVal !== 'favorites') {
    flushFavorites()
  }
}, { immediate: false })

onUnmounted(() => {
  // 标签缓存走「选择即保存」，响应可能晚于卸载才回来：
  // 标记 disposed 后不再弹提示、不再回滚表单，避免对着已销毁的组件改状态
  tagCacheDisposed = true
  // 关闭配置弹窗（destroy-on-close）→ 兜底提交收藏夹配置。
  // 请求在组件销毁后仍会发出并落盘（模块级串行链不随组件销毁）。
  favoritesDisposed = true
  flushFavorites()
  stopProtection()
  document.removeEventListener('contextmenu', disableContextMenu)
  document.removeEventListener('keydown', handleKeyDown)
  if (mqlSegmented.removeEventListener) {
    mqlSegmented.removeEventListener('change', updateSegmentedDirection)
  } else {
    mqlSegmented.removeListener(updateSegmentedDirection)
  }
})
</script>

<style scoped>
/* 页面骨架：左侧菜单 + 右侧内容区。
   分区模板与专属样式已拆到 ./config/ 子组件；跨分区共享的表单/行布局样式
   在 ./config/config-shared.css（全局表，scoped 无法穿透兄弟子组件）。 */
.config-page {
  display: flex;
  height: 100%;
  width: 100%;
}

.config-menu {
  width: 140px;
  flex-shrink: 0;
  border-right: 1px solid var(--border-color);
  padding: 10px 0;
  background: var(--bg-secondary);
}

.menu-item {
  padding: 10px 15px;
  font-size: 13px;
  color: var(--text-secondary);
  cursor: pointer;
  transition: all 0.3s;
}

.menu-item:hover {
  color: #409EFF;
  background: var(--bg-primary);
}

.menu-item.active {
  color: #409EFF;
  background: #ecf5ff;
  border-right: 3px solid #409EFF;
}

.config-content {
  flex: 1;
  padding: 15px 20px;
  overflow-y: auto;
}

.config-section {
  max-width: 400px;
}

/* 移动端适配（页面布局部分；分区共享规则见 config-shared.css，分区专属见各子组件） */
@media screen and (max-width: 768px) {
  .config-page {
    flex-direction: column;
  }

  .config-menu {
    width: 100%;
    display: flex;
    flex-direction: row;
    overflow-x: auto;
    border-right: none;
    border-bottom: 1px solid var(--border-color);
    padding: 0;
    gap: 0;
  }

  .menu-item {
    flex-shrink: 0;
    padding: 12px 16px;
    border-right: none;
    border-bottom: 3px solid transparent;
  }

  .menu-item.active {
    border-right: none;
    border-bottom: 3px solid #409EFF;
    background: var(--bg-primary);
  }

  .config-content {
    padding: 12px;
    overflow-y: auto;
  }
}
</style>
