import { createApp } from 'vue'
import { createPinia } from 'pinia'
// Element Plus 组件与图标改为按需自动引入（见 vite.config.js 的 Components/AutoImport 插件），
// 编程式调用的 ElMessage / ElMessageBox / ElNotification 不经过模板解析，需显式引入对应样式。
import 'element-plus/es/components/message/style/css'
import 'element-plus/es/components/message-box/style/css'
import 'element-plus/es/components/notification/style/css'

import App from './App.vue'
import router from './router'
import './style.css'

const app = createApp(App)

app.use(createPinia())
app.use(router)

app.mount('#app')
