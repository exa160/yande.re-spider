/**
 * TagBrowsePanel.vue — 标签浏览面板（纯展示子组件）
 *
 * 契约（来自源码 defineProps / defineEmits）：
 *   props : tagList / selectedTags / selectedTagType / tagSearchKeyword
 *           / sourceMode / favoriteFolders
 *   emits : select-tag（点击标签项，带 tag 对象）
 *           favorite-tag（点击星标，带 tag 对象）
 *           select-tag-type（切换类型 tab，带类型 value）
 *           tag-search（关键字输入）
 *           update:tagSearchKeyword（v-model:tag-search-keyword 代理写回）
 *
 * 该组件不依赖 @/api，只用到 EP 的 el-icon / el-input 子组件 → 全部 stub。
 */
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import TagBrowsePanel from './TagBrowsePanel.vue'

const elIconStub = { template: '<i class="el-icon-stub"><slot/></i>' }

const elInputStub = {
  props: ['modelValue', 'placeholder'],
  emits: ['update:modelValue', 'input', 'keyup.enter'],
  template:
    '<input class="el-input-stub" :value="modelValue" :placeholder="placeholder"' +
    ' @input="$emit(\'update:modelValue\', $event.target.value); $emit(\'input\', $event.target.value)"' +
    ' @keyup.enter="$emit(\'keyup.enter\')" />',
}

const tagList = [
  { id: 1, name: 'cat_cute', count: 1234, local_count: 5, type: 0 },
  { id: 2, name: 'artist_a', count: 20, local_count: 1, type: 1 },
]

const factory = (props = {}) => mount(TagBrowsePanel, {
  props: { tagList, selectedTags: [], selectedTagType: -1, ...props },
  global: { stubs: { 'el-icon': elIconStub, 'el-input': elInputStub } },
})

describe('TagBrowsePanel.vue', () => {
  it('点击标签触发 select-tag（带 tag 对象）', async () => {
    const wrapper = factory()
    await wrapper.findAll('.tag-item')[0].trigger('click')
    expect(wrapper.emitted('select-tag')).toBeTruthy()
    const tag = wrapper.emitted('select-tag').at(-1)[0]
    expect(tag.name).toBe('cat_cute')
  })

  it('点击收藏星标触发 favorite-tag（不冒泡成 select-tag）', async () => {
    const wrapper = factory()
    await wrapper.findAll('.tag-star')[0].trigger('click')
    expect(wrapper.emitted('favorite-tag')).toBeTruthy()
    expect(wrapper.emitted('favorite-tag').at(-1)[0].name).toBe('cat_cute')
    // @click.stop —— 不应同时触发 select-tag
    expect(wrapper.emitted('select-tag')).toBeFalsy()
  })

  it('切换类型触发 select-tag-type（带类型 value）', async () => {
    const wrapper = factory()
    const tabs = wrapper.findAll('.tag-type-tab')
    // 顺序：全部(-1) / 通用(0) / 艺术家(1) / 版权(3) / 角色(4)
    await tabs[2].trigger('click')
    expect(wrapper.emitted('select-tag-type')).toBeTruthy()
    expect(wrapper.emitted('select-tag-type').at(-1)[0]).toBe(1)
  })

  it('关键字输入触发 tag-search 并写回 update:tagSearchKeyword', async () => {
    const wrapper = factory()
    await wrapper.find('input.el-input-stub').setValue('cat')
    expect(wrapper.emitted('tag-search')).toBeTruthy()
    expect(wrapper.emitted('update:tagSearchKeyword')).toBeTruthy()
    expect(wrapper.emitted('update:tagSearchKeyword').at(-1)[0]).toBe('cat')
  })

  it('选中态由 selectedTags 决定，收藏过的标签星标实心', () => {
    const wrapper = factory({
      selectedTags: ['cat_cute'],
      favoriteFolders: [{ id: 1, name: '#cat_cute', tags: 'cat_cute' }],
    })
    expect(wrapper.findAll('.tag-item')[0].classes()).toContain('selected')
    expect(wrapper.findAll('.tag-star')[0].classes()).toContain('starred')
  })
})
