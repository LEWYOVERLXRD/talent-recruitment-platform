<template>
  <div class="app-page">
    <div class="page-head">
      <div>
        <h1>我的机构</h1>
        <p class="page-sub">机构状态、成员身份与邀请记录；主管可邀请成员并调整角色。</p>
      </div>
    </div>

    <!-- 待处理的机构邀请：置顶内嵌，存在时显示 -->
    <el-card
      v-if="invitations.length > 0 || invitationsError"
      shadow="never"
      class="mb invite-card"
    >
      <template #header>
        <div class="card-head">
          <h4 class="card-title">待处理的机构邀请</h4>
          <span v-if="invitations.length > 0" class="invite-count">
            {{ invitations.length }} 条待处理
          </span>
        </div>
      </template>

      <div v-loading="invitationsLoading">
        <el-alert
          v-if="invitationsError && invitations.length === 0"
          type="info"
          :closable="false"
          show-icon
          :title="invitationsError"
        />
        <template v-else>
          <div v-for="inv in invitations" :key="inv.id" class="invite-item">
            <div class="invite-info">
              <span class="avatar-chip" :class="chipClass(inv?.agency_id)">
                {{ agencyInitial(inv) }}
              </span>
              <div class="invite-text">
                <div class="invite-title">
                  邀请你加入「{{ agencyLabel(inv) }}」
                  <span
                    class="status-pill"
                    :class="inv?.role === 'manager' ? 'status-pill--purple' : 'status-pill--neutral'"
                  >
                    {{ memberRoleText(inv?.role) }}
                  </span>
                </div>
                <div class="invite-meta">
                  <span v-if="inv?.inviter_name">邀请人：{{ inv.inviter_name }}</span>
                  <span v-if="inv?.invited_at">邀请时间：{{ formatInviteTime(inv.invited_at) }}</span>
                  <span v-if="!inv?.inviter_name && !inv?.invited_at">
                    请确认是否以{{ memberRoleText(inv?.role) }}身份加入该机构
                  </span>
                </div>
                <span
                  v-if="expiresText(inv?.expires_at)"
                  class="status-pill status-pill--warning"
                >
                  {{ expiresText(inv.expires_at) }}
                </span>
                <span v-else class="status-pill status-pill--warning">待处理</span>
              </div>
            </div>
            <div class="invite-actions">
              <el-button
                type="primary"
                size="small"
                :loading="decidingId === inv.id"
                @click="decideInvitationAction(inv, true)"
              >
                接受
              </el-button>
              <el-button
                size="small"
                :disabled="decidingId === inv.id"
                @click="decideInvitationAction(inv, false)"
              >
                拒绝
              </el-button>
            </div>
          </div>
        </template>
      </div>
    </el-card>

    <el-card shadow="never">
      <div v-loading="loading">
        <!-- 尚未加入机构 -->
        <el-empty v-if="!agency && !loading" description="你尚未加入任何机构">
          <template #default>
            <span class="muted">
              请等待机构主管邀请，或联系平台管理员创建机构并指定主管。
            </span>
          </template>
        </el-empty>

        <!-- 机构概览 -->
        <el-descriptions v-if="agency" :column="2" border class="mb">
          <el-descriptions-item label="机构名称">{{ agency.name }}</el-descriptions-item>
          <el-descriptions-item label="机构状态">
            <span
              class="status-pill"
              :class="agency.status === 'active' ? 'status-pill--success' : 'status-pill--neutral'"
            >
              {{ agencyStatusText(agency.status) }}
            </span>
          </el-descriptions-item>
          <el-descriptions-item label="我的身份">
            <span v-if="membership" class="status-pill status-pill--info">
              {{ memberRoleText(membership?.role) }}
            </span>
          </el-descriptions-item>
          <el-descriptions-item label="成员状态">
            <span
              v-if="membership"
              class="status-pill"
              :class="memberStatusPill(membership?.status)"
            >
              {{ memberStatusText(membership?.status) }}
            </span>
          </el-descriptions-item>
        </el-descriptions>

        <!-- 状态与权限提示 -->
        <el-alert
          v-if="agency?.status === 'disabled'"
          type="warning"
          :closable="false"
          show-icon
          title="机构已停用，机构业务暂不可操作，请联系平台管理员。"
        />
        <el-alert
          v-else-if="agency && !isManager"
          type="info"
          :closable="false"
          show-icon
          title="你当前是机构顾问，可查看本机构推荐给你的候选人；成员管理由机构主管操作。"
        />
      </div>
    </el-card>

    <!-- 机构主管：成员管理 -->
    <el-card v-if="isManager && agency" shadow="never">
      <template #header>
        <div class="card-head">
          <h4 class="card-title">成员管理</h4>
          <el-button type="primary" size="small" @click="openInvite">邀请成员</el-button>
        </div>
      </template>

      <el-table :data="members" v-loading="membersLoading">
        <el-table-column label="成员" min-width="180">
          <template #default="{ row }">
            <span class="member-cell">
              <span
                class="avatar-chip"
                :class="row?.role === 'manager' ? 'avatar-chip--amber' : 'avatar-chip--blue'"
              >
                {{ memberInitial(row) }}
              </span>
              <span class="member-text">
                <span class="member-name">
                  {{ row?.real_name || row?.username || '姓名未提供' }}
                </span>
                <span v-if="row?.real_name && row?.username" class="member-sub">
                  {{ row.username }}
                </span>
              </span>
            </span>
          </template>
        </el-table-column>
        <el-table-column label="角色" width="110">
          <template #default="{ row }">
            <span
              class="status-pill"
              :class="row.role === 'manager' ? 'status-pill--purple' : 'status-pill--neutral'"
            >
              {{ memberRoleText(row.role) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="成员状态" width="120">
          <template #header>
            <el-tooltip
              content="成员在本机构中的协作状态，如待接受、在职、已拒绝、已取消"
              placement="top"
            >
              <span class="col-head-tip">成员状态</span>
            </el-tooltip>
          </template>
          <template #default="{ row }">
            <span class="status-pill" :class="memberStatusPill(row?.status)">
              {{ memberStatusText(row?.status) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="账号状态" width="120">
          <template #header>
            <el-tooltip
              content="账号状态表示该成员平台账号是否启用；禁用后该成员将无法登录平台"
              placement="top"
            >
              <span class="col-head-tip">账号状态</span>
            </el-tooltip>
          </template>
          <template #default="{ row }">
            <span
              class="status-pill"
              :class="row?.enabled === false ? 'status-pill--danger' : 'status-pill--success'"
            >
              {{ row?.enabled === false ? '已禁用' : '正常' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="加入时间" min-width="160">
          <template #default="{ row }">{{ formatTime(row?.joined_at) }}</template>
        </el-table-column>
        <el-table-column v-if="hasInvitedAt" label="邀请时间" min-width="160">
          <template #default="{ row }">{{ formatTime(row?.invited_at) }}</template>
        </el-table-column>
        <el-table-column v-if="hasExpiresAt" label="邀请有效期至" min-width="160">
          <template #default="{ row }">{{ formatTime(row?.expires_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="170">
          <template #default="{ row }">
            <template v-if="row.status === 'invited'">
              <el-button link type="danger" @click="cancelInvite(row)">取消邀请</el-button>
            </template>
            <template v-else-if="row.status === 'active'">
              <el-button
                v-if="row.role === 'staff'"
                link
                type="primary"
                @click="promoteToManager(row)"
              >
                提升为主管
              </el-button>
              <el-button
                v-else
                link
                type="warning"
                @click="demoteToStaff(row)"
              >
                降为顾问
              </el-button>
            </template>
            <template v-else-if="row.status === 'declined' || row.status === 'cancelled'">
              <el-button
                v-if="row.username"
                link
                type="primary"
                @click="reinvite(row)"
              >
                再次邀请
              </el-button>
              <span v-else class="muted">—</span>
            </template>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 邀请成员弹窗 -->
    <el-dialog
      v-model="inviteVisible"
      title="邀请猎头加入机构"
      width="min(440px, calc(100vw - 32px))"
    >
      <el-form :model="inviteForm" label-width="90px">
        <el-form-item label="猎头账号" required>
          <el-input v-model="inviteForm.username" placeholder="请输入对方的平台登录用户名" />
        </el-form-item>
        <el-form-item label="角色">
          <el-select v-model="inviteForm.role" style="width: 100%">
            <el-option label="顾问" value="staff" />
            <el-option label="主管" value="manager" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="inviteVisible = false">取消</el-button>
        <el-button type="primary" :loading="inviteSaving" @click="submitInvite">发送邀请</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  getAgencyContext,
  listMembers,
  inviteMember,
  setMemberRole,
  cancelInvitation,
  decideInvitation,
} from '@/api/agency'

const loading = ref(false)
const membersLoading = ref(false)
const context = ref({ agency: null, membership: null, invitations: [] })
const members = ref([])

// 待处理的机构邀请（独立加载，不阻塞页面主体）
const invitations = ref([])
const invitationsLoading = ref(false)
const invitationsError = ref('')
const decidingId = ref(null)

const agency = computed(() => context.value.agency)
const membership = computed(() => context.value.membership)
const isManager = computed(
  () => agency.value?.status === 'active' && membership.value?.role === 'manager',
)
const hasInvitedAt = computed(() => members.value.some((m) => m?.invited_at))
const hasExpiresAt = computed(() => members.value.some((m) => m?.expires_at))

const inviteVisible = ref(false)
const inviteSaving = ref(false)
const inviteForm = reactive({ username: '', role: 'staff' })

function agencyStatusText(s) {
  return { active: '运营中', disabled: '已停用' }[s] || (s ? '状态未知' : '—')
}
function memberRoleText(r) {
  return { manager: '主管', staff: '顾问' }[r] || (r ? '角色未知' : '—')
}
function memberStatusText(s) {
  return (
    { invited: '待接受', active: '在职', declined: '已拒绝', cancelled: '已取消', left: '已离职' }[s] ||
    (s ? '状态未知' : '—')
  )
}
function memberStatusPill(s) {
  return (
    {
      invited: 'status-pill--warning',
      active: 'status-pill--success',
      declined: 'status-pill--danger',
      cancelled: 'status-pill--neutral',
      left: 'status-pill--neutral',
    }[s] || 'status-pill--neutral'
  )
}
function formatTime(t) {
  return t ? String(t).replace('T', ' ').slice(0, 19) : '—'
}

function memberInitial(row) {
  return String(row?.real_name || row?.username || '成').slice(0, 1)
}

const chipPalette = [
  'avatar-chip--blue',
  'avatar-chip--violet',
  'avatar-chip--teal',
  'avatar-chip--cyan',
]

function chipClass(id) {
  return chipPalette[Number(id) % chipPalette.length] || chipPalette[0]
}

function agencyLabel(inv) {
  return inv?.agency_name || inv?.agency?.name || '猎头机构'
}

function agencyInitial(inv) {
  const name = String(inv?.agency_name || inv?.agency?.name || '').trim()
  return name ? name.slice(0, 1) : '机'
}

function invAgencyId(inv) {
  return inv?.agency_id ?? inv?.agency?.id ?? inv?.agencyId ?? null
}

function formatInviteTime(t) {
  return t ? String(t).replace('T', ' ').slice(0, 16) : '—'
}

function expiresText(expiresAt) {
  if (!expiresAt) return ''
  const end = new Date(expiresAt).getTime()
  if (Number.isNaN(end)) return ''
  const diff = end - Date.now()
  if (diff <= 0) return '邀请已过期'
  const days = Math.ceil(diff / 86400000)
  return `剩余 ${days} 天有效`
}

function pendingOnly(list) {
  return (Array.isArray(list) ? list : []).filter(
    (inv) => inv && (inv.status == null || inv.status === 'invited' || inv.status === 'pending'),
  )
}

async function loadInvitations() {
  invitationsLoading.value = true
  try {
    const ctx = await getAgencyContext()
    invitations.value = pendingOnly(ctx?.invitations)
    invitationsError.value = ''
  } catch (e) {
    // 柔和提示，不阻塞机构信息与成员管理
    invitationsError.value = '待处理邀请加载失败，稍后刷新即可重试，不影响机构信息查看。'
  } finally {
    invitationsLoading.value = false
  }
}

async function decideInvitationAction(inv, accept) {
  const label = agencyLabel(inv)
  const agencyId = invAgencyId(inv)
  if (!agencyId || inv?.id == null) {
    ElMessage.warning('邀请信息不完整，暂时无法处理')
    return
  }
  try {
    await ElMessageBox.confirm(
      accept
        ? `确定接受「${label}」的邀请并加入该机构吗？`
        : `确定拒绝「${label}」的邀请吗？`,
      accept ? '接受邀请' : '拒绝邀请',
      {
        type: accept ? 'info' : 'warning',
        confirmButtonText: accept ? '接受' : '拒绝',
        cancelButtonText: '取消',
      },
    )
  } catch (e) {
    return
  }
  decidingId.value = inv.id
  try {
    await decideInvitation(agencyId, inv.id, accept)
    ElMessage.success(accept ? `已加入「${label}」` : '已拒绝邀请')
    await Promise.all([loadInvitations(), load()])
  } catch (e) {
    ElMessage.error(e)
  } finally {
    decidingId.value = null
  }
}

async function load() {
  loading.value = true
  try {
    const ctx = await getAgencyContext()
    context.value = {
      agency: ctx?.agency ?? null,
      membership: ctx?.membership ?? null,
      invitations: [],
    }
    if (isManager.value && agency.value) {
      await loadMembers()
    }
  } catch (e) {
    ElMessage.error(e)
    context.value = { agency: null, membership: null, invitations: [] }
  } finally {
    loading.value = false
  }
}

async function loadMembers() {
  membersLoading.value = true
  try {
    members.value = await listMembers(agency.value.id)
  } catch (e) {
    ElMessage.error(e)
  } finally {
    membersLoading.value = false
  }
}

function openInvite() {
  inviteForm.username = ''
  inviteForm.role = 'staff'
  inviteVisible.value = true
}

async function submitInvite() {
  if (!inviteForm.username.trim()) {
    ElMessage.warning('请填写猎头账号')
    return
  }
  inviteSaving.value = true
  try {
    await inviteMember(agency.value.id, {
      username: inviteForm.username.trim(),
      role: inviteForm.role,
    })
    ElMessage.success('已发送邀请')
    inviteVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e)
  } finally {
    inviteSaving.value = false
  }
}

async function promoteToManager(member) {
  await changeRole(member, 'manager')
}
async function demoteToStaff(member) {
  await changeRole(member, 'staff')
}

async function changeRole(member, role) {
  const label = role === 'manager' ? '主管' : '顾问'
  try {
    await ElMessageBox.confirm(
      `确定将「${member.real_name || member.username}」调整为${label}吗？`,
      '调整角色',
      { type: 'warning' },
    )
    await setMemberRole(agency.value.id, member.id, role)
    ElMessage.success('已调整')
    await load()
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') {
      ElMessage.error(e)
    }
  }
}

async function cancelInvite(member) {
  try {
    await ElMessageBox.confirm(
      `确定取消对「${member.real_name || member.username}」的邀请吗？`,
      '取消邀请',
      { type: 'warning' },
    )
    await cancelInvitation(agency.value.id, member.id)
    ElMessage.success('已取消邀请')
    await loadMembers()
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') {
      ElMessage.error(e)
    }
  }
}

async function reinvite(member) {
  if (!member?.username) {
    ElMessage.warning('该成员缺少账号信息，无法再次邀请')
    return
  }
  try {
    await ElMessageBox.confirm(
      `确定向「${member.real_name || member.username}」再次发送机构邀请吗？`,
      '再次邀请',
      { type: 'warning' },
    )
  } catch (e) {
    return
  }
  try {
    await inviteMember(agency.value.id, {
      username: member.username,
      role: member.role === 'manager' ? 'manager' : 'staff',
    })
    ElMessage.success('已重新发送邀请')
    await loadMembers()
  } catch (e) {
    ElMessage.error(e)
  }
}

onMounted(() => {
  load()
  loadInvitations()
})
</script>

<style scoped>
.mb {
  margin-bottom: 16px;
}
.invite-count {
  font-size: 12px;
  color: var(--app-text-muted);
}
.invite-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 14px 16px;
  border: 1px solid var(--app-border);
  border-radius: 12px;
  background: var(--app-surface);
  box-shadow: var(--app-shadow-sm);
  transition: box-shadow 0.2s ease;
}
.invite-item:hover {
  box-shadow: var(--app-shadow-md);
}
.invite-item + .invite-item {
  margin-top: 12px;
}
.invite-info {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
}
.invite-text {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  min-width: 0;
}
.invite-title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 14px;
  font-weight: 500;
  color: var(--app-text-title);
}
.invite-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 14px;
  font-size: 12px;
  color: var(--app-text-muted);
  line-height: 1.4;
}
.invite-actions {
  display: flex;
  gap: 8px;
  flex-shrink: 0;
}
@media (max-width: 640px) {
  .invite-item {
    flex-direction: column;
    align-items: stretch;
  }
  .invite-actions {
    justify-content: flex-end;
  }
}
.member-cell {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}
.member-text {
  display: inline-flex;
  flex-direction: column;
  line-height: 1.35;
  min-width: 0;
}
.member-name {
  font-weight: 500;
  color: var(--app-text-title);
}
.member-sub {
  font-size: 12px;
  color: var(--app-text-muted);
}
.col-head-tip {
  border-bottom: 1px dashed var(--app-text-faint);
  cursor: help;
}
</style>
