<template>
  <div class="app-page">
    <div class="page-head">
      <div>
        <h1>邀请处理</h1>
        <p class="page-sub">接受邀请后将以机构成员身份参与协作；拒绝不影响现有账号。</p>
      </div>
    </div>

    <el-card shadow="never">
      <div v-loading="loading">
        <el-empty v-if="!loading && invitations.length === 0" description="暂无待处理的机构邀请" />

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
                  :class="inv.role === 'manager' ? 'status-pill--purple' : 'status-pill--neutral'"
                >
                  {{ inv.role === 'manager' ? '主管' : '顾问' }}
                </span>
              </div>
              <div class="invite-meta">
                <span v-if="inv?.inviter_name">邀请人：{{ inv.inviter_name }}</span>
                <span v-if="inv?.invited_at">邀请时间：{{ formatTime(inv.invited_at) }}</span>
                <span v-if="!inv?.inviter_name && !inv?.invited_at">
                  请确认是否以{{ inv.role === 'manager' ? '主管' : '顾问' }}身份加入该机构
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
            <el-button type="primary" :loading="decidingId === inv.id" @click="decide(inv, true)">
              接受
            </el-button>
            <el-button :disabled="decidingId === inv.id" @click="decide(inv, false)">
              拒绝
            </el-button>
          </div>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getAgencyContext, decideInvitation } from '@/api/agency'

const loading = ref(false)
const invitations = ref([])
const decidingId = ref(null)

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
  return inv?.agency_name || '猎头机构'
}

function agencyInitial(inv) {
  const name = String(inv?.agency_name || '').trim()
  return name ? name.slice(0, 1) : '机'
}

function formatTime(t) {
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

async function load() {
  loading.value = true
  try {
    const ctx = await getAgencyContext()
    invitations.value = ctx.invitations || []
  } catch (e) {
    ElMessage.error(e)
  } finally {
    loading.value = false
  }
}

async function decide(inv, accept) {
  if (!accept) {
    try {
      await ElMessageBox.confirm(
        `确定拒绝「${agencyLabel(inv)}」的邀请吗？`,
        '拒绝邀请',
        { type: 'warning' },
      )
    } catch (e) {
      return
    }
  }

  decidingId.value = inv.id
  try {
    await decideInvitation(inv.agency_id, inv.id, accept)
    ElMessage.success(accept ? `已加入「${agencyLabel(inv)}」` : '已拒绝邀请')
    await load()
  } catch (e) {
    ElMessage.error(e)
  } finally {
    decidingId.value = null
  }
}

onMounted(load)
</script>

<style scoped>
.invite-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 16px 18px;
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
</style>
