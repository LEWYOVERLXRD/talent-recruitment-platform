import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'
import { fileURLToPath, URL } from 'node:url'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    // 后端地址：开发期将 /api 请求代理到 FastAPI，避免跨域
    proxy: {
      '/api': {
        target: process.env.VITE_API_TARGET || 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    chunkSizeWarningLimit: 1600,
    rollupOptions: {
      output: {
        // 依赖拆包：UI 库与核心运行时各自独立 vendor chunk，提升长缓存命中
        // （Rolldown 下 manualChunks 对象形式报错、函数形式会被 chunk 合并吞并，按实测改用原生 codeSplitting）
        codeSplitting: {
          groups: [
            { name: 'vue-vendor', test: /[\\/](@vue[\\/]|vue[\\/]|vue-router[\\/]|vue-demi[\\/]|pinia[\\/]|@pinia[\\/])/, priority: 20 },
            { name: 'element-plus', test: /[\\/](@element-plus|element-plus)[\\/]/, priority: 10 },
            { name: 'axios', test: /[\\/]axios[\\/]/, priority: 10 },
          ],
        },
      },
    },
  },
})
