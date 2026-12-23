<template>
  <div class="app-page home-page">
    <section class="greeting-bar">
      <div class="greeting-copy">
        <p class="greeting-eyebrow">{{ greetingLine }}</p>
        <h1>{{ heading }}</h1>
      </div>
      <div v-if="headerActions.length" class="page-actions">
        <el-button
          v-for="action in headerActions"
          :key="action.name"
          :type="action.primary ? 'primary' : 'default'"
          @click="go(action.name)"
        >
          <el-icon v-if="action.icon"><component :is="action.icon" /></el-icon>
          {{ action.label }}
        </el-button>
      </div>
    </section>

    <!-- 猎头工作台 -->
    <template v-if="userStore.isHeadhunter">
      <div v-loading="loading" class="kpi-grid">
        <div class="kpi-card">
          <span class="kpi-card__icon" style="--icon-bg: #eef2ff; --icon-color: #4f46e5"><el-icon><List /></el-icon></span>
          <div class="kpi-card__value">{{ fmt(kpi.activeAssignments) }}</div>
          <div class="kpi-card__label">进行中任务</div>
          <div class="kpi-card__hint">合作中的需求</div>
        </div>
        <div class="kpi-card">
          <span class="kpi-card__icon" style="--icon-bg: #f5f3ff; --icon-color: #7c3aed"><el-icon><Avatar /></el-icon></span>
          <div class="kpi-card__value">{{ fmt(kpi.candidateTotal) }}</div>
          <div class="kpi-card__label">人才库候选人</div>
          <div class="kpi-card__hint">全部候选人档案</div>
        </div>
        <div class="kpi-card">
          <span class="kpi-card__icon" style="--icon-bg: #fffbeb; --icon-color: #d97706"><el-icon><Tickets /></el-icon></span>
          <div class="kpi-card__value">{{ fmt(kpi.pendingApplications) }}</div>
          <div class="kpi-card__label">待处理投递</div>
          <div class="kpi-card__hint">新投递待筛选</div>
        </div>
        <div class="kpi-card">
          <span class="kpi-card__icon" style="--icon-bg: #eef2ff; --icon-color: #4f46e5"><el-icon><Promotion /></el-icon></span>
          <div class="kpi-card__value">{{ fmt(kpi.followingRecommendations) }}</div>
          <div class="kpi-card__label">跟进中推荐</div>
          <div class="kpi-card__hint">已推荐 / 面试流程中</div>
        </div>
      </div>

      <nav class="flow-strip" aria-label="快捷流程">
        <button
          v-for="step in chainSteps"
          :key="step.step"
          type="button"
          class="flow-step"
          :class="{ 'flow-step--ai': step.ai }"
          @click="goStep(step)"
        >
          <span class="flow-step__num">{{ step.step }}</span>
          <strong class="flow-step__title">{{ step.title }}</strong>
          <span v-if="step.ai" class="flow-step__ai">AI</span>
        </button>
      </nav>

      <div class="home-grid">
        <section class="panel">
          <div class="panel-head">
            <h2>我的招聘需求</h2>
            <div class="panel-links">
              <el-button link type="primary" @click="goJobs('invited')">
                待接受邀请<template v-if="invitedCount"> ({{ invitedCount }})</template>
              </el-button>
              <el-button link type="primary" @click="goJobs('active')">查看全部</el-button>
            </div>
          </div>
          <div v-loading="loading" class="panel-body">
            <article v-for="task in tasks.slice(0, 6)" :key="task.id" class="task-row" @click="goTask(task)">
              <div class="task-main">
                <strong>{{ task.job_snapshot?.title || '未命名需求' }}</strong>
                <span v-if="task.round_no">第 {{ task.round_no }} 次邀请</span>
              </div>
              <div class="task-meta">
                <span class="status-pill" :class="assignmentPill(task.status)">{{ assignmentText(task.status) }}</span>
                <span v-if="task.status === 'active' && !task.has_current_authorization" class="status-pill status-pill--warning">
                  当前无合作权限
                </span>
              </div>
            </article>
            <el-empty
              v-if="!loading && !tasks.length"
              description="暂无正在合作的需求"
              :image-size="72"
            />
          </div>
        </section>

        <div class="home-side">
          <section class="panel">
            <div class="panel-head">
              <h2>待审核投递</h2>
              <el-button link type="primary" @click="go('Jobs')">查看招聘需求</el-button>
            </div>
            <div v-loading="loading" class="panel-body">
              <div
                v-for="app in pendingApps"
                :key="app.id"
                class="mini-row"
                @click="goApplicationJob(app)"
              >
                <div class="mini-main">
                  <strong>{{ app.candidate_name || '候选人' }}</strong>
                  <small>{{ app.job_title || '未命名岗位' }}</small>
                </div>
                <span class="status-pill status-pill--warning">待审核</span>
              </div>
              <el-empty
                v-if="!loading && !pendingApps.length"
                description="暂无待审核投递"
                :image-size="60"
              />
            </div>
          </section>
        </div>
      </div>
    </template>

    <!-- 管理员工作台 -->
    <template v-else-if="userStore.isAdmin">
      <div class="kpi-grid kpi-grid--5">
        <button
          v-for="entry in adminEntries"
          :key="entry.name"
          type="button"
          class="kpi-card is-clickable admin-entry"
          @click="go(entry.name)"
        >
          <span class="kpi-card__icon" :style="{ '--icon-bg': entry.bg, '--icon-color': entry.color }">
            <el-icon><component :is="entry.icon" /></el-icon>
          </span>
          <div class="admin-entry__title">{{ entry.title }}</div>
          <div class="kpi-card__label">{{ entry.desc }}</div>
        </button>
      </div>
    </template>

    <!-- 客户招聘方工作台 -->
    <template v-else-if="userStore.user?.role === 'recruiter'">
      <section v-if="!userStore.user?.company_id" class="join-card">
        <span class="join-card__icon"><el-icon><OfficeBuilding /></el-icon></span>
        <div class="join-card__copy">
          <h2>完成入企，开始招聘协作</h2>
          <p>你的账号尚未加入企业。进入「企业成员」处理主管发来的邀请，加入后即可发布需求、查看推荐反馈。</p>
        </div>
        <el-button type="primary" @click="go('Company')">前往企业成员</el-button>
      </section>

      <template v-else>
        <div class="company-strip">
          <div class="company-strip__main">
            <strong>{{ userStore.user?.company_name || '我的企业' }}</strong>
            <span>
              {{ userStore.isManager
                ? '主管可确认需求、邀请猎头合作、管理企业成员。'
                : '员工可查看本企业需求并提交推荐反馈；成员管理由主管操作。' }}
            </span>
          </div>
          <span class="status-pill" :class="userStore.isManager ? 'status-pill--purple' : 'status-pill--info'">
            {{ userStore.isManager ? '企业主管' : '普通员工' }}
          </span>
        </div>

        <div v-loading="loading" class="kpi-grid">
          <div class="kpi-card">
            <span class="kpi-card__icon" style="--icon-bg: #eef2ff; --icon-color: #4f46e5"><el-icon><Briefcase /></el-icon></span>
            <div class="kpi-card__value">{{ fmt(kpi.jobTotal) }}</div>
            <div class="kpi-card__label">本企业需求</div>
            <div class="kpi-card__hint">全部招聘需求</div>
          </div>
          <div class="kpi-card">
            <span class="kpi-card__icon" style="--icon-bg: #ecfeff; --icon-color: #0891b2"><el-icon><Connection /></el-icon></span>
            <div class="kpi-card__value">{{ fmt(kpi.activeUndertakes) }}</div>
            <div class="kpi-card__label">合作中需求</div>
            <div class="kpi-card__hint">猎头正在跟进的需求</div>
          </div>
          <div class="kpi-card">
            <span class="kpi-card__icon" style="--icon-bg: #fffbeb; --icon-color: #d97706"><el-icon><ChatDotRound /></el-icon></span>
            <div class="kpi-card__value">{{ fmt(kpi.pendingRecommendations) }}</div>
            <div class="kpi-card__label">待处理推荐</div>
            <div class="kpi-card__hint">待沟通 / 待反馈</div>
          </div>
          <div class="kpi-card">
            <span class="kpi-card__icon" style="--icon-bg: #f0fdf4; --icon-color: #16a34a"><el-icon><Calendar /></el-icon></span>
            <div class="kpi-card__value">{{ fmt(kpi.interviewStage) }}</div>
            <div class="kpi-card__label">面试中 / 通过</div>
            <div class="kpi-card__hint">进入面试流程的推荐</div>
          </div>
        </div>

        <section class="panel">
          <div class="panel-head">
            <h2>待反馈推荐</h2>
            <el-button link type="primary" @click="go('Jobs')">查看招聘需求</el-button>
          </div>
          <div v-loading="loading" class="panel-body">
            <article
              v-for="rec in pendingRecs"
              :key="rec.id"
              class="task-row"
              @click="goRecommendation(rec)"
            >
              <div class="task-main">
                <strong>{{ rec.job_title || '未命名岗位' }}</strong>
                <span>{{ recCandidateName(rec) }}</span>
              </div>
              <div class="task-meta">
                <span class="status-pill" :class="recPill(rec.status)">{{ recText(rec.status) }}</span>
                <span class="ai-badge">查看详情与 AI 面试题</span>
              </div>
            </article>
            <el-empty
              v-if="!loading && !pendingRecs.length"
              description="暂无待反馈的推荐"
              :image-size="72"
            />
          </div>
        </section>
      </template>
    </template>

    <!-- 求职者工作台 -->
    <template v-else-if="userStore.isJobseeker">
      <section class="hero-card">
        <h2 class="hero-card__title">发现你的下一份高端机会</h2>
        <p class="hero-card__sub">精选企业直委与专业猎头寻访岗位，透明追踪每一次投递进展</p>
        <div class="hero-card__search">
          <el-input
            v-model="keyword"
            size="large"
            clearable
            placeholder="搜索职位关键词，如：Java 架构师、产品经理"
            @keyup.enter="goSearch"
          >
            <template #prefix><el-icon><Search /></el-icon></template>
          </el-input>
          <el-button size="large" type="primary" class="js-primary-btn" @click="goSearch">搜索职位</el-button>
        </div>
        <div class="hero-card__pills">
          <button type="button" class="quick-pill" @click="go('Jobs')">浏览全部职位</button>
          <button type="button" class="quick-pill" @click="go('JobseekerResume')">完善我的简历</button>
          <button type="button" class="quick-pill" @click="go('Applications')">查看投递进度</button>
        </div>
      </section>

      <div v-loading="loading" class="js-grid">
        <section class="panel js-card">
          <div class="panel-head">
            <h2>我的简历</h2>
            <el-button link type="primary" @click="go('JobseekerResume')">管理我的简历</el-button>
          </div>
          <div class="panel-body">
            <div v-if="primaryResume" class="resume-file">
              <span class="resume-file__icon"><el-icon><Document /></el-icon></span>
              <div class="resume-file__main">
                <strong>{{ primaryResume.original_name || '未命名简历' }}</strong>
                <span>{{ resumeMeta(primaryResume) }}</span>
              </div>
              <span class="status-pill status-pill--success resume-file__badge">当前默认主简历</span>
            </div>
            <el-empty
              v-else-if="!loading"
              description="还没有上传简历，上传后即可投递并查看匹配推荐"
              :image-size="72"
            >
              <el-button type="primary" class="js-primary-btn" @click="go('JobseekerResume')">去上传简历</el-button>
            </el-empty>
            <p v-if="primaryResume" class="js-hint">
              共 {{ fmt(kpi.resumeCount) }} 份简历 · 投递默认使用主简历
            </p>
          </div>
        </section>

        <section class="panel js-card">
          <div class="panel-head">
            <h2>最近投递进展</h2>
            <el-button link type="primary" @click="go('Applications')">查看全部投递</el-button>
          </div>
          <div class="panel-body">
            <article
              v-for="app in recentApplications"
              :key="app.id"
              class="apply-row"
              @click="go('Applications')"
            >
              <div class="apply-row__main">
                <strong>{{ app.job_title || '未命名岗位' }}</strong>
                <small>{{ fmtTime(app.status_updated_at || app.submitted_at) }}</small>
              </div>
              <span class="status-pill" :class="applicationPill(app.status)">{{ applicationText(app.status) }}</span>
            </article>
            <el-empty
              v-if="!loading && !recentApplications.length"
              description="还没有投递记录，去职位广场逛逛吧"
              :image-size="72"
            >
              <el-button type="primary" class="js-primary-btn" @click="go('Jobs')">去逛职位广场</el-button>
            </el-empty>
          </div>
        </section>
      </div>
    </template>

    <!-- 角色未加载完成 / 未知角色：安全占位，避免闪烁错误页面 -->
    <section v-else class="panel placeholder-panel">
      <p class="placeholder-text">正在加载工作台信息，请稍候…</p>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Avatar,
  Briefcase,
  Calendar,
  ChatDotRound,
  Connection,
  Document,
  List,
  OfficeBuilding,
  Plus,
  Promotion,
  Search,
  Shop,
  Tickets,
  User,
} from '@element-plus/icons-vue'
import { useUserStore } from '@/stores/user'
import { listAssignments } from '@/api/assignment'
import { listCandidates } from '@/api/candidate'
import { listApplications, listMyApplications, listMyResumes } from '@/api/jobseeker'
import { listRecommendations } from '@/api/recommendation'
import { listJobs } from '@/api/job'

const router = useRouter()
const userStore = useUserStore()

const loading = ref(false)
const tasks = ref([])
const pendingApps = ref([])
const pendingRecs = ref([])
const myResumes = ref([])
const myApplications = ref([])
const keyword = ref('')

const kpi = reactive({
  activeAssignments: null,
  candidateTotal: null,
  pendingApplications: null,
  followingRecommendations: null,
  jobTotal: null,
  activeUndertakes: null,
  pendingRecommendations: null,
  interviewStage: null,
  resumeCount: null,
})

const greetingWord = computed(() => {
  const hour = new Date().getHours()
  if (hour < 6) return '夜深了'
  if (hour < 12) return '早上好'
  if (hour < 18) return '下午好'
  return '晚上好'
})

const heading = computed(() => '工作台')

const greetingLine = computed(() => {
  const name = userStore.displayName || userStore.roleLabel || '你好'
  return `${greetingWord.value}，${name}`
})

const headerActions = computed(() => {
  if (userStore.isHeadhunter) {
    return [
      { name: 'Candidates', label: '录入候选人', primary: true, icon: Plus },
    ]
  }
  if (userStore.user?.role === 'recruiter' && userStore.user?.company_id) {
    return [
      { name: 'Jobs', label: '查看招聘需求', primary: true },
    ]
  }
  return []
})

// 猎头：一行紧凑快捷流程条（招聘需求已融合原合作需求与推荐管理）
const chainSteps = [
  { step: 1, title: '招聘需求', desc: '接受邀请 · 跟进合作', to: 'Jobs', tab: 'active' },
  { step: 2, title: '录入候选人', desc: '档案 · 简历 · 沟通', to: 'Candidates' },
  { step: 3, title: 'AI 智能匹配', desc: '技能识别 · 人岗匹配', to: 'Candidates', ai: true },
  { step: 4, title: '推荐到岗位', desc: '在岗位内管理推荐', to: 'Jobs', tab: 'active' },
]

// 管理员：5 个平台运营入口
const adminEntries = [
  { name: 'Companies', title: '企业管理', desc: '客户企业与成员', icon: OfficeBuilding, bg: '#eef2ff', color: '#4f46e5' },
  { name: 'Users', title: '用户管理', desc: '账号状态与启用禁用', icon: User, bg: '#f5f3ff', color: '#7c3aed' },
  { name: 'Agencies', title: '机构管理', desc: '猎头机构与成员', icon: Shop, bg: '#ecfeff', color: '#0891b2' },
  { name: 'Candidates', title: '人才库', desc: '候选人归属与异常提醒', icon: Avatar, bg: '#fffbeb', color: '#d97706' },
  { name: 'Recommendations', title: '推荐记录', desc: '推荐与历史记录', icon: Promotion, bg: '#fef2f2', color: '#dc2626' },
]

// 求职者：简历状态派生
const primaryResume = computed(() => myResumes.value.find((item) => item.is_primary) || null)
const invitedCount = computed(() => tasks.value.filter((item) => item?.status === 'invited').length)

const APPLICATION_TEXT = {
  submitted: '已投递',
  screening: '筛选中',
  interview: '面试中',
  offer: '已发 Offer',
  rejected: '未通过',
  withdrawn: '已撤回',
}
const APPLICATION_PILL = {
  submitted: 'status-pill--info',
  screening: 'status-pill--warning',
  interview: 'status-pill--indigo',
  offer: 'status-pill--success',
  rejected: 'status-pill--danger',
  withdrawn: 'status-pill--soft-danger',
}

function applicationTime(item) {
  const time = new Date(item.status_updated_at || item.submitted_at || '').getTime()
  return Number.isNaN(time) ? 0 : time
}

const recentApplications = computed(() =>
  myApplications.value
    .filter((item) => item.record_kind !== 'duplicate')
    .slice()
    .sort((a, b) => applicationTime(b) - applicationTime(a))
    .slice(0, 5),
)

function applicationText(status) {
  return APPLICATION_TEXT[status] || status
}

function applicationPill(status) {
  return APPLICATION_PILL[status] || 'status-pill--neutral'
}

const ASSIGNMENT_TEXT = {
  invited: '待接受',
  active: '已承接',
  declined: '已拒绝',
  cancelled: '已撤销',
  completed: '已完成',
}
const ASSIGNMENT_PILL = {
  invited: 'status-pill--warning',
  active: 'status-pill--success',
  declined: 'status-pill--neutral',
  cancelled: 'status-pill--danger',
  completed: 'status-pill--neutral',
}
const REC_TEXT = {
  pending_contact: '待发送',
  contacted: '待发送',
  pending_recommend: '待发送',
  recommended: '已推荐',
  accepted: '已推荐',
  interviewing: '面试中',
  passed: '已通过',
  rejected: '不合适',
}
const REC_PILL = {
  pending_contact: 'status-pill--warning',
  contacted: 'status-pill--warning',
  pending_recommend: 'status-pill--warning',
  recommended: 'status-pill--info',
  accepted: 'status-pill--info',
  interviewing: 'status-pill--indigo',
  passed: 'status-pill--success',
  rejected: 'status-pill--neutral',
}

function fmt(value) {
  return value == null ? '—' : value
}

function fmtTime(value) {
  return value ? String(value).replace('T', ' ').slice(0, 16) : '—'
}

// 推荐候选人展示名：优先候选人姓名，其次交付时岗位名称，最后兜底“候选人”
function recCandidateName(rec) {
  return rec?.candidate_name || rec?.delivery_snapshot?.candidate?.name || rec?.job_title || '候选人'
}

// 简历元信息：第 N 版 · 上传时间（无版本号时不展示版本）
function resumeMeta(resume) {
  const uploaded = `上传于 ${fmtTime(resume?.created_at)}`
  return resume?.version ? `第 ${resume.version} 版 · ${uploaded}` : uploaded
}

function go(name, query) {
  router.push(query ? { name, query } : { name })
}

// 招聘需求列表快捷跳转（tab: active 寻访中 / invited 待接受邀请 / historical 历史已结束）
function goJobs(tab) {
  router.push({ name: 'Jobs', query: tab ? { tab } : {} })
}

function goStep(step) {
  if (step.tab) {
    goJobs(step.tab)
    return
  }
  go(step.to)
}

function goSearch() {
  const kw = keyword.value.trim()
  router.push({ name: 'Jobs', query: kw ? { keyword: kw } : {} })
}

function goTask(task) {
  if (task?.job_id) {
    router.push({ name: 'JobDetail', params: { id: task.job_id } })
    return
  }
  router.push({ name: 'AssignmentDetail', params: { id: task.id } })
}

function goRecommendation(rec) {
  if (rec?.id) {
    router.push({ name: 'RecommendationDetail', params: { id: rec.id } })
    return
  }
  if (rec?.job_id) {
    router.push({ name: 'JobDetail', params: { id: rec.job_id }, query: { tab: 'recommendations' } })
    return
  }
  go('Jobs')
}

function goApplicationJob(app) {
  if (app?.job_id) {
    router.push({ name: 'JobDetail', params: { id: app.job_id }, query: { tab: 'applications' } })
    return
  }
  go('Jobs')
}

function assignmentText(status) {
  return ASSIGNMENT_TEXT[status] || status
}

function assignmentPill(status) {
  return ASSIGNMENT_PILL[status] || 'status-pill--neutral'
}

function recText(status) {
  return REC_TEXT[status] || status
}

function recPill(status) {
  return REC_PILL[status] || 'status-pill--neutral'
}

// 单路取数：失败返回 fallback，仅 console 记录，不打断工作台
async function safe(fn, fallback = null) {
  try {
    return await fn()
  } catch (error) {
    console.error('[HomeView] 指标加载失败', error)
    return fallback
  }
}

function asArray(value) {
  return Array.isArray(value) ? value : []
}

async function loadHeadhunter() {
  const [assignments, candidates, applications, recommendations] = await Promise.all([
    safe(() => listAssignments(), []),
    safe(() => listCandidates({ page: 1, size: 1 })),
    safe(() => listApplications(), []),
    safe(() => listRecommendations({ page: 1, size: 100 })),
  ])
  const assignmentList = asArray(assignments)
  const applicationList = asArray(applications)
  const pending = applicationList.filter(
    (item) => item.status === 'submitted' && item.record_kind !== 'duplicate',
  )
  const recItems = asArray(recommendations?.items)

  tasks.value = assignmentList
  pendingApps.value = pending.slice(0, 4)
  kpi.activeAssignments = assignmentList.filter((item) => item.status === 'active').length
  kpi.candidateTotal = candidates?.total ?? null
  kpi.pendingApplications = pending.length
  kpi.followingRecommendations = recItems.filter(
    (item) => ['recommended', 'interviewing', 'accepted'].includes(item.status),
  ).length
}

async function loadRecruiter() {
  const [jobs, assignments, recommendations] = await Promise.all([
    safe(() => listJobs({ page: 1, size: 1 })),
    safe(() => listAssignments(), []),
    safe(() => listRecommendations({ page: 1, size: 100 })),
  ])
  const assignmentList = asArray(assignments)
  const recItems = asArray(recommendations?.items)
  const pendingFeedback = recItems.filter(
    (item) => ['pending_contact', 'contacted', 'pending_recommend', 'recommended', 'accepted'].includes(item.status),
  )

  kpi.jobTotal = jobs?.total ?? null
  kpi.activeUndertakes = assignmentList.filter((item) => item.status === 'active').length
  kpi.pendingRecommendations = pendingFeedback.length
  kpi.interviewStage = recItems.filter(
    (item) => ['interviewing', 'passed'].includes(item.status),
  ).length
  pendingRecs.value = pendingFeedback.slice(0, 5)
}

async function loadJobseeker() {
  const [resumes, applications] = await Promise.all([
    safe(() => listMyResumes(), []),
    safe(() => listMyApplications(), []),
  ])
  myResumes.value = asArray(resumes?.items ?? resumes)
  myApplications.value = asArray(applications)
  kpi.resumeCount = myResumes.value.length
}

async function loadWorkbench() {
  loading.value = true
  try {
    if (userStore.isHeadhunter) {
      await loadHeadhunter()
    } else if (userStore.isAdmin) {
      // 管理员运营入口为静态卡片，无需取数
    } else if (userStore.user?.role === 'recruiter' && userStore.user?.company_id) {
      await loadRecruiter()
    } else if (userStore.isJobseeker) {
      await loadJobseeker()
    }
  } finally {
    loading.value = false
  }
}

onMounted(loadWorkbench)

// 若进入页面时用户信息尚未就绪，角色就绪后补拉一次工作台数据
watch(
  () => userStore.role,
  (role, prev) => {
    if (role && role !== prev) loadWorkbench()
  },
)
</script>

<style scoped>
/* 顶部轻盈问候条 */
.greeting-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 20px 24px;
  background: var(--app-surface, #ffffff);
  border: 1px solid #e6e9f0;
  border-radius: 14px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}

.greeting-copy {
  min-width: 0;
}

.greeting-eyebrow {
  margin: 0 0 4px;
  color: #4f46e5;
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 0.2px;
}

.greeting-bar h1 {
  margin: 0;
  font-size: 24px;
  font-weight: 650;
  letter-spacing: 0.2px;
  color: #0f172a;
}

.home-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr);
  gap: 20px;
  align-items: start;
}

.home-side {
  display: flex;
  flex-direction: column;
  gap: 20px;
  min-width: 0;
}

.panel {
  background: var(--app-surface, #ffffff);
  border: 1px solid #e6e9f0;
  border-radius: 14px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
  padding: 18px 20px;
  min-width: 0;
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 6px;
}

.panel-head h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: #0f172a;
}

.panel-body {
  min-height: 88px;
}

.task-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 13px 0;
  border-bottom: 1px solid #f1f5f9;
  cursor: pointer;
}

.task-row:first-child {
  padding-top: 6px;
}

.task-row:last-child {
  border-bottom: 0;
}

.task-main {
  min-width: 0;
}

.task-main strong {
  display: block;
  font-size: 14px;
  color: #0f172a;
  overflow-wrap: anywhere;
}

.task-main span {
  display: block;
  margin-top: 2px;
  color: #94a3b8;
  font-size: 12px;
}

.task-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.mini-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 11px 0;
  border-bottom: 1px solid #f1f5f9;
  cursor: pointer;
}

.mini-row:first-child {
  padding-top: 4px;
}

.mini-row:last-child {
  border-bottom: 0;
}

.mini-main {
  min-width: 0;
}

.mini-main strong {
  display: block;
  font-size: 13px;
  color: #0f172a;
}

.mini-main small {
  display: block;
  margin-top: 1px;
  color: #94a3b8;
  font-size: 12px;
  overflow-wrap: anywhere;
}

.panel-links {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  flex-shrink: 0;
}

.panel-links .el-button + .el-button {
  margin-left: 0;
}

/* 猎头：一行紧凑快捷流程条（简洁待办流，不占首屏） */
.flow-strip {
  display: flex;
  align-items: stretch;
  height: 48px;
  margin-bottom: 16px;
  border: 1px solid #e6e9f0;
  border-radius: 14px;
  background: var(--app-surface, #ffffff);
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
  overflow: hidden;
}

.flow-step {
  flex: 1 1 0;
  min-width: 0;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 0 14px;
  border: 0;
  border-right: 1px solid #f1f5f9;
  background: transparent;
  font: inherit;
  color: inherit;
  text-align: left;
  cursor: pointer;
  transition: background-color 0.15s ease;
}

.flow-step:last-child {
  border-right: 0;
}

.flow-step:hover {
  background: #f8fafc;
}

.flow-step--ai {
  background: linear-gradient(135deg, #fbfdff 0%, #f5f3ff 100%);
}

.flow-step--ai:hover {
  background: linear-gradient(135deg, #f5f9ff 0%, #ede9fe 100%);
}

.flow-step__num {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #eef2ff;
  color: #4338ca;
  font-size: 11px;
  font-weight: 700;
  flex-shrink: 0;
}

.flow-step--ai .flow-step__num {
  background: linear-gradient(135deg, #4f46e5, #7c3aed);
  color: #ffffff;
}

.flow-step__title {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
  white-space: nowrap;
  flex-shrink: 0;
}

.flow-step__desc {
  min-width: 0;
  color: #94a3b8;
  font-size: 12px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.flow-step__ai {
  margin-left: auto;
  padding: 1px 6px;
  border-radius: 999px;
  background: #ede9fe;
  color: #6d28d9;
  font-size: 10px;
  font-weight: 600;
  flex-shrink: 0;
}

/* 管理员入口卡为 button 元素时的基础重置 */
.kpi-grid button.kpi-card {
  font: inherit;
  color: inherit;
  width: 100%;
  text-align: left;
}

.admin-entry__title {
  font-size: 15px;
  font-weight: 600;
  color: #0f172a;
  line-height: 1.4;
}

.placeholder-panel {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 200px;
}

.placeholder-text {
  margin: 0;
  color: #94a3b8;
  font-size: 13px;
}

/* 招聘方：入企引导卡 */
.join-card {
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 26px 26px;
  border: 1px solid #dbeafe;
  border-radius: 12px;
  background: linear-gradient(135deg, #eef2ff 0%, #f5f3ff 100%);
  box-shadow: var(--app-shadow-sm);
}

.join-card__icon {
  display: grid;
  place-items: center;
  width: 52px;
  height: 52px;
  border-radius: 14px;
  background: #ffffff;
  color: #4f46e5;
  font-size: 26px;
  flex-shrink: 0;
  box-shadow: var(--app-shadow-sm);
}

.join-card__copy {
  flex: 1;
  min-width: 0;
}

.join-card__copy h2 {
  margin: 0;
  font-size: 17px;
  font-weight: 600;
  color: #0f172a;
}

.join-card__copy p {
  margin: 6px 0 0;
  color: #64748b;
  font-size: 13px;
  line-height: 1.7;
}

/* 招聘方：企业身份条 */
.company-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 20px;
  border: 1px solid var(--app-border, #e6e9f0);
  border-radius: 12px;
  background: var(--app-surface, #ffffff);
  box-shadow: var(--app-shadow-sm);
}

.company-strip__main {
  min-width: 0;
}

.company-strip__main strong {
  display: block;
  font-size: 16px;
  font-weight: 600;
  color: #0f172a;
}

.company-strip__main span {
  display: block;
  margin-top: 3px;
  color: #64748b;
  font-size: 12px;
  line-height: 1.6;
}

.hero-card {
  border-radius: 16px;
  padding: 36px 40px;
  border: 1px solid #e0e7ff;
  background: linear-gradient(135deg, #eef2ff 0%, #e0e7ff 55%, #f5f3ff 100%);
  box-shadow: 0 6px 24px rgba(15, 23, 42, 0.06);
  margin-bottom: 20px;
}

.hero-card__title {
  margin: 0;
  font-size: 28px;
  font-weight: 700;
  letter-spacing: -0.01em;
  color: #0f172a;
}

.hero-card__sub {
  margin: 8px 0 0;
  color: #64748b;
  font-size: 14px;
  line-height: 1.7;
}

.hero-card__search {
  display: flex;
  gap: 12px;
  max-width: 640px;
  margin: 20px 0 16px;
}

.hero-card__search .el-input {
  flex: 1;
}

.hero-card__search .el-button {
  flex-shrink: 0;
}

.hero-card__pills {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.quick-pill {
  display: inline-flex;
  align-items: center;
  padding: 7px 16px;
  border-radius: 999px;
  border: 1px solid #e6e9f0;
  background: #ffffff;
  color: #334155;
  font: inherit;
  font-size: 13px;
  line-height: 1.5;
  cursor: pointer;
  transition: border-color 0.15s ease, color 0.15s ease, background-color 0.15s ease;
}

.quick-pill:hover {
  border-color: #4f46e5;
  color: #4f46e5;
  background: #eef2ff;
}

.js-grid {
  display: grid;
  grid-template-columns: 5fr 7fr;
  gap: 20px;
  align-items: start;
}

.js-card {
  border-radius: 14px;
  padding: 22px 24px;
  box-shadow: 0 6px 24px rgba(15, 23, 42, 0.06);
}

.js-primary-btn {
  background: #4f46e5;
  border-color: #4f46e5;
}

.js-primary-btn:hover,
.js-primary-btn:focus {
  background: #4338ca;
  border-color: #4338ca;
}

.js-primary-btn:active {
  background: #3730a3;
  border-color: #3730a3;
}

.resume-file {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
}

.resume-file__icon {
  display: grid;
  place-items: center;
  width: 46px;
  height: 46px;
  border-radius: 12px;
  background: #eef2ff;
  color: #4f46e5;
  font-size: 22px;
  flex-shrink: 0;
}

.resume-file__main {
  flex: 1;
  min-width: 180px;
}

.resume-file__main strong {
  display: block;
  font-size: 15px;
  color: #0f172a;
  overflow-wrap: anywhere;
}

.resume-file__main span {
  display: block;
  margin-top: 3px;
  color: #94a3b8;
  font-size: 12px;
}

.resume-file__badge {
  flex-shrink: 0;
}

.js-hint {
  margin: 12px 0 0;
  padding-top: 12px;
  border-top: 1px dashed #eef2f7;
  color: #94a3b8;
  font-size: 12px;
}

.apply-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 12px 0;
  border-bottom: 1px solid #f1f5f9;
  cursor: pointer;
}

.apply-row:first-child {
  padding-top: 4px;
}

.apply-row:last-child {
  border-bottom: 0;
  padding-bottom: 0;
}

.apply-row__main {
  min-width: 0;
}

.apply-row__main strong {
  display: block;
  font-size: 14px;
  color: #0f172a;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.apply-row__main small {
  display: block;
  margin-top: 2px;
  color: #94a3b8;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.status-pill--indigo {
  --dot-color: #4f46e5;
  background: #eef2ff;
  color: #4338ca;
  border-color: #e0e7ff;
}

.status-pill--soft-danger {
  --dot-color: #f43f5e;
  background: #fff1f2;
  color: #be123c;
  border-color: #ffe4e6;
}

@media (max-width: 1150px) {
  .home-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 900px) {
  .js-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .flow-strip {
    overflow-x: auto;
  }

  .flow-step {
    flex: 0 0 auto;
    min-width: 150px;
  }

  .flow-step__desc {
    display: none;
  }
}

@media (max-width: 800px) {
  .greeting-bar {
    flex-direction: column;
    align-items: flex-start;
    padding: 16px;
  }

  .task-row {
    align-items: flex-start;
    flex-direction: column;
    gap: 8px;
  }

  .task-meta {
    justify-content: flex-start;
  }

  .join-card {
    flex-direction: column;
    align-items: flex-start;
  }

  .company-strip {
    flex-direction: column;
    align-items: flex-start;
  }

  .hero-card {
    padding: 26px 22px;
  }

  .hero-card__search {
    flex-direction: column;
  }

  .apply-row {
    align-items: flex-start;
    flex-direction: column;
    gap: 8px;
  }

  .panel {
    padding: 16px;
  }
}

@media (prefers-reduced-motion: no-preference) {
  .kpi-grid button.kpi-card {
    transition: box-shadow 0.2s ease, transform 0.2s ease;
  }

  .kpi-grid button.kpi-card:hover {
    border-color: #d9deea;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
    transform: none;
  }

  .task-row,
  .mini-row {
    transition: background-color 0.15s ease;
  }

  .task-row:hover,
  .mini-row:hover {
    background: #f8fafc;
  }
}

@media (prefers-reduced-motion: no-preference) {
  .js-card {
    transition: box-shadow 0.2s ease, transform 0.2s ease;
  }

  .js-card:hover {
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
    transform: none;
  }

  .apply-row {
    transition: background-color 0.15s ease;
  }

  .apply-row:hover {
    background: #f8fafc;
  }
}
</style>
