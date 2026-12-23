<template>
  <div v-loading="loading" class="app-page">
    <div class="back-row">
      <el-button link type="primary" @click="goBack">← 返回列表</el-button>
    </div>

    <el-alert v-if="loadError" :title="loadError" type="error" :closable="false" show-icon />

    <template v-if="candidate">
      <!-- 候选人概览头卡 -->
      <section class="profile-card">
        <div class="profile-top">
          <span class="avatar-chip profile-avatar" :class="avatarVariant">{{ nameInitial }}</span>
          <div class="profile-id">
            <div class="profile-title">
              <h1 class="profile-name">{{ candidate.name }}</h1>
              <span class="status-pill" :class="ownershipPill">{{ ownershipText }}</span>
            </div>
            <p class="profile-meta" :class="{ 'is-empty': !hasProfileMeta }">{{ profileMeta }}</p>
            <div v-if="metaChips.length" class="profile-chips">
              <span v-for="chip in metaChips" :key="chip.label" class="profile-chip">
                <span class="profile-chip__label">{{ chip.label }}</span>
                <span class="profile-chip__value">{{ chip.value }}</span>
              </span>
            </div>
          </div>
          <div class="profile-actions">
            <el-button v-if="canRecommend" type="primary" @click="openRecommend">
              <el-icon class="btn-icon"><Plus /></el-icon>推荐到岗位
            </el-button>
            <el-button v-if="canEdit" plain @click="openEdit">
              <el-icon class="btn-icon"><Edit /></el-icon>编辑资料
            </el-button>
            <el-dropdown v-if="canTransfer" trigger="click" @command="handleMoreCommand">
              <el-button plain>更多 ▾</el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="transfer">转派负责人</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </div>
      </section>

      <!-- 左右分屏工作台：左为原文溯源阅读器，右为 AI 与协作面板 -->
      <section class="workbench">
        <div class="workbench-left">
          <ResumeEvidenceReader
            v-if="resumes.length"
            :resumes="resumes"
            v-model:resume-id="activeResumeId"
            :highlight-evidence="highlightEvidence"
          />
          <div v-else class="reader-empty">
            <el-empty description="暂无简历版本，请在【简历版本管理】上传">
              <el-button type="primary" plain @click="activeTab = 'resumes'">去简历版本管理</el-button>
            </el-empty>
          </div>
        </div>

        <div class="workbench-right">
          <el-tabs v-model="activeTab" class="workbench-tabs" @tab-change="refreshPanel">
            <el-tab-pane label="技能核对" name="skills" lazy>
              <SkillReviewPanel
                ref="skillsPanel"
                :key="`s-${candidate.id}`"
                :candidate="candidate"
                :can-mutate="canMutate"
                :initial-resume-id="activeResumeId"
                :resume-id="activeResumeId"
                @access-lost="load"
                @select-resume="onSkillsSelectResume"
                @highlight-evidence="onSkillHighlight"
              />
            </el-tab-pane>
            <el-tab-pane label="AI 人岗匹配" name="matches" lazy>
              <MatchPanel
                ref="matchesPanel"
                :key="`m-${candidate.id}`"
                :candidate="candidate"
                :can-generate="canGenerateMatch"
                @access-lost="load"
              />
            </el-tab-pane>
            <el-tab-pane label="沟通记录" name="communications" lazy>
              <CommunicationPanel
                ref="communicationsPanel"
                :key="`c-${candidate.id}`"
                :candidate="candidate"
                @access-lost="load"
              />
            </el-tab-pane>
            <el-tab-pane label="简历版本管理" name="resumes" lazy>
              <ResumeVersionsPanel
                ref="resumesPanel"
                :key="`r-${candidate.id}`"
                :candidate="candidate"
                :can-mutate="canMutate"
                @access-lost="load"
                @open-skills="showSkills"
              />
            </el-tab-pane>
          </el-tabs>
        </div>
      </section>
    </template>

    <!-- 编辑资料弹窗 -->
    <el-dialog v-model="editVisible" title="编辑候选人资料" width="min(620px, calc(100vw - 32px))">
      <el-form :model="editForm" label-width="110px">
        <el-form-item label="姓名" required>
          <el-input v-model="editForm.name" />
        </el-form-item>
        <el-form-item label="性别"><el-input v-model="editForm.gender" /></el-form-item>
        <el-form-item label="手机号"><el-input v-model="editForm.phone" /></el-form-item>
        <el-form-item label="邮箱"><el-input v-model="editForm.email" /></el-form-item>
        <el-form-item label="当前公司"><el-input v-model="editForm.current_company" /></el-form-item>
        <el-form-item label="当前职位"><el-input v-model="editForm.current_position" /></el-form-item>
        <el-form-item label="工作年限">
          <el-input-number v-model="editForm.years_of_experience" :min="0" />
        </el-form-item>
        <el-form-item label="最高学历"><el-input v-model="editForm.education" /></el-form-item>
        <el-form-item label="期望薪资"><el-input v-model="editForm.expected_salary" /></el-form-item>
        <el-form-item label="期望工作地"><el-input v-model="editForm.expected_location" /></el-form-item>
        <el-form-item label="来源">
          <el-select v-model="editForm.source" style="width: 100%">
            <el-option label="手动录入" value="manual" />
            <el-option label="自助投递" value="self_apply" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveEdit">保存</el-button>
      </template>
    </el-dialog>

    <!-- 转派弹窗 -->
    <el-dialog v-model="transferVisible" title="转派负责人" width="min(440px, calc(100vw - 32px))">
      <el-form label-width="110px">
        <el-form-item label="新负责人" required>
          <el-select v-model="transferUserId" placeholder="选择同机构的猎头" style="width: 100%">
            <el-option
              v-for="m in transferableMembers"
              :key="m.id"
              :label="m.real_name || m.username"
              :value="m.user_id"
            >
              <span :title="m.username">{{ m.real_name || m.username }}</span>
            </el-option>
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="transferVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveTransfer">确认转派</el-button>
      </template>
    </el-dialog>

    <!-- 发起推荐弹窗（仅猎头） -->
    <el-dialog
      v-model="recommendVisible"
      title="推荐到岗位"
      width="min(520px, calc(100vw - 32px))"
      @closed="recommendAssignmentId = null"
    >
      <div v-loading="recommendOptionsLoading" class="recommend-body">
        <el-form v-if="recommendAssignments.length" label-width="96px">
          <el-form-item label="合作岗位" required>
            <el-select
              v-model="recommendAssignmentId"
              filterable
              placeholder="选择要推荐的合作岗位"
              style="width: 100%"
              :disabled="recommending"
            >
              <el-option
                v-for="a in recommendAssignments"
                :key="a.id"
                :label="assignmentLabel(a)"
                :value="a.id"
              />
            </el-select>
          </el-form-item>
        </el-form>
        <el-empty
          v-else-if="!recommendOptionsLoading"
          description="暂无可推荐岗位"
          :image-size="72"
        />
        <p v-if="recommendAssignments.length" class="recommend-tip">
          仅展示正在合作且授权有效的岗位；同一候选人与同一岗位已在流程中时会提示。
        </p>
      </div>
      <template #footer>
        <el-button :disabled="recommending" @click="recommendVisible = false">取消</el-button>
        <el-button
          type="primary"
          :loading="recommending"
          :disabled="recommendOptionsLoading || recommendAssignments.length === 0"
          @click="submitRecommend"
        >
          确认发起
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onBeforeUnmount, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useUserStore } from '@/stores/user'
import { getCandidate, updateCandidate, transferCandidate } from '@/api/candidate'
import { getAgencyContext, listMembers } from '@/api/agency'
import { allResumeVersions } from '@/api/resume'
import { createRecommendation } from '@/api/recommendation'
import { listAssignments } from '@/api/assignment'
import ResumeVersionsPanel from './ResumeVersionsPanel.vue'
import ResumeEvidenceReader from './ResumeEvidenceReader.vue'
import SkillReviewPanel from './SkillReviewPanel.vue'
import MatchPanel from './MatchPanel.vue'
import CommunicationPanel from './CommunicationPanel.vue'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const isAdmin = computed(() => userStore.role === 'admin')

const loading = ref(false)
const loadError = ref('')
const candidate = ref(null)
const context = ref({ agency: null, membership: null, invitations: [] })
const activeTab = ref('skills')
const resumesPanel = ref(null)
const skillsPanel = ref(null)
const matchesPanel = ref(null)
const communicationsPanel = ref(null)
let loadSequence = 0

// 左右分屏联动状态：版本列表 / 当前版本 / 技能证据高亮
const resumes = ref([])
const activeResumeId = ref(null)
const highlightEvidence = ref('')

const editVisible = ref(false)
const transferVisible = ref(false)
const saving = ref(false)
const members = ref([])
const transferUserId = ref(null)

// 发起推荐（仅猎头）
const recommendVisible = ref(false)
const recommendOptionsLoading = ref(false)
const recommendAssignments = ref([])
const recommendAssignmentId = ref(null)
const recommending = ref(false)
let recommendOptionSequence = 0

const ownershipText = computed(() => {
  if (candidate.value?.provider_kind === 'agency') return '机构候选人'
  if (candidate.value?.provider_kind === 'individual') return '个人档案'
  return '归属待确认'
})
const ownershipPill = computed(() => {
  if (candidate.value?.provider_kind === 'agency') return 'status-pill--warning'
  if (candidate.value?.provider_kind === 'individual') return 'status-pill--success'
  return 'status-pill--info'
})
const sourceText = computed(() =>
  ({ manual: '手动录入', self_apply: '自助投递' }[candidate.value?.source] ||
    candidate.value?.source ||
    '-'),
)

// 头像按候选人 id 稳定取色
const CHIP_VARIANTS = [
  'avatar-chip--blue',
  'avatar-chip--violet',
  'avatar-chip--teal',
  'avatar-chip--amber',
  'avatar-chip--rose',
  'avatar-chip--cyan',
]
const avatarVariant = computed(
  () => CHIP_VARIANTS[(candidate.value?.id || 0) % CHIP_VARIANTS.length],
)
const nameInitial = computed(() => {
  const t = String(candidate.value?.name || '').trim()
  return t ? t.slice(0, 1) : '·'
})
const profileMetaParts = computed(() => {
  const c = candidate.value
  if (!c) return []
  const parts = []
  if (c.current_company) parts.push(c.current_company)
  if (c.current_position) parts.push(c.current_position)
  if (c.years_of_experience != null) parts.push(`${c.years_of_experience} 年经验`)
  if (c.education) parts.push(c.education)
  return parts
})
const hasProfileMeta = computed(() => profileMetaParts.value.length > 0)
const profileMeta = computed(() =>
  profileMetaParts.value.length ? profileMetaParts.value.join(' · ') : '资料待完善',
)
const metaChips = computed(() => {
  const c = candidate.value
  if (!c) return []
  const list = []
  const push = (label, value) => {
    if (value == null) return
    const text = String(value).trim()
    if (!text || text === '-' || text === '—') return
    list.push({ label, value: text })
  }
  push('手机号', c.phone)
  push('邮箱', c.email)
  push('期望薪资', c.expected_salary)
  push('期望地点', c.expected_location)
  push('负责人', c.owner_name || c.owner_username)
  push('来源', sourceText.value)
  return list
})
function handleMoreCommand(cmd) {
  if (cmd === 'transfer') openTransfer()
}

// 当前用户是否该候选人负责人
const isOwner = computed(
  () => candidate.value?.owner_user_id != null &&
    candidate.value.owner_user_id === userStore.user?.id,
)
// 当前用户是否该候选人所属机构的主管
const isAgencyManager = computed(
  () =>
    candidate.value?.agency_id != null &&
    context.value.agency?.status === 'active' &&
    context.value.membership?.status === 'active' &&
    context.value.membership?.role === 'manager' &&
    context.value.membership?.agency_id === candidate.value.agency_id,
)
const canEdit = computed(() => isAdmin.value || isOwner.value || isAgencyManager.value)
// 简历/技能等私密材料的操作权限：负责人、机构主管或管理员
const canMutate = computed(() => isAdmin.value || isOwner.value || isAgencyManager.value)
// 生成匹配仅猎头具备（管理员仅查看，不代猎头生成）
const canGenerateMatch = computed(() => canMutate.value && userStore.isHeadhunter)
// 发起推荐仅猎头可见
const canRecommend = computed(() => userStore.isHeadhunter)
// 转派仅面向机构候选人，且由该机构主管或管理员执行
const canTransfer = computed(
  () => candidate.value?.agency_id != null && (isAdmin.value || isAgencyManager.value),
)
// 可转派的同机构有效成员
const transferableMembers = computed(() =>
  members.value.filter((m) => m.status === 'active' && m.enabled === true),
)

const editForm = reactive({})

function formatTime(t) {
  if (!t) return '—'
  return String(t).replace('T', ' ').slice(0, 16)
}

async function load() {
  const sequence = ++loadSequence
  loading.value = true
  loadError.value = ''
  candidate.value = null
  members.value = []
  resumes.value = []
  activeResumeId.value = null
  highlightEvidence.value = ''
  context.value = { agency: null, membership: null, invitations: [] }
  editVisible.value = false
  transferVisible.value = false
  recommendVisible.value = false
  recommendAssignments.value = []
  recommendAssignmentId.value = null
  try {
    const id = Number(route.params.id)
    const data = await getCandidate(id)
    const ctx = await getAgencyContext().catch(() => ({ agency: null, membership: null, invitations: [] }))
    if (sequence !== loadSequence) return
    candidate.value = data
    context.value = ctx
    // 版本列表供左侧原文阅读器使用；失败静默清空
    try {
      const versions = await allResumeVersions(data.id)
      if (sequence !== loadSequence) return
      resumes.value = versions
    } catch {
      if (sequence !== loadSequence) return
      resumes.value = []
    }
    const primary = resumes.value.find((r) => r.is_primary) || resumes.value[0]
    activeResumeId.value = primary ? primary.id : null
    if (canTransfer.value) {
      await loadMembers()
    }
  } catch (e) {
    if (sequence !== loadSequence) return
    candidate.value = null
    loadError.value = e
    ElMessage.error(e)
  } finally {
    if (sequence === loadSequence) loading.value = false
  }
}

async function loadMembers() {
  const sequence = loadSequence
  try {
    const data = await listMembers(candidate.value.agency_id)
    if (sequence === loadSequence) members.value = data
  } catch (e) {
    ElMessage.error(e)
  }
}

// 版本面板可能上传/设主后列表有变，切回该 Tab 时同步左侧阅读器
async function syncVersions() {
  if (!candidate.value) return
  const sequence = loadSequence
  try {
    const versions = await allResumeVersions(candidate.value.id)
    if (sequence !== loadSequence) return
    resumes.value = versions
    if (!versions.some((r) => r.id === activeResumeId.value)) {
      const primary = versions.find((r) => r.is_primary) || versions[0]
      activeResumeId.value = primary ? primary.id : null
    }
  } catch {
    // 静默降级：保留现有列表
  }
}

function goBack() {
  router.push({ name: 'Candidates' })
}

function showSkills(resumeId) {
  activeResumeId.value = resumeId
  activeTab.value = 'skills'
}

// 技能面板切换版本 / 悬停证据的联动回写
function onSkillsSelectResume(resumeId) {
  activeResumeId.value = resumeId
}

function onSkillHighlight(evidence) {
  highlightEvidence.value = evidence || ''
}

async function refreshPanel(name) {
  await nextTick()
  const panel = { resumes: resumesPanel, skills: skillsPanel, matches: matchesPanel, communications: communicationsPanel }[name]
  await panel?.value?.refresh()
  if (name === 'resumes') await syncVersions()
}

function openEdit() {
  Object.assign(editForm, {
    name: candidate.value.name,
    gender: candidate.value.gender ?? '',
    phone: candidate.value.phone ?? '',
    email: candidate.value.email ?? '',
    current_company: candidate.value.current_company ?? '',
    current_position: candidate.value.current_position ?? '',
    years_of_experience: candidate.value.years_of_experience,
    education: candidate.value.education ?? '',
    expected_salary: candidate.value.expected_salary ?? '',
    expected_location: candidate.value.expected_location ?? '',
    source: candidate.value.source || 'manual',
  })
  editVisible.value = true
}

async function saveEdit() {
  if (!editForm.name) {
    ElMessage.warning('请填写姓名')
    return
  }
  saving.value = true
  try {
    await updateCandidate(candidate.value.id, editForm)
    ElMessage.success('已更新')
    editVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e)
  } finally {
    saving.value = false
  }
}

function openTransfer() {
  transferUserId.value = null
  transferVisible.value = true
}

async function saveTransfer() {
  if (!transferUserId.value) {
    ElMessage.warning('请选择新负责人')
    return
  }
  saving.value = true
  try {
    await transferCandidate(candidate.value.id, transferUserId.value)
    ElMessage.success('已转派')
    transferVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e)
  } finally {
    saving.value = false
  }
}

function assignmentLabel(a) {
  const job = a?.job_title || a?.job_snapshot?.title || '未命名岗位'
  const company = a?.client_company_name || '企业信息暂缺'
  return `${job} · ${company}`
}

async function loadRecommendAssignments() {
  const seq = ++recommendOptionSequence
  recommendOptionsLoading.value = true
  recommendAssignments.value = []
  try {
    const assignments = await listAssignments()
    if (seq !== recommendOptionSequence) return
    const candidateProviderId = candidate.value?.provider_id
    recommendAssignments.value = (assignments || []).filter((a) => {
      if (!a || a.status !== 'active' || !a.has_current_authorization) return false
      // 双方都有服务主体时需一致，避免选择无关主体的合作岗位
      if (
        candidateProviderId != null &&
        a.provider_id != null &&
        a.provider_id !== candidateProviderId
      ) {
        return false
      }
      return true
    })
  } catch (e) {
    if (seq !== recommendOptionSequence) return
    recommendAssignments.value = []
    ElMessage.error(typeof e === 'string' ? e : e?.message || '加载合作岗位失败，请稍后重试')
  } finally {
    if (seq === recommendOptionSequence) recommendOptionsLoading.value = false
  }
}

function openRecommend() {
  if (!canRecommend.value) return
  recommendAssignmentId.value = null
  recommendVisible.value = true
  loadRecommendAssignments()
}

async function submitRecommend() {
  if (recommending.value || !canRecommend.value) return
  if (!recommendAssignmentId.value) {
    ElMessage.warning('请选择一个合作岗位')
    return
  }
  if (!candidate.value?.id) return
  recommending.value = true
  try {
    const created = await createRecommendation({
      assignment_id: recommendAssignmentId.value,
      candidate_id: candidate.value.id,
    })
    if (!created?.id) {
      ElMessage.error('推荐到岗位未返回有效结果，请前往推荐列表查看')
      recommendVisible.value = false
      return
    }
    ElMessage.success('已推荐到岗位，请继续完善推荐信息')
    recommendVisible.value = false
    await router.push({ name: 'RecommendationDetail', params: { id: created.id } })
  } catch (e) {
    const status = e?.status
    const message = typeof e === 'string' ? e : e?.message || ''
    if (status === 409) {
      ElMessage.warning(message || '该候选人与该岗位已有进行中的推荐，请前往推荐列表查看')
    } else if (status === 403) {
      ElMessage.error(message || '当前账号无权向该岗位推荐候选人')
    } else {
      ElMessage.error(message || '推荐到岗位失败，请稍后重试')
    }
  } finally {
    recommending.value = false
  }
}

// Tab 白名单：支持外部（如召回结果「去 AI 精排」）通过 ?tab= 直达指定面板
const TAB_WHITELIST = ['skills', 'matches', 'resumes', 'communications']
watch(
  () => [route.params.id, userStore.user?.id, userStore.role],
  () => {
    // 切换候选人时重置子面板状态，避免旧数据残留；query.tab 合法时直达该 Tab
    activeTab.value = TAB_WHITELIST.includes(route.query.tab) ? route.query.tab : 'skills'
    highlightEvidence.value = ''
    load()
  },
  { immediate: true },
)
// 同一详情页内仅 query.tab 变化时（如从外部跳回简历版本 Tab）也能自动切换
watch(
  () => route.query.tab,
  (tab) => {
    if (typeof tab === 'string' && TAB_WHITELIST.includes(tab) && activeTab.value !== tab) {
      activeTab.value = tab
      refreshPanel(tab)
    }
  },
  { immediate: true },
)
onBeforeUnmount(() => {
  ++loadSequence
  ++recommendOptionSequence
})
</script>

<style scoped>
.back-row {
  display: flex;
  margin-bottom: -12px;
}

/* 候选人概览头卡 */
.profile-card {
  background: var(--app-surface);
  border: 1px solid #e6e9f0;
  border-radius: 14px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
  padding: 20px 24px;
  min-width: 0;
}

.profile-top {
  display: flex;
  align-items: flex-start;
  gap: 18px;
}

.profile-avatar {
  width: 52px;
  height: 52px;
  font-size: 20px;
  flex-shrink: 0;
}

.profile-id {
  flex: 1;
  min-width: 0;
}

.profile-title {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.profile-name {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  letter-spacing: 0.2px;
  color: var(--app-text-title);
  overflow-wrap: anywhere;
}

.profile-meta {
  margin: 6px 0 0;
  color: var(--app-muted);
  font-size: 13px;
}

.profile-meta.is-empty {
  color: var(--app-text-faint);
}

.profile-chips {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}

.profile-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 100%;
  padding: 3px 10px;
  border: 1px solid #e6e9f0;
  border-radius: 999px;
  background: #f1f5f9;
  color: #475569;
  font-size: 12px;
  line-height: 1.6;
}

.profile-chip__label {
  color: var(--app-text-faint);
  flex-shrink: 0;
}

.profile-chip__value {
  overflow-wrap: anywhere;
}

.profile-actions {
  display: flex;
  flex-direction: row;
  align-items: center;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
  flex-shrink: 0;
}

.profile-actions :deep(.el-button + .el-button) {
  margin-left: 0;
}

.btn-icon {
  margin-right: 4px;
}

.recommend-body {
  min-height: 72px;
}

.recommend-tip {
  margin: 4px 0 0;
  color: var(--app-muted);
  font-size: 12px;
  line-height: 1.6;
}

.more-toggle {
  padding: 2px 0;
}

.more-arrow {
  margin-left: 2px;
  transition: transform 0.2s ease;
}

.more-arrow.is-open {
  transform: rotate(180deg);
}

.profile-more {
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px dashed #e6e9f0;
}

.more-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px 28px;
}

.more-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.more-label {
  font-size: 12px;
  color: var(--app-text-faint);
}

.more-value {
  font-size: 13px;
  color: var(--app-text-body);
  overflow-wrap: anywhere;
}

/* 左右分屏工作台 */
.workbench {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 20px;
  align-items: start;
}

.workbench-left {
  min-width: 0;
}

.workbench-right {
  min-width: 0;
}

.reader-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 320px;
  background: var(--app-surface);
  border: 1px solid #e6e9f0;
  border-radius: 14px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}

@media (min-width: 1100px) {
  .workbench {
    grid-template-columns: 48fr 52fr;
    gap: 20px;
  }

  .workbench-left {
    position: sticky;
    top: 84px;
  }
}

@media (max-width: 800px) {
  .profile-card {
    padding: 16px;
  }

  .profile-top {
    flex-direction: column;
    gap: 14px;
  }

  .profile-actions {
    flex-direction: row;
    align-items: center;
    flex-wrap: wrap;
  }
}
</style>
