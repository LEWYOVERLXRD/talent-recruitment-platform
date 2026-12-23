// 路由配置 + 全局前置守卫
import { createRouter, createWebHistory } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useUserStore } from '@/stores/user'
import { canAccessRoles } from '@/utils/permissions'

// 路由按模块组织：auth（登录/注册/找回密码/协议）、home（首页）
// 后续新增模块（job/resume/application/...）时，在此处分块追加
const routes = [
  // ===== home 模块 =====
  {
    path: '/',
    name: 'Home',
    component: () => import('@/views/home/HomeView.vue'),
    meta: { requiresAuth: true, title: '工作台' },
  },

  // ===== auth 模块 =====
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/auth/LoginView.vue'),
    meta: { title: '登录' },
  },
  {
    path: '/register',
    name: 'Register',
    component: () => import('@/views/auth/RegisterView.vue'),
    meta: { title: '注册' },
  },
  {
    path: '/forgot-password',
    name: 'ForgotPassword',
    component: () => import('@/views/auth/ForgotPasswordView.vue'),
    meta: { title: '找回密码' },
  },
  {
    // 协议静态页：按 :type 区分《服务协议》与《隐私政策》
    path: '/agreement/:type',
    name: 'Agreement',
    component: () => import('@/views/auth/AgreementView.vue'),
    meta: { title: '协议条款' },
  },

  // ===== job 模块（招聘需求管理）=====
  {
    path: '/jobs',
    name: 'Jobs',
    component: () => import('@/views/job/JobListView.vue'),
    meta: {
      requiresAuth: true,
      roles: ['admin', 'recruiter', 'headhunter', 'jobseeker'],
      title: '招聘需求',
    },
  },
  {
    path: '/jobs/:id',
    name: 'JobDetail',
    component: () => import('@/views/job/JobDetailView.vue'),
    meta: {
      requiresAuth: true,
      roles: ['admin', 'recruiter', 'headhunter', 'jobseeker'],
      title: '招聘需求详情',
    },
  },

  // ===== assignment 模块（需求承接/定向邀请）=====
  {
    path: '/jobseeker/resume',
    name: 'JobseekerResume',
    component: () => import('@/views/jobseeker/JobseekerResumeView.vue'),
    meta: { requiresAuth: true, roles: ['jobseeker'], title: '我的简历' },
  },
  {
    path: '/applications',
    name: 'Applications',
    component: () => import('@/views/jobseeker/ApplicationListView.vue'),
    meta: { requiresAuth: true, roles: ['jobseeker', 'headhunter', 'admin'], title: '投递记录' },
  },
  {
    // 合作需求已融合进「招聘需求」单一中心；保留路由名兼容旧跳转，统一重定向到招聘需求列表
    path: '/assignments',
    name: 'Assignments',
    redirect: { name: 'Jobs' },
    meta: {
      requiresAuth: true,
      roles: ['admin', 'recruiter', 'headhunter'],
      title: '招聘需求',
    },
  },
  {
    path: '/assignments/:id',
    name: 'AssignmentDetail',
    component: () => import('@/views/assignment/AssignmentDetailView.vue'),
    meta: {
      requiresAuth: true,
      roles: ['admin', 'recruiter', 'headhunter'],
      title: '合作详情',
    },
  },

  // ===== agency 模块（猎头机构）=====
  {
    path: '/agency',
    name: 'Agency',
    component: () => import('@/views/agency/AgencyView.vue'),
    meta: { requiresAuth: true, roles: ['headhunter'], title: '我的机构' },
  },
  {
    path: '/agency/invitations',
    name: 'AgencyInvitations',
    component: () => import('@/views/agency/AgencyInvitationsView.vue'),
    meta: { requiresAuth: true, roles: ['headhunter'], title: '邀请处理' },
  },
  {
    path: '/agencies',
    name: 'Agencies',
    component: () => import('@/views/agency/AgencyManageView.vue'),
    meta: { requiresAuth: true, roles: ['admin'], title: '机构管理' },
  },
  {
    path: '/users',
    name: 'Users',
    component: () => import('@/views/user/UserListView.vue'),
    meta: { requiresAuth: true, roles: ['admin'], title: '用户管理' },
  },
  {
    path: '/company',
    name: 'Company',
    component: () => import('@/views/company/CompanyView.vue'),
    meta: { requiresAuth: true, roles: ['recruiter'], title: '企业成员' },
  },
  {
    // 平台管理员只读企业信息，与客户自身的 /company 保持独立路由名
    path: '/companies',
    name: 'Companies',
    component: () => import('@/views/company/CompanyAdminView.vue'),
    meta: { requiresAuth: true, roles: ['admin'], title: '企业管理' },
  },

  // ===== candidate 模块（候选人）=====
  {
    path: '/candidates',
    name: 'Candidates',
    component: () => import('@/views/candidate/CandidateListView.vue'),
    meta: { requiresAuth: true, roles: ['admin', 'headhunter'], title: '人才库' },
  },
  {
    path: '/candidates/:id',
    name: 'CandidateDetail',
    component: () => import('@/views/candidate/CandidateDetailView.vue'),
    meta: { requiresAuth: true, roles: ['admin', 'headhunter'], title: '候选人详情' },
  },

  // ===== recommendation 模块（候选人推荐/企业反馈/平台审核）=====
  {
    path: '/recommendations',
    name: 'Recommendations',
    component: () => import('@/views/recommendation/RecommendationListView.vue'),
    meta: {
      requiresAuth: true,
      roles: ['admin', 'recruiter', 'headhunter'],
      title: '候选人推荐',
    },
  },
  {
    path: '/recommendations/:id',
    name: 'RecommendationDetail',
    component: () => import('@/views/recommendation/RecommendationDetailView.vue'),
    meta: {
      requiresAuth: true,
      roles: ['admin', 'recruiter', 'headhunter'],
      title: '推荐详情',
    },
  },

  {
    // 未匹配路由统一回到首页
    path: '/:pathMatch(.*)*',
    redirect: '/',
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// 已登录后无需再访问的页面（协议页不在此列，登录后也应能查看）
const AUTH_PAGES = ['Login', 'Register', 'ForgotPassword']

// 全局前置守卫：
// 1. 访问需要登录的页面时，若未登录则跳转登录页
// 2. 已登录用户访问登录/注册页，重定向到首页
// 3. 页面声明了 meta.roles 时，校验当前用户角色是否有权访问
router.beforeEach(async (to, from, next) => {
  const userStore = useUserStore()

  // 已登录但还没拉取用户信息：拉一次（用于页面展示与角色判断）
  if (userStore.isLoggedIn && !userStore.user) {
    try {
      await userStore.fetchCurrentUser()
    } catch (e) {
      // 拉取失败（token 失效）继续往下走，下面会拦截到登录页
    }
  }

  if (to.meta.requiresAuth && !userStore.isLoggedIn) {
    return next({ name: 'Login', query: { redirect: to.fullPath } })
  }

  // 求职者端已无中转工作台首页：访问 Home 时直接重定向到职位广场（仅拦截 Home，避免循环）
  if (userStore.isLoggedIn && userStore.isJobseeker && to.name === 'Home') {
    return next({ name: 'Jobs' })
  }

  // 保留目标地址；App 显示 403，阻止无权限的业务组件加载。
  if (!canAccessRoles(to.meta.roles, userStore.role)) {
    ElMessage.error('403：当前账号无权访问此页面')
  }

  if (AUTH_PAGES.includes(to.name) && userStore.isLoggedIn) {
    return next({ name: 'Home' })
  }

  next()
})

// 页面标题（求职者端展示 C 端友好名称，与求职门户菜单一致）
const JOBSEEKER_TITLES = {
  Home: '工作台',
  Jobs: '岗位浏览',
  JobDetail: '职位详情',
  Applications: '我的投递',
}

// 各角色侧边栏标题与菜单文案保持一致
const ROLE_TITLES = {
  Recommendations: {
    admin: '推荐记录',
    recruiter: '候选人推荐',
    headhunter: '候选人推荐',
  },
}

router.afterEach((to) => {
  const userStore = useUserStore()
  const title =
    (userStore.role === 'jobseeker' && JOBSEEKER_TITLES[to.name]) ||
    ROLE_TITLES[to.name]?.[userStore.role] ||
    to.meta.title
  if (title) {
    document.title = `${title} - 智能招聘平台`
  }
})

export default router
