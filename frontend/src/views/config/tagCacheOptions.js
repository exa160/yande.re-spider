// 标签缓存定时更新：频率预设常量与星期选项。
// Config.vue（cron 解析 / 生成 / 摘要逻辑）与 AdvancedFeaturesSection.vue（模板
// v-if / v-for）共用，抽成共享模块避免双份定义或层层透传 props。

export const TAG_CACHE_FREQ_DAILY = 'daily'
export const TAG_CACHE_FREQ_WEEKLY = 'weekly'
export const TAG_CACHE_FREQ_CUSTOM = 'custom'

// cron 周字段 0=周日 … 6=周六；UI 按「一…日」顺序展示，故显式给出顺序表
export const WEEKDAY_OPTIONS = [
  { value: 1, label: '一' },
  { value: 2, label: '二' },
  { value: 3, label: '三' },
  { value: 4, label: '四' },
  { value: 5, label: '五' },
  { value: 6, label: '六' },
  { value: 0, label: '日' },
]