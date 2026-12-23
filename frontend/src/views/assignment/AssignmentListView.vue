<template>
  <div class="app-page">
    <div class="page-head">
      <div>
        <h1>{{ userStore.isHeadhunter ? '我的任务' : '需求承接' }}</h1>
        <p class="page-sub">查看你承接的岗位、对接状态与结束原因；授权过期会单独提示。</p>
      </div>
      <div class="page-actions">
        <el-button plain @click="load">
          <el-icon class="btn-icon"><Refresh /></el-icon>刷新
        </el-button>
      </div>
    </div>

    <el-card shadow="never">
      <div class="table-toolbar">
        <div class="funnel-tabs">
          <button
            v-for="tab in statusTabs"
            :key="tab.value"
            type="button"
            class="funnel-tabs__item"
            :class="{ 'is-active': activeTab === tab.value }"
            @click="activeTab = tab.value"
          >
            {{ tab.label }}
            <span class="funnel-tabs__count">{{ tabCounts[tab.value] ?? 0 }}</span>
          </button>
        </div>
        <el-input
          v-model="keyword"
          placeholder="按岗位/猎头/企业检索"
          clearable
          class="toolbar-search"
        >
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
      </div>

      <el-table :data="filteredRows" v-loading="loading" class="assignment-table" style="width: 100%">
        <el-table-column label="岗位名称" min-width="220">
          <template #default="{ row, $index }">
            <div class="entity">
              <span class="avatar-chip" :class="chipVariant($index)">{{ initial(assignmentTitle(row)) }}</span>
              <div class="entity-text">
                <span class="entity-name">{{ assignmentTitle(row) }}</span>
                <span class="entity-sub">{{ row.client_company_name || '—' }}</span>
              </div>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="合作方/服务机构" min-width="150">
          <template #default="{ row }">
            <span :class="{ 'col-muted': !row.provider_name }">{{ row.provider_name || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="负责人" width="110">
          <template #default="{ row }">
            <span :class="{ 'col-muted': !hasOwnerName(row) }">{{ ownerName(row) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="180">
          <template #default="{ row }">
            <div class="pill-group">
              <span class="status-pill" :class="asgStatusPill(row.status)">{{ asgStatusText(row.status) }}</span>
              <el-tooltip
                v-if="row.status === 'active' && !row.has_current_authorization"
                content="当前授权已过期或已被合作方收回，请联系企业重新确认合作"
                placement="top"
              >
                <span class="status-pill status-pill--warning">授权已过期</span>
              </el-tooltip>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="邀请批次" width="100">
          <template #default="{ row }">
            <span :class="{ 'col-muted': !row.round_no }">{{ row.round_no ? `第 ${row.round_no} 次` : '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="邀请时间" min-width="150">
          <template #default="{ row }"><span class="col-muted">{{ fmt(row.invited_at) }}</span></template>
        </el-table-column>
        <el-table-column label="结束原因" min-width="140">
          <template #default="{ row }"><span class="col-muted">{{ row.end_reason ?? '—' }}</span></template>
        </el-table-column>
        <el-table-column label="操作" width="190" fixed="right">
          <template #default="{ row }">
            <div class="action-cell">
              <el-button link type="primary" @click="goDetail(row)">详情</el-button>
              <template v-if="canOperateProvider(row) && row.status === 'invited'">
                <el-button link type="success" @click="actions.accept(row)">接受</el-button>
                <el-button link type="danger" @click="actions.decline(row)">拒绝</el-button>
              </template>
              <el-button
                v-if="isClientManager && row.status === 'active'"
                link
                type="success"
                @click="actions.complete(row)"
              >
                确认完成
              </el-button>
              <el-dropdown
                v-if="hasMoreActions(row)"
                trigger="click"
                @command="(cmd) => handleMoreCommand(cmd, row)"
              >
                <el-button link type="primary">更多</el-button>
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item
                      v-if="canCancel(row)"
                      command="cancel"
                    >
                      {{ isClientManager ? '取消授权' : '终止' }}
                    </el-dropdown-item>
                    <el-dropdown-item
                      v-if="canAssignOwner(row)"
                      command="assign"
                    >
                      分配负责人
                    </el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
            </div>
          </template>
        </el-table-column>
      </el-table>

      <el-empty
        v-if="!loading && !filteredRows.length"
        :description="hasFilter ? '没有符合条件的承接记录' : '暂无需求承接记录'"
      />
    </el-card>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useUserStore } from '@/stores/user'
import { listAssignments } from '@/api/assignment'
import { getAgencyContext } from '@/api/agency'
import { useAssignmentActions } from '@/composables/assignmentActions'

const router = useRouter()
const userStore = useUserStore()

const loading = ref(false)
const rows = ref([])
const agencyCtx = ref({ agency: null, membership: null, invitations: [] })
const contextLoaded = ref(false)

const isClientManager = computed(() => userStore.isClientManager)
const isIndependent = computed(
  () => contextLoaded.value && userStore.isHeadhunter && agencyCtx.value.membership == null,
)
const isAgencyManager = computed(
  () =>
    userStore.isHeadhunter &&
    agencyCtx.value.agency?.status === 'active' &&
    agencyCtx.value.membership?.role === 'manager',
)

function canOperateProvider(row) {
  return (row.provider_kind === 'individual' && isIndependent.value) ||
    (row.provider_kind === 'agency' && isAgencyManager.value)
}

function canCancel(row) {
  if (row.status !== 'invited' && row.status !== 'active') return false
  if (isClientManager.value) return true
  return canOperateProvider(row)
}

function canAssignOwner(row) {
  return isAgencyManager.value && row.provider_kind === 'agency' && !!row.has_current_authorization
}

function hasMoreActions(row) {
  return canCancel(row) || canAssignOwner(row)
}

function handleMoreCommand(command, row) {
  if (command === 'cancel') {
    actions.cancel(row, isClientManager.value)
  } else if (command === 'assign') {
    goDetail(row, 'owner')
  }
}

function asgStatusText(s) {
  return { invited: '待接受', active: '已承接', declined: '已拒绝', cancelled: '已撤销', completed: '已完成' }[s] || s
}
function asgStatusPill(s) {
  return {
    invited: 'status-pill--warning',
    active: 'status-pill--success',
    declined: 'status-pill--neutral',
    cancelled: 'status-pill--danger',
    completed: 'status-pill--info',
  }[s] || 'status-pill--neutral'
}
function fmt(t) {
  return t ? String(t).replace('T', ' ').slice(0, 19) : '—'
}

// 纯展示辅助：状态 Tab 与关键字为客户端过滤，不改变任何请求
const statusTabs = [
  { label: '全部', value: 'all' },
  { label: '待接受', value: 'invited' },
  { label: '已承接', value: 'active' },
  { label: '已完成', value: 'completed' },
  { label: '已拒绝', value: 'declined' },
  { label: '已撤销', value: 'cancelled' },
]
const activeTab = ref('all')
const keyword = ref('')

const tabCounts = computed(() => {
  const counts = { all: rows.value.length }
  for (const row of rows.value) {
    counts[row.status] = (counts[row.status] || 0) + 1
  }
  return counts
})

const hasFilter = computed(() => activeTab.value !== 'all' || !!keyword.value.trim())

function assignmentTitle(row) {
  return row.job_title || row.job_snapshot?.title || '未命名岗位'
}

function hasOwnerName(row) {
  const raw = row.owner_name
  if (!raw) return false
  const t = String(raw).trim()
  if (!t) return false
  // 永不展示裸 #ID（如“用户 #3”）
  return !/^[^\d#]*#\s*\d+$/.test(t)
}

function ownerName(row) {
  if (!hasOwnerName(row)) return '尚未分配'
  return String(row.owner_name).trim()
}

const filteredRows = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return rows.value.filter((row) => {
    if (activeTab.value !== 'all' && row.status !== activeTab.value) return false
    if (!kw) return true
    return [
      assignmentTitle(row),
      row.client_company_name,
      row.provider_name,
      hasOwnerName(row) ? ownerName(row) : '',
    ]
      .filter(Boolean)
      .some((text) => String(text).toLowerCase().includes(kw))
  })
})

const CHIP_VARIANTS = ['avatar-chip--blue', 'avatar-chip--violet', 'avatar-chip--teal', 'avatar-chip--amber', 'avatar-chip--rose', 'avatar-chip--cyan']
function chipVariant(index) {
  return CHIP_VARIANTS[index % CHIP_VARIANTS.length]
}
function initial(text) {
  const t = String(text || '').trim()
  return t ? t.slice(0, 1) : '·'
}

async function load() {
  loading.value = true
  try {
    rows.value = await listAssignments()
  } catch (e) {
    ElMessage.error(e)
    rows.value = []
  } finally {
    loading.value = false
  }
}

function goDetail(row, action) {
  router.push({
    name: 'AssignmentDetail',
    params: { id: row.id },
    query: action ? { action } : {},
  })
}

const actions = useAssignmentActions(load)

onMounted(async () => {
  await load()
  if (userStore.isHeadhunter) {
    try {
      agencyCtx.value = await getAgencyContext()
      contextLoaded.value = true
    } catch (e) {
      ElMessage.error(e)
    }
  }
})
</script>

<style scoped>
.btn-icon { margin-right: 6px; }
.table-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}
.toolbar-search { width: 240px; }
.entity { display: flex; align-items: center; gap: 10px; min-width: 0; }
.entity-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.entity-name { font-weight: 600; color: #0f172a; font-size: 13px; line-height: 1.4; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.entity-sub { font-size: 12px; color: #94a3b8; line-height: 1.3; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.pill-group { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }
.col-muted { color: #64748b; }
.action-cell { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 8px; }
.action-cell :deep(.el-button + .el-button) { margin-left: 0; }
.assignment-table :deep(.el-table__header-wrapper),
.assignment-table :deep(.el-table__body-wrapper) { overflow-x: auto; }
@media (max-width: 800px) {
  .table-toolbar { flex-direction: column; align-items: stretch; }
  .toolbar-search { width: 100%; }
  .funnel-tabs { flex-wrap: nowrap; overflow-x: auto; }
  .action-cell { flex-wrap: nowrap; }
}
</style>
