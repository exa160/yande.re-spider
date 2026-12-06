<template>
  <!-- 标签浏览面板（从 AdvancedQuery.vue 提取的自包含 UI 块）：
       tag-list（标签列表 + 收藏星标 + 选中态 + 统计）+ tag-type-tabs（类型过滤）
       + tag-search-bar（关键字搜索）。
       纯展示组件：数据加载 / 选中逻辑 / 收藏夹操作仍由父组件 AdvancedQuery 持有，
       通过 props 下行、emits 上行。 -->
  <div class="tag-list">
    <div
      v-for="tag in tagList"
      :key="tag.id"
      class="tag-item"
      :class="{ selected: selectedTags.includes(tag.name) }"
      @click="$emit('select-tag', tag)"
    >
      <el-icon
        class="tag-star"
        :class="{ starred: isTagFavorited(tag.name) }"
        :style="{ '--star-color': getTagColor(tag.type) }"
        @click.stop="$emit('favorite-tag', tag)"
      >
        <StarFilled v-if="isTagFavorited(tag.name)" />
        <Star v-else />
      </el-icon>
      <span class="tag-name" :style="{ color: getTagColor(tag.type) }">#{{ tag.name }}</span>
      <span class="tag-check" v-if="selectedTags.includes(tag.name)">
        <el-icon><Check /></el-icon>
      </span>
      <span class="tag-stats">
        <span v-if="sourceMode === 'local'" class="stat-local">
          本地 {{ tag.local_count || 0 }}
        </span>
        <span class="stat-remote">
          / yande {{ formatCount(tag.count) }}
        </span>
      </span>
    </div>
    <div v-if="tagList.length === 0" class="tag-empty">
      暂无标签
    </div>
  </div>
  <div class="tag-type-tabs">
    <span
      v-for="type in tagTypeOptions"
      :key="type.value"
      :class="{ active: selectedTagType === type.value }"
      class="tag-type-tab"
      @click="$emit('select-tag-type', type.value)"
    >
      <span class="type-dot" :style="{ backgroundColor: type.color }"></span>
      {{ type.label }}
    </span>
  </div>
  <div class="tag-search-bar">
    <el-input
      v-model="searchKeyword"
      placeholder="搜索标签..."
      size="small"
      clearable
      @input="$emit('tag-search')"
    >
      <template #prefix>
        <el-icon><Search /></el-icon>
      </template>
    </el-input>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { Search, Star, StarFilled, Check } from '@element-plus/icons-vue'

const props = defineProps({
  // 已加载的标签列表（父组件 loadTags 持有，含 count / local_count / type）
  tagList: { type: Array, default: () => [] },
  // 当前选中的标签名列表（输入框 chips 与列表选中态共用）
  selectedTags: { type: Array, default: () => [] },
  // 当前类型过滤（-1 = 全部）
  selectedTagType: { type: Number, default: 0 },
  // 搜索关键字（v-model:tag-search-keyword）
  tagSearchKeyword: { type: String, default: '' },
  // 'local' 时额外展示本地统计列
  sourceMode: { type: String, default: 'local' },
  // 收藏夹列表 —— 仅用于计算标签是否已被收藏（星标实心态）
  favoriteFolders: { type: Array, default: () => [] },
})

const emit = defineEmits([
  'select-tag',        // 点击标签项 → 父组件切换选中并触发搜索
  'favorite-tag',      // 点击星标 → 父组件收藏 / 取消收藏该标签
  'select-tag-type',   // 切换类型 tab → 父组件重新 loadTags
  'tag-search',        // 关键字变化（input 后）→ 父组件重新 loadTags
  'update:tagSearchKeyword',
])

// el-input v-model 代理：写操作转发给父组件（关键字状态归 AdvancedQuery 所有，
// loadTags / switchToTagsTab 等 vm 契约成员需要读它）
const searchKeyword = computed({
  get: () => props.tagSearchKeyword,
  set: (v) => emit('update:tagSearchKeyword', v),
})

const tagTypeOptions = [
  { label: '全部', value: -1, color: '#888' },
  { label: '通用', value: 0, color: '#ee8887' },
  { label: '艺术家', value: 1, color: '#cccc00' },
  { label: '版权', value: 3, color: '#D0D' },
  { label: '角色', value: 4, color: '#0A0' },
]

const TAG_TYPE_COLORS = {
  0: '#ee8887',  // 通用
  1: '#cccc00',  // 艺术家
  3: '#D0D',     // 版权
  4: '#0A0',     // 角色
}

const getTagColor = (type) => {
  return TAG_TYPE_COLORS[type] || TAG_TYPE_COLORS[0]
}

const formatCount = (count) => {
  if (count >= 1000) {
    return (count / 1000).toFixed(1) + 'k'
  }
  return count
}

// 标签是否已被某个收藏夹收藏（folder.tags 匹配标签名，兼容带 # 前缀写法）
const isTagFavorited = (tagName) => {
  return props.favoriteFolders.some(folder =>
    folder.tags === tagName || folder.tags === `#${tagName}`
  )
}
</script>

<style scoped>
/* 半透明滑块滚动条 */
.tag-list::-webkit-scrollbar {
  width: 6px;
  height: 6px;
}

.tag-list::-webkit-scrollbar-track {
  background: transparent;
}

.tag-list::-webkit-scrollbar-thumb {
  background: rgba(128, 128, 128, 0.3);
  border-radius: 3px;
}

.tag-list::-webkit-scrollbar-thumb:hover {
  background: rgba(128, 128, 128, 0.5);
}

.tag-list::-webkit-scrollbar-button {
  height: 0;
  display: block;
}

.tag-list::-webkit-scrollbar-track-piece {
  background: transparent;
}

.tag-list {
  -ms-overflow-style: none;
  scrollbar-width: thin;
}

/* 标签浏览 */
.tag-search-bar {
  padding: 8px 12px;
  border-top: 1px solid var(--border-color); /* 视觉上现在是底部，加顶部边框 */
}

.tag-type-tabs {
  display: flex;
  padding: 8px 12px;
  gap: 6px;
  border-top: 1px solid var(--border-color); /* 视觉上现在是底部，加顶部边框 */
  flex-wrap: wrap;
}

.tag-type-tab {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 4px 10px;
  border-radius: 12px;
  font-size: 12px;
  cursor: pointer;
  background: var(--bg-primary);
  color: var(--text-muted);
  transition: all 0.2s;
}

.tag-type-tab:hover {
  background: var(--bg-tertiary);
  color: var(--text-primary);
}

.tag-type-tab.active {
  background: var(--bg-tertiary);
  color: var(--text-primary);
}

.type-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.tag-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
}

.tag-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 6px;
  cursor: pointer;
  transition: background-color 0.2s;
}

.tag-item:hover {
  background: var(--bg-tertiary);
}

.tag-item.selected {
  background: var(--bg-tertiary);
  border: 1px solid var(--el-color-primary);
}

.tag-check {
  font-size: 14px;
  color: var(--el-color-primary);
  flex-shrink: 0;
}

.tag-star {
  font-size: 14px;
  color: var(--text-muted);
  cursor: pointer;
  transition: color 0.2s, transform 0.2s;
  flex-shrink: 0;
  opacity: 0.4; /* 未收藏时不显眼 */
}

.tag-star:hover {
  opacity: 0.8;
  color: var(--star-color, #E6A23C);
}

.tag-star.starred {
  opacity: 1;
  /* 与 tag-type-tabs 的 type-dot、tag-name 同色（按标签类型取色） */
  color: var(--star-color, #E6A23C);
  font-size: 15px; /* 实心星略大，更醒目 */
  transform: scale(1.05);
}

.tag-name {
  font-size: 13px;
  color: var(--text-primary);
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tag-stats {
  font-size: 11px;
  color: var(--text-muted);
}

.tag-stats .stat-local {
  color: #67C23A;
}

.tag-empty {
  text-align: center;
  padding: 24px 16px;
  color: var(--text-muted);
  font-size: 13px;
}
</style>