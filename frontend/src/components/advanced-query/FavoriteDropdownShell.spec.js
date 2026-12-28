/**
 * FavoriteDropdownShell.vue — 收藏夹/Tags 下拉面板外壳（纯展示子组件）
 *
 * 契约（来自源码 defineProps / defineEmits）：
 *   props : width（必填 Number）/ activeTab / isInlineForm
 *   emits : set-tab（分段切换，带 'favorites' | 'tags'）
 *           subscribe（订阅当前按钮）
 *
 * 面板内容由默认 slot 提供（父组件把 FavoritePanel / TagBrowsePanel 放进来），
 * 这里用一段占位 slot 内容验证 slot 渲染。
 *
 * 该组件不依赖 @/api，只用到 EP 的 el-button → stub。
 */
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import FavoriteDropdownShell from './FavoriteDropdownShell.vue'

const elButtonStub = {
  template: '<button class="el-button-stub" @click="$emit(\'click\')"><slot/></button>',
  emits: ['click'],
}

const factory = (props = {}) => mount(FavoriteDropdownShell, {
  props: { width: 320, activeTab: 'favorites', ...props },
  slots: { default: '<div class="panel-slot-stub">panel content</div>' },
  global: { stubs: { 'el-button': elButtonStub } },
})

describe('FavoriteDropdownShell.vue', () => {
  it('渲染默认 slot 内容', () => {
    const wrapper = factory()
    expect(wrapper.find('.panel-slot-stub').exists()).toBe(true)
  })

  it('切换到「标签浏览」触发 set-tab(tags)', async () => {
    const wrapper = factory()
    const tabs = wrapper.findAll('.segment-item')
    expect(tabs.length).toBe(2)
    await tabs[1].trigger('click')
    expect(wrapper.emitted('set-tab')).toBeTruthy()
    expect(wrapper.emitted('set-tab').at(-1)[0]).toBe('tags')
  })

  it('切换到「我的收藏」触发 set-tab(favorites)', async () => {
    const wrapper = factory({ activeTab: 'tags' })
    await wrapper.findAll('.segment-item')[0].trigger('click')
    expect(wrapper.emitted('set-tab')).toBeTruthy()
    expect(wrapper.emitted('set-tab').at(-1)[0]).toBe('favorites')
  })

  it('activeTab 决定高亮的分段', () => {
    const wrapper = factory({ activeTab: 'tags' })
    const tabs = wrapper.findAll('.segment-item')
    expect(tabs[0].classes()).not.toContain('active')
    expect(tabs[1].classes()).toContain('active')
  })

  it('点击「订阅当前」触发 subscribe', async () => {
    const wrapper = factory()
    const btn = wrapper.find('button.el-button-stub')
    expect(btn.exists()).toBe(true)
    await btn.trigger('click')
    expect(wrapper.emitted('subscribe')).toBeTruthy()
  })

  it('isInlineForm=true 时隐藏 header（无分段切换 / 订阅按钮）', () => {
    const wrapper = factory({ isInlineForm: true })
    expect(wrapper.find('.panel-header').exists()).toBe(false)
    expect(wrapper.find('.segment-item').exists()).toBe(false)
  })
})
