<template>
  <!-- API配置分区：重试 / 超时 / 代理 / 请求头入口。
       状态（apiConfig）与保存逻辑保留在 Config.vue，本组件只做展示与事件上抛。 -->
  <el-form :model="config" label-width="100px" class="config-form">
    <el-form-item label="重试次数">
      <el-input-number v-model="config.retry_times" :min="0" :max="500" />
    </el-form-item>
    <el-form-item label="超时时间">
      <el-input-number v-model="config.timeout" :min="1" :max="300" /> 秒
    </el-form-item>
    <el-form-item label="代理模式">
      <el-segmented
        v-model="config.proxy_enable"
        :options="proxyModeOptions"
        :direction="segmentedDirection"
        class="proxy-mode-segmented"
      />
    </el-form-item>
    <el-form-item v-if="config.proxy_enable === true" label="代理地址">
      <el-input v-model="config.proxy" placeholder="http://host:port 或 socks5://host:port" size="small" />
    </el-form-item>
    <el-form-item v-else-if="config.proxy_enable === null" label="提示">
      <el-alert type="info" :closable="false" show-icon>
        使用系统环境变量中的代理配置
      </el-alert>
    </el-form-item>
    <el-form-item label="请求头">
      <el-button @click="$emit('edit-headers')" size="small">
        编辑
      </el-button>
    </el-form-item>
    <el-form-item>
      <el-button type="primary" @click="$emit('save')" :loading="saving" size="small">
        保存
      </el-button>
      <!-- 分段重置：只重置 API 分区（后端按 section 重置），不误伤其它分区 -->
      <el-button @click="$emit('reset')" size="small">
        重置
      </el-button>
    </el-form-item>
  </el-form>
</template>

<script setup>
// 代理模式选项（纯静态 UI 数据，仅本分区使用）
const proxyModeOptions = [
  { label: '关闭', value: false },
  { label: '自定义', value: true },
  { label: '系统代理', value: null },
]

defineProps({
  // Config.vue 的 apiConfig 对象（响应式对象与父共享，v-model 直接改其字段）
  config: { type: Object, required: true },
  saving: { type: Boolean, default: false },
  // 窄屏（<540px）时 segmented 垂直堆叠方向，由 Config.vue 的 matchMedia 计算
  segmentedDirection: { type: String, default: 'horizontal' },
})

defineEmits(['save', 'edit-headers', 'reset'])
</script>

<style scoped>
/* 代理模式 segmented 撑开容器，去掉 block 后仍保持三按钮单行可读 */
.proxy-mode-segmented {
  min-width: 320px;
  max-width: 100%;
}

.proxy-mode-segmented :deep(.el-segmented__item) {
  white-space: nowrap;
  padding: 0 16px;
}

/* 窄屏垂直堆叠：三段一行 -> 三行一列，释放水平空间 */
@media screen and (max-width: 539px) {
  .proxy-mode-segmented {
    min-width: 0;
    width: 100%;
  }
}
</style>