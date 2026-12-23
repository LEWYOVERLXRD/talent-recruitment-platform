<template>
  <div class="auth-page">
    <!-- 左侧品牌侧板（纯视觉展示） -->
    <aside class="brand-panel">
      <div class="brand-glow brand-glow--one" aria-hidden="true"></div>
      <div class="brand-glow brand-glow--two" aria-hidden="true"></div>
      <div class="brand-inner">
        <div class="brand-head">
          <div class="brand-logo">
            <span class="brand-mark" aria-hidden="true">
              <el-icon :size="22"><Aim /></el-icon>
            </span>
            <span class="brand-name">智能招聘平台</span>
          </div>
          <p class="brand-tagline">AI 智能招聘协作平台 · 让招聘更高效</p>
        </div>

        <div class="brand-cards">
          <div class="brand-card">
            <span class="brand-card-icon" aria-hidden="true">
              <el-icon :size="18"><Cpu /></el-icon>
            </span>
            <div class="brand-card-body">
              <div class="brand-card-title">
                简历技能智能识别，逐条追溯原文
                <span class="ai-badge">AI</span>
              </div>
              <p class="brand-card-desc">从简历原文识别技能要点并标注出处，方便人工核对。</p>
            </div>
          </div>
          <div class="brand-card">
            <span class="brand-card-icon" aria-hidden="true">
              <el-icon :size="18"><Connection /></el-icon>
            </span>
            <div class="brand-card-body">
              <div class="brand-card-title">
                大模型人岗匹配评估
                <span class="ai-badge">AI</span>
              </div>
              <p class="brand-card-desc">结合岗位需求与候选人画像，输出多维匹配评估，辅助推荐决策。</p>
            </div>
          </div>
          <div class="brand-card">
            <span class="brand-card-icon" aria-hidden="true">
              <el-icon :size="18"><ChatDotRound /></el-icon>
            </span>
            <div class="brand-card-body">
              <div class="brand-card-title">
                岗位定制 AI 面试题
                <span class="ai-badge">AI</span>
              </div>
              <p class="brand-card-desc">结合岗位要求与候选人履历，一键生成针对性面试题与考察要点。</p>
            </div>
          </div>
        </div>

        <div class="brand-foot">© {{ currentYear }} 智能招聘平台 · 让每一次人岗匹配有据可依</div>
      </div>
    </aside>

    <!-- 右侧表单区 -->
    <main class="form-panel">
      <div class="form-box">
        <header class="form-head">
          <h2 class="form-title">欢迎回来</h2>
          <p class="form-subtitle">登录智能招聘平台，继续你的招聘协作</p>
        </header>

        <el-form
          ref="formRef"
          :model="form"
          :rules="rules"
          label-position="top"
          @submit.prevent="handleLogin"
        >
          <el-form-item label="用户名" prop="username">
            <el-input
              v-model="form.username"
              placeholder="请输入用户名"
              :prefix-icon="User"
              size="large"
              clearable
            />
          </el-form-item>

          <el-form-item label="密码" prop="password">
            <el-input
              v-model="form.password"
              type="password"
              placeholder="请输入密码"
              :prefix-icon="Lock"
              size="large"
              show-password
            />
          </el-form-item>

          <div class="forgot-row">
            <router-link class="forgot-link" to="/forgot-password">忘记密码？</router-link>
          </div>

          <el-form-item>
            <div class="agreement-wrap">
              <div class="agreement-row">
                <el-checkbox v-model="agreed" @change="agreeError = ''">我已阅读并同意</el-checkbox>
                <a class="agreement-link" @click.prevent="openAgreement('service')">《服务协议》</a>
                <span class="agreement-and">和</span>
                <a class="agreement-link" @click.prevent="openAgreement('privacy')">《隐私政策》</a>
              </div>
              <div v-if="agreeError" class="field-error" role="alert">{{ agreeError }}</div>
            </div>
          </el-form-item>

          <el-form-item>
            <el-button
              type="primary"
              class="submit-btn"
              size="large"
              native-type="submit"
              :loading="loading"
            >
              登录
            </el-button>
          </el-form-item>

          <div class="auth-footer">
            还没有账号？
            <router-link to="/register">立即注册</router-link>
          </div>
        </el-form>
      </div>
    </main>
  </div>
</template>

<script setup>
import { ref, reactive } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { User, Lock } from '@element-plus/icons-vue'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()

const formRef = ref(null)
const loading = ref(false)
const agreed = ref(false)
const agreeError = ref('')

// 纯展示：品牌侧板版权年份
const currentYear = new Date().getFullYear()

const form = reactive({
  username: '',
  password: '',
})

// 登录只校验必填，不在登录页展示注册时的长度规则
const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

function openAgreement(type) {
  const url = router.resolve({ name: 'Agreement', params: { type } }).href
  window.open(url, '_blank')
}

async function handleLogin() {
  if (!formRef.value || loading.value) return
  try {
    await formRef.value.validate()
  } catch (e) {
    return // 校验不通过
  }

  agreeError.value = ''
  if (!agreed.value) {
    agreeError.value = '请先阅读并同意《服务协议》和《隐私政策》'
    return
  }

  loading.value = true
  try {
    await userStore.login({ ...form })
    ElMessage.success('登录成功')
    // 登录成功跳首页（或 redirect 参数指向的页面）
    const redirect = route.query.redirect || '/'
    router.push(redirect)
  } catch (err) {
    ElMessage.error(err || '登录失败')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
/* ===== 双栏布局骨架 ===== */
.auth-page {
  display: flex;
  min-height: 100vh;
  background: #f7f8fa;
}

/* ===== 左侧深邃靛蓝渐变品牌侧板 ===== */
.brand-panel {
  position: relative;
  width: 44%;
  flex: none;
  display: flex;
  overflow: hidden;
  color: #fff;
  background: linear-gradient(160deg, #312e81 0%, #4f46e5 58%, #6366f1 100%);
}

/* 细腻网格纹理（自上而下渐隐） */
.brand-panel::before {
  content: '';
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.05) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.05) 1px, transparent 1px);
  background-size: 44px 44px;
  -webkit-mask-image: linear-gradient(to bottom, rgba(0, 0, 0, 0.6), rgba(0, 0, 0, 0.18) 55%, transparent 92%);
  mask-image: linear-gradient(to bottom, rgba(0, 0, 0, 0.6), rgba(0, 0, 0, 0.18) 55%, transparent 92%);
  pointer-events: none;
}

/* 径向光斑装饰 */
.brand-glow {
  position: absolute;
  border-radius: 50%;
  filter: blur(64px);
  pointer-events: none;
  animation: brand-drift 16s ease-in-out infinite alternate;
}

.brand-glow--one {
  width: 440px;
  height: 440px;
  top: -160px;
  right: -150px;
  background: radial-gradient(circle, rgba(124, 58, 237, 0.5), transparent 65%);
}

.brand-glow--two {
  width: 400px;
  height: 400px;
  bottom: -140px;
  left: -130px;
  background: radial-gradient(circle, rgba(56, 189, 248, 0.32), transparent 65%);
  animation-delay: -8s;
}

@keyframes brand-drift {
  from {
    transform: translate(0, 0) scale(1);
  }
  to {
    transform: translate(26px, 20px) scale(1.05);
  }
}

.brand-inner {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 36px;
  width: 100%;
  padding: 52px 48px 36px;
}

/* logo 标记 + 系统名 */
.brand-logo {
  display: flex;
  align-items: center;
  gap: 12px;
}

.brand-mark {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  flex: none;
  border-radius: 12px;
  background: linear-gradient(135deg, #818cf8 0%, #c4b5fd 100%);
  box-shadow: 0 10px 22px -8px rgba(23, 10, 60, 0.5);
  color: #fff;
}

.brand-name {
  font-size: 20px;
  font-weight: 600;
  letter-spacing: 0.5px;
  color: #fff;
}

.brand-tagline {
  margin: 14px 0 0;
  font-size: 13.5px;
  line-height: 1.7;
  color: rgba(255, 255, 255, 0.78);
}

/* 三大 AI 能力卡片（深色半透明白卡） */
.brand-cards {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.brand-card {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  padding: 18px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.16);
  animation: brand-card-in 0.5s ease both;
}

.brand-card:nth-child(2) {
  animation-delay: 0.08s;
}

.brand-card:nth-child(3) {
  animation-delay: 0.16s;
}

@keyframes brand-card-in {
  from {
    opacity: 0;
    transform: translateY(10px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}

.brand-card-icon {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  flex: none;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.12);
  border: 1px solid rgba(255, 255, 255, 0.18);
  color: #e0e7ff;
}

.brand-card-title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 14px;
  font-weight: 600;
  line-height: 1.5;
  color: #fff;
}

.brand-card-desc {
  margin: 6px 0 0;
  font-size: 12.5px;
  line-height: 1.65;
  color: rgba(255, 255, 255, 0.72);
}

/* 深色底上的 AI 徽章：浅色玻璃变体（局部覆写共享类） */
.ai-badge {
  flex: none;
  display: inline-flex;
  align-items: center;
  padding: 1px 9px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
  line-height: 1.6;
  letter-spacing: 0.3px;
  background: rgba(255, 255, 255, 0.14);
  border: 1px solid rgba(255, 255, 255, 0.3);
  color: #e0e7ff;
}

.ai-badge::before {
  content: '✦';
  margin-right: 4px;
  font-size: 10px;
}

.brand-foot {
  font-size: 12px;
  letter-spacing: 0.3px;
  color: rgba(255, 255, 255, 0.55);
}

/* ===== 右侧雾白画布 + 轻盈表单卡 ===== */
.form-panel {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 48px 40px;
  background: #f7f8fa;
}

.form-box {
  width: 100%;
  max-width: 440px;
  padding: 34px 32px 30px;
  background: #ffffff;
  border: 1px solid #e6e9f0;
  border-radius: 18px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
  animation: brand-card-in 0.45s ease both;
}

.form-head {
  margin-bottom: 26px;
}

.form-title {
  margin: 0;
  font-size: 24px;
  font-weight: 600;
  letter-spacing: 0.2px;
  color: #0f172a;
}

.form-subtitle {
  margin: 8px 0 0;
  font-size: 14px;
  color: #64748b;
}

/* Element Plus 视觉微调：输入框/按钮统一 10px 圆角 */
.form-box :deep(.el-input__wrapper),
.form-box :deep(.el-select__wrapper),
.form-box :deep(.el-textarea__inner) {
  border-radius: 10px;
}

.form-box :deep(.el-button) {
  border-radius: 10px;
}

.submit-btn {
  width: 100%;
  --el-button-bg-color: #4f46e5;
  --el-button-border-color: #4f46e5;
  --el-button-hover-bg-color: #4338ca;
  --el-button-hover-border-color: #4338ca;
  --el-button-active-bg-color: #3730a3;
  --el-button-active-border-color: #3730a3;
  --el-button-outline-color: #c7d2fe;
}

.forgot-row {
  display: flex;
  justify-content: flex-end;
  margin: -6px 0 14px;
}

.forgot-link {
  font-size: 13px;
  color: #4f46e5;
  text-decoration: none;
}

.forgot-link:hover {
  text-decoration: underline;
}

.agreement-wrap {
  width: 100%;
}

.agreement-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 2px;
  line-height: 1.6;
}

.agreement-and {
  color: #606266;
}

.field-error {
  margin-top: 2px;
  font-size: 12px;
  line-height: 1.5;
  color: #f56c6c;
}

.agreement-link {
  color: #4f46e5;
  cursor: pointer;
}

.agreement-link:hover {
  text-decoration: underline;
}

.auth-footer {
  margin-top: 10px;
  text-align: center;
  font-size: 14px;
  color: #94a3b8;
}

.auth-footer a {
  color: #4f46e5;
  font-weight: 500;
  text-decoration: none;
}

.auth-footer a:hover {
  text-decoration: underline;
}

/* ===== 窄屏 <900px：品牌侧板压缩为顶部窄条，表单单栏铺满 ===== */
@media (max-width: 899.98px) {
  .auth-page {
    flex-direction: column;
  }

  .brand-panel {
    width: 100%;
  }

  .brand-panel::before,
  .brand-glow,
  .brand-tagline,
  .brand-cards,
  .brand-foot {
    display: none;
  }

  .brand-inner {
    justify-content: center;
    padding: 16px 20px;
  }

  .brand-mark {
    width: 34px;
    height: 34px;
    border-radius: 10px;
  }

  .brand-name {
    font-size: 16px;
  }

  .form-panel {
    padding: 28px 16px 48px;
  }

  .form-box {
    padding: 26px 20px 22px;
    border-radius: 16px;
  }
}

/* ===== 动效偏好：关闭动画 ===== */
@media (prefers-reduced-motion: reduce) {
  .brand-glow,
  .brand-card,
  .form-box {
    animation: none;
  }
}
</style>
