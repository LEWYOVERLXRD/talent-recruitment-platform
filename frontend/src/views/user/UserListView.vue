<template>
  <div class="app-page">
    <div class="page-head">
      <div>
        <h1>用户管理</h1>
        <p class="page-sub">查看平台账号的角色、企业归属与启用状态。</p>
      </div>
      <div class="page-actions">
        <span class="summary">共 {{ total }} 个账号</span>
      </div>
    </div>

    <el-card shadow="never">
      <div class="filter-bar">
        <el-input
          v-model="query.keyword"
          placeholder="搜索用户名或姓名"
          clearable
          class="keyword"
          aria-label="搜索用户名或姓名"
          @keyup.enter="search"
          @clear="search"
        />
        <el-select
          v-model="query.role"
          clearable
          placeholder="全部角色"
          class="filter-select"
          aria-label="按平台角色筛选"
          @change="search"
        >
          <el-option v-for="role in roles" :key="role.value" :label="role.label" :value="role.value" />
        </el-select>
        <el-select
          v-model="query.enabled"
          clearable
          placeholder="全部状态"
          class="filter-select"
          aria-label="按账号状态筛选"
          @change="search"
        >
          <el-option label="启用" value="true" />
          <el-option label="禁用" value="false" />
        </el-select>
        <el-button type="primary" @click="search">查询</el-button>
        <el-button @click="resetFilters">重置</el-button>
      </div>

      <div class="table-wrap">
        <el-table :data="rows" v-loading="loading">
          <el-table-column prop="username" label="用户名" min-width="170">
            <template #default="{ row }">
              <div class="user-cell">
                <span :class="['avatar-chip', roleTint[row.role] || 'avatar-chip--blue']">
                  {{ avatarText(row?.real_name?.trim() || row?.username) }}
                </span>
                <span class="user-cell__name">{{ row.username }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="real_name" label="姓名" min-width="110">
            <template #default="{ row }">
              <el-tooltip v-if="!row.real_name" content="未填写姓名" placement="top">
                <span class="muted">—</span>
              </el-tooltip>
              <span v-else>{{ row.real_name }}</span>
            </template>
          </el-table-column>
          <el-table-column label="平台角色" min-width="120">
            <template #default="{ row }">{{ roleLabel(row.role) }}</template>
          </el-table-column>
          <el-table-column label="所属企业" min-width="160">
            <template #default="{ row }">
              <el-tooltip v-if="!row.company_name" content="未加入任何企业" placement="top">
                <span class="muted">—</span>
              </el-tooltip>
              <span v-else>{{ row.company_name }}</span>
            </template>
          </el-table-column>
          <el-table-column label="企业角色" min-width="110">
            <template #default="{ row }">
              <el-tooltip v-if="!row.company_role" content="仅企业招聘方拥有企业角色" placement="top">
                <span class="muted">—</span>
              </el-tooltip>
              <span v-else>{{ companyRoleLabel(row.company_role) }}</span>
            </template>
          </el-table-column>
          <el-table-column v-if="hasAgencyField" label="所属机构" min-width="150">
            <template #default="{ row }">{{ row?.agency_name || '—' }}</template>
          </el-table-column>
          <el-table-column label="账号状态" width="110">
            <template #default="{ row }">
              <span
                :class="['status-pill', row.enabled ? 'status-pill--success' : 'status-pill--neutral']"
              >
                {{ row.enabled ? '启用' : '禁用' }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="150" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="openDetail(row)">详情</el-button>
              <el-button
                v-if="row.id !== userStore.user?.id"
                link
                :type="row.enabled ? 'danger' : 'primary'"
                :disabled="busyId === row.id"
                @click="toggleStatus(row)"
              >
                {{ row.enabled ? '禁用' : '启用' }}
              </el-button>
              <span v-else class="self-label">当前账号</span>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="没有符合条件的账号" />
          </template>
        </el-table>
      </div>

      <el-pagination
        v-if="total > query.size"
        class="pager"
        background
        layout="total, prev, pager, next"
        :total="total"
        :page-size="query.size"
        v-model:current-page="query.page"
        @current-change="load"
      />
    </el-card>

    <el-dialog v-model="detailVisible" title="账号详情" width="min(460px, calc(100vw - 32px))">
      <el-descriptions v-if="detailRow" :column="1" border>
        <el-descriptions-item label="用户名">{{ detailRow.username || '—' }}</el-descriptions-item>
        <el-descriptions-item label="姓名">{{ detailRow.real_name || '—' }}</el-descriptions-item>
        <el-descriptions-item label="平台角色">{{ roleLabel(detailRow.role) }}</el-descriptions-item>
        <el-descriptions-item label="所属企业">{{ detailRow.company_name || '—' }}</el-descriptions-item>
        <el-descriptions-item label="企业角色">{{ companyRoleLabel(detailRow.company_role) }}</el-descriptions-item>
        <el-descriptions-item v-if="detailRow.agency_name" label="所属机构">
          {{ detailRow.agency_name }}
        </el-descriptions-item>
        <el-descriptions-item label="账号状态">{{ detailRow.enabled ? '启用' : '禁用' }}</el-descriptions-item>
      </el-descriptions>
      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useUserStore } from '@/stores/user'
import { listUsers, setUserStatus } from '@/api/users'

const userStore = useUserStore()
const roles = [
  { value: 'admin', label: '平台管理员' },
  { value: 'recruiter', label: '企业招聘方' },
  { value: 'headhunter', label: '猎头' },
  { value: 'jobseeker', label: '求职者' },
]
const roleTint = {
  admin: 'avatar-chip--violet',
  recruiter: 'avatar-chip--blue',
  headhunter: 'avatar-chip--amber',
  jobseeker: 'avatar-chip--teal',
}

function avatarText(name) {
  return String(name || '').trim().charAt(0).toUpperCase() || '?'
}
const query = reactive({ page: 1, size: 20, keyword: '', role: '', enabled: '' })
const rows = ref([])
const total = ref(0)
const loading = ref(false)
const busyId = ref(null)
const detailVisible = ref(false)
const detailRow = ref(null)
const hasAgencyField = computed(() => rows.value.some((row) => Boolean(row?.agency_name)))

function roleLabel(role) {
  return roles.find((item) => item.value === role)?.label || role || '—'
}

function companyRoleLabel(role) {
  return ({ manager: '企业主管', staff: '普通员工' })[role] || '—'
}

function search() {
  query.page = 1
  load()
}

function resetFilters() {
  query.keyword = ''
  query.role = ''
  query.enabled = ''
  query.page = 1
  load()
}

function openDetail(row) {
  detailRow.value = row
  detailVisible.value = true
}

async function load() {
  loading.value = true
  try {
    const data = await listUsers({
      page: query.page,
      size: query.size,
      keyword: query.keyword.trim() || undefined,
      role: query.role || undefined,
      enabled: query.enabled || undefined,
    })
    rows.value = data.items
    total.value = data.total
  } catch (error) {
    ElMessage.error(error)
  } finally {
    loading.value = false
  }
}

async function toggleStatus(row) {
  const enabled = !row.enabled
  const action = enabled ? '启用' : '禁用'
  const displayName = row?.real_name || row?.username || '该用户'
  try {
    await ElMessageBox.confirm(
      enabled
        ? `确认启用“${displayName}”的账号吗？`
        : `禁用后该用户会被立即退出登录。确认禁用“${displayName}”吗？`,
      `${action}账号`,
      { type: enabled ? 'info' : 'warning', confirmButtonText: action, cancelButtonText: '取消' },
    )
  } catch {
    return
  }

  busyId.value = row.id
  try {
    await setUserStatus(row.id, enabled)
    ElMessage.success(`账号已${action}`)
    await load()
  } catch (error) {
    ElMessage.error(error)
  } finally {
    busyId.value = null
  }
}

onMounted(load)
</script>

<style scoped>
.table-wrap {
  width: 100%;
  overflow-x: auto;
}

.table-wrap :deep(.el-table) {
  min-width: 960px;
}

.user-cell {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.user-cell__name {
  overflow-wrap: anywhere;
}

.keyword {
  width: min(260px, 100%);
}

.filter-select {
  width: 150px;
}

@media (max-width: 640px) {
  .keyword,
  .filter-select {
    width: 100%;
  }

  .filter-bar :deep(.el-button) {
    width: 100%;
    margin-left: 0;
  }
}
</style>
