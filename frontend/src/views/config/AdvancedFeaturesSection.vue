<template>
  <!-- 高级功能分区：缓存更新（标签 / 艺术家刷新 + 定时更新）与预览图清理。
       所有状态与请求逻辑保留在 Config.vue（tagStats / tagCacheForm / 串行保存链等），
       本组件只做展示与事件上抛；「选择即保存」的控件 change 全部透传给父处理。 -->
  <!-- 缓存更新 section -->
  <div class="advanced-section">
    <div class="advanced-title">缓存更新</div>
    <div class="advanced-desc">从 yande.re API 刷新标签和艺术家信息到本地数据库（首次全量，之后增量）</div>

    <div class="cache-stats">
      <div class="stat-item">
        <span class="stat-label">标签缓存</span>
        <span class="stat-value">{{ tagStats.total || 0 }}</span>
        <span class="stat-tip">最大ID: {{ tagStats.max_id || 0 }}</span>
      </div>
      <div class="stat-item">
        <span class="stat-label">艺术家缓存</span>
        <span class="stat-value">{{ artistStats.total || 0 }}</span>
      </div>
    </div>

    <div class="refresh-controls">
      <div class="refresh-item refresh-item--stacked refresh-item--tag-refresh">
        <div class="refresh-main">
          <div class="refresh-info">
            <div class="refresh-name">更新标签</div>
            <div class="refresh-params">
              <span class="param-tip">从 ID {{ tagStats.max_id || 0 }} 开始增量更新</span>
              <span class="param-tip" style="color: #E6A23C; margin-left: 8px;">长按全量刷新</span>
            </div>
          </div>
          <el-button
            type="primary"
            @click="$emit('refresh-tags')"
            @mousedown.native="$emit('long-press-start')"
            @mouseup.native="$emit('long-press-end')"
            @mouseleave.native="$emit('long-press-end')"
            @touchstart.native="$emit('long-press-start')"
            @touchend.native="$emit('long-press-end')"
            :loading="refreshingTags"
            size="small"
          >
            刷新
          </el-button>
        </div>

        <!-- 定时更新并入「更新标签」框：开关与频率/时间/星期/Cron 使用同一套选项行 -->
        <div class="tag-cache-schedule">
          <div class="tag-cache-field tag-cache-toggle">
            <span class="tag-cache-label">定时更新</span>
            <span class="tag-cache-summary">{{ tagCacheSummary }}</span>
            <span v-if="savingTagCache" class="tag-cache-saving">保存中…</span>
            <el-radio-group
              v-model="tagCacheForm.enableDailyRefresh"
              size="small"
              class="tag-cache-enable"
              @change="$emit('tag-cache-toggle')"
            >
              <el-radio-button :label="false">关闭</el-radio-button>
              <el-radio-button :label="true">开启</el-radio-button>
            </el-radio-group>
          </div>

          <div v-if="tagCacheForm.enableDailyRefresh" class="tag-cache-fields">
            <div class="tag-cache-field">
              <span class="tag-cache-label">频率</span>
              <el-radio-group
                v-model="tagCacheForm.freq"
                size="small"
                @change="$emit('tag-cache-freq-change')"
              >
                <el-radio-button value="daily">每天</el-radio-button>
                <el-radio-button value="weekly">每周</el-radio-button>
                <el-radio-button value="custom">自定义</el-radio-button>
              </el-radio-group>
            </div>

            <div v-if="tagCacheForm.freq !== TAG_CACHE_FREQ_CUSTOM" class="tag-cache-field">
              <span class="tag-cache-label">时间</span>
              <el-time-picker
                v-model="tagCacheForm.time"
                format="HH:mm"
                value-format="HH:mm"
                placeholder="选择时间"
                size="small"
                class="tag-cache-time-picker"
                @change="$emit('tag-cache-time-change', $event)"
              />
            </div>

            <div v-if="tagCacheForm.freq === TAG_CACHE_FREQ_WEEKLY" class="tag-cache-field">
              <span class="tag-cache-label">星期</span>
              <el-checkbox-group
                v-model="tagCacheForm.weekdays"
                size="small"
                @change="$emit('tag-cache-weekday-change')"
              >
                <el-checkbox
                  v-for="d in WEEKDAY_OPTIONS"
                  :key="d.value"
                  :value="d.value"
                >{{ d.label }}</el-checkbox>
              </el-checkbox-group>
            </div>

            <div v-if="tagCacheForm.freq === TAG_CACHE_FREQ_CUSTOM" class="tag-cache-field">
              <span class="tag-cache-label">Cron</span>
              <el-input
                v-model="tagCacheForm.refreshCron"
                size="small"
                class="tag-cache-cron-input"
                placeholder="分 时 日 月 周"
                @blur="$emit('tag-cache-cron-commit')"
                @keydown.enter="$emit('tag-cache-cron-commit')"
              />
              <a
                class="tag-cache-cron-link"
                href="https://crontab.guru/"
                target="_blank"
                rel="noopener"
              >cron 语法参考</a>
            </div>
          </div>
        </div>
      </div>

      <div class="refresh-item">
        <div class="refresh-info">
          <div class="refresh-name">更新艺术家</div>
          <div class="refresh-params">
            <el-input-number v-model="refreshArtistsParams.max_pages" :min="1" :max="100" size="small" /> 页
            <span class="param-tip">(每页100条)</span>
          </div>
        </div>
        <el-button
          type="primary"
          @click="$emit('refresh-artists')"
          :loading="refreshingArtists"
          size="small"
        >
          刷新
        </el-button>
      </div>

      <div class="refresh-item">
        <div class="refresh-info">
          <div class="refresh-name">预览图清理</div>
          <div class="refresh-params">
            <span class="param-tip">删除 downloads/previews/ 下的缩略图缓存</span>
          </div>
        </div>
        <div class="cleanup-buttons">
          <el-button
            type="primary"
            size="small"
            @click="$emit('open-cleanup', 'clean_local_previews')"
          >
            本地清理
          </el-button>
          <el-button
            type="warning"
            size="small"
            @click="$emit('open-cleanup', 'clean_all_previews')"
          >
            全量清理
          </el-button>
        </div>
      </div>


    </div>
  </div>

  <!-- Task 19：收藏夹独立分页（已从高级里抽出，置于高级之上） -->
</template>

<script setup>
// 频率常量与星期选项（与 Config.vue 的 cron 解析 / 生成逻辑共享同一份定义）
import { TAG_CACHE_FREQ_WEEKLY, TAG_CACHE_FREQ_CUSTOM, WEEKDAY_OPTIONS } from './tagCacheOptions'

defineProps({
  // 缓存统计（Config.vue 切到高级功能时加载）
  tagStats: { type: Object, default: () => ({ total: 0, max_id: 0 }) },
  artistStats: { type: Object, default: () => ({ total: 0 }) },
  refreshingTags: { type: Boolean, default: false },
  refreshingArtists: { type: Boolean, default: false },
  // 艺术家刷新参数（max_pages 直接 v-model，对象与父共享）
  refreshArtistsParams: { type: Object, required: true },
  // 标签缓存定时更新表单：「选择即保存」的串行链 / 回滚逻辑都在 Config.vue，
  // 本组件只把控件改动以 change 事件上抛，v-model 直接写共享对象的字段
  tagCacheForm: { type: Object, required: true },
  savingTagCache: { type: Boolean, default: false },
  tagCacheSummary: { type: String, default: '' },
})

defineEmits([
  'refresh-tags',
  'long-press-start',
  'long-press-end',
  'refresh-artists',
  'open-cleanup',
  'tag-cache-toggle',
  'tag-cache-freq-change',
  'tag-cache-time-change',
  'tag-cache-weekday-change',
  'tag-cache-cron-commit',
])
</script>

<style scoped>
/* 高级功能样式 */
.advanced-section {
  max-width: 500px;
}

.cache-stats {
  display: flex;
  gap: 20px;
  margin-bottom: 24px;
  padding: 12px 16px;
  background: var(--bg-primary);
  border-radius: 8px;
}

.stat-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.stat-label {
  font-size: 12px;
  color: var(--text-muted);
}

.stat-value {
  font-size: 20px;
  font-weight: 600;
  color: var(--text-primary);
}

.stat-tip {
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 2px;
}

.refresh-main {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
}

.tag-cache-schedule {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px dashed var(--border-color);
}

.tag-cache-toggle {
  align-items: center;
  flex-wrap: nowrap;
}

.tag-cache-enable {
  flex-shrink: 0;
  margin-left: auto;
}

.tag-cache-saving {
  flex-shrink: 0;
  font-size: 12px;
  color: var(--text-muted);
}

.tag-cache-summary {
  flex: 1;
  min-width: 0;
  font-size: 12px;
  color: var(--text-muted);
  line-height: 1.6;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.tag-cache-fields {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 2px;
}

.tag-cache-field {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.tag-cache-label {
  font-size: 12px;
  color: var(--text-muted);
  width: 56px;
  flex-shrink: 0;
}

.tag-cache-time-picker {
  width: 130px;
}

.tag-cache-cron-input {
  width: 170px;
}

.tag-cache-cron-link {
  font-size: 12px;
  /* 用 element-plus 变量取色，暗色模式下自动跟随主题 */
  color: var(--el-color-primary);
  text-decoration: none;
}

.tag-cache-cron-link:hover {
  text-decoration: underline;
}

.cleanup-buttons {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.cleanup-buttons .el-button {
  margin-left: 0;
}

/* 移动端适配（分区专属部分；共享行布局规则见 config-shared.css，页面布局见 Config.vue） */
@media screen and (max-width: 768px) {
  .advanced-section {
    max-width: 100%;
  }

  .cache-stats {
    flex-direction: column;
    gap: 12px;
  }

  .cleanup-buttons {
    width: 100%;
  }

  .refresh-main {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>