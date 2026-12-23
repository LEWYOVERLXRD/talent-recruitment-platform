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
          <h2 class="form-title">找回密码</h2>
          <p class="form-subtitle">通过注册时设置的密保问题验证身份并重置密码</p>
        </header>

        <el-steps :active="step" align-center finish-status="success" class="steps">
          <el-step title="验证账号" />
          <el-step title="回答密保问题并重设密码" />
        </el-steps>

        <div v-if="step === 1" class="account-echo">
          <span>正在找回：<strong>{{ accountForm.username }}</strong></span>
          <el-button link type="primary" :disabled="loading" @click="backToAccount">换个账号</el-button>
        </div>

        <!-- 第一步：输入账号，取回密保问题 -->
        <el-form
          v-if="step === 0"
          ref="accountFormRef"
          :model="accountForm"
          :rules="accountRules"
          label-position="top"
          @submit.prevent="handleFetchQuestions"
        >
          <el-form-item label="用户名" prop="username">
            <el-input
              v-model="accountForm.username"
              placeholder="请输入注册时使用的用户名"
              :prefix-icon="User"
              size="large"
              clearable
            />
          </el-form-item>

          <el-form-item>
            <el-button
              type="primary"
              class="submit-btn"
              size="large"
              native-type="submit"
              :loading="loading"
            >
              下一步
            </el-button>
          </el-form-item>
        </el-form>

        <!-- 第二步：回答密保问题 + 设置新密码 -->
        <el-form
          v-else
          ref="resetFormRef"
          :model="resetForm"
          :rules="resetRules"
          label-position="top"
          @submit.prevent="handleReset"
        >
          <el-form-item
            v-for="(item, index) in resetForm.answers"
            :key="item.question_code"
            :label="`${index + 1}. ${item.question_text}`"
            :prop="`answers.${index}.answer`"
            :rules="[
              { required: true, message: '请填写答案', trigger: 'blur' },
              { max: 50, message: '长度不超过 50 个字符', trigger: 'blur' },
            ]"
          >
            <el-input v-model="item.answer" placeholder="请输入答案" maxlength="50" size="large" clearable />
          </el-form-item>

          <el-form-item label="新密码" prop="new_password">
            <el-input
              v-model="resetForm.new_password"
              type="password"
              placeholder="6-50 位字符"
              :prefix-icon="Lock"
              size="large"
              show-password
            />
          </el-form-item>

          <el-form-item label="确认新密码" prop="confirmPassword">
            <el-input
              v-model="resetForm.confirmPassword"
              type="password"
              placeholder="请再次输入新密码"
              :prefix-icon="Lock"
              size="large"
              show-password
            />
          </el-form-item>

          <el-alert
            v-if="locked"
            class="lock-tip"
            type="error"
            :closable="false"
            show-icon
            :title="lockTipText"
          />

          <el-form-item>
            <div class="btn-row">
              <el-button size="large" :disabled="loading" @click="backToAccount">返回上一步</el-button>
              <el-button
                type="primary"
                class="submit-btn"
                size="large"
                native-type="submit"
                :loading="loading"
                :disabled="locked"
              >
                重置密码
              </el-button>
            </div>
          </el-form-item>
        </el-form>

        <div class="auth-footer">
          想起密码了？
          <router-link to="/login">返回登录</router-link>
        </div>
      </div>
    </main>
  </div>
</template>

<script setup>
import { ref, reactive, computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { User, Lock } from '@element-plus/icons-vue'
import { getSecurityQuestions, resetPassword } from '@/api/auth'

const router = useRouter()

// 纯展示：品牌侧板版权年份
const currentYear = new Date().getFullYear()

const step = ref(0)
const loading = ref(false)
const locked = ref(false)
// 锁定后后端返回的剩余等待分钟数（可能为空）
const lockRemaining = ref(null)

const lockTipText = computed(() => {
  if (!locked.value) return ''
  return lockRemaining.value
    ? `密保校验失败次数过多，账号已被临时锁定，请约 ${lockRemaining.value} 分钟后再试。`
    : '密保校验失败次数过多，账号已被临时锁定，请稍后再试。'
})

const accountFormRef = ref(null)
const resetFormRef = ref(null)

const accountForm = reactive({ username: '' })

// 第二步表单：answers 由后端返回的题目填充
const resetForm = reactive({
  answers: [],
  new_password: '',
  confirmPassword: '',
})

const accountRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 3, max: 50, message: '长度在 3 到 50 个字符', trigger: 'blur' },
  ],
}

const validateConfirm = (rule, value, callback) => {
  if (value !== resetForm.new_password) {
    callback(new Error('两次输入的密码不一致'))
  } else {
    callback()
  }
}

const resetRules = {
  new_password: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    { min: 6, max: 50, message: '长度在 6 到 50 个字符', trigger: 'blur' },
  ],
  confirmPassword: [
    { required: true, message: '请再次输入新密码', trigger: 'blur' },
    { validator: validateConfirm, trigger: 'blur' },
  ],
}

// 锁定判断：优先按 423 状态码/结构化错误；兼容统一拦截器抛出的字符串，保留原正则兜底
function isLockedError(err) {
  if (err && typeof err === 'object') {
    if (err.status === 423 || err.response?.status === 423) return true
    return /锁定|分钟后再试/.test(err.message || '')
  }
  return /锁定|分钟后再试/.test(String(err || ''))
}

// 从后端文案中提取剩余等待分钟数（“请 X 分钟后再试”或“已锁定 X 分钟”）
function extractWaitMinutes(message) {
  const text = String(message || '')
  const matched =
    text.match(/请\s*(\d+)\s*分钟后再试/) || text.match(/锁定\s*(\d+)\s*分钟/)
  return matched ? Number(matched[1]) : null
}

// 第一步：按账号取密保问题（404 账号不存在 / 400 未设密保由后端返回文案）
async function handleFetchQuestions() {
  if (!accountFormRef.value || loading.value) return
  try {
    await accountFormRef.value.validate()
  } catch (e) {
    return
  }

  loading.value = true
  try {
    const data = await getSecurityQuestions(accountForm.username)
    resetForm.answers = (data.questions || []).map((q) => ({
      question_code: q.question_code,
      question_text: q.question_text,
      answer: '',
    }))
    resetForm.new_password = ''
    resetForm.confirmPassword = ''
    locked.value = false
    lockRemaining.value = null
    step.value = 1
  } catch (err) {
    ElMessage.error(err || '获取密保问题失败')
  } finally {
    loading.value = false
  }
}

// 第二步：答对全部密保问题才能改密码
async function handleReset() {
  if (!resetFormRef.value || loading.value) return
  try {
    await resetFormRef.value.validate()
  } catch (e) {
    return
  }

  loading.value = true
  try {
    await resetPassword({
      username: accountForm.username,
      answers: resetForm.answers.map((item) => ({
        question_code: item.question_code,
        answer: item.answer,
      })),
      new_password: resetForm.new_password,
    })
    ElMessage.success('密码重置成功，请使用新密码登录')
    router.push({ name: 'Login' })
  } catch (err) {
    const message =
      err && typeof err === 'object' ? err.message || '密码重置失败' : err || '密码重置失败'
    ElMessage.error(message)
    // 后端锁定账号时返回 423，文案含“锁定/分钟后再试”，此时禁止继续提交
    if (isLockedError(err)) {
      locked.value = true
      lockRemaining.value = extractWaitMinutes(message)
    }
  } finally {
    loading.value = false
  }
}

function backToAccount() {
  step.value = 0
  locked.value = false
  lockRemaining.value = null
}
</script>

<style scoped>
/* ===== 双栏布局骨架 ===== */
.auth-page {
  display: flex;
  min-height: 100vh;
  background: #fff;
}

/* ===== 左侧深邃靛蓝渐变品牌侧板 ===== */
.brand-panel {
  position: relative;
  width: 44%;
  flex: none;
  display: flex;
  overflow: hidden;
  color: #fff;
  background: linear-gradient(160deg, #1e3a8a 0%, #2563eb 55%, #7c3aed 100%);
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
  background: linear-gradient(135deg, #60a5fa 0%, #a78bfa 100%);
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
  color: #dbeafe;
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

/* ===== 右侧纯白表单区 ===== */
.form-panel {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 48px 40px;
  background: #fff;
}

.form-box {
  width: 100%;
  max-width: 440px;
  animation: brand-card-in 0.45s ease both;
}

.form-head {
  margin-bottom: 22px;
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

/* 步骤条视觉微调 */
.steps {
  margin-bottom: 26px;
}

.steps :deep(.el-step__title) {
  font-size: 13px;
}

.account-echo {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin: -12px 0 18px;
  padding: 8px 12px;
  border-radius: 8px;
  background: #f5f7fa;
  font-size: 13px;
  line-height: 1.5;
  color: #475569;
}

.account-echo strong {
  color: #0f172a;
  font-weight: 600;
  word-break: break-all;
}

/* Element Plus 视觉微调：输入框/按钮统一 8px 圆角 */
.form-box :deep(.el-input__wrapper),
.form-box :deep(.el-select__wrapper),
.form-box :deep(.el-textarea__inner) {
  border-radius: 8px;
}

.form-box :deep(.el-button) {
  border-radius: 8px;
}

.submit-btn {
  width: 100%;
  --el-button-bg-color: #2563eb;
  --el-button-border-color: #2563eb;
  --el-button-hover-bg-color: #1d4ed8;
  --el-button-hover-border-color: #1d4ed8;
  --el-button-active-bg-color: #1d4ed8;
  --el-button-active-border-color: #1d4ed8;
  --el-button-outline-color: #93c5fd;
}

.lock-tip {
  margin-bottom: 18px;
}

.btn-row {
  display: flex;
  gap: 12px;
  width: 100%;
}

.btn-row .el-button {
  flex: 1;
}

.auth-footer {
  margin-top: 10px;
  text-align: center;
  font-size: 14px;
  color: #94a3b8;
}

.auth-footer a {
  color: #2563eb;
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
    padding: 36px 20px 56px;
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
