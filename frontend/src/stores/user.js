// 用户状态：token、当前用户、登录/退出动作、角色派生信息
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { login as apiLogin, register as apiRegister, getCurrentUser as apiGetMe } from '@/api/auth'
import {
  deriveUserPermissions,
  getRoleLabel,
  getCompanyRoleLabel,
  getMenusByRole,
} from '@/utils/permissions'

const TOKEN_KEY = 'recruitment_token'

export const useUserStore = defineStore('user', () => {
  // token：初始值从 localStorage 读取（刷新页面不丢失）
  const token = ref(localStorage.getItem(TOKEN_KEY) || '')
  // 当前登录用户信息
  const user = ref(null)

  // 是否已登录（有 token 即认为登录）
  const isLoggedIn = computed(() => !!token.value)

  // 显示名：优先用 real_name，其次 username
  const displayName = computed(() => user.value?.real_name || user.value?.username || '')

  // 平台角色
  const role = computed(() => user.value?.role || '')

  // 权限标记（平台角色 + 企业内角色派生，规则见 utils/permissions.js）
  const permissions = computed(() => deriveUserPermissions(user.value))

  // 平台角色中文
  const roleLabel = computed(() => getRoleLabel(role.value))

  // 企业内角色中文（非招聘方为空）
  const companyRoleLabel = computed(() => getCompanyRoleLabel(user.value?.company_role))

  // 是否平台管理员
  const isAdmin = computed(() => permissions.value.isAdmin)

  // 是否企业主管（仅本企业 staff 的管理权限）
  const isManager = computed(() => permissions.value.isManager)

  // 是否客户企业主管（B 批：确认需求、暂停/恢复/关闭、定向邀请、撤权、确认完成）
  const isClientManager = computed(() => permissions.value.isClientManager)

  // 是否企业普通员工
  const isRecruiterStaff = computed(() => permissions.value.isRecruiterStaff)

  // 是否猎头（含机构主管/顾问/独立猎头）
  const isHeadhunter = computed(() => permissions.value.isHeadhunter)
  const isJobseeker = computed(() => permissions.value.isJobseeker)

  // 当前角色可见的菜单
  const menus = computed(() => getMenusByRole(role.value))

  // 保存 token（同时写入 localStorage）
  function setToken(newToken) {
    token.value = newToken
    if (newToken) {
      localStorage.setItem(TOKEN_KEY, newToken)
    } else {
      localStorage.removeItem(TOKEN_KEY)
    }
  }

  // 登录：调接口拿 token，接着拉一次用户信息（角色菜单依赖它）
  async function login(loginForm) {
    const data = await apiLogin(loginForm)
    setToken(data.access_token)
    await fetchCurrentUser()
    return data
  }

  // 注册：调接口创建用户，成功后自动登录
  async function register(registerForm) {
    await apiRegister(registerForm)
    // 注册成功后自动用相同账号密码登录
    await login({
      username: registerForm.username,
      password: registerForm.password,
    })
  }

  // 拉取当前用户信息
  async function fetchCurrentUser() {
    if (!token.value) return null
    try {
      user.value = await apiGetMe()
      return user.value
    } catch (e) {
      // token 失效，清掉
      setToken('')
      user.value = null
      throw e
    }
  }

  // 退出登录：清除 token 和用户状态
  function logout() {
    setToken('')
    user.value = null
  }

  return {
    token,
    user,
    isLoggedIn,
    displayName,
    role,
    roleLabel,
    companyRoleLabel,
    isAdmin,
    isManager,
    isClientManager,
    isRecruiterStaff,
    isHeadhunter,
    isJobseeker,
    menus,
    setToken,
    login,
    register,
    fetchCurrentUser,
    logout,
  }
})
