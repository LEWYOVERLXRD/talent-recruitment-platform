<template>
  <div class="app-page">
    <!-- 求职者 C 端：投递进度卡片流 -->
    <template v-if="isJobseeker">
      <div class="page-head">
        <div>
          <h1>我的投递</h1>
          <p class="page-sub">透明追踪每一次投递进展</p>
        </div>
      </div>

      <div class="funnel-tabs js-funnel">
        <button
          v-for="tab in SEEKER_TABS"
          :key="tab.value"
          type="button"
          class="funnel-tabs__item"
          :class="{ 'is-active': seekerTab === tab.value }"
          @click="seekerTab = tab.value"
        >
          {{ tab.label }}
          <span class="funnel-tabs__count">{{ seekerTabCounts[tab.value] ?? 0 }}</span>
        </button>
      </div>

      <div v-loading="loading" class="js-app-list">
        <article
          v-for="row in seekerRows"
          :id="`js-app-${row.id}`"
          :key="row.id"
          class="js-app-card"
        >
          <div class="js-app-card__left">
            <button
              type="button"
              class="js-job-link"
              :class="{ 'is-disabled': !jobAvailable(row) }"
              :disabled="!jobAvailable(row)"
              @click="goJob(row)"
            >
              {{ jobTitleOf(row) }}
            </button>
            <div class="js-app-card__meta">
              <template v-if="row.record_kind === 'duplicate'">
                <span>本次为重复投递记录</span>
              </template>
              <template v-else>
                <span v-if="row.client_company_name" class="js-job-org">{{ row.client_company_name }}</span>
                <span>投递简历：{{ row?.resume_name || '已提交简历' }}</span>
              </template>
              <span class="js-app-card__time">{{ fmtShortDate(row.submitted_at) }}</span>
            </div>
          </div>

          <div class="js-app-card__mid">
            <span class="status-pill" :class="seekerPill(row)">{{ seekerStatusText(row) }}</span>
            <div v-if="row.record_kind !== 'duplicate'" class="js-flow">
              <template v-for="(label, index) in FLOW_STEPS" :key="label">
                <div class="js-flow__node" :class="{ 'is-done': index < flowStep(row) }">
                  <span class="js-flow__dot"></span>
                  <span class="js-flow__label">{{ label }}</span>
                </div>
                <span
                  v-if="index < FLOW_STEPS.length - 1"
                  class="js-flow__link"
                  :class="{ 'is-done': index + 1 < flowStep(row) }"
                ></span>
              </template>
              <template v-if="isTerminal(row)">
                <span
                  class="js-flow__link"
                  :class="row.status === 'withdrawn' ? 'is-done-gray' : 'is-done-red'"
                ></span>
                <div
                  class="js-flow__node js-flow__node--terminal"
                  :class="row.status === 'withdrawn' ? 'is-terminal-gray' : 'is-terminal-red'"
                >
                  <span class="js-flow__dot"></span>
                  <span class="js-flow__label">{{ terminalLabel(row) }}</span>
                </div>
              </template>
            </div>
            <p v-if="seekerNote(row)" class="js-flow__note">{{ seekerNote(row) }}</p>
          </div>

          <div class="js-app-card__actions">
            <el-button v-if="jobAvailable(row)" size="small" plain type="primary" @click="goJob(row)">查看岗位</el-button>
            <el-button
              v-if="row.record_kind === 'duplicate' && primaryApplication(row)"
              size="small"
              plain
              type="primary"
              @click="focusPrimary(row)"
            >查看首次投递</el-button>
            <el-button v-if="canWithdraw(row)" size="small" plain type="danger" @click="withdrawApplication(row)">撤回投递</el-button>
          </div>
        </article>

        <el-empty v-if="!loading && !rows.length" :description="seekerEmptyText" :image-size="88">
          <div class="js-empty-actions">
            <el-button type="primary" plain @click="goJobSquare">去职位广场看看机会</el-button>
            <el-button plain @click="goResume">完善简历</el-button>
          </div>
        </el-empty>
        <el-empty
          v-else-if="!loading && !seekerRows.length"
          :description="seekerEmptyText"
          :image-size="88"
        >
          <div class="js-empty-actions">
            <el-button type="primary" plain @click="seekerTab = 'all'">查看全部状态</el-button>
            <el-button plain @click="goJobSquare">去职位广场看看</el-button>
            <el-button plain @click="goResume">完善简历</el-button>
          </div>
        </el-empty>
      </div>
    </template>

    <!-- 猎头/管理员 B 端：审核表格与弹窗 -->
    <template v-else>
      <div class="page-head">
        <div>
          <h1>投递记录</h1>
          <p class="page-sub">
            {{ isHunter ? '初筛收到的求职者投递：直接选择「推荐给企业」或「不合适」。' : '查看全平台投递记录。' }}
          </p>
        </div>
        <el-button plain :loading="loading" @click="load">
          <el-icon class="btn-icon"><Refresh /></el-icon>刷新
        </el-button>
      </div>

      <el-card shadow="never" v-loading="loading">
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
          <div class="toolbar-search-wrap">
            <el-input
              v-model="keyword"
              placeholder="按岗位/候选人/简历检索"
              clearable
              class="toolbar-search"
            >
              <template #prefix><el-icon><Search /></el-icon></template>
            </el-input>
            <span v-if="hasFilter" class="filter-hint">筛选出 {{ filteredRows.length }} 条</span>
          </div>
        </div>

        <div class="table-scroll">
          <el-table :data="filteredRows" class="admin-table">
            <el-table-column label="岗位" min-width="200">
              <template #default="{ row, $index }">
                <div class="entity">
                  <span class="avatar-chip" :class="chipVariant($index)">{{ initial(jobTitleOf(row)) }}</span>
                  <div class="entity-text">
                    <span class="entity-name">{{ jobTitleOf(row) }}</span>
                    <span
                      v-if="row.record_kind !== 'duplicate' && row.client_company_name"
                      class="entity-sub"
                    >{{ row.client_company_name }}</span>
                  </div>
                </div>
              </template>
            </el-table-column>
            <el-table-column v-if="isInternal" label="候选人" min-width="130">
              <template #default="{ row, $index }">
                <div class="entity">
                  <span class="avatar-chip" :class="chipVariant($index)">{{ initial(candidateNameOf(row)) }}</span>
                  <span class="entity-name">{{ candidateNameOf(row) }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="简历" min-width="150">
              <template #default="{ row }">
                <span class="col-muted col-ellipsis">{{ row?.record_kind === 'duplicate' ? '' : (row?.resume_name || '已提交简历') }}</span>
              </template>
            </el-table-column>
            <el-table-column label="状态" min-width="120">
              <template #default="{ row }">
                <div class="status-cell">
                  <span class="status-pill" :class="unifiedStatus(row).pill">{{ unifiedStatus(row).text }}</span>
                  <div v-if="statusNotes(row).length" class="cell-notes status-cell__notes">
                    <div v-for="(line, idx) in statusNotes(row)" :key="idx" class="cell-note-line">{{ line }}</div>
                  </div>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="投递时间" min-width="145">
              <template #default="{ row }">
                <span class="col-muted">{{ fmt(row.submitted_at) }}</span>
              </template>
            </el-table-column>
            <el-table-column v-if="isInternal" label="操作" width="230">
              <template #default="{ row }">
                <div class="row-actions">
                  <template v-if="row.record_kind === 'duplicate'">
                    <span class="muted">—</span>
                  </template>
                  <template v-else>
                    <el-button link type="primary" @click="openQuickResume(row)">看简历</el-button>
                    <el-button
                      v-if="canRecommend(row)"
                      link
                      type="success"
                      @click="recommend(row)"
                    >推荐给企业</el-button>
                    <el-button
                      v-if="canMarkNotRecommended(row)"
                      link
                      type="danger"
                      @click="openReview(row)"
                    >不合适</el-button>
                    <el-dropdown trigger="click" @command="(command) => onRowCommand(command, row)">
                      <el-button link type="primary" class="more-btn">更多<span class="more-caret">▾</span></el-button>
                      <template #dropdown>
                        <el-dropdown-menu>
                          <el-dropdown-item command="download">下载简历</el-dropdown-item>
                          <el-dropdown-item v-if="isHunter && profileId(row)" command="profile">候选人档案</el-dropdown-item>
                        </el-dropdown-menu>
                      </template>
                    </el-dropdown>
                  </template>
                </div>
              </template>
            </el-table-column>
          </el-table>
        </div>
        <el-empty v-if="!loading && !filteredRows.length" :description="emptyDescription" />
      </el-card>

      <el-dialog v-model="dialogVisible" title="更新投递进度" width="min(520px, 94vw)" @closed="resetDialog">
        <el-form :model="form" label-width="100px">
          <el-form-item label="候选人"><span>{{ selected?.candidate_name || '-' }}</span></el-form-item>
          <el-form-item label="目标状态" required>
            <el-select v-model="form.status" style="width: 100%">
              <el-option v-for="item in nextStatuses(selected?.status)" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>
          </el-form-item>
          <el-form-item v-if="form.status === 'rejected'" label="拒收类别">
            <el-input v-model="form.rejection_reason_category" maxlength="50" placeholder="如：经验不匹配" />
          </el-form-item>
          <el-form-item v-if="form.status === 'rejected'" label="拒收原因" required>
            <el-input v-model="form.rejection_reason_note" type="textarea" :rows="3" maxlength="2000" show-word-limit placeholder="请填写具体原因" />
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="dialogVisible = false">取消</el-button>
          <el-button type="primary" :loading="saving" @click="saveUpdate">保存</el-button>
        </template>
      </el-dialog>

      <el-dialog v-model="reviewDialogVisible" title="标记为不合适" width="min(520px, 94vw)">
        <el-form :model="reviewForm" label-width="90px">
          <el-form-item label="候选人"><span>{{ reviewSelected?.candidate_name || '-' }}</span></el-form-item>
          <el-form-item label="内部原因" required>
            <el-input v-model="reviewForm.review_note" type="textarea" :rows="4" maxlength="2000" show-word-limit placeholder="仅招聘方内部可见，不会展示给求职者" />
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="reviewDialogVisible = false">取消</el-button>
          <el-button type="danger" :loading="reviewSaving" @click="saveReview">确认不合适</el-button>
        </template>
      </el-dialog>

      <QuickResumeDrawer
        v-model="quickVisible"
        :title="quickTitle"
        :subtitle="quickSubtitle"
        :resume-id="quickRow?.resume_id ?? null"
        :candidate-id="quickRow?.candidate_id ?? null"
        :application-id="quickRow?.id ?? null"
        :file-name="quickRow?.resume_name || ''"
        :actions="quickFooterVisible"
        @download="handleQuickDownload"
      >
        <template #footer>
          <div v-if="quickFooterVisible" class="quick-footer">
            <el-button
              v-if="canRecommend(quickRow)"
              type="success"
              plain
              @click="quickRecommend"
            >推荐给企业</el-button>
            <el-button
              v-if="canMarkNotRecommended(quickRow)"
              type="danger"
              plain
              @click="quickMarkNotRecommended"
            >不合适</el-button>
            <el-button
              v-if="isHunter && profileId(quickRow)"
              plain
              type="primary"
              @click="goCandidateProfile(quickRow)"
            >查看完整档案</el-button>
          </div>
        </template>
      </QuickResumeDrawer>
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useUserStore } from '@/stores/user'
import QuickResumeDrawer from '@/components/QuickResumeDrawer.vue'
import {
  listApplications,
  listMyApplications,
  updateApplicationStatus,
  withdrawMyApplication,
  downloadApplicationResume,
  reviewApplication,
  createRecommendationFromApplication,
  revertApplicationStatus,
} from '@/api/application'
import { listAssignments } from '@/api/assignment'

const userStore = useUserStore()
const router = useRouter()
const isHunter = computed(() => userStore.role === 'headhunter')
const isInternal = computed(() => isHunter.value || userStore.role === 'admin')
const isJobseeker = computed(() => userStore.role === 'jobseeker')
const rows = ref([])
const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const selected = ref(null)
const form = reactive({ status: '', rejection_reason_category: '', rejection_reason_note: '' })
const reviewDialogVisible = ref(false)
const reviewSaving = ref(false)
const reviewSelected = ref(null)
const reviewForm = reactive({ review_note: '' })
const assignments = ref([])
const quickVisible = ref(false)
const quickRow = ref(null)

const STATUS_LABELS = {
  submitted: '已投递', screening: '筛选中', interview: '面试中', offer: '已发 Offer', rejected: '未通过', withdrawn: '已撤回',
}
const NEXT = {
  submitted: [{ value: 'screening', label: '进入筛选' }, { value: 'rejected', label: '拒收' }],
  screening: [{ value: 'interview', label: '进入面试' }, { value: 'rejected', label: '拒收' }],
  interview: [{ value: 'offer', label: '发出 Offer' }, { value: 'rejected', label: '拒收' }],
}
const REVERT_TARGET_LABELS = {
  screening: '待筛选',
  interview: '筛选中',
  offer: '面试中',
  rejected: '筛选中',
}
const REVERTABLE_STATUSES = ['screening', 'interview', 'offer', 'rejected']

function statusText(status) {
  if (!status) return '未知状态'
  return STATUS_LABELS[status] || '处理中'
}
function nextStatuses(status) { return NEXT[status] || [] }

// B 端极简单一状态：只做初筛 2 选 1，不与推荐状态来回踢
function unifiedStatus(row) {
  if (!row) return { text: '待处理', pill: 'status-pill--slate' }
  if (row.record_kind === 'duplicate') return { text: '重复投递', pill: 'status-pill--neutral' }
  if (row.status === 'withdrawn') return { text: '已撤回', pill: 'status-pill--neutral' }
  if (['recommended', 'recommendation_draft'].includes(row.review_status)) return { text: '已推荐', pill: 'status-pill--purple' }
  if (row.review_status === 'not_recommended' || row.status === 'rejected') return { text: '不合适', pill: 'status-pill--danger' }
  return { text: '待处理', pill: 'status-pill--info' }
}

// B 端状态徽标下方小字说明：合并审核备注、拒收原因与内部提示；无值不显示占位
function statusNotes(row) {
  if (!row) return []
  const lines = []
  if (row.record_kind !== 'duplicate') {
    if (row.review_note) lines.push(`审核备注：${row.review_note}`)
    if (row.status === 'rejected') {
      if (row.rejection_reason_category) lines.push(`拒收类别：${row.rejection_reason_category}`)
      if (row.rejection_reason_note) lines.push(`拒收原因：${row.rejection_reason_note}`)
    }
  }
  const note = internalNote(row)
  if (note) lines.push(note)
  return lines
}

function hasStatusUpdate(row) {
  const updated = updatedAtOf(row)
  if (!updated) return false
  return fmt(updated) !== fmt(row?.submitted_at)
}

// 统一日期格式化：优先按 Date 解析为本地时间，避免直接截断字符串带来的时区/格式问题
function pad2(value) { return String(value).padStart(2, '0') }
function fmt(value) {
  if (value === null || value === undefined || value === '') return '-'
  const date = value instanceof Date ? value : new Date(value)
  if (Number.isNaN(date.getTime())) {
    return String(value).replace('T', ' ').slice(0, 19)
  }
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())} ${pad2(date.getHours())}:${pad2(date.getMinutes())}:${pad2(date.getSeconds())}`
}

// 岗位标题兜底：后端可能返回“岗位 #id”或空值，统一转为可读提示并禁用跳转
const JOB_FALLBACK_RE = /^岗位\s*#\s*\d+$/
const CLOSED_JOB_STATUS = ['closed', 'offline', 'archived', 'paused']
function rawJobTitle(row) {
  return String(row?.job_title || '').trim()
}
function hasJobTitle(row) {
  const title = rawJobTitle(row)
  return !!title && !JOB_FALLBACK_RE.test(title)
}
function jobTitleOf(row) {
  if (row?.record_kind === 'duplicate' && !hasJobTitle(row)) return '岗位信息暂不可用'
  return hasJobTitle(row) ? rawJobTitle(row) : '岗位信息暂不可用'
}
function jobAvailable(row) {
  if (!row || row.job_id == null) return false
  if (!hasJobTitle(row)) return false
  const jobStatus = row?.job_status
  if (jobStatus != null && CLOSED_JOB_STATUS.includes(String(jobStatus).toLowerCase())) return false
  return true
}
function fmtShortDate(value) {
  if (!value) return ''
  return String(value).replace('T', ' ').slice(0, 16)
}

function updatedAtOf(row) {
  return row?.status_updated_at || row?.updated_at || null
}

// B 端内部提示：把后端内部文案“该人选已入库”转成自然表述
function internalNote(row) {
  const msg = row?.visibility_message
  if (!msg) return ''
  if (msg === '该人选已入库') return '已有人才库档案'
  return msg
}

const CANDIDATE_FALLBACK_RE = /^候选人\s*#\s*\d+$/
function candidateNameOf(row) {
  const name = String(row?.candidate_name || '').trim()
  if (!name || name === '该人选已入库' || CANDIDATE_FALLBACK_RE.test(name)) {
    return row?.record_kind === 'duplicate' ? '已有人才库档案' : '姓名未提供'
  }
  return name
}

// B 端筛选 Tab 极简为 4 个
const statusTabs = [
  { label: '全部', value: 'all' },
  { label: '待处理', value: 'pending' },
  { label: '已推荐', value: 'recommended' },
  { label: '已结束', value: 'ended' },
]
const activeTab = ref('all')
const keyword = ref('')

function statusBucket(row) {
  if (row.record_kind === 'duplicate' || row.status === 'withdrawn' || row.status === 'rejected' || row.review_status === 'not_recommended') return 'ended'
  if (['recommended', 'recommendation_draft'].includes(row.review_status)) return 'recommended'
  return 'pending'
}

const tabCounts = computed(() => {
  const counts = { all: rows.value.length }
  for (const row of rows.value) {
    const bucket = statusBucket(row)
    counts[bucket] = (counts[bucket] || 0) + 1
  }
  return counts
})

const hasFilter = computed(() => activeTab.value !== 'all' || !!keyword.value.trim())

const filteredRows = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return rows.value.filter((row) => {
    if (activeTab.value !== 'all' && statusBucket(row) !== activeTab.value) return false
    if (!kw) return true
    return [row.job_title, row.client_company_name, row.candidate_name, row.resume_name]
      .filter(Boolean)
      .some((text) => String(text).toLowerCase().includes(kw))
  })
})

const emptyDescription = computed(() => {
  if (hasFilter.value) return '没有符合条件的投递记录'
  if (isHunter.value) return '暂无自己发布岗位收到的投递'
  if (isInternal.value) return '暂无投递记录'
  return '暂无投递记录，去岗位浏览看看吧'
})

const SEEKER_TABS = [
  { label: '全部', value: 'all' },
  { label: '已投递', value: 'submitted' },
  { label: '筛选中', value: 'screening' },
  { label: '面试中', value: 'interview' },
  { label: '已发 Offer', value: 'offer' },
  { label: '已结束', value: 'ended' },
]
const SEEKER_TERMINAL = ['rejected', 'withdrawn']
const SEEKER_WITHDRAWABLE = ['submitted', 'screening']
const SEEKER_PILLS = {
  submitted: 'js-pill--submitted',
  screening: 'js-pill--screening',
  interview: 'js-pill--interview',
  offer: 'js-pill--offer',
  rejected: 'js-pill--rejected',
  withdrawn: 'js-pill--withdrawn',
  duplicate: 'js-pill--duplicate',
}
const FLOW_STEPS = ['已投递', '简历筛选', '面试沟通', '录用结果']
const FLOW_STEP_INDEX = { submitted: 1, screening: 2, interview: 3, offer: 4, rejected: 1, withdrawn: 1 }
const seekerTab = ref('all')

function seekerStatus(row) {
  return row?.record_kind === 'duplicate' ? 'duplicate' : row?.status
}

function seekerBucket(row) {
  const status = seekerStatus(row)
  if (status === 'duplicate' || SEEKER_TERMINAL.includes(status)) return 'ended'
  return status
}

function seekerStatusText(row) {
  if (row?.record_kind === 'duplicate') return '此前已投递'
  return statusText(row?.status)
}

function seekerPill(row) {
  return SEEKER_PILLS[seekerStatus(row)] || 'js-pill--withdrawn'
}

function flowStep(row) {
  return FLOW_STEP_INDEX[seekerStatus(row)] ?? 1
}

function isTerminal(row) {
  return SEEKER_TERMINAL.includes(seekerStatus(row))
}

function terminalLabel(row) {
  return row?.status === 'withdrawn' ? '已撤回' : '未通过'
}

function seekerNote(row) {
  if (!row) return ''
  if (row.record_kind === 'duplicate') {
    return '你此前已投递过该岗位，本次仅保留记录；进度请以该岗位的首次投递为准。'
  }
  // 后端内部文案“该人选已入库”不直接展示给求职者
  if (row.visibility_message && row.visibility_message !== '该人选已入库') return row.visibility_message
  if (row.status_remark) return row.status_remark
  if (row.status === 'rejected') return '本次岗位暂未匹配成功，可继续浏览职位广场其他机会。'
  if (row.status === 'withdrawn') return '你已撤回本次投递，如仍感兴趣可重新投递该岗位。'
  if (row.status === 'interview') return row.next_step_desc || '已进入面试沟通阶段，请留意招聘企业的联系。'
  if (row.status === 'offer') return row.next_step_desc || '已发 Offer，是否入职以企业后续通知为准。'
  return ''
}

function canWithdraw(row) {
  return row?.record_kind !== 'duplicate' && SEEKER_WITHDRAWABLE.includes(row?.status)
}

// 重复投递卡片：定位同一岗位的首次投递记录
function primaryApplication(row) {
  if (!row || row.record_kind !== 'duplicate') return null
  const sameJob = rows.value.filter((item) => item.record_kind !== 'duplicate' && item.job_id === row.job_id)
  return sameJob.find((item) => item.record_kind === 'primary') || sameJob[0] || null
}

async function focusPrimary(row) {
  const target = primaryApplication(row)
  if (!target) {
    ElMessage.info('首次投递记录暂未找到，请切换到“全部”查看')
    return
  }
  seekerTab.value = 'all'
  await nextTick()
  const el = document.getElementById(`js-app-${target.id}`)
  if (el && typeof el.scrollIntoView === 'function') {
    el.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }
}

const seekerTabCounts = computed(() => {
  const counts = { all: rows.value.length }
  for (const row of rows.value) {
    const bucket = seekerBucket(row)
    counts[bucket] = (counts[bucket] || 0) + 1
  }
  return counts
})

const seekerRows = computed(() => {
  if (seekerTab.value === 'all') return rows.value
  return rows.value.filter((row) => seekerBucket(row) === seekerTab.value)
})

const seekerEmptyText = computed(() => {
  if (seekerTab.value === 'all') return '还没有投递记录，去职位广场看看机会'
  const tab = SEEKER_TABS.find((item) => item.value === seekerTab.value)
  return `「${tab?.label || '当前状态'}」下暂无投递记录`
})

function goJob(row) {
  if (!jobAvailable(row)) return
  router.push({ name: 'JobDetail', params: { id: row.job_id } })
}

function goJobSquare() {
  router.push({ name: 'Jobs' })
}

function goResume() {
  router.push({ name: 'JobseekerResume' })
}

async function withdrawApplication(row) {
  const title = hasJobTitle(row) ? rawJobTitle(row) : '该岗位'
  try {
    await ElMessageBox.confirm(`确定撤回「${title}」的投递吗？撤回后不可恢复。`, '撤回投递', {
      type: 'warning',
      confirmButtonText: '确认撤回',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await withdrawMyApplication(row.id)
    ElMessage.success('投递已撤回')
    await load()
  } catch (error) {
    ElMessage.error(error?.message || '撤回投递失败')
  }
}

const CHIP_VARIANTS = ['avatar-chip--blue', 'avatar-chip--violet', 'avatar-chip--teal', 'avatar-chip--amber', 'avatar-chip--rose', 'avatar-chip--cyan']
function chipVariant(index) {
  return CHIP_VARIANTS[index % CHIP_VARIANTS.length]
}
function initial(text) {
  const t = String(text || '').trim()
  return t ? t.slice(0, 1) : '·'
}

function profileId(row) {
  if (!row || row.record_kind === 'duplicate') return null
  return row.working_candidate_id ?? null
}

function openQuickResume(row) {
  if (!row || row.record_kind === 'duplicate') return
  quickRow.value = row
  quickVisible.value = true
}

function handleQuickDownload() {
  if (quickRow.value) downloadResume(quickRow.value)
}

const quickTitle = computed(() => (quickRow.value ? candidateNameOf(quickRow.value) : '简历预览'))
const quickSubtitle = computed(() => {
  const row = quickRow.value
  if (!row) return ''
  return [jobTitleOf(row), row.client_company_name].filter(Boolean).join(' · ')
})

function canRecommend(row) {
  return isHunter.value && !!row && row.record_kind !== 'duplicate' && row.status !== 'withdrawn' && !!row.can_recommend
}

function canUpdateProgress(row) {
  return isHunter.value && !!row && row.record_kind !== 'duplicate' && row.status !== 'withdrawn' && nextStatuses(row.status).length > 0
}

function canMarkNotRecommended(row) {
  return isHunter.value && !!row && row.record_kind !== 'duplicate' && row.status !== 'withdrawn' && row.review_status === 'pending'
}

function canRestorePending(row) {
  return isHunter.value && !!row && row.record_kind !== 'duplicate' && row.status !== 'withdrawn' && row.review_status === 'not_recommended'
}

function canRevert(row) {
  return isHunter.value && !!row && row.record_kind !== 'duplicate' && row.status !== 'withdrawn' && REVERTABLE_STATUSES.includes(row.status)
}

const quickFooterVisible = computed(() =>
  canRecommend(quickRow.value) || canMarkNotRecommended(quickRow.value) || (isHunter.value && !!profileId(quickRow.value)),
)

function goCandidateProfile(row) {
  const id = profileId(row)
  if (!id) return
  quickVisible.value = false
  router.push(`/candidates/${id}`)
}

async function onRowCommand(command, row) {
  if (!row) return
  if (command === 'download') {
    await downloadResume(row)
  } else if (command === 'profile') {
    goCandidateProfile(row)
  } else if (command === 'update') {
    openUpdate(row)
  } else if (command === 'notRecommended') {
    openReview(row)
  } else if (command === 'restorePending') {
    await restorePending(row)
  } else if (command === 'revert') {
    await revertStatus(row)
  }
}

function quickRecommend() {
  const row = quickRow.value
  if (!canRecommend(row)) return
  recommend(row)
}

function quickMarkNotRecommended() {
  const row = quickRow.value
  if (!canMarkNotRecommended(row)) return
  quickVisible.value = false
  openReview(row)
}

async function restorePending(row) {
  if (!canRestorePending(row)) return
  try {
    await ElMessageBox.confirm(
      `确定将「${candidateNameOf(row)}」恢复为待筛选吗？`,
      '恢复待筛选',
      { type: 'warning', confirmButtonText: '确认恢复', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await reviewApplication(row.id, { decision: 'pending' })
    ElMessage.success('已恢复为待筛选')
    await load()
  } catch (error) {
    ElMessage.error(error?.message || '恢复待筛选失败')
  }
}

async function revertStatus(row) {
  if (!canRevert(row)) return
  const targetLabel = REVERT_TARGET_LABELS[row.status] || '上一状态'
  try {
    await ElMessageBox.confirm(
      `确定将「${candidateNameOf(row)}」的投递状态从「${unifiedStatus(row).text}」回退为「${targetLabel}」吗？`,
      '回退上一状态',
      { type: 'warning', confirmButtonText: '确认回退', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await revertApplicationStatus(row.id, {})
    ElMessage.success(`已回退为「${targetLabel}」`)
    await load()
  } catch (error) {
    ElMessage.error(error?.message || '回退投递状态失败')
  }
}

async function downloadResume(row) {
  try {
    await downloadApplicationResume(row.id, row.resume_name || undefined)
  } catch (error) {
    ElMessage.error(error?.message || '简历下载失败')
  }
}

async function load() {
  loading.value = true
  try {
    if (isInternal.value) {
      const result = await Promise.all([listApplications(), isHunter.value ? listAssignments() : Promise.resolve([])])
      rows.value = result[0]
      assignments.value = result[1] || []
    } else {
      rows.value = await listMyApplications()
    }
  } catch (error) {
    ElMessage.error(error?.message || '投递记录加载失败')
  } finally {
    loading.value = false
  }
}

function openReview(row) {
  if (!canMarkNotRecommended(row)) return
  reviewSelected.value = row
  reviewForm.review_note = ''
  reviewDialogVisible.value = true
}

async function saveReview() {
  if (!reviewSelected.value || !reviewForm.review_note.trim()) {
    ElMessage.warning('请填写内部原因')
    return
  }
  reviewSaving.value = true
  try {
    await reviewApplication(reviewSelected.value.id, { decision: 'not_recommended', review_note: reviewForm.review_note })
    ElMessage.success('已标记为暂不推荐')
    reviewDialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error?.message || '审核记录失败')
  } finally {
    reviewSaving.value = false
  }
}

async function recommend(row) {
  if (!canRecommend(row)) return
  const match = assignments.value.find((item) => item.id === row.assignment_id && item.status === 'active' && item.has_current_authorization)
  if (!match) {
    ElMessage.warning('该岗位当前无法发起推荐，请联系管理员确认岗位合作状态')
    return
  }
  try {
    const recommendation = await createRecommendationFromApplication(row.id, { assignment_id: match.id })
    ElMessage.success('已创建推荐，正在打开推荐详情页继续完善')
    quickVisible.value = false
    await load()
    router.push(`/recommendations/${recommendation.id}`)
  } catch (error) {
    ElMessage.error(error?.message || '创建推荐失败')
  }
}

function openUpdate(row) {
  if (!canUpdateProgress(row)) return
  selected.value = row
  Object.assign(form, { status: nextStatuses(row.status)[0]?.value || '', rejection_reason_category: '', rejection_reason_note: '' })
  dialogVisible.value = true
}

function resetDialog() {
  selected.value = null
  Object.assign(form, { status: '', rejection_reason_category: '', rejection_reason_note: '' })
}

async function saveUpdate() {
  if (!selected.value || !form.status) return
  if (form.status === 'rejected' && !form.rejection_reason_note.trim()) {
    ElMessage.warning('拒收时必须填写原因')
    return
  }
  saving.value = true
  try {
    await updateApplicationStatus(selected.value.id, {
      status: form.status,
      rejection_reason_category: form.rejection_reason_category || null,
      rejection_reason_note: form.rejection_reason_note || null,
    })
    ElMessage.success('投递状态已更新')
    dialogVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(error?.message || '投递状态更新失败')
  } finally {
    saving.value = false
  }
}

onMounted(load)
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
.toolbar-search-wrap {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.toolbar-search { width: 240px; }
.filter-hint { font-size: 12px; color: #64748b; white-space: nowrap; }
.table-scroll { width: 100%; overflow-x: auto; -webkit-overflow-scrolling: touch; }
.admin-table { width: 100%; }
.entity { display: flex; align-items: center; gap: 10px; min-width: 0; }
.entity-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.entity-name { font-weight: 600; color: #0f172a; font-size: 13px; line-height: 1.4; overflow-wrap: anywhere; }
.entity-sub { font-size: 12px; color: #94a3b8; line-height: 1.3; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cell-note { margin-top: 4px; font-size: 12px; color: #94a3b8; line-height: 1.4; }
.cell-notes { display: flex; flex-direction: column; gap: 2px; }
.cell-note-line { font-size: 12.5px; color: #64748b; line-height: 1.5; overflow-wrap: anywhere; }
.col-muted { color: #64748b; }
.muted { color: #94a3b8; }
.col-ellipsis {
  display: inline-block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  vertical-align: bottom;
}
.status-pill--slate {
  --dot-color: #64748b;
  background: #eef2f7;
  color: #475569;
  border-color: #dbe3ed;
}
.status-cell {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  min-width: 0;
}
.status-cell__notes { gap: 2px; }
.status-cell__notes .cell-note-line { font-size: 12px; color: #94a3b8; line-height: 1.4; }
.time-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.time-sub { font-size: 12px; color: #94a3b8; line-height: 1.3; white-space: nowrap; }
.row-actions {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  flex-wrap: nowrap;
  white-space: nowrap;
}
.row-actions :deep(.el-dropdown) {
  display: inline-flex;
  align-items: center;
}
.row-actions :deep(.el-button) {
  padding: 0 4px;
  margin-left: 0;
}
.row-actions :deep(.el-button + .el-button) { margin-left: 0; }
.more-btn { padding: 0 4px; }
.more-caret { margin-left: 2px; font-size: 11px; }
.quick-footer {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  flex-wrap: wrap;
  width: 100%;
}

.js-funnel { margin-bottom: 2px; }

.js-app-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 240px;
}

/* 轻盈紧凑投递卡片行 */
.js-app-card {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1.1fr) auto;
  align-items: center;
  gap: 18px;
  background: #ffffff;
  border: 1px solid #e6e9f0;
  border-radius: 14px;
  padding: 14px 18px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
  transition: border-color 0.16s ease;
}

.js-app-card:hover {
  border-color: #d5dbe6;
}

.js-app-card__left {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.js-job-link {
  border: none;
  background: none;
  padding: 0;
  font: inherit;
  font-size: 15px;
  font-weight: 600;
  color: #0f172a;
  line-height: 1.45;
  text-align: left;
  cursor: pointer;
  overflow-wrap: anywhere;
  transition: color 0.15s ease;
}

.js-job-link:hover {
  color: #4f46e5;
  text-decoration: underline;
  text-underline-offset: 3px;
}

.js-job-link.is-disabled,
.js-job-link:disabled {
  color: #94a3b8;
  cursor: not-allowed;
  text-decoration: none;
}

.js-job-link.is-disabled:hover,
.js-job-link:disabled:hover {
  color: #94a3b8;
  text-decoration: none;
}

.js-app-card__meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px 10px;
  font-size: 12px;
  color: #64748b;
  line-height: 1.5;
}

.js-app-card__meta span { overflow-wrap: anywhere; }

.js-job-org {
  color: #334155;
  font-weight: 500;
}

.js-app-card__time {
  color: #94a3b8;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.js-app-card__mid {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  min-width: 0;
}

.js-pill--submitted {
  --dot-color: #4f46e5;
  background: #eef2ff;
  color: #4f46e5;
  border-color: #e0e7ff;
}

.js-pill--screening {
  --dot-color: #b45309;
  background: #fffbeb;
  color: #b45309;
  border-color: #fef3c7;
}

.js-pill--interview {
  --dot-color: #ffffff;
  background: #4f46e5;
  color: #ffffff;
  border-color: #4f46e5;
}

.js-pill--offer {
  --dot-color: #059669;
  background: #ecfdf5;
  color: #059669;
  border-color: #d1fae5;
}

.js-pill--rejected {
  --dot-color: #dc2626;
  background: #fef2f2;
  color: #dc2626;
  border-color: #fee2e2;
}

.js-pill--withdrawn,
.js-pill--duplicate {
  --dot-color: #64748b;
  background: #f8fafc;
  color: #64748b;
  border-color: #e2e8f0;
}

.js-flow {
  display: flex;
  align-items: center;
  gap: 5px;
  width: 100%;
  overflow-x: auto;
  padding-bottom: 1px;
}

.js-flow__node {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}

.js-flow__dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #dbe3ed;
  flex-shrink: 0;
}

.js-flow__node.is-done .js-flow__dot {
  background: #6366f1;
}

.js-flow__label {
  font-size: 11.5px;
  color: #94a3b8;
  font-weight: 400;
  white-space: nowrap;
}

.js-flow__node.is-done .js-flow__label {
  color: #4f46e5;
  font-weight: 500;
}

.js-flow__link {
  flex: 1 1 0;
  min-width: 10px;
  height: 1.5px;
  border-radius: 999px;
  background: #e6e9f0;
}

.js-flow__link.is-done {
  background: #a5b4fc;
}

.js-flow__link.is-done-red { background: #fca5a5; }
.js-flow__link.is-done-gray { background: #cbd5e1; }

.js-flow__node--terminal.is-terminal-red .js-flow__dot { background: #dc2626; }
.js-flow__node--terminal.is-terminal-red .js-flow__label { color: #dc2626; font-weight: 500; }
.js-flow__node--terminal.is-terminal-gray .js-flow__dot { background: #64748b; }
.js-flow__node--terminal.is-terminal-gray .js-flow__label { color: #64748b; font-weight: 500; }

.js-flow__note {
  margin: 0;
  font-size: 11.5px;
  color: #94a3b8;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.js-app-card__actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  flex-wrap: wrap;
}

.js-app-card__actions :deep(.el-button + .el-button) {
  margin-left: 0;
}

.js-empty-actions {
  display: flex;
  justify-content: center;
  gap: 10px;
  flex-wrap: wrap;
}

@media (max-width: 1100px) {
  .js-app-card {
    grid-template-columns: minmax(0, 1fr) auto;
  }
  .js-app-card__mid {
    grid-column: 1 / -1;
    grid-row: 2;
  }
}

@media (max-width: 800px) {
  .table-toolbar { flex-direction: column; align-items: stretch; }
  .toolbar-search-wrap { width: 100%; }
  .toolbar-search { width: 100%; }
  .admin-table { min-width: 760px; }
  .funnel-tabs { flex-wrap: nowrap; overflow-x: auto; }
  .js-app-card {
    grid-template-columns: 1fr;
    gap: 10px;
    padding: 14px;
  }
  .js-app-card__mid { grid-column: auto; grid-row: auto; }
  .js-app-card__actions { justify-content: flex-start; }
}

@media (prefers-reduced-motion: reduce) {
  .js-app-card,
  .js-job-link { transition: none; }
}
</style>
