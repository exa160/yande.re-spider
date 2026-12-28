<template>
  <!-- 下载器配置分区：并发 / 分块 / 分段 / 重试 / MD5 校验。
       状态（downloaderConfig）与保存逻辑保留在 Config.vue，本组件只做展示与事件上抛。 -->
  <el-form :model="config" label-width="100px" class="config-form">
    <el-form-item label="并发下载数">
      <el-input-number v-model="config.max_concurrent_tasks" :min="1" :max="10" />
    </el-form-item>
    <el-form-item label="分块大小">
      <el-input-number v-model="config.chunk_size" :min="1" :max="102400" /> KB
    </el-form-item>
    <el-form-item label="分段大小">
      <el-input-number v-model="config.split_size" :min="1" :max="1000000" /> MB
    </el-form-item>
    <el-form-item label="重试次数">
      <el-input-number v-model="config.retry_times" :min="0" :max="500" />
    </el-form-item>
    <el-form-item label="校验 MD5">
      <el-switch v-model="config.verify_md5" />
      <span class="param-tip" style="margin-left: 8px;">关闭后跳过文件 MD5 校验（用于 yande 源文件被改动、MD5 永久对不上的图片）</span>
    </el-form-item>
    <el-form-item>
      <el-button type="primary" @click="$emit('save')" :loading="saving" size="small">
        保存
      </el-button>
      <!-- 分段重置：只重置下载器分区（后端按 section 重置），不误伤其它分区 -->
      <el-button @click="$emit('reset')" size="small">
        重置
      </el-button>
    </el-form-item>
  </el-form>
</template>

<script setup>
defineProps({
  // Config.vue 的 downloaderConfig 对象（响应式对象与父共享，v-model 直接改其字段）
  config: { type: Object, required: true },
  saving: { type: Boolean, default: false },
})

defineEmits(['save', 'reset'])
</script>