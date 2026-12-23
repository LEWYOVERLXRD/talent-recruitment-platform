<template>
  <div class="app-shell">
    <Header />
    <main class="app-content">
      <slot />
    </main>
  </div>
</template>

<script setup>
import Header from '@/views/common/Header.vue'
</script>

<style scoped>
/* 统一外壳（B 端 / 求职者共用）：悬浮胶囊顶栏 + 雾白居中主内容区 */
.app-shell {
  min-height: 100vh;
  background: var(--app-canvas, #f7f8fa);
}

.app-content {
  flex: 1;
  width: 100%;
  max-width: 1240px;
  margin: 0 auto;
  padding: 28px 24px 48px;
}

@media (max-width: 1150px) {
  .app-content {
    padding: 24px 20px 40px;
  }
}

@media (max-width: 800px) {
  .app-content {
    padding: 18px 16px 32px;
  }
}
</style>
