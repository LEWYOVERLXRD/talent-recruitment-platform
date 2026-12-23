<template>
  <div class="app-page">
    <div class="page-head">
      <div>
        <h1>企业成员</h1>
        <p class="page-sub">查看本企业信息、成员与邀请记录。</p>
      </div>
      <div class="page-actions">
        <span v-if="company" class="status-pill" :class="isManager ? 'status-pill--purple' : 'status-pill--neutral'">
          {{ isManager ? '企业主管' : '普通员工' }}
        </span>
      </div>
    </div>

    <div v-loading="loading" class="page-body">
      <el-alert
        v-if="!company"
        type="info"
        :closable="false"
        title="当前账号尚未加入企业，接受企业主管发来的邀请后即可加入。"
      />

      <template v-if="!loading">
        <el-card v-if="company" shadow="never">
          <template #header>
            <div class="card-head">
              <h2 class="card-title">企业信息</h2>
            </div>
          </template>
          <el-descriptions :column="isNarrow ? 1 : 2" border>
            <el-descriptions-item label="企业名称">{{ company?.name || '—' }}</el-descriptions-item>
            <el-descriptions-item label="当前身份">{{ isManager ? '企业主管' : '普通员工' }}</el-descriptions-item>
          </el-descriptions>
        </el-card>

        <el-card shadow="never">
          <el-tabs v-model="activeTab" class="company-tabs">
            <el-tab-pane v-if="company && isManager" label="企业成员" name="members">
              <div class="tab-toolbar">
                <span class="muted">共 {{ members.length }} 名成员</span>
                <el-button type="primary" @click="inviteVisible = true">邀请员工</el-button>
              </div>
              <el-table v-if="!isNarrow" :data="members" v-loading="membersLoading">
                <el-table-column label="成员" min-width="220">
                  <template #default="{ row }">
                    <div class="member-cell">
                      <span class="avatar-chip" :class="chipClass(row.id)">{{ chipText(row.real_name || row.username) }}</span>
                      <div class="member-cell__text">
                        <span class="cell-main">{{ row.real_name || row.username }}</span>
                        <span v-if="row.real_name" class="cell-sub">{{ row.username }}</span>
                      </div>
                    </div>
                  </template>
                </el-table-column>
            <el-table-column label="企业角色" width="120">
              <template #default="{ row }">
                <span class="status-pill" :class="row.company_role === 'manager' ? 'status-pill--purple' : 'status-pill--neutral'">
                  {{ row.company_role === 'manager' ? '主管' : '普通员工' }}
                </span>
              </template>
            </el-table-column>
            <el-table-column label="账号状态" width="110">
              <template #default="{ row }">
                <span class="status-pill" :class="row.enabled ? 'status-pill--success' : 'status-pill--danger'">
                  {{ row.enabled ? '启用' : '禁用' }}
                </span>
              </template>
            </el-table-column>
                <el-table-column label="操作" width="190" fixed="right">
                  <template #default="{ row }">
                    <span v-if="row.id === userStore.user?.id" class="muted">本人</span>
                    <template v-else>
                      <el-button link type="primary" @click="changeRole(row)">{{ row.company_role === 'manager' ? '设为普通员工' : '设为主管' }}</el-button>
                      <el-button v-if="row.company_role === 'staff'" link :type="row.enabled ? 'danger' : 'primary'" @click="toggleMemberStatus(row)">{{ row.enabled ? '禁用' : '启用' }}</el-button>
                    </template>
                  </template>
                </el-table-column>
            <template #empty><el-empty description="暂无成员" /></template>
          </el-table>
          <div v-else class="record-list" v-loading="membersLoading">
            <article v-for="member in members" :key="member.id" class="record-row">
              <div class="record-main">
                <span class="avatar-chip" :class="chipClass(member.id)">{{ chipText(member.real_name || member.username) }}</span>
                <div class="record-text">
                  <strong>{{ member.real_name || member.username }}</strong>
                  <span v-if="member.real_name">{{ member.username }}</span>
                </div>
              </div>
              <div class="record-meta">
                <span class="status-pill" :class="member.company_role === 'manager' ? 'status-pill--purple' : 'status-pill--neutral'">
                  {{ member.company_role === 'manager' ? '主管' : '普通员工' }}
                </span>
                <span class="status-pill" :class="member.enabled ? 'status-pill--success' : 'status-pill--danger'">
                  {{ member.enabled ? '启用' : '禁用' }}
                </span>
              </div>
              <div class="record-actions">
                <span v-if="member.id === userStore.user?.id" class="muted">本人</span>
                <template v-else>
                  <el-button size="small" @click="changeRole(member)">{{ member.company_role === 'manager' ? '设为普通员工' : '设为主管' }}</el-button>
                  <el-button v-if="member.company_role === 'staff'" size="small" :type="member.enabled ? 'danger' : 'primary'" @click="toggleMemberStatus(member)">{{ member.enabled ? '禁用' : '启用' }}</el-button>
                </template>
              </div>
            </article>
            <el-empty v-if="!membersLoading && !members.length" description="暂无成员" />
          </div>
            </el-tab-pane>

            <el-tab-pane v-if="company && isManager" label="邀请记录" name="invitations">
              <div class="tab-toolbar">
                <span class="muted">查看已发出的邀请及处理状态</span>
                <el-button :icon="Refresh" circle aria-label="刷新邀请记录" @click="loadInvitations" />
              </div>
              <el-table v-if="!isNarrow" :data="invitations" v-loading="invitationsLoading">
                <el-table-column label="受邀账号" min-width="170">
                  <template #default="{ row }">
                    <div class="member-cell">
                      <span class="avatar-chip" :class="chipClass(row.id)">{{ chipText(row.real_name || row.username) }}</span>
                      <div class="member-cell__text">
                        <span class="cell-main">{{ row.real_name || row.username }}</span>
                        <span v-if="row.real_name" class="cell-sub">{{ row.username }}</span>
                      </div>
                    </div>
                  </template>
                </el-table-column>
                <el-table-column v-if="hasInviterField" label="邀请人" min-width="120">
                  <template #default="{ row }">{{ inviterLabel(row) || '—' }}</template>
                </el-table-column>
                <el-table-column label="邀请时间" min-width="150">
                  <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
                </el-table-column>
                <el-table-column label="有效期至" min-width="150">
                  <template #default="{ row }">{{ formatTime(row.expires_at) }}</template>
                </el-table-column>
                <el-table-column label="状态" width="110">
                  <template #default="{ row }">
                    <span class="status-pill" :class="statusPill(row.status)">{{ statusText(row.status) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="操作" width="90">
                  <template #default="{ row }">
                    <el-button v-if="row.status === 'pending'" link type="danger" @click="revoke(row)">撤销</el-button>
                    <span v-else class="muted">—</span>
                  </template>
                </el-table-column>
                <template #empty><el-empty description="暂无邀请记录" /></template>
              </el-table>
              <div v-else class="record-list" v-loading="invitationsLoading">
                <article v-for="invitation in invitations" :key="invitation.id" class="record-row">
                  <div class="record-main">
                    <span class="avatar-chip" :class="chipClass(invitation.id)">{{ chipText(invitation.real_name || invitation.username) }}</span>
                    <div class="record-text">
                      <strong>{{ invitation.real_name || invitation.username }}</strong>
                      <span v-if="invitation.real_name">{{ invitation.username }}</span>
                      <span>邀请于 {{ formatTime(invitation.created_at) }} · 有效期至 {{ formatTime(invitation.expires_at) }}</span>
                      <span v-if="inviterLabel(invitation)">邀请人：{{ inviterLabel(invitation) }}</span>
                    </div>
                  </div>
                  <div class="record-meta">
                    <span class="status-pill" :class="statusPill(invitation.status)">{{ statusText(invitation.status) }}</span>
                    <el-button v-if="invitation.status === 'pending'" link type="danger" @click="revoke(invitation)">撤销</el-button>
                  </div>
                </article>
                <el-empty v-if="!invitationsLoading && !invitations.length" description="暂无邀请记录" />
              </div>
            </el-tab-pane>

            <el-tab-pane label="收到的邀请" name="incoming">
              <div class="tab-toolbar">
                <span v-if="company && hasPendingIncoming" class="muted">
                  当前账号已加入企业，暂不能接受其他企业邀请
                </span>
                <span v-else class="muted">接受邀请后即可加入对应企业</span>
                <el-button :icon="Refresh" circle aria-label="刷新收到的企业邀请" @click="loadMyInvitations" />
              </div>
              <el-table v-if="!isNarrow" :data="myInvitations" v-loading="myInvitationsLoading">
                <el-table-column label="邀请企业" min-width="200">
                  <template #default="{ row }">
                    <div class="member-cell">
                      <span class="avatar-chip" :class="chipClass(row.id)">{{ chipText(row?.company_name) }}</span>
                      <span class="cell-main">{{ row?.company_name || '—' }}</span>
                    </div>
                  </template>
                </el-table-column>
                <el-table-column label="邀请时间" min-width="150">
                  <template #default="{ row }">{{ formatTime(row?.created_at) }}</template>
                </el-table-column>
                <el-table-column label="有效期至" min-width="150">
                  <template #default="{ row }">{{ formatTime(row?.expires_at) }}</template>
                </el-table-column>
                <el-table-column label="状态" width="110">
                  <template #default="{ row }">
                    <span class="status-pill" :class="statusPill(row.status)">{{ statusText(row.status) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="操作" width="160" fixed="right">
                  <template #default="{ row }">
                    <template v-if="row.status === 'pending'">
                      <el-tooltip
                        :disabled="!company"
                        content="当前账号已加入企业，暂不能接受其他企业邀请"
                        placement="top"
                      >
                        <span>
                          <el-button
                            link
                            type="primary"
                            :disabled="acting || !!company"
                            @click="decide(row, true)"
                          >
                            接受
                          </el-button>
                        </span>
                      </el-tooltip>
                      <el-button link :disabled="acting" @click="decide(row, false)">拒绝</el-button>
                    </template>
                    <span v-else class="muted">—</span>
                  </template>
                </el-table-column>
                <template #empty><el-empty description="暂无企业邀请" /></template>
              </el-table>
              <div v-else class="record-list" v-loading="myInvitationsLoading">
                <article v-for="invitation in myInvitations" :key="invitation.id" class="record-row">
                  <div class="record-main">
                    <span class="avatar-chip" :class="chipClass(invitation.id)">{{ chipText(invitation?.company_name) }}</span>
                    <div class="record-text">
                      <strong>{{ invitation?.company_name || '—' }}</strong>
                      <span>邀请于 {{ formatTime(invitation?.created_at) }} · 有效期至 {{ formatTime(invitation?.expires_at) }}</span>
                    </div>
                  </div>
                  <div class="record-meta">
                    <span class="status-pill" :class="statusPill(invitation.status)">{{ statusText(invitation.status) }}</span>
                  </div>
                  <div v-if="invitation.status === 'pending'" class="record-actions">
                    <el-tooltip
                      :disabled="!company"
                      content="当前账号已加入企业，暂不能接受其他企业邀请"
                      placement="top"
                    >
                      <span>
                        <el-button
                          type="primary"
                          size="small"
                          :disabled="acting || !!company"
                          @click="decide(invitation, true)"
                        >
                          接受
                        </el-button>
                      </span>
                    </el-tooltip>
                    <el-button size="small" :disabled="acting" @click="decide(invitation, false)">拒绝</el-button>
                  </div>
                </article>
                <el-empty v-if="!myInvitationsLoading && !myInvitations.length" description="暂无企业邀请" />
              </div>
            </el-tab-pane>
          </el-tabs>
        </el-card>
      </template>
    </div>

    <el-dialog v-model="inviteVisible" title="邀请招聘员工" width="min(440px, calc(100vw - 32px))">
      <el-form @submit.prevent="sendInvite">
        <el-form-item label="员工用户名" required>
          <el-input v-model="inviteUsername" maxlength="50" placeholder="填写对方注册时使用的用户名" @keyup.enter="sendInvite" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="inviteVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="sendInvite">发送邀请</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import {
  decideCompanyInvitation,
  getMyCompany,
  inviteCompanyMember,
  listCompanyInvitations,
  listCompanyMembers,
  listMyCompanyInvitations,
  revokeCompanyInvitation,
  updateCompanyMemberRole,
} from '@/api/company'
import { setUserStatus } from '@/api/users'
import { useUserStore } from '@/stores/user'

const userStore = useUserStore()
const loading = ref(false)
const membersLoading = ref(false)
const invitationsLoading = ref(false)
const myInvitationsLoading = ref(false)
const saving = ref(false)
const acting = ref(false)
const isNarrow = ref(window.matchMedia('(max-width: 640px)').matches)
const company = ref(null)
const members = ref([])
const invitations = ref([])
const myInvitations = ref([])
const inviteVisible = ref(false)
const inviteUsername = ref('')
const activeTab = ref('incoming')
const isManager = computed(() => userStore.user?.company_role === 'manager')
const hasPendingIncoming = computed(() =>
  myInvitations.value.some((item) => item?.status === 'pending'),
)
const hasInviterField = computed(() =>
  invitations.value.some((item) => item?.inviter_name || item?.inviter_username),
)
let tabInitialized = false

const chipPalette = [
  'avatar-chip--blue',
  'avatar-chip--violet',
  'avatar-chip--teal',
  'avatar-chip--cyan',
  'avatar-chip--amber',
  'avatar-chip--rose',
]

function chipClass(id) {
  return chipPalette[Number(id) % chipPalette.length] || chipPalette[0]
}
function chipText(name) {
  return String(name || '').trim().slice(0, 1) || '?'
}
function statusText(status) {
  return ({ pending: '待处理', accepted: '已接受', declined: '已拒绝', revoked: '已撤销', expired: '已过期' })[status] || status
}
function statusPill(status) {
  return ({
    pending: 'status-pill--warning',
    accepted: 'status-pill--success',
    declined: 'status-pill--danger',
    revoked: 'status-pill--neutral',
    expired: 'status-pill--neutral',
  })[status] || 'status-pill--neutral'
}
function inviterLabel(invitation) {
  return invitation?.inviter_name || invitation?.inviter_username || ''
}
function formatTime(value) {
  return value ? String(value).replace('T', ' ').slice(0, 16) : '—'
}

async function loadMembers() {
  membersLoading.value = true
  try { members.value = await listCompanyMembers() }
  catch (error) { members.value = []; ElMessage.error(error) }
  finally { membersLoading.value = false }
}
async function loadInvitations() {
  invitationsLoading.value = true
  try { invitations.value = await listCompanyInvitations() }
  catch (error) { invitations.value = []; ElMessage.error(error) }
  finally { invitationsLoading.value = false }
}
async function loadMyInvitations() {
  myInvitationsLoading.value = true
  try { myInvitations.value = await listMyCompanyInvitations() }
  catch (error) { myInvitations.value = []; ElMessage.error(error) }
  finally { myInvitationsLoading.value = false }
}
async function load() {
  loading.value = true
  try {
    await userStore.fetchCurrentUser()
    members.value = []
    invitations.value = []
    if (!userStore.user?.company_id) company.value = null
    else company.value = await getMyCompany()
    if (!tabInitialized) {
      activeTab.value = company.value && isManager.value ? 'members' : 'incoming'
      tabInitialized = true
    } else if (!(company.value && isManager.value) && activeTab.value !== 'incoming') {
      activeTab.value = 'incoming'
    }
    if (company.value && isManager.value) await Promise.all([loadMembers(), loadInvitations()])
    await loadMyInvitations()
  } catch (error) {
    company.value = null
    members.value = []
    invitations.value = []
    myInvitations.value = []
    ElMessage.error(error)
  }
  finally { loading.value = false }
}

async function sendInvite() {
  const username = inviteUsername.value.trim()
  if (!username) return ElMessage.warning('请填写员工用户名')
  saving.value = true
  try {
    const result = await inviteCompanyMember(username)
    const expiresAt = result?.expires_at ? formatTime(result.expires_at) : ''
    ElMessage.success(
      expiresAt ? `邀请已发送，有效期至 ${expiresAt}` : '邀请已发送，对方接受后即可加入企业',
    )
    inviteVisible.value = false
    inviteUsername.value = ''
    await loadInvitations()
  } catch (error) { ElMessage.error(error) }
  finally { saving.value = false }
}

async function decide(row, accept) {
  if (acting.value) return
  acting.value = true
  try {
    await ElMessageBox.confirm(
      accept ? `接受加入“${row.company_name}”并成为普通员工？` : `拒绝“${row.company_name}”的邀请？`,
      accept ? '加入企业' : '拒绝邀请',
      { type: 'info', confirmButtonText: accept ? '确认加入' : '确认拒绝', cancelButtonText: '取消' },
    )
    await decideCompanyInvitation(row.id, accept)
    ElMessage.success(accept ? '已加入企业' : '已拒绝邀请')
    await userStore.fetchCurrentUser()
    await load()
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') {
      ElMessage.error(error)
      await load()
    }
  } finally {
    acting.value = false
  }
}

async function revoke(row) {
  try {
    await ElMessageBox.confirm(`撤销发给“${row.username}”的邀请？`, '撤销邀请', {
      type: 'warning', confirmButtonText: '确认撤销', cancelButtonText: '取消',
    })
    await revokeCompanyInvitation(row.id)
    ElMessage.success('邀请已撤销')
    await loadInvitations()
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(error)
  }
}

async function changeRole(row) {
  const target = row.company_role === 'manager' ? 'staff' : 'manager'
  const action = target === 'manager' ? '设为主管' : '设为普通员工'
  const displayName = row?.real_name || row?.username || '该成员'
  try {
    await ElMessageBox.confirm(`确认将“${displayName}”${action}吗？`, action, {
      type: 'warning', confirmButtonText: '确认', cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await updateCompanyMemberRole(row.id, target)
    ElMessage.success('成员角色已更新')
    await loadMembers()
  } catch (error) {
    ElMessage.error(error)
  }
}

async function toggleMemberStatus(row) {
  const enabled = !row.enabled
  const action = enabled ? '启用' : '禁用'
  const displayName = row?.real_name || row?.username || '该成员'
  try {
    await ElMessageBox.confirm(
      enabled ? `确认启用“${displayName}”的账号吗？` : `禁用后该成员会被立即退出登录。确认禁用“${displayName}”吗？`,
      `${action}账号`,
      { type: enabled ? 'info' : 'warning', confirmButtonText: action, cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await setUserStatus(row.id, enabled)
    ElMessage.success(`账号已${action}`)
    await loadMembers()
  } catch (error) {
    ElMessage.error(error)
  }
}

onMounted(load)
const viewport = window.matchMedia('(max-width: 640px)')
function syncViewport(event) { isNarrow.value = event.matches }
viewport.addEventListener('change', syncViewport)
onBeforeUnmount(() => viewport.removeEventListener('change', syncViewport))
</script>

<style scoped>
.page-body {
  min-height: 140px;
}

.tab-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 12px;
}

.company-tabs :deep(.el-tabs__header) {
  margin-bottom: 16px;
}

.member-cell {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.member-cell__text {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.cell-main {
  font-weight: 500;
  color: var(--app-text-title);
  line-height: 1.45;
  overflow-wrap: anywhere;
}

.cell-sub {
  color: var(--app-muted);
  font-size: 12px;
  line-height: 1.45;
  overflow-wrap: anywhere;
}

.record-list {
  display: flex;
  flex-direction: column;
}

.record-row {
  display: grid;
  gap: 10px;
  padding: 14px 0;
  border-bottom: 1px solid var(--app-border);
}

.record-row:last-child {
  border-bottom: 0;
  padding-bottom: 0;
}

.record-main {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.record-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.record-text strong {
  font-size: 14px;
  color: var(--app-text-title);
  overflow-wrap: anywhere;
}

.record-text span {
  color: var(--app-muted);
  font-size: 12px;
  line-height: 1.45;
}

.record-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.record-actions {
  display: flex;
  justify-content: flex-start;
  gap: 8px;
}
</style>
