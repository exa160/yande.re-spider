<template>
  <!-- 收藏夹配置分区（Task 19 从高级功能抽出）：收藏夹入口显隐、我的最爱 /
       随机浏览 / 最近下载总开关与预览偏好。favoritesForm 状态、脏标记与
       兜底提交逻辑全部保留在 Config.vue，本组件只做展示与事件上抛。 -->
  <div class="favorites-inner-section">
    <div class="advanced-title">收藏夹</div>
    <div class="advanced-desc">配置收藏夹按钮显示、我的最爱 / 随机浏览 / 最近下载总开关，以及每文件夹预览图数量</div>

    <div class="refresh-controls">
      <!-- 主页显示收藏夹（入口显隐，收藏夹模块总开关） -->
      <div class="refresh-item">
        <div class="refresh-info">
          <div class="refresh-name">主页显示收藏夹</div>
          <div class="refresh-params">
            <el-radio-group v-model="form.buttonMode" size="small" @change="$emit('change', 'buttonMode')">
              <el-radio-button label="hidden">关闭</el-radio-button>
              <el-radio-button label="shown">开启</el-radio-button>
              <el-radio-button label="default">默认显示</el-radio-button>
            </el-radio-group>
          </div>
        </div>
      </div>

      <!-- 我的最爱总开关：关闭时后端 include_favorite_status 联动不连表，避免 DB 开销 -->
      <div class="refresh-item">
        <div class="refresh-info">
          <div class="refresh-name">我的最爱</div>
          <div class="refresh-params">
            <el-radio-group v-model="form.enableMyFavorites" size="small" @change="$emit('change', 'enableMyFavorites')">
              <el-radio-button :label="false">关闭</el-radio-button>
              <el-radio-button :label="true">开启</el-radio-button>
            </el-radio-group>
          </div>
        </div>
      </div>

      <div class="refresh-item">
        <div class="refresh-info">
          <div class="refresh-name">在线图片收藏自动下载</div>
          <div class="refresh-params">
            <el-radio-group
              v-model="form.enableFavoriteAutodownload"
              size="small"
              :disabled="!form.enableMyFavorites"
              @change="$emit('change', 'enableFavoriteAutodownload')"
            >
              <el-radio-button :label="false">关闭</el-radio-button>
              <el-radio-button :label="true">开启</el-radio-button>
            </el-radio-group>
          </div>
        </div>
      </div>

      <div class="refresh-item">
        <div class="refresh-info">
          <div class="refresh-name">随机浏览</div>
          <div class="refresh-params">
            <el-radio-group v-model="form.enableRandomBrowse" size="small" @change="$emit('change', 'enableRandomBrowse')">
              <el-radio-button :label="false">关闭</el-radio-button>
              <el-radio-button :label="true">开启</el-radio-button>
            </el-radio-group>
          </div>
        </div>
      </div>

      <!-- 最近下载总开关：独立功能（数据源是 download_task 的已完成记录），
           与「我的最爱」无父子依赖，因此不启用随父开关禁用 -->
      <div class="refresh-item">
        <div class="refresh-info">
          <div class="refresh-name">最近下载</div>
          <div class="refresh-params">
            <el-radio-group v-model="form.enableRecentDownloads" size="small" @change="$emit('change', 'enableRecentDownloads')">
              <el-radio-button :label="false">关闭</el-radio-button>
              <el-radio-button :label="true">开启</el-radio-button>
            </el-radio-group>
          </div>
        </div>
      </div>

      <div class="refresh-item">
        <div class="refresh-info">
          <div class="refresh-name">收藏夹大小</div>
          <div class="refresh-params">
            <el-radio-group v-model="form.tileSize" size="small" @change="$emit('change', 'tileSize')">
              <el-radio-button label="adaptive">自适应</el-radio-button>
              <el-radio-button label="4">4张</el-radio-button>
              <el-radio-button label="6">6张</el-radio-button>
              <el-radio-button label="8">8张</el-radio-button>
            </el-radio-group>
          </div>
        </div>
      </div>

      <div class="refresh-item">
        <div class="refresh-info">
          <div class="refresh-name">收藏夹预览图顺序</div>
          <div class="refresh-params">
            <el-radio-group v-model="form.previewOrder" size="small" @change="$emit('change', 'previewOrder')">
              <el-radio-button label="random">随机</el-radio-button>
              <el-radio-button label="desc">最新优先</el-radio-button>
              <el-radio-button label="asc">最早优先</el-radio-button>
            </el-radio-group>
          </div>
        </div>
      </div>

      <div class="refresh-item">
        <div class="refresh-info">
          <div class="refresh-name">收藏夹预览包含未下载图片</div>
          <div class="refresh-params">
            <el-radio-group v-model="form.includeOnline" size="small" @change="$emit('change', 'includeOnline')">
              <el-radio-button :label="false">关闭</el-radio-button>
              <el-radio-button :label="true">开启</el-radio-button>
            </el-radio-group>
          </div>
        </div>
      </div>

      <div class="favorites-save-row">
        <el-button
          type="primary"
          size="small"
          :loading="savingFavorites"
          @click="$emit('save')"
        >
          保存收藏夹配置
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup>
defineProps({
  // Config.vue 的 favoritesForm（reactive 对象与父共享；radio v-model 直接写其字段，
  // 父组件的 watch 负责同步回 useFavoritesConfig composable）
  form: { type: Object, required: true },
  savingFavorites: { type: Boolean, default: false },
})

// change 携带字段名（如 'buttonMode'），父组件 onFavoritesChange 只标 dirty 不发请求
defineEmits(['change', 'save'])
</script>

<style scoped>
/* 收藏夹 section 保存按钮 */
.favorites-save-row {
  display: flex;
  justify-content: flex-end;
  margin-top: 8px;
}
</style>