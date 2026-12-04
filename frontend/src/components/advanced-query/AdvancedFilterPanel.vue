<template>
  <!-- 高级筛选面板（从 AdvancedQuery.vue 提取的自包含 UI 块）：
       在线内容开关（favorites-folder-detail 专属）+ 上传者/评分/格式 +
       宽高/文件大小范围 + 排序/ID范围/像素/比例/日期范围（仅在线模式）+ 底部按钮。
       纯展示组件：queryParams 是父组件的 reactive 对象（按引用传入，控件直接
       v-model 其属性）；showAdvanced / resetParams / applyAndSearch /
       handleIncludeOnlineChange 等状态与动作仍由 AdvancedQuery 持有。 -->
  <el-collapse-transition>
    <div v-if="showAdvanced" class="advanced-panel">
      <!-- mode=favorites-folder-detail 专属行：是否展示在线内容 -->
      <div v-if="mode === 'favorites-folder-detail'" class="panel-row include-online-row">
        <div class="row-item">
          <label>是否展示在线内容</label>
          <el-radio-group
            :model-value="includeOnline"
            size="small"
            @change="$emit('include-online-change', $event)"
          >
            <el-radio-button :label="false">否</el-radio-button>
            <el-radio-button :label="true">是</el-radio-button>
          </el-radio-group>
        </div>
      </div>

      <!-- 第一行：上传者、评分、格式 -->
      <div class="panel-row">
        <div class="row-item">
          <label>上传者</label>
          <el-input
            v-model="queryParams.author"
            placeholder="作者名称"
            size="small"
            clearable
          />
        </div>

        <div class="row-item">
          <label>评分</label>
          <div class="checkbox-group">
            <el-checkbox-button
              v-for="opt in ratingOptions"
              :key="opt.value"
              :value="opt.value"
              v-model="queryParams.rating"
              :label="opt.label"
            />
          </div>
        </div>

        <div class="row-item">
          <label>格式</label>
          <div class="checkbox-group" v-if="sourceMode === 'local'">
            <el-checkbox-button
              v-for="opt in fileTypeOptions"
              :key="opt.value"
              :value="opt.value"
              v-model="queryParams.fileType"
              :label="opt.label"
            />
          </div>
          <el-radio-group v-else v-model="queryParams.fileTypeSingle" class="radio-group">
            <el-radio-button
              v-for="opt in fileTypeOptions"
              :key="opt.value"
              :value="opt.value"
            >
              {{ opt.label }}
            </el-radio-button>
          </el-radio-group>
        </div>
      </div>

      <!-- 第二行：宽度、高度 -->
      <div class="panel-row">
        <div class="row-item range-item">
          <label>宽度</label>
          <div class="range-inputs">
            <el-input-number v-model="queryParams.minWidth" :min="0" size="small" placeholder="最小" />
            <span class="range-separator">-</span>
            <el-input-number v-model="queryParams.maxWidth" :min="0" size="small" placeholder="最大" />
          </div>
        </div>

        <div class="row-item range-item">
          <label>高度</label>
          <div class="range-inputs">
            <el-input-number v-model="queryParams.minHeight" :min="0" size="small" placeholder="最小" />
            <span class="range-separator">-</span>
            <el-input-number v-model="queryParams.maxHeight" :min="0" size="small" placeholder="最大" />
          </div>
        </div>

        <div class="row-item range-item">
          <label>文件大小</label>
          <div class="range-inputs">
            <el-input-number v-model="queryParams.minFileSize" :min="0" size="small" placeholder="最小" />
            <span class="range-separator">-</span>
            <el-input-number v-model="queryParams.maxFileSize" :min="0" size="small" placeholder="最大" />
          </div>
        </div>
      </div>

      <!-- 第三行：排序 (仅在线模式) -->
      <div class="panel-row" v-if="sourceMode === 'yande'">
        <div class="row-item">
          <label>排序</label>
          <div class="sort-selects">
            <el-select v-model="queryParams.sortBy" size="small">
              <el-option label="ID" value="id" />
              <el-option label="评分" value="score" />
              <el-option label="像素" value="mpixels" />
              <el-option label="横向优先" value="landscape" />
              <el-option label="纵向优先" value="portrait" />
              <el-option label="投票" value="vote" />
            </el-select>
            <el-select v-model="queryParams.sortOrder" size="small">
              <el-option label="降序" value="desc" />
              <el-option label="升序" value="asc" />
            </el-select>
          </div>
        </div>
      </div>

      <!-- 第四行：ID范围 (仅在线模式) -->
      <div class="panel-row" v-if="sourceMode === 'yande'">
        <div class="row-item range-item">
          <label>ID范围</label>
          <div class="range-inputs">
            <el-input-number v-model="queryParams.minId" :min="0" size="small" placeholder="最小" />
            <span class="range-separator">-</span>
            <el-input-number v-model="queryParams.maxId" :min="0" size="small" placeholder="最大" />
          </div>
        </div>

        <div class="row-item range-item">
          <label>像素(M)</label>
          <div class="range-inputs">
            <el-input-number v-model="queryParams.minMpixels" :min="0" :precision="1" size="small" placeholder="最小" />
            <span class="range-separator">-</span>
            <el-input-number v-model="queryParams.maxMpixels" :min="0" :precision="1" size="small" placeholder="最大" />
          </div>
        </div>

        <div class="row-item">
          <label>比例</label>
          <el-input
            v-model="queryParams.ratio"
            placeholder="如 16:9"
            size="small"
            clearable
            style="width: 100px;"
          />
        </div>
      </div>

      <!-- 第五行：日期范围 (仅在线模式) -->
      <div class="panel-row" v-if="sourceMode === 'yande'">
        <div class="row-item range-item">
          <label>日期范围</label>
          <div class="range-inputs">
            <el-date-picker
              v-model="queryParams.minDate"
              type="date"
              size="small"
              placeholder="开始日期"
              style="width: 140px;"
              format="YYYY-MM-DD"
              value-format="YYYY-MM-DD"
            />
            <span class="range-separator">-</span>
            <el-date-picker
              v-model="queryParams.maxDate"
              type="date"
              size="small"
              placeholder="结束日期"
              style="width: 140px;"
              format="YYYY-MM-DD"
              value-format="YYYY-MM-DD"
            />
          </div>
        </div>
      </div>

      <!-- 底部按钮 -->
      <div class="panel-footer">
        <el-button size="small" @click="$emit('reset')">重置</el-button>
        <el-button type="primary" size="small" @click="$emit('apply')">应用</el-button>
      </div>
    </div>
  </el-collapse-transition>
</template>

<script setup>
defineProps({
  // 高级面板开合（父组件 showAdvanced；Gallery.spec 通过 vm 断言其值）
  showAdvanced: { type: Boolean, default: false },
  // 三态模式原样下传：仅 favorites-folder-detail 渲染"在线内容"行
  mode: { type: String, default: 'gallery' },
  sourceMode: { type: String, default: 'local' },
  // 父组件的 reactive queryParams —— 控件直接 v-model 其属性（按引用共享，
  // 不重新赋值 prop 本身，故不违反单向数据流）
  queryParams: { type: Object, required: true },
  // 二级页面"是否展示在线内容"当前值（useFavoritesConfig 全局偏好）
  includeOnline: { type: Boolean, default: false },
})

defineEmits([
  'reset',                 // 重置按钮 → 父组件 resetParams
  'apply',                 // 应用按钮 → 父组件 applyAndSearch（关面板 + 搜索）
  'include-online-change', // 在线内容开关变更 → 父组件写回全局偏好并触发搜索
])

// 选项配置（仅高级面板模板使用，随模板迁入）
const ratingOptions = [
  { label: 'Safe', value: 's' },
  { label: 'Questionable', value: 'q' },
  { label: 'Explicit', value: 'e' },
]

const fileTypeOptions = [
  { label: 'JPG', value: 'jpg' },
  { label: 'PNG', value: 'png' },
  { label: 'GIF', value: 'gif' },
  { label: 'WEBP', value: 'webp' },
]
</script>

<style scoped>
/* 高级筛选面板 */
.advanced-panel {
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--border-color);
}

.panel-row {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  margin-bottom: 16px;
}

.panel-row:last-of-type {
  margin-bottom: 12px;
}

.row-item {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 150px;
}

.row-item label {
  color: var(--text-secondary);
  font-size: 13px;
  white-space: nowrap;
  min-width: 50px;
}

.range-item {
  flex: 2;
  min-width: 280px;
}

.range-inputs {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
}

.range-separator {
  color: var(--text-muted);
}

.checkbox-group {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.sort-selects {
  display: flex;
  gap: 8px;
}

.sort-selects .el-select {
  width: 120px;
}

/* 输入框样式 */
.row-item :deep(.el-input__wrapper) {
  background: var(--bg-primary);
  box-shadow: none;
  border: 1px solid var(--border-color);
}

.row-item :deep(.el-input__inner) {
  color: var(--text-primary);
}

.row-item :deep(.el-input-number) {
  width: 90px;
}

.row-item :deep(.el-input-number .el-input__wrapper) {
  background: var(--bg-primary);
  box-shadow: none;
  border: 1px solid var(--border-color);
}

.row-item :deep(.el-select .el-input__wrapper) {
  background: var(--bg-primary);
  box-shadow: none;
  border: 1px solid var(--border-color);
}

.row-item :deep(.el-checkbox-button__inner) {
  background: var(--bg-primary);
  border: 1px solid var(--border-color);
  color: var(--text-secondary);
  padding: 4px 10px;
  font-size: 12px;
}

.row-item :deep(.el-checkbox-button.is-checked .el-checkbox-button__inner) {
  background: #409EFF;
  border-color: #409EFF;
  color: white;
}

.row-item :deep(.el-radio-button__inner) {
  background: var(--bg-primary);
  border: 1px solid var(--border-color);
  color: var(--text-secondary);
  padding: 4px 10px;
  font-size: 12px;
}

.row-item :deep(.el-radio-button.is-active .el-radio-button__inner) {
  background: #409EFF;
  border-color: #409EFF;
  color: white;
}

.row-item :deep(.el-radio-button:first-child .el-radio-button__inner) {
  border-radius: 4px 0 0 4px;
}

.row-item :deep(.el-radio-button:last-child .el-radio-button__inner) {
  border-radius: 0 4px 4px 0;
}

.radio-group {
  display: flex;
}

/* 面板底部 */
.panel-footer {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--border-color);
}

.panel-footer :deep(.el-button) {
  background: var(--bg-primary);
  border: 1px solid var(--border-color);
  color: var(--text-primary);
}

.panel-footer :deep(.el-button--primary) {
  background: #409EFF;
  border-color: #409EFF;
  color: white;
}

.panel-footer :deep(.el-button--primary:hover) {
  background: #66b1ff;
  border-color: #66b1ff;
}
</style>