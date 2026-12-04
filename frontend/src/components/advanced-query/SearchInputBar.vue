<template>
  <!-- 一级搜索输入框（从 AdvancedQuery.vue 提取的自包含 UI 块）：
       搜索图标 + 输入框前缀 chips（虚拟 favorite / 收藏夹 / 选中标签）+ 文本输入。
       纯展示组件：selectedTags / selectedFavorite / searchText 等状态与
       handleTagInput / removeInputTag / clearSelectedFavorite / handleSearchInputChange
       等动作仍由 AdvancedQuery 持有，通过 props 下行、emits 上行。 -->
  <div class="search-input-wrapper" :class="{ 'has-input-tags': hasInputTags }">
    <el-icon class="search-icon"><Search /></el-icon>
    <!-- 输入框前缀：选中的标签 -->
    <div class="input-tags-container" v-if="hasInputTags">
      <div class="input-tags-wrapper">
        <!-- 虚拟 favorite chip（我的最爱 / 随机浏览）：
             锁定的上下文标识（🔒 不可关闭），返回由 BackButton 触发。
             与 favorites folder-detail 的 selectedFavorite chip 视觉一致
             （都是锁定的 chip，让用户知道当前在某个收藏夹上下文里）。
             与 selectedFavorite 互斥：favorites → 虚拟视图 时 handleSourceChange
             已 _clearSelectedFavoriteNoSearch 清空 selectedFavorite。 -->
        <span
          v-if="virtualFavorite"
          class="input-tag favorite-tag virtual-favorite-tag"
        >
          <span class="input-tag-text" :title="'★ ' + virtualFavorite.name">★ {{ virtualFavorite.name }}</span>
          <span class="lock-icon" title="锁定虚拟收藏夹">🔒</span>
        </span>
        <span
          v-else-if="selectedFavorite"
          class="input-tag favorite-tag"
        >
          <span class="input-tag-text" :title="'★ ' + selectedFavorite.name">★ {{ selectedFavorite.name }}</span>
          <!-- 二级页面（lockFavoriteChip=true）：X 替换为 🔒，不可关闭 -->
          <el-icon v-if="!lockFavoriteChip" class="input-tag-close" @click.stop="$emit('clear-favorite')"><Close /></el-icon>
          <span v-else class="lock-icon" title="锁定收藏夹">🔒</span>
        </span>
        <span
          v-for="tag in selectedTags"
          :key="tag"
          class="input-tag"
        >
          <span class="input-tag-text" :title="'#' + tag">#{{ tag }}</span>
          <el-icon class="input-tag-close" @click.stop="$emit('remove-tag', tag)"><Close /></el-icon>
        </span>
      </div>
    </div>
    <el-input
      class="search-input"
      v-model="text"
      :placeholder="placeholder"
      @keyup.enter="$emit('tag-input')"
      @input="$emit('input-change', $event)"
      clearable
    />
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { Search, Close } from '@element-plus/icons-vue'

const props = defineProps({
  // 搜索文本（v-model:search-text；回车转标签 / 输入触发搜索的逻辑在父组件）
  searchText: { type: String, default: '' },
  selectedTags: { type: Array, default: () => [] },
  selectedFavorite: { type: Object, default: null },
  // 虚拟 favorite chip（我的最爱 / 随机浏览）—— 由 Gallery 派生下传，语义见
  // AdvancedQuery.vue props 注释；null 时不渲染 chip
  virtualFavorite: { type: Object, default: null },
  // folder chip 是否锁定（二级页面 🔒 替换 X）
  lockFavoriteChip: { type: Boolean, default: false },
  placeholder: { type: String, default: '' },
})

const emit = defineEmits([
  'update:searchText',
  'tag-input',        // 回车 → 父组件 handleTagInput（输入转标签）
  'remove-tag',       // chip X → 父组件 removeInputTag
  'clear-favorite',   // 收藏夹 chip X → 父组件 clearSelectedFavorite
  'input-change',     // 输入事件 → 父组件 handleSearchInputChange（favorites-filter）
])

const hasInputTags = computed(
  () => props.selectedTags.length > 0 || props.selectedFavorite || props.virtualFavorite
)

// el-input v-model 代理：写操作转发给父组件（searchText 是 AdvancedQuery 的
// vm 契约成员之一，reset() 等需要直接操作它）
const text = computed({
  get: () => props.searchText,
  set: (v) => emit('update:searchText', v),
})
</script>

<style scoped>
.search-input-wrapper {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 8px;
  background: var(--bg-primary);
  border: 1px solid var(--border-color);
  border-radius: 8px;
  padding: 0 12px;
  min-height: 40px;
  max-height: 40px;
  flex-wrap: wrap;
}

.search-input-wrapper.has-input-tags {
  padding: 4px 8px;
  flex-wrap: nowrap;
  overflow: hidden;
}

.search-input-wrapper :deep(.el-input__inner) {
  color: var(--text-primary);
  flex: 1;
  min-width: 80px;
}

.search-input-wrapper :deep(.el-input__inner::placeholder) {
  color: var(--text-muted);
}

.search-input-wrapper :deep(.el-input) {
  flex: 1;
  min-width: 0;
}

/* 输入框中的标签容器 - 可以缩小标签 */
.input-tags-container {
  display: flex;
  flex-shrink: 1;
  min-width: 0;
  overflow: hidden;
}

/* 输入框中的标签样式 */
.input-tags-wrapper {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  align-items: center;
  overflow: hidden;
}

.search-input-wrapper :deep(.el-input__wrapper) {
  background: transparent;
  box-shadow: none;
  padding: 0;
  flex: 1;
  min-width: 120px;
}

.input-tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  background: var(--el-color-primary-light-9);
  border: 1px solid var(--el-color-primary-light-7);
  border-radius: 4px;
  font-size: 12px;
  color: var(--el-color-primary);
  cursor: default;
  white-space: nowrap;
  max-width: 150px;
  overflow: hidden;
  flex-shrink: 0;
}

.input-tag-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
  flex: 1;
}

.input-tag-close {
  flex-shrink: 0;
  cursor: pointer;
  padding: 2px;
  border-radius: 2px;
  transition: background-color 0.2s;
}

.input-tag-close:hover {
  background: var(--el-color-primary-light-7);
}

.search-icon {
  color: var(--text-muted);
  flex-shrink: 0;
}
</style>