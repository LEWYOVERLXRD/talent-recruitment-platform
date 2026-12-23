<template>
  <div class="app-page">
    <div class="page-head">
      <div>
        <el-button link type="primary" class="back-link" @click="router.push({ name: 'Assignments' })">← 返回列表</el-button>
        <div class="title-row">
          <h1>{{ assignment ? jobTitle : '合作详情' }}</h1>
          <el-button
            v-if="assignment?.job_id"
            link
            type="primary"
            class="job-link"
            @click="router.push({ name: 'JobDetail', params: { id: assignment.job_id } })"
          >
            查看岗位详情
          </el-button>
        </div>
      </div>
      <div v-if="assignment" class="page-actions">
        <span class="status-pill" :class="asgStatusPill(assignment.status)">{{ asgStatusText(assignment.status) }}</span>
      </div>
    </div>

    <el-card shadow="never" v-loading="loading">
      <el-alert v-if="loadError" :title="loadError" type="error" :closable="false" show-icon />

      <template v-if="assignment">
        <!-- 操作区（承接方 / 流程管理两组，条件显隐原样保留） -->
        <div class="actions">
          <div v-if="canOperateProvider(assignment) && assignment.status === 'invited'" class="action-group">
            <el-button type="success" @click="actions.accept(assignment)">接受</el-button>
            <el-button type="danger" plain @click="actions.decline(assignment)">拒绝</el-button>
          </div>
          <div class="action-group">
            <el-button
              v-if="isClientManager && assignment.status === 'active'"
              type="success"
              @click="actions.complete(assignment)"
            >
              确认完成
            </el-button>
            <el-button v-if="canCancel(assignment)" type="danger" plain @click="actions.cancel(assignment, isClientManager)">
              {{ isClientManager ? '取消授权' : '终止' }}
            </el-button>
            <el-button v-if="canTransfer" type="warning" plain @click="openOwner">
              分配负责人
            </el-button>
          </div>
        </div>

        <el-descriptions :column="2" border class="mb">
          <el-descriptions-item label="岗位名称">{{ jobTitle }}</el-descriptions-item>
          <el-descriptions-item label="客户企业">{{ assignment.client_company_name || '待确认' }}</el-descriptions-item>
          <el-descriptions-item label="合作方/服务机构">{{ assignment.provider_name || '待确认' }}</el-descriptions-item>
          <el-descriptions-item label="任务负责人">{{ ownerName }}</el-descriptions-item>
          <el-descriptions-item label="合作授权">
            <span class="status-pill" :class="assignment.has_current_authorization ? 'status-pill--success' : 'status-pill--warning'">
              {{ assignment.has_current_authorization ? '正常' : '已失效' }}
            </span>
            <span v-if="!assignment.has_current_authorization" class="auth-note">{{ authInvalidReason }}</span>
          </el-descriptions-item>
          <el-descriptions-item label="邀请时间">{{ fmt(assignment.invited_at) }}</el-descriptions-item>
          <el-descriptions-item label="接受时间">{{ fmt(assignment.accepted_at) }}</el-descriptions-item>
          <el-descriptions-item label="结束时间">{{ fmt(assignment.ended_at) }}</el-descriptions-item>
          <el-descriptions-item label="结束原因">{{ assignment.end_reason || '-' }}</el-descriptions-item>
          <el-descriptions-item label="客户联系人">{{ assignment.contact_person || '-' }}</el-descriptions-item>
          <el-descriptions-item label="联系方式">{{ assignment.contact_info || '-' }}</el-descriptions-item>
        </el-descriptions>

        <el-card shadow="never" class="mb jd-card">
          <template #header><h4 class="card-title">岗位详情</h4></template>
          <div class="meta-pills">
            <span class="meta-pill"><em>部门</em>{{ assignment.job_snapshot?.department ?? '—' }}</span>
            <span class="meta-pill"><em>地点</em>{{ assignment.job_snapshot?.location ?? '—' }}</span>
            <span class="meta-pill"><em>薪资</em>{{ assignment.job_snapshot?.salary_min ?? '-' }} - {{ assignment.job_snapshot?.salary_max ?? '-' }}K</span>
            <span class="meta-pill"><em>招聘人数</em>{{ assignment.job_snapshot?.hiring_count ?? '—' }}</span>
          </div>
          <div class="jd-section">
            <h5 class="jd-label">岗位职责</h5>
            <p class="jd-text">{{ assignment.job_snapshot?.description || '（未填写）' }}</p>
          </div>
          <div class="jd-section">
            <h5 class="jd-label">岗位要求</h5>
            <p class="jd-text">{{ assignment.job_snapshot?.requirements || '（未填写）' }}</p>
          </div>
        </el-card>

        <!-- AI 混合召回面板：授权有效的承接猎头或管理员可见（组件内部按 canRecall 控制） -->
        <JobCandidateRecallPanel class="mb" :job-id="assignment.job_id" :can-recall="canRecallCandidates" />

        <el-card shadow="never">
          <template #header><h4 class="card-title">操作历史</h4></template>
          <el-timeline v-if="events.length" class="event-timeline">
            <el-timeline-item
              v-for="e in events"
              :key="e.id"
              :timestamp="fmt(e.created_at)"
              :type="eventTypeColor(e.event_type)"
              hollow
            >
              <div class="event-card">
                <div class="event-head">
                  <span class="event-type">{{ eventTypeText(e.event_type) }}</span>
                  <span class="event-meta">操作人：{{ e.actor_name || '系统成员' }}</span>
                </div>
                <p v-if="e.reason" class="event-reason">原因：{{ e.reason }}</p>
                <p v-if="e.event_type === 'reassigned'" class="event-reason">
                  负责人：{{ e.from_owner_name || e.payload?.from_owner_name || '系统成员' }} → {{ e.to_owner_name || e.payload?.to_owner_name || '系统成员' }}
                </p>
              </div>
            </el-timeline-item>
          </el-timeline>
          <el-empty v-else description="暂无操作历史" />
        </el-card>
      </template>

      <!-- 分配负责人弹窗 -->
      <el-dialog v-model="ownerVisible" title="分配任务负责人" width="min(480px, 94vw)">
        <el-form label-width="90px">
          <el-form-item label="新负责人" required>
            <el-select v-model="selectedOwner" filterable placeholder="选择本机构成员" style="width: 100%">
              <el-option
                v-for="m in memberOptions"
                :key="m.user_id"
                :label="`${m.real_name || '未命名成员'}（${m.role === 'manager' ? '主管' : '顾问'}）`"
                :value="m.user_id"
              />
            </el-select>
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="ownerVisible = false">取消</el-button>
          <el-button type="primary" :loading="ownerSaving" @click="submitOwner">确定</el-button>
        </template>
      </el-dialog>
    </el-card>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useUserStore } from '@/stores/user'
import { getAssignment, getAssignmentEvents, transferOwner } from '@/api/assignment'
import { getAgencyContext, listMembers } from '@/api/agency'
import { useAssignmentActions } from '@/composables/assignmentActions'
import JobCandidateRecallPanel from '@/views/job/JobCandidateRecallPanel.vue'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const loading = ref(false)
const assignment = ref(null)
const events = ref([])
const agencyCtx = ref({ agency: null, membership: null })
const contextLoaded = ref(false)
const loadError = ref('')
let loadSequence = 0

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

const canTransfer = computed(() => isAgencyManager.value &&
  assignment.value?.provider_kind === 'agency' && assignment.value?.has_current_authorization)

// AI 混合召回面板可见性：当前授权有效，且为承接猎头或管理员
const canRecallCandidates = computed(() =>
  assignment.value?.has_current_authorization &&
  (userStore.role === 'headhunter' || userStore.role === 'admin'),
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

const jobTitle = computed(
  () => assignment.value?.job_title || assignment.value?.job_snapshot?.title || '未命名岗位',
)
const ownerName = computed(() => assignment.value?.owner_name || '尚未分配')
const authInvalidReason = computed(() => {
  const a = assignment.value
  if (!a || a.has_current_authorization) return ''
  if (a.ended_at || a.end_reason) return '（合作已结束，授权自动失效）'
  return '（授权已过期或被企业取消）'
})

function asgStatusText(s) {
  return { invited: '待接受', active: '已承接', declined: '已拒绝', cancelled: '已撤销', completed: '已完成' }[s] || s
}
// 纯展示：状态胶囊配色（与 HomeView 承接状态映射保持一致）
function asgStatusPill(s) {
  return { invited: 'status-pill--warning', active: 'status-pill--success', declined: 'status-pill--neutral', cancelled: 'status-pill--danger', completed: 'status-pill--neutral' }[s] || 'status-pill--neutral'
}
function eventTypeText(t) {
  return { invited: '邀请', accepted: '接受', declined: '拒绝', cancelled: '取消授权/终止', completed: '完成', reassigned: '转派' }[t] || t
}
function eventTypeColor(t) {
  return { accepted: 'success', declined: 'danger', cancelled: 'warning', completed: 'success', reassigned: 'primary' }[t] || 'primary'
}
function fmt(t) {
  return t ? String(t).replace('T', ' ').slice(0, 19) : '-'
}

async function load() {
  const sequence = ++loadSequence
  const id = route.params.id
  loading.value = true
  assignment.value = null
  events.value = []
  loadError.value = ''
  ownerVisible.value = false
  try {
    const [data, history] = await Promise.all([getAssignment(id), getAssignmentEvents(id)])
    if (sequence !== loadSequence) return
    assignment.value = data
    events.value = history
  } catch (e) {
    if (sequence !== loadSequence) return
    assignment.value = null
    events.value = []
    loadError.value = String(e)
    ElMessage.error(e)
  } finally {
    if (sequence === loadSequence) loading.value = false
  }
}

const actions = useAssignmentActions(load)

// ===== 分配负责人 =====
const ownerVisible = ref(false)
const ownerSaving = ref(false)
const members = ref([])
const selectedOwner = ref(null)
const memberOptions = computed(() =>
  members.value.filter((m) => m.status === 'active' && m.enabled !== false),
)

async function openOwner() {
  if (!canTransfer.value) return
  selectedOwner.value = assignment.value.owner_user_id ?? null
  members.value = []
  ownerVisible.value = true
  try {
    members.value = await listMembers(agencyCtx.value.agency.id)
  } catch (e) {
    ElMessage.error(e)
  }
}

async function submitOwner() {
  if (!selectedOwner.value) {
    ElMessage.warning('请选择新负责人')
    return
  }
  ownerSaving.value = true
  try {
    await transferOwner(assignment.value.id, {
      expected_round: assignment.value.round_no,
      expected_owner_user_id: assignment.value.owner_user_id ?? null,
      owner_user_id: selectedOwner.value,
    })
    ElMessage.success('已分配负责人')
    ownerVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e)
    await load()
  } finally {
    ownerSaving.value = false
  }
}

onMounted(async () => {
  if (userStore.isHeadhunter) {
    try {
      agencyCtx.value = await getAgencyContext()
      contextLoaded.value = true
    } catch (e) {
      ElMessage.error(e)
    }
  }
  await load()
  if (route.query.action === 'owner' && canTransfer.value) await openOwner()
})
watch(() => route.params.id, load)
</script>

<style scoped>
.actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 18px; }
.action-group { display: flex; flex-wrap: wrap; gap: 8px; }
.action-group + .action-group { margin-left: 10px; }
.title-row { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
.title-row h1 { margin: 0; }
.job-link { font-size: 13px; }
.auth-note { margin-left: 8px; color: #94a3b8; font-size: 12px; }
.mb { margin-bottom: 16px; }
.meta-pills { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 4px; }
.meta-pill { display: inline-flex; align-items: center; gap: 7px; padding: 4px 12px; border-radius: 999px; background: #f8fafc; border: 1px solid var(--app-border); color: #334155; font-size: 12.5px; line-height: 1.5; white-space: nowrap; }
.meta-pill em { font-style: normal; color: #94a3b8; font-size: 12px; }
.jd-card :deep(.el-card__body) { padding: 20px 24px; }
.jd-section + .jd-section { margin-top: 18px; padding-top: 18px; border-top: 1px dashed var(--app-border); }
.jd-label { display: flex; align-items: center; gap: 8px; margin: 0 0 8px; font-size: 13px; font-weight: 600; color: #0f172a; }
.jd-label::before { content: ''; width: 3px; height: 12px; border-radius: 2px; background: var(--app-primary); flex-shrink: 0; }
.jd-text { margin: 0; max-width: 76ch; font-size: 13.5px; line-height: 1.8; color: #334155; white-space: pre-wrap; overflow-wrap: anywhere; }
.event-timeline { padding-left: 2px; }
.event-card { min-width: 0; }
.event-head { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
.event-type { font-weight: 600; font-size: 13px; color: #0f172a; }
.event-meta { color: #94a3b8; font-size: 12px; }
.event-reason { margin: 4px 0 0; color: #64748b; font-size: 12px; line-height: 1.6; overflow-wrap: anywhere; }
@media (max-width: 800px) {
  .actions { gap: 6px; }
  .action-group + .action-group { margin-left: 0; }
}
</style>
