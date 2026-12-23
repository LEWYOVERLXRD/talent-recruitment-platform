import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'
import { fileURLToPath, URL } from 'node:url'
import AutoImport from 'unplugin-auto-import/vite'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'

// 模板中直接使用 <Search />、<Document /> 等图标名（沿用原先全局注册的写法）：
// 由该解析器按需生成 `import { Search } from '@element-plus/icons-vue'`，
// 仅打包实际用到的图标，避免全量注册 @element-plus/icons-vue 造成的体积膨胀。
const ELEMENT_PLUS_ICON_NAMES = new Set(Object.keys(ElementPlusIconsVue))

function ElementPlusIconResolver() {
  return {
    type: 'component',
    resolve(name) {
      if (!ELEMENT_PLUS_ICON_NAMES.has(name)) return
      return { name, from: '@element-plus/icons-vue' }
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    vue(),
    AutoImport({
      // 保持现有显式 import 风格，自动引入仅作兜底（Vue / Router / Pinia 及 Element Plus 编程式 API）
      imports: ['vue', 'vue-router', 'pinia'],
      resolvers: [ElementPlusResolver({ importStyle: 'css' })],
      dts: false,
    }),
    Components({
      // Element Plus 组件与 v-loading 指令按需引入（自动注入对应样式）
      resolvers: [ElementPlusResolver({ importStyle: 'css' }), ElementPlusIconResolver()],
      dts: false,
    }),
  ],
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
