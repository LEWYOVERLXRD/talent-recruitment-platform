// 角色、菜单与页面可见性派生规则（纯函数，无框架依赖，便于单元测试）
// 平台角色中文映射
export const ROLE_LABELS = {
  admin: '平台管理员',
  recruiter: '企业招聘方',
  headhunter: '猎头',
  jobseeker: '求职者',
}

// 企业内角色中文映射
export const COMPANY_ROLE_LABELS = {
  manager: '企业主管',
  staff: '普通员工',
}

// 角色菜单：按平台角色 + 企业内角色决定侧边栏可见项
export const MENUS_BY_ROLE = {
  admin: [
    { key: 'dashboard', label: '工作台' },
    { key: 'jobs', label: '招聘需求', done: true },
    { key: 'agencies', label: '机构管理', done: true },
    { key: 'candidates', label: '人才库', done: true },
    { key: 'recommendations', label: '推荐记录', done: true },
    { key: 'companies', label: '企业管理', done: true },
    { key: 'users', label: '用户管理', done: true },
  ],
  recruiter: [
    { key: 'dashboard', label: '工作台' },
    { key: 'jobs', label: '招聘需求', done: true },
    { key: 'company', label: '企业成员', done: true },
  ],
  headhunter: [
    { key: 'dashboard', label: '工作台' },
    { key: 'jobs', label: '招聘需求', done: true },
    { key: 'candidates', label: '人才库', done: true },
    { key: 'agency', label: '我的机构', done: true },
  ],
  jobseeker: [
    { key: 'jobs', label: '找职位', done: true },
    { key: 'applications', label: '我的投递', done: true },
    { key: 'resume', label: '我的简历', done: true },
  ],
}

// 平台角色中文；未知角色原样返回，空角色返回空串
export function getRoleLabel(role) {
  if (!role) return ''
  return ROLE_LABELS[role] || role
}

// 企业内角色中文（非招聘方或未设置时为空串）
export function getCompanyRoleLabel(companyRole) {
  return COMPANY_ROLE_LABELS[companyRole] || ''
}

// 当前平台角色可见的菜单；未知角色返回空数组
export function getMenusByRole(role) {
  return MENUS_BY_ROLE[role] || []
}

// 由后端返回的用户对象派生权限标记（平台角色 + 企业内角色）
export function deriveUserPermissions(user) {
  const role = user?.role || ''
  const companyRole = user?.company_role || ''
  return {
    role,
    companyRole,
    isAdmin: role === 'admin',
    // 企业主管（仅本企业 staff 的管理权限；客户企业主管同源）
    isManager: role === 'recruiter' && companyRole === 'manager',
    isClientManager: role === 'recruiter' && companyRole === 'manager',
    isRecruiterStaff: role === 'recruiter' && companyRole === 'staff',
    isHeadhunter: role === 'headhunter',
    isJobseeker: role === 'jobseeker',
  }
}

// 页面是否允许该角色访问：
// meta.roles 未声明时所有已登录角色可访问；声明后仅列出的角色可见。
// App.vue 的 403 判定与 router 全局守卫共用同一规则，避免两处逻辑漂移。
export function canAccessRoles(metaRoles, role) {
  if (!metaRoles) return true
  return metaRoles.includes(role)
}
