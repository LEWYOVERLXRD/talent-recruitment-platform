<template>
  <header class="floating-topbar">
    <div class="topbar-inner">
      <router-link class="brand" :to="{ name: brandRoute }" :aria-label="brandAria">
        <span class="brand-mark" aria-hidden="true">
          <el-icon><Connection /></el-icon>
        </span>
        <span class="brand-name">智能招聘</span>
      </router-link>

      <nav
        class="nav-capsule"
        :class="{ 'nav-capsule--compact': userStore.isAdmin }"
        aria-label="平台导航"
      >
        <router-link
          v-for="item in visibleMenus"
          :key="item.key"
          class="nav-pill"
          :class="{ 'is-active': isActive(item) }"
          :to="{ name: menuRoute(item) }"
          :aria-current="isActive(item) ? 'page' : undefined"
        >{{ item.label }}</router-link>
      </nav>

      <div class="topbar-right">
        <span class="role-chip" :class="`role-chip--${roleChip.mod}`">{{ roleChip.text }}</span>
        <el-dropdown trigger="click" @command="handleCommand">
          <button class="account-btn" type="button" aria-label="账号菜单">
            <span class="avatar" aria-hidden="true">{{ avatarText }}</span>
            <span class="account-name">{{ accountName }}</span>
            <el-icon class="account-caret"><ArrowDown /></el-icon>
          </button>
          <template #dropdown>
            <el-dropdown-menu>
              <div class="dropdown-profile">
                <strong>{{ profileTitle }}</strong>
                <small>{{ profileSub }}</small>
              </div>
              <el-dropdown-item v-if="userStore.isJobseeker" divided command="resume">我的简历</el-dropdown-item>
              <el-dropdown-item :divided="!userStore.isJobseeker" command="logout">退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
        <button
          class="nav-burger"
          type="button"
          aria-label="打开导航菜单"
          :aria-expanded="drawerOpen ? 'true' : 'false'"
          @click="drawerOpen = true"
        >
          <el-icon><Menu /></el-icon>
        </button>
      </div>
    </div>

    <Teleport to="body">
      <div v-if="drawerOpen" class="drawer-scrim" @click="drawerOpen = false" />
      <aside
        v-if="drawerOpen"
        class="nav-drawer"
        role="dialog"
        aria-modal="true"
        aria-label="平台导航"
        @keydown.esc="drawerOpen = false"
      >
        <div class="drawer-head">
          <span class="drawer-title">导航</span>
          <button class="drawer-close" type="button" aria-label="关闭导航" @click="drawerOpen = false">
            <el-icon><Close /></el-icon>
          </button>
        </div>
        <nav class="drawer-nav">
          <router-link
            v-for="item in visibleMenus"
            :key="item.key"
            class="drawer-link"
            :class="{ 'is-active': isActive(item) }"
            :to="{ name: menuRoute(item) }"
            :aria-current="isActive(item) ? 'page' : undefined"
            @click="drawerOpen = false"
          >{{ item.label }}</router-link>
        </nav>
        <div class="drawer-foot">
          <span class="role-chip" :class="`role-chip--${roleChip.mod}`">{{ roleChip.text }}</span>
          <span class="drawer-user">{{ accountName }}</span>
        </div>
      </aside>
    </Teleport>
  </header>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowDown, Close, Connection, Menu } from '@element-plus/icons-vue'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const drawerOpen = ref(false)

const MENU_ROUTES = {
  dashboard: 'Home',
  jobs: 'Jobs',
  resume: 'JobseekerResume',
  applications: 'Applications',
  agency: 'Agency',
  agencies: 'Agencies',
  candidates: 'Candidates',
  company: 'Company',
  companies: 'Companies',
  recommendations: 'Recommendations',
  users: 'Users',
}

const DETAIL_ROUTES = {
  jobs: ['JobDetail', 'AssignmentDetail'],
  candidates: ['CandidateDetail'],
  recommendations: ['RecommendationDetail'],
}

const brandRoute = computed(() => (userStore.isJobseeker ? 'Jobs' : 'Home'))
const brandAria = computed(() =>
  userStore.isJobseeker ? '智能招聘 找职位' : '智能招聘 工作台',
)

const visibleMenus = computed(() => userStore.menus.filter((item) => item.done !== false))

function menuRoute(item) {
  return MENU_ROUTES[item.key] || 'Home'
}

// 路由高亮：详情页归入对应一级入口；非管理员在推荐详情/合作详情时高亮「招聘需求」
function isActive(item) {
  const target = MENU_ROUTES[item.key]
  if (!target) return false
  if (route.name === target) return true
  if (item.key === 'jobs' && route.name === 'RecommendationDetail' && !userStore.isAdmin) {
    return true
  }
  return (DETAIL_ROUTES[item.key] || []).includes(route.name)
}

const accountName = computed(() => userStore.displayName || '我的账号')
const avatarText = computed(() => (userStore.displayName || '我').slice(0, 1))

// 彩色角色身份胶囊：管理员紫 / 企业侧蓝 / 猎头琥珀 / 求职者青绿
const roleChip = computed(() => {
  if (userStore.isAdmin) return { text: '管理员', mod: 'purple' }
  if (userStore.role === 'recruiter') {
    if (userStore.user?.company_role === 'manager') return { text: '企业主管', mod: 'info' }
    if (userStore.user?.company_role === 'staff') return { text: '普通员工', mod: 'info' }
    return { text: '企业招聘方', mod: 'info' }
  }
  if (userStore.isHeadhunter) return { text: '猎头', mod: 'warning' }
  if (userStore.isJobseeker) return { text: '求职者', mod: 'teal' }
  return { text: userStore.roleLabel || '访客', mod: 'neutral' }
})

const orgLabel = computed(
  () => userStore.user?.agency_name || userStore.user?.company_name || '',
)

const profileTitle = computed(() => {
  if (orgLabel.value) return orgLabel.value
  if (userStore.isAdmin) return '平台运营'
  return roleChip.value.text
})

const profileSub = computed(() => {
  if (orgLabel.value) return roleChip.value.text
  return userStore.user?.username ? `账号：${userStore.user.username}` : accountName.value
})

async function handleCommand(command) {
  if (command === 'resume') {
    router.push({ name: 'JobseekerResume' })
    return
  }
  if (command !== 'logout') return
  try {
    await ElMessageBox.confirm('确定要退出登录吗？', '退出登录', {
      type: 'warning',
      confirmButtonText: '退出登录',
      cancelButtonText: '取消',
    })
    userStore.logout()
    ElMessage.success('已退出登录')
    router.push({ name: 'Login' })
  } catch {
    // 用户取消
  }
}

watch(
  () => route.fullPath,
  () => {
    drawerOpen.value = false
  },
)
</script>

<style scoped>
/* ---------- 悬浮胶囊顶栏骨架（B 端） ---------- */
.floating-topbar {
  position: sticky;
  top: 0;
  z-index: 30;
  background: rgba(247, 248, 250, 0.9);
  -webkit-backdrop-filter: blur(12px);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid rgba(230, 233, 240, 0.75);
}

.topbar-inner {
  max-width: 1240px;
  height: 68px;
  margin: 0 auto;
  padding: 0 24px;
  display: flex;
  align-items: center;
  gap: 18px;
}

/* 左侧品牌：深石墨圆角方标 + 智能招聘 */
.brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  flex: none;
  color: #0f172a;
  text-decoration: none;
}

.brand-mark {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: #0f172a;
  color: #ffffff;
  font-size: 17px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.12);
}

.brand-name {
  font-size: 16px;
  font-weight: 700;
  letter-spacing: 0.2px;
  color: #0f172a;
  white-space: nowrap;
}

/* 中间：白色悬浮胶囊导航 */
.nav-capsule {
  display: flex;
  align-items: center;
  gap: 2px;
  margin: 0 auto;
  padding: 4px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 999px;
  box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
  min-width: 0;
  white-space: nowrap;
}

.nav-pill {
  display: inline-flex;
  align-items: center;
  height: 34px;
  padding: 0 16px;
  border-radius: 999px;
  color: #475569;
  font-size: 14px;
  font-weight: 500;
  line-height: 1;
  text-decoration: none;
  white-space: nowrap;
  transition: background-color 0.16s ease, color 0.16s ease;
}

.nav-pill:hover {
  background: #f1f5f9;
  color: #0f172a;
}

.nav-pill:focus-visible {
  outline: 2px solid #4f46e5;
  outline-offset: 2px;
}

/* 选中项：深石墨胶囊 + 纯白文字 */
.nav-pill.is-active {
  background: #0f172a;
  color: #ffffff;
  font-weight: 600;
}

.nav-pill.is-active:hover {
  background: #0f172a;
  color: #ffffff;
}

/* 管理员 7 项：缩小水平 padding，1280~1440px 单行舒展不换行 */
.nav-capsule--compact .nav-pill {
  padding: 0 12px;
  font-size: 13.5px;
}

/* 右侧：角色身份轻胶囊 + 圆形头像用户名 + 退出下拉 */
.topbar-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: none;
  margin-left: auto;
}

.role-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex: none;
  padding: 3px 11px;
  border: 1px solid transparent;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 500;
  white-space: nowrap;
}

.role-chip::before {
  content: '';
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
}

.role-chip--purple {
  color: #6d28d9;
  background: #f5f3ff;
  border-color: #ede9fe;
}

.role-chip--info {
  color: #4338ca;
  background: #eef2ff;
  border-color: #e0e7ff;
}

.role-chip--warning {
  color: #b45309;
  background: #fffbeb;
  border-color: #fef3c7;
}

.role-chip--teal {
  color: #0f766e;
  background: #f0fdfa;
  border-color: #ccfbf1;
}

.role-chip--neutral {
  color: #475569;
  background: #f1f5f9;
  border-color: #e2e8f0;
}

.account-btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  max-width: 220px;
  padding: 4px 8px 4px 4px;
  border: 0;
  border-radius: 999px;
  background: transparent;
  font: inherit;
  cursor: pointer;
  transition: background-color 0.16s ease;
}

.account-btn:hover {
  background: #eef0f4;
}

.account-btn:focus-visible {
  outline: 2px solid #4f46e5;
  outline-offset: 1px;
}

.avatar {
  width: 32px;
  height: 32px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: #eef2ff;
  color: #4f46e5;
  font-size: 13px;
  font-weight: 700;
}

.account-name {
  color: #0f172a;
  font-size: 13.5px;
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.account-caret {
  flex: none;
  color: #94a3b8;
  font-size: 12px;
}

/* 下拉面板中的账号信息块 */
.dropdown-profile {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 180px;
  padding: 10px 16px 12px;
}

.dropdown-profile strong {
  color: #0f172a;
  font-size: 14px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dropdown-profile small {
  color: #64748b;
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 窄屏汉堡 + 抽屉 */
.nav-burger {
  display: none;
  align-items: center;
  justify-content: center;
  width: 38px;
  height: 38px;
  padding: 0;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  background: #ffffff;
  color: #0f172a;
  font-size: 19px;
  cursor: pointer;
}

.nav-burger:focus-visible {
  outline: 2px solid #4f46e5;
  outline-offset: 2px;
}

.drawer-scrim {
  position: fixed;
  inset: 68px 0 0;
  z-index: 29;
  background: rgba(15, 23, 42, 0.32);
}

.nav-drawer {
  position: fixed;
  top: 68px;
  right: 0;
  bottom: 0;
  z-index: 30;
  width: min(300px, 84vw);
  display: flex;
  flex-direction: column;
  padding: 14px;
  background: #ffffff;
  border-left: 1px solid #e6e9f0;
  box-shadow: -8px 0 28px rgba(15, 23, 42, 0.08);
}

.drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 2px 6px 12px;
}

.drawer-title {
  font-size: 13px;
  font-weight: 600;
  color: #94a3b8;
  letter-spacing: 0.6px;
}

.drawer-close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border: 0;
  border-radius: 10px;
  background: #f1f5f9;
  color: #334155;
  font-size: 16px;
  cursor: pointer;
}

.drawer-nav {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.drawer-link {
  display: flex;
  align-items: center;
  min-height: 44px;
  padding: 0 14px;
  border-radius: 12px;
  color: #334155;
  font-size: 14px;
  font-weight: 500;
  text-decoration: none;
}

.drawer-link:hover {
  background: #f1f5f9;
  color: #0f172a;
}

.drawer-link.is-active {
  background: #0f172a;
  color: #ffffff;
  font-weight: 600;
}

.drawer-foot {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: auto;
  padding: 14px 8px 4px;
  border-top: 1px solid #eef0f4;
}

.drawer-user {
  color: #334155;
  font-size: 13px;
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 1280px 以下仍保持单行：进一步收紧胶囊内边距 */
@media (max-width: 1280px) {
  .topbar-inner {
    gap: 12px;
    padding: 0 18px;
  }

  .nav-pill {
    padding: 0 12px;
    font-size: 13.5px;
  }

  .role-chip {
    display: none;
  }
}

@media (max-width: 1100px) {
  .nav-capsule--compact .nav-pill,
  .nav-pill {
    padding: 0 10px;
    font-size: 13px;
  }
}

/* 窄屏 < 900px：切换为汉堡按钮 + 抽屉导航 */
@media (max-width: 900px) {
  .topbar-inner {
    height: 60px;
    padding: 0 16px;
  }

  .nav-capsule {
    display: none;
  }

  .nav-burger {
    display: inline-flex;
  }

  .drawer-scrim {
    inset: 60px 0 0;
  }

  .nav-drawer {
    top: 60px;
  }

  .account-name {
    display: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .nav-pill,
  .account-btn {
    transition: none;
  }
}
</style>
