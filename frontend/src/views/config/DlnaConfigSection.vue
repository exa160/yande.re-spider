<template>
  <!-- DLNA 服务分区：将收藏夹 / 我的最爱 / 随机浏览 / 最近下载以 DLNA 虚拟目录共享。
       状态（dlnaConfig）与保存逻辑保留在 Config.vue，本组件只做展示与事件上抛。 -->
  <div class="dlna-inner-section">
    <div class="advanced-title">DLNA 服务</div>
    <div class="advanced-desc">在局域网内通过 DLNA 设备浏览收藏夹、我的最爱、随机浏览与最近下载；默认关闭，请勿暴露到公网</div>

    <el-form :model="config" label-width="110px" class="config-form">
      <el-form-item label="启用 DLNA">
        <el-switch v-model="config.enabled" />
        <span class="param-tip dlna-enabled-tip">开启后监听配置端口并发送 SSDP 广播</span>
      </el-form-item>
      <el-form-item label="设备名称">
        <el-input v-model="config.device_name" placeholder="Yande.re Gallery" size="small" />
      </el-form-item>
      <el-form-item label="端口">
        <el-input-number v-model="config.port" :min="1" :max="65535" />
      </el-form-item>
      <el-form-item label="广播地址">
        <el-input v-model="config.advertise_ip" placeholder="留空自动探测；多网卡时手动指定" size="small" />
      </el-form-item>
      <el-form-item label="允许的评级">
        <div class="dlna-rating-field">
          <el-checkbox-group v-model="config.rating_mode" class="dlna-rating-group">
            <el-checkbox value="s">Safe (s)</el-checkbox>
            <el-checkbox value="q">Questionable (q)</el-checkbox>
            <el-checkbox value="e">Explicit (e)</el-checkbox>
          </el-checkbox-group>
          <div v-if="!config.rating_mode.length" class="param-tip dlna-rating-empty">未选择 = 仅 Safe</div>
        </div>
      </el-form-item>
      <el-form-item label="媒体来源">
        <el-radio-group v-model="config.media_source" size="small">
          <el-radio-button label="auto">自动</el-radio-button>
          <el-radio-button label="preview">预览图</el-radio-button>
          <el-radio-button label="original">原图</el-radio-button>
        </el-radio-group>
      </el-form-item>
      <el-form-item label="容器单页上限">
        <el-input-number v-model="config.max_items_per_container" :min="1" :max="1000" />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="$emit('save')" :loading="saving" size="small">
          保存
        </el-button>
        <!-- 分段重置：只重置 DLNA 分区（后端按 section 重置），不误伤其它分区 -->
        <el-button @click="$emit('reset')" :disabled="saving" size="small">
          重置
        </el-button>
      </el-form-item>
    </el-form>
  </div>
</template>

<script setup>
defineProps({
  // Config.vue 的 dlnaConfig 对象（响应式对象与父共享，v-model 直接改其字段）
  config: { type: Object, required: true },
  saving: { type: Boolean, default: false },
})

defineEmits(['save', 'reset'])
</script>

<style scoped>
.dlna-enabled-tip {
  margin-left: 8px;
}

.dlna-rating-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.dlna-rating-group {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 16px;
}
</style>
