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
          <h2 class="form-title">创建新账号</h2>
          <p class="form-subtitle">完成注册即可体验智能人岗匹配与候选人推荐</p>
        </header>

        <el-form
          ref="formRef"
          :model="form"
          :rules="rules"
          label-position="top"
          @submit.prevent="handleRegister"
        >
          <el-form-item label="用户名" prop="username">
            <el-input
              v-model="form.username"
              placeholder="3-50 位字符，登录时使用"
              :prefix-icon="User"
              size="large"
              clearable
            />
          </el-form-item>

          <el-form-item label="密码" prop="password">
            <el-input
              v-model="form.password"
              type="password"
              placeholder="6-50 位字符"
              :prefix-icon="Lock"
              size="large"
              show-password
            />
          </el-form-item>

          <el-form-item label="确认密码" prop="confirmPassword">
            <el-input
              v-model="form.confirmPassword"
              type="password"
              placeholder="请再次输入密码"
              :prefix-icon="Lock"
              size="large"
              show-password
            />
          </el-form-item>

          <el-form-item label="真实姓名（选填）" prop="real_name">
            <el-input v-model="form.real_name" placeholder="选填，用于展示与沟通" size="large" clearable />
          </el-form-item>

          <el-form-item label="身份" prop="role">
            <el-radio-group v-model="form.role" @change="handleRoleChange">
              <el-radio-button value="recruiter">企业招聘方</el-radio-button>
              <el-radio-button value="headhunter">猎头</el-radio-button>
              <el-radio-button value="jobseeker">求职者</el-radio-button>
            </el-radio-group>
          </el-form-item>

          <!-- 招聘方需要归属企业：首位注册者建企业并成为主管 -->
          <template v-if="form.role === 'recruiter'">
            <el-form-item label="如何加入企业">
              <el-radio-group v-model="form.company_join_mode" class="join-mode-group">
                <el-radio value="create">创建新企业</el-radio>
                <el-radio value="invited">先注册，稍后接受企业邀请加入</el-radio>
              </el-radio-group>
            </el-form-item>
            <el-form-item v-if="form.company_join_mode === 'create'" label="所属企业名称" prop="company_name">
              <el-input
                v-model="form.company_name"
                placeholder="如：××科技有限公司"
                size="large"
                clearable
              />
            </el-form-item>
            <el-alert
              class="role-tip"
              type="info"
              :closable="false"
              show-icon
              :title="form.company_join_mode === 'create' ? '创建新企业后，你将自动成为该企业主管。' : '注册后等待企业主管发送邀请，接受邀请即可加入企业（邀请 7 天内有效）。'"
            />
          </template>

          <el-form-item label="邮箱（选填）" prop="email">
            <el-input v-model="form.email" placeholder="选填，用于通知联系" size="large" clearable />
          </el-form-item>

          <el-form-item label="手机号（选填）" prop="phone">
            <el-input v-model="form.phone" placeholder="选填，11 位手机号" size="large" clearable />
          </el-form-item>

          <div class="section-head">
            <el-divider content-position="left">安全设置（密保问题，用于找回密码）</el-divider>
            <el-button link type="primary" class="section-toggle" @click="securityOpen = !securityOpen">
              {{ securityOpen ? '收起' : '展开' }}
            </el-button>
          </div>

          <div v-show="securityOpen" class="security-block">
            <el-form-item
              v-for="(item, index) in form.security_answers"
              :key="index"
              :label="`问题 ${index + 1}`"
              :prop="`security_answers.${index}.answer`"
              :rules="[
                { required: true, message: '请填写密保答案', trigger: 'blur' },
                { max: 50, message: '长度不超过 50 个字符', trigger: 'blur' },
              ]"
            >
              <div class="security-row">
                <el-select v-model="item.question_code" placeholder="请选择问题" size="large" style="width: 100%">
                  <el-option
                    v-for="q in securityQuestions"
                    :key="q.code"
                    :label="q.text"
                    :value="q.code"
                    :disabled="isQuestionUsed(q.code, index)"
                  />
                </el-select>
                <el-input v-model="item.answer" placeholder="请输入答案" maxlength="50" size="large" clearable />
              </div>
            </el-form-item>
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
              注册
            </el-button>
          </el-form-item>

          <div class="auth-footer">
            已有账号？
            <router-link to="/login">去登录</router-link>
          </div>
        </el-form>
      </div>
    </main>
  </div>
</template>

<script setup>
import { ref, reactive } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { User, Lock } from '@element-plus/icons-vue'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()

// 纯展示：品牌侧板版权年份
const currentYear = new Date().getFullYear()

// 与后端 SECURITY_QUESTIONS 保持一致的题目文案
const securityQuestions = [
  { code: 'primary_school', text: '你就读的第一所小学叫什么名字？' },
  { code: 'mother_name', text: '你母亲的姓名是什么？' },
  { code: 'birth_city', text: '你出生的城市是哪个？' },
]

const formRef = ref(null)
const loading = ref(false)
const agreed = ref(false)
const agreeError = ref('')
// 密保问题分组可折叠，默认展开；校验失败时自动展开，保证字段完整提交
const securityOpen = ref(true)

const form = reactive({
  username: '',
  password: '',
  confirmPassword: '',
  real_name: '',
  email: '',
  phone: '',

  role: 'recruiter',
  company_name: '',
  company_join_mode: 'create',
  // 固定 3 题，默认按顺序取三题
  security_answers: securityQuestions.map((q) => ({
    question_code: q.code,
    answer: '',
  })),
})

// 该题目是否已被其他行占用（保证 3 道题不重复）
function isQuestionUsed(code, currentIndex) {
  return form.security_answers.some(
    (item, index) => index !== currentIndex && item.question_code === code,
  )
}

// 切换身份时清掉无关字段，避免残留脏数据
function handleRoleChange(value) {
  if (value !== 'recruiter') {
    form.company_name = ''
    form.company_join_mode = 'create'
  }
}

// 确认密码校验
const validateConfirm = (rule, value, callback) => {
  if (value !== form.password) {
    callback(new Error('两次输入的密码不一致'))
  } else {
    callback()
  }
}

const rules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 3, max: 50, message: '长度在 3 到 50 个字符', trigger: 'blur' },
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, max: 50, message: '长度在 6 到 50 个字符', trigger: 'blur' },
  ],
  confirmPassword: [
    { required: true, message: '请再次输入密码', trigger: 'blur' },
    { validator: validateConfirm, trigger: 'blur' },
  ],
  real_name: [{ max: 50, message: '长度不超过 50 个字符', trigger: 'blur' }],
  email: [
    { type: 'email', message: '邮箱格式不正确', trigger: 'blur' },
    { max: 100, message: '长度不超过 100 个字符', trigger: 'blur' },
  ],
  phone: [
    { max: 20, message: '长度不超过 20 个字符', trigger: 'blur' },
    {
      validator: (_rule, value, callback) => {
        const text = String(value || '').trim()
        if (!text || /^1[3-9]\d{9}$/.test(text)) callback()
        else callback(new Error('请输入 11 位手机号'))
      },
      trigger: 'blur',
    },
  ],
  role: [{ required: true, message: '请选择身份', trigger: 'change' }],
  company_name: [
    { validator: (_rule, value, callback) => {
      if (form.role === 'recruiter' && form.company_join_mode === 'create' && !value?.trim()) callback(new Error('请输入所属企业名称'))
      else callback()
    }, trigger: 'blur' },
    { max: 100, message: '长度不超过 100 个字符', trigger: 'blur' },
  ],
}

// 协议页在路由里按 meta.type 区分内容，用新标签页打开便于对照表单
function openAgreement(type) {
  const url = router.resolve({ name: 'Agreement', params: { type } }).href
  window.open(url, '_blank')
}

async function handleRegister() {
  if (!formRef.value || loading.value) return
  try {
    await formRef.value.validate()
  } catch (e) {
    securityOpen.value = true
    return
  }

  agreeError.value = ''
  if (!agreed.value) {
    agreeError.value = '请先阅读并同意《服务协议》和《隐私政策》'
    return
  }

  loading.value = true
  try {
    // 只提交后端接受的字段
    const payload = {
      username: form.username,
      password: form.password,
      real_name: form.real_name || null,
      email: form.email || null,
      phone: form.phone || null,
      role: form.role,
      company_name: form.role === 'recruiter' && form.company_join_mode === 'create' ? form.company_name : null,
      company_join_mode: form.role === 'recruiter' ? form.company_join_mode : 'create',
      security_answers: form.security_answers.map((item) => ({
        question_code: item.question_code,
        answer: item.answer,
      })),
    }
    await userStore.register(payload)
    ElMessage.success('注册成功，已自动登录')
    router.push('/')
  } catch (err) {
    ElMessage.error(err || '注册失败')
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
  width: 100%;
  padding: 52px 48px 36px;
  gap: 32px;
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
  margin-top: auto;
  margin-bottom: auto;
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

/* Element Plus 视觉微调：输入框/按钮统一 8px 圆角 */
.form-box :deep(.el-input__wrapper),
.form-box :deep(.el-select__wrapper),
.form-box :deep(.el-textarea__inner) {
  border-radius: 8px;
}

.form-box :deep(.el-button) {
  border-radius: 8px;
}

.form-box :deep(.el-divider__text) {
  font-size: 13px;
  font-weight: 600;
  color: #475569;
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

.role-tip {
  margin-bottom: 18px;
}

.join-mode-group {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 0;
}

.section-head {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
}

.section-head :deep(.el-divider) {
  flex: 1;
  margin: 18px 0;
}

.section-toggle {
  flex: none;
  font-size: 12px;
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

.security-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  width: 100%;
}

.agreement-link {
  color: #2563eb;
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

/* 超窄屏：密保问题选择与答案纵向堆叠 */
@media (max-width: 559.98px) {
  .security-row {
    grid-template-columns: 1fr;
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
