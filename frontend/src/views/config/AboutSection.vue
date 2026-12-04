<template>
  <!-- 关于分区：版本信息与 GitHub 链接。
       防篡改检测（元素监听 / 右键与快捷键拦截）逻辑保留在 Config.vue，
       其 document.querySelectorAll('.about-title, ...') 依赖本模板的类名，勿改名。 -->
  <div class="about-content">
    <div class="about-title">Yande.re Local Picture Manager</div>
    <div class="about-version">Version {{ version }}</div>
    <div class="about-desc">Yande.re 本地图片管理工具</div>
    <div class="about-links">
      <a href="https://github.com/exa160/yande.re-spider" target="_blank" class="github-link">
        <svg height="20" width="20" viewBox="0 0 24 24" fill="currentColor">
          <path d="M12 0c-6.626 0-12 5.373-12 12 0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.807 5.625-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576 4.765-1.589 8.199-6.086 8.199-11.386 0-6.627-5.373-12-12-12z"/>
        </svg>
        GitHub
      </a>
    </div>
    <div class="about-protection" v-if="tamperDetected">
      <el-alert type="warning" :closable="false" show-icon>
        检测到异常操作，如需帮助请提issue
      </el-alert>
    </div>
  </div>
</template>

<script setup>
defineProps({
  // 编译时注入的版本号（Config.vue 的 __APP_VERSION__）
  version: { type: String, default: '' },
  tamperDetected: { type: Boolean, default: false },
})
</script>

<style scoped>
/* 关于页面样式 */
.about-content {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 40px 20px;
  text-align: center;
}

.about-title {
  font-size: 24px;
  font-weight: 600;
  color: var(--text-primary);
  margin-bottom: 10px;
}

.about-version {
  font-size: 14px;
  color: var(--text-secondary);
  margin-bottom: 20px;
}

.about-desc {
  font-size: 14px;
  color: var(--text-secondary);
  line-height: 1.6;
  margin-bottom: 30px;
  max-width: 400px;
}

.about-links {
  display: flex;
  gap: 20px;
  margin-bottom: 30px;
}

.github-link {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #409EFF;
  text-decoration: none;
  font-size: 14px;
  transition: opacity 0.3s;
}

.github-link:hover {
  opacity: 0.8;
}

.about-protection {
  margin-top: 20px;
  width: 100%;
  max-width: 300px;
}
</style>