<template>
  <!-- 收藏夹/Tags 下拉面板外壳（从 AdvancedQuery.vue 提取的自包含 UI 块）：
       下拉容器 + 底部 panel-header（"我的收藏 / 标签浏览" 分段切换 + 订阅当前按钮）。
       面板内容（FavoritePanel / TagBrowsePanel）由默认 slot 提供 ——
       slot 内容在父组件作用域编译，FavoritePanel 的 ref 与事件绑定保持原位。 -->
  <div class="favorite-dropdown" @click.stop :style="{ width: width + 'px' }">
    <slot />
    <!-- 面板头部 - 移到最下方; inline-form (创建/编辑) 时隐藏 -->
    <div v-if="!isInlineForm" class="panel-header">
      <div class="segmented-control">
        <div
          :class="['segment-item', { active: activeTab === 'favorites' }]"
          @click="$emit('set-tab', 'favorites')"
        >
          我的收藏
        </div>
        <div
          :class="['segment-item', { active: activeTab === 'tags' }]"
          @click="$emit('set-tab', 'tags')"
        >
          标签浏览
        </div>
      </div>
      <el-button
        size="small"
        type="primary"
        class="subscribe-btn"
        @click="$emit('subscribe')"
      >
        订阅当前
      </el-button>
    </div>
  </div>
</template>

<script setup>
defineProps({
  // 动态宽度：父组件按 search-panel 实际宽度计算（280–360px）
  width: { type: Number, required: true },
  // 当前激活的分段（'favorites' | 'tags'）
  activeTab: { type: String, default: 'favorites' },
  // 收藏夹子组件处于 inline-form（创建/编辑）时隐藏 header
  isInlineForm: { type: Boolean, default: false },
})

defineEmits([
  'set-tab',   // 分段切换 → 父组件（'tags' 走 switchToTagsTab，含数据加载）
  'subscribe', // 订阅当前 → 父组件 subscribeCurrentSearch
])
</script>

<style scoped>
/* 收藏夹下拉面板 - 向上展开 */
.favorite-dropdown {
  position: absolute;
  bottom: 100%;
  right: 0;
  margin-bottom: 8px;
  width: 360px;
  max-height: 400px;
  background: rgba(var(--bg-secondary-rgb, 255, 255, 255), 0.85);
  backdrop-filter: blur(20px);
  -webkit-backdrop-filter: blur(20px);
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 8px;
  box-shadow: 0 -4px 16px rgba(0, 0, 0, 0.1);
  z-index: 1001;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

/* 深色模式 */
html.dark-mode .favorite-dropdown {
  background: rgba(var(--bg-secondary-rgb, 45, 45, 45), 0.85);
  border: 1px solid rgba(255, 255, 255, 0.1);
}

/* Segmented Control 样式 - 与 .search-panel 同源的半透明玻璃风
   (图片栏 .float-header/底部按钮用的也是 rgba + backdrop-filter 模式) */
.panel-header {
  padding: 8px 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.2);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  background: rgba(var(--bg-secondary-rgb, 255, 255, 255), 0.6);
}

html.dark-mode .panel-header {
  background: rgba(var(--bg-secondary-rgb, 45, 45, 45), 0.6);
  border-bottom-color: rgba(255, 255, 255, 0.1);
}

.segmented-control {
  display: flex;
  background: var(--bg-primary);
  border-radius: 8px;
  padding: 3px;
  gap: 3px;
  flex: 1;
}

.subscribe-btn {
  flex-shrink: 0;
}

.segment-item {
  flex: 1;
  padding: 6px 12px;
  border-radius: 6px;
  font-size: 13px;
  font-weight: 500;
  text-align: center;
  cursor: pointer;
  color: var(--text-muted);
  transition: all 0.2s;
}

.segment-item:hover {
  color: var(--text-primary);
}

.segment-item.active {
  background: var(--bg-secondary);
  color: #409EFF;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
}
</style>