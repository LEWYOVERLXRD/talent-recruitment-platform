import assert from 'node:assert/strict'
import test from 'node:test'
import {
  canAccessRoles,
  deriveUserPermissions,
  getCompanyRoleLabel,
  getMenusByRole,
  getRoleLabel,
} from '../src/utils/permissions.js'

test('deriveUserPermissions：按平台角色与企业内角色正确派生权限矩阵，缺字段时安全降级', () => {
  const admin = deriveUserPermissions({ role: 'admin', company_role: 'staff' })
  assert.deepEqual(
    [admin.isAdmin, admin.isManager, admin.isClientManager, admin.isRecruiterStaff, admin.isHeadhunter, admin.isJobseeker],
    [true, false, false, false, false, false],
  )

  const clientManager = deriveUserPermissions({ role: 'recruiter', company_role: 'manager' })
  assert.deepEqual(
    [clientManager.isAdmin, clientManager.isManager, clientManager.isClientManager, clientManager.isRecruiterStaff],
    [false, true, true, false],
  )

  const recruiterStaff = deriveUserPermissions({ role: 'recruiter', company_role: 'staff' })
  assert.deepEqual(
    [recruiterStaff.isAdmin, recruiterStaff.isManager, recruiterStaff.isClientManager, recruiterStaff.isRecruiterStaff],
    [false, false, false, true],
  )

  const headhunter = deriveUserPermissions({ role: 'headhunter', company_role: 'manager' })
  assert.equal(headhunter.isHeadhunter, true)
  // 非招聘方即使残留 company_role 也不应获得企业主管权限
  assert.equal(headhunter.isManager, false)
  assert.equal(headhunter.isClientManager, false)

  const jobseeker = deriveUserPermissions({ role: 'jobseeker' })
  assert.equal(jobseeker.isJobseeker, true)
  assert.equal(jobseeker.isRecruiterStaff, false)

  const anonymous = deriveUserPermissions(null)
  assert.deepEqual(
    [anonymous.role, anonymous.companyRole, anonymous.isAdmin, anonymous.isManager, anonymous.isHeadhunter, anonymous.isJobseeker],
    ['', '', false, false, false, false],
  )
  assert.equal(deriveUserPermissions(undefined).role, '')
})

test('getRoleLabel / getCompanyRoleLabel：已知映射为中文，未知角色原样返回，空值返回空串', () => {
  assert.equal(getRoleLabel('admin'), '平台管理员')
  assert.equal(getRoleLabel('recruiter'), '企业招聘方')
  assert.equal(getRoleLabel('headhunter'), '猎头')
  assert.equal(getRoleLabel('jobseeker'), '求职者')
  assert.equal(getRoleLabel('auditor'), 'auditor')
  assert.equal(getRoleLabel(''), '')
  assert.equal(getRoleLabel(undefined), '')

  assert.equal(getCompanyRoleLabel('manager'), '企业主管')
  assert.equal(getCompanyRoleLabel('staff'), '普通员工')
  assert.equal(getCompanyRoleLabel('unknown'), '')
  assert.equal(getCompanyRoleLabel(undefined), '')
})

test('getMenusByRole：各平台角色只看到各自菜单项，未知角色为空数组', () => {
  assert.deepEqual(
    getMenusByRole('admin').map((m) => m.key),
    ['dashboard', 'jobs', 'agencies', 'candidates', 'recommendations', 'companies', 'users'],
  )
  assert.deepEqual(
    getMenusByRole('recruiter').map((m) => m.key),
    ['dashboard', 'jobs', 'company'],
  )
  assert.deepEqual(
    getMenusByRole('headhunter').map((m) => m.key),
    ['dashboard', 'jobs', 'candidates', 'agency'],
  )
  assert.deepEqual(
    getMenusByRole('jobseeker').map((m) => m.key),
    ['jobs', 'applications', 'resume'],
  )
  assert.deepEqual(getMenusByRole('auditor'), [])
  assert.deepEqual(getMenusByRole(''), [])
})

test('canAccessRoles：未声明 roles 的路由全员可访问，声明后仅白名单角色可访问（含空数组拒绝）', () => {
  // 未声明 meta.roles：任何角色（含尚未加载用户信息的空角色）放行
  assert.equal(canAccessRoles(undefined, 'recruiter'), true)
  assert.equal(canAccessRoles(null, ''), true)

  // 声明 roles：仅列出角色可访问
  const adminOnly = ['admin']
  assert.equal(canAccessRoles(adminOnly, 'admin'), true)
  assert.equal(canAccessRoles(adminOnly, 'recruiter'), false)
  assert.equal(canAccessRoles(adminOnly, ''), false)

  const shared = ['admin', 'recruiter', 'headhunter']
  assert.equal(canAccessRoles(shared, 'headhunter'), true)
  assert.equal(canAccessRoles(shared, 'jobseeker'), false)

  // 空数组为已声明但无任何角色：拒绝（与改造前 `roles && !roles.includes()` 语义一致）
  assert.equal(canAccessRoles([], 'admin'), false)
})
