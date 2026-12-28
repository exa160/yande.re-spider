/**
 * AdvancedFilterPanel.vue — 高级筛选面板（纯展示子组件）
 *
 * 契约（来自源码 defineProps / defineEmits）：
 *   props : showAdvanced / mode / sourceMode / queryParams（必填）/ includeOnline
 *   emits : reset（重置按钮）
 *           apply（应用按钮）
 *           include-online-change（"是否展示在线内容" 选择变更）
 *
 * 实现说明（与任务描述略有出入，以源码为准）：
 *   "include online" 不是 el-switch，而是 el-radio-group（否 / 是 两个 el-radio-button），
 *   变更事件是 el-radio-group 的 change 事件 → 这里用带 change 的 radio-group stub 触发。
 *
 * 该组件不依赖 @/api，只用到 EP 子组件 → 全部 stub。
 */
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import AdvancedFilterPanel from './AdvancedFilterPanel.vue'

const elCollapseTransitionStub = {
  template: '<div class="el-collapse-transition-stub"><slot/></div>',
}

const elButtonStub = {
  template: '<button class="el-button-stub" @click="$emit(\'click\')"><slot/></button>',
  emits: ['click'],
}

const elInputStub = {
  template: '<input class="el-input-stub" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
  props: ['modelValue'],
  emits: ['update:modelValue'],
}

const elInputNumberStub = {
  template: '<input class="el-input-number-stub" type="number" :value="modelValue" @input="$emit(\'update:modelValue\', Number($event.target.value))" />',
  props: ['modelValue'],
  emits: ['update:modelValue'],
}

const elCheckboxButtonStub = {
  template: '<label class="el-checkbox-button-stub"><slot/></label>',
  props: ['modelValue', 'value', 'label'],
  emits: ['update:modelValue'],
}

// radio-group 的 change 由测试显式触发（模拟用户选中"是"）
const elRadioGroupStub = {
  template:
    '<div class="el-radio-group-stub" @click="$emit(\'change\', true)"><slot/></div>',
  props: ['modelValue'],
  emits: ['change'],
}

const elRadioButtonStub = {
  template: '<label class="el-radio-button-stub"><slot/></label>',
  props: ['label'],
}

const elSelectStub = {
  template: '<div class="el-select-stub"><slot/></div>',
  props: ['modelValue'],
  emits: ['update:modelValue'],
}

const elOptionStub = { template: '<div class="el-option-stub"><slot/></div>' }

const elDatePickerStub = {
  template: '<input class="el-date-picker-stub" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
  props: ['modelValue'],
  emits: ['update:modelValue'],
}

const makeQueryParams = () => ({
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

const factory = (props = {}) => mount(AdvancedFilterPanel, {
  props: {
    showAdvanced: true,
    mode: 'gallery',
    sourceMode: 'local',
    queryParams: makeQueryParams(),
    includeOnline: false,
    ...props,
  },
  global: {
    stubs: {
      'el-collapse-transition': elCollapseTransitionStub,
      'el-button': elButtonStub,
      'el-input': elInputStub,
      'el-input-number': elInputNumberStub,
      'el-checkbox-button': elCheckboxButtonStub,
      'el-radio-group': elRadioGroupStub,
      'el-radio-button': elRadioButtonStub,
      'el-select': elSelectStub,
      'el-option': elOptionStub,
      'el-date-picker': elDatePickerStub,
    },
  },
})

const findButtonByText = (wrapper, text) =>
  wrapper.findAll('button.el-button-stub').find(b => b.text() === text)

describe('AdvancedFilterPanel.vue', () => {
  it('点击「重置」触发 reset', async () => {
    const wrapper = factory()
    const btn = findButtonByText(wrapper, '重置')
    expect(btn).toBeTruthy()
    await btn.trigger('click')
    expect(wrapper.emitted('reset')).toBeTruthy()
  })

  it('点击「应用」触发 apply', async () => {
    const wrapper = factory()
    const btn = findButtonByText(wrapper, '应用')
    expect(btn).toBeTruthy()
    await btn.trigger('click')
    expect(wrapper.emitted('apply')).toBeTruthy()
  })

  it('include online 选择变更触发 include-online-change', async () => {
    const wrapper = factory({ mode: 'favorites-folder-detail', includeOnline: false })
    // 该行仅在 mode=favorites-folder-detail 渲染
    expect(wrapper.find('.include-online-row').exists()).toBe(true)
    await wrapper.find('.el-radio-group-stub').trigger('click')
    expect(wrapper.emitted('include-online-change')).toBeTruthy()
    expect(wrapper.emitted('include-online-change').at(-1)[0]).toBe(true)
  })

  it('showAdvanced=false 时不渲染面板内容', () => {
    const wrapper = factory({ showAdvanced: false })
    expect(wrapper.find('.advanced-panel').exists()).toBe(false)
    expect(wrapper.emitted('reset')).toBeFalsy()
  })

  it('mode != favorites-folder-detail 时不渲染"是否展示在线内容"行', () => {
    const wrapper = factory({ mode: 'gallery' })
    expect(wrapper.find('.include-online-row').exists()).toBe(false)
  })
})
