/**
 * FavoritePanel.vue — 虚拟磁贴 prepend 测试（Task 16）
 *
 * 验证：
 * 1. enableMyFavorites=true 时 prepend「我的最爱」虚拟磁贴
 * 2. enableMyFavorites=false 时不 prepend
 * 3. enableRandomBrowse=true 时 prepend「随机浏览」虚拟磁贴
 * 4. enableRandomBrowse=false 时不 prepend
 * 5. 点击「我的最爱」虚拟磁贴 → router.push 包含 querySource=my-favorites
 * 6. 既有真实收藏夹 prop 仍可接收（folders / realFolders 兼容）
 * 7. 最近下载：第三个虚拟磁贴（顺序固定在末尾）+ 点击 emit 分支（设计文档 §2.2 / §4.4）
 *
 * 设计要点：
 * - useFavoritesConfig 是模块级 singleton（state 在 module scope 共享），
 *   不能用 vi.doMock 在测试间切换（vi.doMock 不会 re-run import-time side effects，
 *   且 module registry 不会 reset）。改用「直接 import 并 mutate ref.value」：
 *   state 已载入 → mutate ref.value → mount → 触发 computed 重算 → 断言。
 * - FolderTile 必须真实渲染（不能 stub），因为测试断言 `.virtual-tile.virtual-my-favorites`
 *   这个 class 是 FolderTile 在 isVirtual=true 分支渲染出来的。
 * - @/api 必须 mock 掉，否则 useFavoritesConfig 内部 GET /config/favorites 会真实发请求。
 * - vue-router 的 useRouter() 必须 mock 掉（注入 mock router 提供 push spy）。
 *   测试环境未安装 vue-router 插件，useRouter() 本身会抛 "No router provided"。
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { Clock, Timer } from '@element-plus/icons-vue'

// router mock：使用 router 仅用于 useRoute 上下文（FavoritePanel 已不再用 useRouter）
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn() }),
  useRoute: () => ({}),
  createRouter: vi.fn(),
  createWebHistory: vi.fn(),
}))

vi.mock('@/api', () => ({
  default: {
    get: vi.fn().mockResolvedValue({ data: {} }),
    put: vi.fn().mockResolvedValue({ data: {} }),
    post: vi.fn().mockResolvedValue({ data: {} }),
  },
}))

const { wakeDownloadStateMock } = vi.hoisted(() => ({ wakeDownloadStateMock: vi.fn() }))
vi.mock('@/composables/useDownloadState', () => ({
  useDownloadState: () => ({ wake: wakeDownloadStateMock }),
}))

const FavoritePanel = (await import('./FavoritePanel.vue')).default
const { useFavoritesConfig } = await import('@/composables/useFavoritesConfig')
const api = (await import('@/api')).default

// Element Plus stubs（与项目其他 spec 保持一致）
const elementStubs = {
  'el-icon': { template: '<i class="el-icon-stub"><slot/></i>' },
  'el-tag': { template: '<span class="el-tag-stub"><slot/></span>' },
  'el-button': {
    props: ['disabled', 'title', 'loading', 'type', 'circle', 'text'],
    emits: ['click'],
    template: '<button class="el-button-stub" :disabled="disabled" :title="title" @click="$emit(\'click\', $event)"><slot/></button>',
  },
  'el-input': {
    props: ['modelValue', 'placeholder'],
    emits: ['update:modelValue', 'input', 'keydown.enter'],
    template: `<input
      class="el-input-stub"
      :value="modelValue"
      :placeholder="placeholder"
      @input="$emit('update:modelValue', $event.target.value); $emit('input', $event.target.value)"
      @keydown.enter="$emit('keydown.enter', $event)"
    />`,
  },
  'el-form': { template: '<form><slot/></form>' },
  'el-form-item': { template: '<div class="el-form-item-stub"><slot/></div>' },
  'el-radio-group': { template: '<div><slot/></div>' },
  'el-radio': { template: '<div><slot/></div>' },
  'el-checkbox-group': { template: '<div><slot/></div>' },
  'el-checkbox': { template: '<div><slot/></div>' },
  'el-switch': { template: '<div><slot/></div>' },
  'el-popconfirm': { template: '<div><slot/></slot></div>' },
  'el-time-picker': { template: '<div></div>' },
  'el-input-number': { template: '<div></div>' },
}

const factory = (props = {}) =>
  mount(FavoritePanel, {
    props: { realFolders: [], colorOptions: ['#409EFF'], ...props },
    global: {
      stubs: elementStubs,
    },
  })

beforeEach(() => {
  // 每个测试前重置 singleton 状态到已知值（避免跨测试 state 污染）
  const cfg = useFavoritesConfig()
  cfg.enableMyFavorites.value = false
  cfg.enableRandomBrowse.value = false
  cfg.enableRecentDownloads.value = false
  cfg.myFavoritesCount.value = 0
  cfg.recentDownloadsCount.value = 0
  wakeDownloadStateMock.mockClear()
  // 注意：FavoritePanel 不再 router.push（URL 污染修复），故此处不验证 router.push 调用
})

describe('FavoritePanel.vue 虚拟磁贴 prepend', () => {
  it('enableMyFavorites=true 时 prepend「我的最爱」虚拟磁贴', async () => {
    const cfg = useFavoritesConfig()
    cfg.enableMyFavorites.value = true
    cfg.myFavoritesCount.value = 42

    const wrapper = factory()
    await flushPromises()

    expect(wrapper.text()).toContain('我的最爱')
    // virtual-tile 是 FolderTile 在 isVirtual=true 分支渲染的 class
    const myFavTile = wrapper.find('.virtual-tile.virtual-my-favorites')
    expect(myFavTile.exists()).toBe(true)
    // 角标显示总数
    expect(myFavTile.text()).toContain('42')
  })

  it('enableMyFavorites=false 时不 prepend「我的最爱」', async () => {
    const wrapper = factory()
    await flushPromises()

    expect(wrapper.find('.virtual-tile.virtual-my-favorites').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('我的最爱')
  })

  it('enableRandomBrowse=true 时 prepend「随机浏览」虚拟磁贴', async () => {
    const cfg = useFavoritesConfig()
    cfg.enableRandomBrowse.value = true

    const wrapper = factory()
    await flushPromises()

    expect(wrapper.text()).toContain('随机浏览')
    const randomTile = wrapper.find('.virtual-tile.virtual-random')
    expect(randomTile.exists()).toBe(true)
    // 角标固定 0（随机浏览没有"总数"概念）
    expect(randomTile.text()).toContain('0')
  })

  it('enableRandomBrowse=false 时不 prepend「随机浏览」', async () => {
    const wrapper = factory()
    await flushPromises()

    expect(wrapper.find('.virtual-tile.virtual-random').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('随机浏览')
  })

  it('点击「我的最爱」虚拟磁贴 → emit virtual-tile-click + emit virtual-tile-navigate（修复问题 3、5、9：URL 污染 + 重复点击失效）', async () => {
    const cfg = useFavoritesConfig()
    cfg.enableMyFavorites.value = true

    const wrapper = factory()
    await flushPromises()

    const myFavTile = wrapper.find('.virtual-tile.virtual-my-favorites')
    expect(myFavTile.exists()).toBe(true)
    await myFavTile.trigger('click')

    // emit 'virtual-tile-click' 让 AdvancedQuery 关闭弹窗
    expect(wrapper.emitted('virtual-tile-click')).toBeTruthy()
    expect(wrapper.emitted('virtual-tile-click').length).toBe(1)
    expect(wrapper.emitted('virtual-tile-click')[0][0].id).toBe('my-favorites')

    // emit 'virtual-tile-navigate' 让 Gallery handleSourceChange 强制刷新（绕过 vue-router 同 url 不发事件的限制）
    expect(wrapper.emitted('virtual-tile-navigate')).toBeTruthy()
    expect(wrapper.emitted('virtual-tile-navigate').length).toBe(1)
    expect(wrapper.emitted('virtual-tile-navigate')[0][0]).toBe('my-favorites')

    // 不再 router.push（修复问题 9：URL 污染 + 返回后我的收藏点击失效）
    //   之前的实现：router.push 同 url 写 querySource 到 URL → 用户切回 favorites 再点我的收藏 → vue-router 检测到同 url 不发事件 → 失效
    //   新实现：仅 emit，URL 保持干净（state 由 localStorage 持久化 + URL 仅作为分享链接初始入口）
  })

  it('点击「随机浏览」虚拟磁贴 → emit virtual-tile-click + emit virtual-tile-navigate', async () => {
    const cfg = useFavoritesConfig()
    cfg.enableRandomBrowse.value = true

    const wrapper = factory()
    await flushPromises()

    const randomTile = wrapper.find('.virtual-tile.virtual-random')
    expect(randomTile.exists()).toBe(true)
    await randomTile.trigger('click')

    // emit 'virtual-tile-click' 让 AdvancedQuery 关闭弹窗
    expect(wrapper.emitted('virtual-tile-click')).toBeTruthy()
    expect(wrapper.emitted('virtual-tile-click').length).toBe(1)
    expect(wrapper.emitted('virtual-tile-click')[0][0].id).toBe('random')

    // emit 'virtual-tile-navigate' 让 Gallery handleSourceChange 强制刷新
    expect(wrapper.emitted('virtual-tile-navigate')).toBeTruthy()
    expect(wrapper.emitted('virtual-tile-navigate').length).toBe(1)
    expect(wrapper.emitted('virtual-tile-navigate')[0][0]).toBe('random')
  })

  it('两个开关同时开启时 prepend 两个虚拟磁贴，按「我的最爱 → 随机浏览」顺序', async () => {
    const cfg = useFavoritesConfig()
    cfg.enableMyFavorites.value = true
    cfg.myFavoritesCount.value = 7
    cfg.enableRandomBrowse.value = true

    const wrapper = factory()
    await flushPromises()

    // 两个都存在
    expect(wrapper.find('.virtual-tile.virtual-my-favorites').exists()).toBe(true)
    expect(wrapper.find('.virtual-tile.virtual-random').exists()).toBe(true)

    // 顺序：我的最爱在前（prepend 顺序在 virtualTiles computed 里 hardcoded）
    const allVirtualTiles = wrapper.findAll('.virtual-tile')
    expect(allVirtualTiles.length).toBe(2)
    expect(allVirtualTiles[0].classes()).toContain('virtual-my-favorites')
    expect(allVirtualTiles[1].classes()).toContain('virtual-random')
  })

  it('真实收藏夹仍可通过 `folders` prop（旧 AdvancedQuery 调用方式）传入', async () => {
    const realFolders = [
      { id: 1, name: '真实收藏夹', color: '#409EFF', local_count: 5 },
    ]
    // 注意：传 folders（不是 realFolders），验证 fallback 兼容
    const wrapper = factory({ folders: realFolders, realFolders: undefined })
    await flushPromises()

    expect(wrapper.text()).toContain('真实收藏夹')
  })
})

// =============================================================================
// 最近下载磁贴（第三个虚拟磁贴）— 设计文档 §2.2 顺序 / §4.4 点击分支
// =============================================================================
describe('FavoritePanel.vue 最近下载虚拟磁贴', () => {
  it('enableRecentDownloads=true 时 prepend「最近下载」虚拟磁贴并显示角标', async () => {
    const cfg = useFavoritesConfig()
    cfg.enableRecentDownloads.value = true
    cfg.recentDownloadsCount.value = 66

    const wrapper = factory()
    await flushPromises()

    expect(wrapper.text()).toContain('最近下载')
    const tile = wrapper.find('.virtual-tile.virtual-recent-downloads')
    expect(tile.exists()).toBe(true)
    expect(tile.text()).toContain('66')
  })

  it('enableRecentDownloads=false 时不 prepend「最近下载」', async () => {
    const wrapper = factory()
    await flushPromises()

    expect(wrapper.find('.virtual-tile.virtual-recent-downloads').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('最近下载')
  })

  it('点击「最近下载」虚拟磁贴 → emit virtual-tile-click + emit virtual-tile-navigate', async () => {
    const cfg = useFavoritesConfig()
    cfg.enableRecentDownloads.value = true

    const wrapper = factory()
    await flushPromises()

    const tile = wrapper.find('.virtual-tile.virtual-recent-downloads')
    expect(tile.exists()).toBe(true)
    await tile.trigger('click')

    expect(wrapper.emitted('virtual-tile-click')).toBeTruthy()
    expect(wrapper.emitted('virtual-tile-click').length).toBe(1)
    expect(wrapper.emitted('virtual-tile-click')[0][0].id).toBe('recent-downloads')

    expect(wrapper.emitted('virtual-tile-navigate')).toBeTruthy()
    expect(wrapper.emitted('virtual-tile-navigate').length).toBe(1)
    expect(wrapper.emitted('virtual-tile-navigate')[0][0]).toBe('recent-downloads')
  })

  it('三个开关全开时按「我的最爱 → 随机浏览 → 最近下载」顺序渲染（最近下载在末尾）', async () => {
    const cfg = useFavoritesConfig()
    cfg.enableMyFavorites.value = true
    cfg.myFavoritesCount.value = 7
    cfg.enableRandomBrowse.value = true
    cfg.enableRecentDownloads.value = true
    cfg.recentDownloadsCount.value = 3

    const wrapper = factory()
    await flushPromises()

    const allVirtualTiles = wrapper.findAll('.virtual-tile')
    expect(allVirtualTiles.length).toBe(3)
    expect(allVirtualTiles[0].classes()).toContain('virtual-my-favorites')
    expect(allVirtualTiles[1].classes()).toContain('virtual-random')
    expect(allVirtualTiles[2].classes()).toContain('virtual-recent-downloads')
  })
})

// =============================================================================
// 数量展示口径：只有在线（yande）模式展示 online_count，
// 本地 / 收藏夹 / 虚拟视图一律展示 local_count。
// =============================================================================
describe('FavoritePanel.vue 收藏夹数量展示口径', () => {
  const folder = {
    id: 901,
    name: 'count_folder',
    tags: 'count_tag',
    local_count: 123,
    online_count: 456,
    schedule_enabled: false,
  }

  const countText = async (sourceMode) => {
    const wrapper = factory({ realFolders: [folder], sourceMode })
    await flushPromises()
    return wrapper.find('.folder-count').text()
  }

  it('在线模式（yande）展示 online_count', async () => {
    expect(await countText('yande')).toBe('456')
  })

  it('本地模式展示 local_count', async () => {
    expect(await countText('local')).toBe('123')
  })

  it('收藏夹模式展示 local_count（不再落到 online 分支）', async () => {
    expect(await countText('favorites')).toBe('123')
  })

  it('虚拟视图（我的最爱 / 随机浏览 / 最近下载）展示 local_count', async () => {
    expect(await countText('my-favorites')).toBe('123')
    expect(await countText('random')).toBe('123')
    expect(await countText('recent-downloads')).toBe('123')
  })
})

// =============================================================================
// 徽章与定时任务开关解绑：
// - 上次执行时间只要存在就展示（手动执行同样会写入）
// - 图标区分触发来源：Clock=定时任务，Timer=手动执行
// - 编辑面板的「同步游标」行不随开关隐藏
// =============================================================================
describe('FavoritePanel.vue 调度徽章/游标与 schedule_enabled 解绑', () => {
  const recent = new Date(Date.now() - 3600 * 1000).toISOString()
  const baseFolder = {
    id: 902,
    name: 'badge_folder',
    tags: 'badge_tag',
    local_count: 1,
    last_synced_id: 4321,
    last_scheduled_at: recent,
    last_schedule_status: 'success',
  }

  it('定时任务关闭时仍展示上次执行时间，并用 Timer 图标', async () => {
    const wrapper = factory({
      realFolders: [{ ...baseFolder, schedule_enabled: false }],
    })
    await flushPromises()

    const badge = wrapper.find('.schedule-badge')
    expect(badge.exists()).toBe(true)
    expect(badge.text()).toContain('小时前')
    expect(badge.findComponent(Timer).exists()).toBe(true)
    expect(badge.findComponent(Clock).exists()).toBe(false)
    // 游标徽章同样不依赖开关
    expect(wrapper.find('.cursor-badge').text()).toContain('#4321')
  })

  it('定时任务开启时保持 Clock 图标', async () => {
    const wrapper = factory({
      realFolders: [{ ...baseFolder, schedule_enabled: true }],
    })
    await flushPromises()

    const badge = wrapper.find('.schedule-badge')
    expect(badge.findComponent(Clock).exists()).toBe(true)
    expect(badge.findComponent(Timer).exists()).toBe(false)
  })

  it('从未执行过（last_scheduled_at 为空）时不展示时间徽章', async () => {
    const wrapper = factory({
      realFolders: [{ ...baseFolder, last_scheduled_at: null }],
    })
    await flushPromises()

    expect(wrapper.find('.schedule-badge').exists()).toBe(false)
  })

  it('编辑面板关闭定时任务时仍展示「同步游标」行', async () => {
    const folder = { ...baseFolder, schedule_enabled: false }
    const wrapper = factory({ realFolders: [folder] })
    await flushPromises()

    wrapper.vm.openEdit(folder)
    await flushPromises()

    // el-form-item stub 不渲染 label，「上次同步至」即游标行内容
    expect(wrapper.text()).toContain('上次同步至')
    expect(wrapper.text()).toContain('#4321')
  })
})

describe('FavoritePanel.vue 手动立即执行', () => {
  it('立即执行成功后调用 wake()，让空闲的下载轮询重新发现后端任务', async () => {
    const folder = {
      id: 903,
      name: 'run_now_folder',
      tags: 'run_now_tag',
      local_count: 0,
      schedule_enabled: false,
    }
    const wrapper = factory({ realFolders: [folder] })
    await flushPromises()

    const triggerBtn = wrapper.find('.folder-trigger-btn')
    expect(triggerBtn.exists()).toBe(true)
    await triggerBtn.trigger('click')
    await flushPromises()

    expect(wrapper.emitted('triggered')).toBeTruthy()
    expect(wakeDownloadStateMock).toHaveBeenCalledTimes(1)
  })
})

describe('FavoritePanel.vue 同步游标编辑', () => {
  const baseFolder = {
    id: 904,
    name: 'cursor_folder',
    tags: 'cursor_tag',
    local_count: 0,
    schedule_enabled: false,
    last_synced_id: 4321,
  }

  const openEdit = async (wrapper, folder = baseFolder) => {
    wrapper.vm.openEdit(folder)
    await flushPromises()
  }

  beforeEach(() => {
    api.get.mockReset()
    api.get.mockResolvedValue({ data: { preview_images: [] } })
  })

  it('默认保持原展示样式并隐藏四个小按钮，点击游标后才进入编辑', async () => {
    const wrapper = factory({ realFolders: [baseFolder] })
    await openEdit(wrapper)

    expect(wrapper.text()).toContain('上次同步至')
    expect(wrapper.text()).toContain('#4321')
    expect(wrapper.find('.sync-cursor-btn').exists()).toBe(false)
    expect(wrapper.find('.sync-cursor-input').exists()).toBe(false)

    await wrapper.find('.sync-cursor-value').trigger('click')

    expect(wrapper.findAll('.sync-cursor-btn')).toHaveLength(4)
    expect(wrapper.find('.sync-cursor-input').exists()).toBe(true)
  })

  it('未初始化仍按原样式展示，点击后可以自定义起始游标并确认', async () => {
    const folder = { ...baseFolder, last_synced_id: null }
    const wrapper = factory({ realFolders: [folder] })
    await openEdit(wrapper, folder)

    expect(wrapper.text()).toContain('未初始化')
    expect(wrapper.find('.sync-cursor-btn').exists()).toBe(false)

    await wrapper.find('.sync-cursor-value').trigger('click')
    const input = wrapper.find('.sync-cursor-input')
    await input.setValue('5555')
    await wrapper.find('button[title="确认编辑"]').trigger('click')
    await flushPromises()

    expect(wrapper.emitted('update-cursor')).toBeTruthy()
    expect(wrapper.emitted('update-cursor').at(-1)[0]).toMatchObject({
      value: 5555,
    })
    expect(wrapper.find('.sync-cursor-btn').exists()).toBe(false)
  })

  it('已初始化时修改数字并确认，发送新游标值', async () => {
    const wrapper = factory({ realFolders: [baseFolder] })
    await openEdit(wrapper)

    await wrapper.find('.sync-cursor-value').trigger('click')
    await wrapper.find('.sync-cursor-input').setValue('7777')
    await wrapper.find('button[title="确认编辑"]').trigger('click')
    await flushPromises()

    expect(wrapper.emitted('update-cursor').at(-1)[0]).toMatchObject({
      value: 7777,
    })
    expect(wrapper.find('.sync-cursor-btn').exists()).toBe(false)
  })

  it('取消编辑恢复原值且不发送更新事件', async () => {
    const wrapper = factory({ realFolders: [baseFolder] })
    await openEdit(wrapper)

    await wrapper.find('.sync-cursor-value').trigger('click')
    await wrapper.find('.sync-cursor-input').setValue('9999')
    await wrapper.find('button[title="取消编辑"]').trigger('click')
    await flushPromises()

    expect(wrapper.emitted('update-cursor')).toBeFalsy()
    expect(wrapper.text()).toContain('#4321')
    expect(wrapper.find('.sync-cursor-btn').exists()).toBe(false)
  })

  it('M 获取本地最新后填入并直接确认', async () => {
    api.get.mockResolvedValueOnce({
      data: { preview_images: [{ id: 1269815 }] },
    })
    const wrapper = factory({ realFolders: [baseFolder] })
    await openEdit(wrapper)

    await wrapper.find('.sync-cursor-value').trigger('click')
    await wrapper.find('button[title="获取本地最新并填入确定"]').trigger('click')
    await flushPromises()

    expect(api.get).toHaveBeenCalledWith(
      expect.stringContaining('/favorites/904/preview?')
    )
    expect(wrapper.emitted('update-cursor').at(-1)[0]).toMatchObject({
      value: 1269815,
    })
    expect(wrapper.find('.sync-cursor-btn').exists()).toBe(false)
  })

  it('R 需要二次点击才清除，首次点击显示跟随鼠标的确认气泡', async () => {
    const wrapper = factory({ realFolders: [baseFolder] })
    await openEdit(wrapper)

    await wrapper.find('.sync-cursor-value').trigger('click')
    const clearBtn = wrapper.findAll('.sync-cursor-btn').at(3)
    expect(clearBtn.attributes('title')).toBe('游标清除，将全量重扫获取缺漏图片。')

    await clearBtn.trigger('click', { clientX: 200, clientY: 180 })
    await flushPromises()
    expect(wrapper.emitted('reset-sync')).toBeFalsy()
    expect(wrapper.findAll('.sync-cursor-btn').at(3).attributes('title'))
      .toBe('再次点击确认：游标清除，将全量重扫获取缺漏图片。')
    const hint = document.body.querySelector('.cursor-reset-hint')
    expect(hint).not.toBeNull()
    expect(hint.textContent.trim()).toBe('再次点击确认清除')
    expect(hint.style.left).toBe('200px')
    expect(hint.style.top).toBe('180px')

    window.dispatchEvent(new MouseEvent('mousemove', { clientX: 320, clientY: 240 }))
    await flushPromises()
    expect(hint.style.left).toBe('320px')
    expect(hint.style.top).toBe('240px')

    await wrapper.findAll('.sync-cursor-btn').at(3).trigger('click')
    await flushPromises()
    expect(wrapper.emitted('reset-sync')).toBeTruthy()
    expect(wrapper.emitted('reset-sync').at(-1)[0]).toMatchObject({ id: 904 })
    expect(wrapper.find('.sync-cursor-btn').exists()).toBe(false)
    expect(document.body.querySelector('.cursor-reset-hint')).toBeNull()
    wrapper.unmount()
  })
})
