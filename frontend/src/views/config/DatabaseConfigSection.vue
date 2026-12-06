<template>
  <!-- 数据库配置分区：启用开关 + 连接参数 + 保存 / 测试 / 重置。
       状态（databaseConfig）与请求逻辑保留在 Config.vue，本组件只做展示与事件上抛。 -->
  <el-form :model="config" label-width="100px" class="config-form">
    <el-form-item label="启用数据库">
      <el-switch v-model="config.enable" />
    </el-form-item>
    <template v-if="config.enable">
      <el-form-item label="主机">
        <el-input v-model="config.host" size="small" />
      </el-form-item>
      <el-form-item label="端口">
        <el-input-number v-model="config.port" :min="1" :max="65535" size="small" />
      </el-form-item>
      <el-form-item label="用户名">
        <el-input v-model="config.user" size="small" />
      </el-form-item>
      <el-form-item label="密码">
        <el-input v-model="config.password" type="password" show-password size="small" />
      </el-form-item>
      <el-form-item label="数据库名">
        <el-input v-model="config.schema_name" size="small" />
      </el-form-item>
    </template>
    <el-form-item v-else>
      <el-alert type="info" :closable="false" show-icon>
        禁用后将使用 SQLite 本地数据库
      </el-alert>
    </el-form-item>
    <el-form-item>
      <el-button type="primary" @click="$emit('save')" :loading="saving" size="small">
        保存
      </el-button>
      <el-button @click="$emit('test-connection')" :loading="testing" size="small">
        测试连接
      </el-button>
      <el-button @click="$emit('reset')" size="small">
        重置
      </el-button>
    </el-form-item>
  </el-form>
</template>

<script setup>
defineProps({
  // Config.vue 的 databaseConfig 对象（响应式对象与父共享，v-model 直接改其字段）
  config: { type: Object, required: true },
  saving: { type: Boolean, default: false },
  testing: { type: Boolean, default: false },
})

defineEmits(['save', 'test-connection', 'reset'])
</script>