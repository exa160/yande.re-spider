/**
 * SearchInputBar.vue — 一级搜索输入框（纯展示子组件）
 *
 * 契约（来自源码 defineProps / defineEmits）：
 *   props : searchText / selectedTags / selectedFavorite / virtualFavorite
 *           / lockFavoriteChip / placeholder
 *   emits : update:searchText（v-model 代理写回）
 *           tag-input（回车）
 *           remove-tag（chip 的 X）
 *           clear-favorite（收藏夹 chip 的 X）
 *           input-change（输入事件）
 *
 * 该组件不依赖 @/api，也不直接 import element-plus（只用 @element-plus/icons-vue 的
 * 图标组件），因此这里只需把用到的 EP 子组件 stub 成最小可用 DOM。
 */
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import SearchInputBar from './SearchInputBar.vue'

const elIconStub = { template: '<i class="el-icon-stub"><slot/></i>' }

const elInputStub = {
  props: ['modelValue', 'placeholder'],
  emits: ['update:modelValue', 'input', 'keyup.enter'],
  template:
    '<input class="el-input-stub" :value="modelValue" :placeholder="placeholder"' +
    ' @input="$emit(\'update:modelValue\', $event.target.value); $emit(\'input\', $event.target.value)"' +
    ' @keyup.enter="$emit(\'keyup.enter\')" />',
}

const factory = (props = {}) => mount(SearchInputBar, {
  props: { searchText: '', ...props },
  global: { stubs: { 'el-icon': elIconStub, 'el-input': elInputStub } },
})

describe('SearchInputBar.vue', () => {
  it('输入文本后触发 update:searchText（v-model 代理写回父组件）', async () => {
    const wrapper = factory()
    await wrapper.find('input.el-input-stub').setValue('hello')
    expect(wrapper.emitted('update:searchText')).toBeTruthy()
    expect(wrapper.emitted('update:searchText').at(-1)[0]).toBe('hello')
  })

  it('回车触发 tag-input（输入转标签由父组件处理）', async () => {
    const wrapper = factory()
    await wrapper.find('input.el-input-stub').trigger('keyup.enter')
    expect(wrapper.emitted('tag-input')).toBeTruthy()
    expect(wrapper.emitted('tag-input').at(-1)).toEqual([])
  })

  it('删除 chip 触发 remove-tag（带 tag 名）', async () => {
    const wrapper = factory({ selectedTags: ['cat_cute'] })
    const close = wrapper.find('.input-tag-close')
    expect(close.exists()).toBe(true)
    await close.trigger('click')
    expect(wrapper.emitted('remove-tag')).toBeTruthy()
    expect(wrapper.emitted('remove-tag').at(-1)[0]).toBe('cat_cute')
  })

  it('清空收藏触发 clear-favorite（收藏夹 chip 的 X）', async () => {
    const wrapper = factory({ selectedFavorite: { id: 1, name: 'fav', tags: 'cat' } })
    const close = wrapper.find('.input-tag-close')
    expect(close.exists()).toBe(true)
    await close.trigger('click')
    expect(wrapper.emitted('clear-favorite')).toBeTruthy()
  })

  it('lockFavoriteChip=true 时收藏夹 chip 不可关闭（不触发 clear-favorite）', async () => {
    const wrapper = factory({
      selectedFavorite: { id: 1, name: 'fav', tags: 'cat' },
      lockFavoriteChip: true,
    })
    expect(wrapper.find('.lock-icon').exists()).toBe(true)
    expect(wrapper.find('.input-tag-close').exists()).toBe(false)
  })

  it('关键字变化触发 input-change', async () => {
    const wrapper = factory()
    await wrapper.find('input.el-input-stub').setValue('keyword')
    expect(wrapper.emitted('input-change')).toBeTruthy()
    expect(wrapper.emitted('input-change').at(-1)[0]).toBe('keyword')
  })

  it('placeholder 由父组件传入', () => {
    const wrapper = factory({ placeholder: '输入标签搜索' })
    expect(wrapper.find('input.el-input-stub').attributes('placeholder')).toBe('输入标签搜索')
  })
})
