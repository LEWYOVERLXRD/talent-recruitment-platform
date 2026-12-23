<template>
  <div class="app-page">
    <div class="page-head">
      <div>
        <el-button link type="primary" class="back-link" @click="goBack">{{ backLabel }}</el-button>
        <h1>推荐详情</h1>
      </div>
    </div>

    <div v-loading="loading">
      <el-alert v-if="loadError" :title="loadError" type="error" :closable="false" show-icon class="mb" />

      <template v-if="detail">
        <!-- 早期推荐（仅管理员可见） -->
        <el-card v-if="detail.historical_pending_verification" shadow="never">
          <el-alert
            type="warning"
            :closable="false"
            show-icon
            title="这条早期推荐缺少猎头/服务机构信息，仅管理员可查看。"
            class="mb"
          />
          <el-descriptions :column="2" border>
            <el-descriptions-item label="候选人">{{ detail.candidate_name || '姓名未提供' }}</el-descriptions-item>
            <el-descriptions-item label="当前职位">{{ detail.candidate_position || '—' }}</el-descriptions-item>
            <el-descriptions-item label="状态">
              <el-tag :type="statusTag(detail.status)" size="small">{{ statusText(detail.status) }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="推荐人">{{ detail.recommended_by_name || '—' }}</el-descriptions-item>
          </el-descriptions>
        </el-card>

        <!-- 已交付查看态：紧凑单层抬头（融合迷你 3 步进度条）+ 清爽双栏 -->
        <template v-else-if="snapshot">
          <section class="rec-topbar mb">
            <div class="rec-topbar__left">
              <div class="rec-topbar__title-row">
                <h2 class="rec-candidate-name">{{ candidateName }}</h2>
                <el-tag :type="statusTag(detail.status)" size="small" effect="light">
                  {{ statusText(detail.status) }}
                </el-tag>
              </div>
              <p v-if="candidateSubline" class="rec-topbar__sub">{{ candidateSubline }}</p>
              <p class="rec-topbar__job">
                应聘：<strong>{{ targetJobTitle }}</strong>
                <template v-if="targetJobMeta"> · {{ targetJobMeta }}</template>
              </p>
            </div>

            <div class="rec-topbar__right">
              <ol class="mini-steps" aria-label="推荐进度">
                <li
                  v-for="(step, idx) in miniSteps"
                  :key="step.key"
                  class="mini-step"
                  :class="step.state"
                >
                  <span v-if="idx > 0" class="mini-step__line" />
                  <span class="mini-step__dot">{{ step.state === 'done' ? '✓' : idx + 1 }}</span>
                  <span class="mini-step__label">{{ step.label }}</span>
                </li>
              </ol>
              <p class="mini-steps__hint">{{ statusHint }}</p>
            </div>
          </section>

          <div class="rec-workspace">
            <!-- 左栏：推荐摘要（无套娃）+ 简历/岗位 Tab -->
            <div class="rec-col-left">
              <section class="rec-panel rec-summary mb">
                <div class="rec-summary__note">
                  <div class="rec-note-head">
                    <span class="rec-note-tag">推荐理由</span>
                    <span class="rec-note-by">推荐方：{{ recommendedByName }}</span>
                  </div>
                  <p class="rec-note-body">{{ snapshot.recommendation?.note || '推荐方未填写推荐说明' }}</p>
                  <p v-if="showShareBasis" class="rec-note-share">授权说明：{{ detail.share_basis }}</p>
                </div>

                <div v-if="candidateMetaItems.length" class="rec-meta-row">
                  <span v-for="item in candidateMetaItems" :key="item.label" class="rec-meta-item">
                    <em>{{ item.label }}</em>{{ item.value }}
                  </span>
                </div>

                <div v-if="snapshot.resume" class="rec-file-row">
                  <div class="rec-file-main">
                    <span class="rec-file-name">{{ snapshot.resume.file_name || '已归档简历' }}</span>
                    <span class="rec-file-meta">
                      {{ snapshot.resume.file_type || '文件' }} · {{ formatSize(snapshot.resume.file_size) }}
                    </span>
                  </div>
                  <el-button size="small" plain :loading="downloading" @click="download">下载附件</el-button>
                </div>
              </section>

              <section class="rec-panel">
                <el-tabs v-model="leftTab" class="rec-tabs">
                  <el-tab-pane label="候选人简历" name="resume">
                    <pre v-if="resumeText" class="block">{{ resumeText }}</pre>
                    <el-empty v-else description="暂无简历正文" :image-size="60" />
                  </el-tab-pane>
                  <el-tab-pane label="目标岗位要求" name="job">
                    <div v-if="jobDescription || jobRequirements" class="rec-job-req">
                      <template v-if="jobDescription">
                        <h4 class="rec-job-req-title">岗位职责</h4>
                        <pre class="block">{{ jobDescription }}</pre>
                      </template>
                      <template v-if="jobRequirements">
                        <h4 class="rec-job-req-title">任职要求</h4>
                        <pre class="block">{{ jobRequirements }}</pre>
                      </template>
                    </div>
                    <el-empty v-else description="暂无岗位要求" :image-size="60" />
                  </el-tab-pane>
                </el-tabs>
              </section>
            </div>

            <!-- 右栏：清爽双 Tab -->
            <div class="rec-col-right">
              <section class="rec-panel">
                <el-tabs v-model="rightTab" class="rec-tabs">
                  <el-tab-pane label="流程与反馈" name="flow">
                    <div
                      v-if="isTerminal"
                      class="rec-result-bar mb"
                      :class="detail.status === 'passed' ? 'is-passed' : 'is-rejected'"
                    >
                      <span class="rec-result-title">{{ terminalResultText }}</span>
                      <span v-if="terminalResultDetail" class="rec-result-detail">{{ terminalResultDetail }}</span>
                    </div>

                    <div v-if="canFeedback && actionableActions.length" class="rec-action-card mb">
                      <div class="rec-action-buttons">
                        <el-button
                          v-for="a in primaryActions"
                          :key="a.key"
                          :type="selectedAction?.key === a.key ? (a.danger ? 'danger' : a.type) : 'info'"
                          :plain="selectedAction?.key !== a.key"
                          @click="selectAction(a.key)"
                        >
                          {{ a.label }}
                        </el-button>
                      </div>
                      <div class="rec-action-form">
                        <el-input
                          v-model="feedbackForm.content"
                          type="textarea"
                          :rows="3"
                          maxlength="5000"
                          show-word-limit
                          :placeholder="actionPlaceholder"
                        />
                        <div class="rec-action-foot">
                          <span class="rec-action-hint">{{ actionHint }}</span>
                          <el-button
                            type="primary"
                            :loading="feedbackSaving"
                            :disabled="!canSubmitAction"
                            @click="submitActionFeedback"
                          >
                            {{ actionSubmitLabel }}
                          </el-button>
                        </div>
                      </div>
                    </div>

                    <div v-loading="feedbackLoading" class="rec-timeline">
                      <el-timeline v-if="feedbacks.length">
                        <el-timeline-item
                          v-for="row in feedbacks"
                          :key="row.id"
                          :type="timelineType(row.conclusion)"
                          :timestamp="fmt(row.created_at)"
                          placement="top"
                        >
                          <div class="rec-tl-head">
                            <el-tag size="small" :type="conclusionTag(row.conclusion)">
                              {{ conclusionLabel(row) }}
                            </el-tag>
                            <span class="rec-tl-actor">{{ row.actor_name || '企业招聘方' }}</span>
                          </div>
                          <p class="rec-tl-content">{{ row.content }}</p>
                        </el-timeline-item>
                      </el-timeline>
                      <el-empty v-else-if="!feedbackLoading" description="暂无反馈记录" :image-size="60" />
                    </div>

                    <el-pagination
                      v-if="feedbackTotal > feedbackSize"
                      class="pager"
                      layout="prev, pager, next, total"
                      :total="feedbackTotal"
                      :page-size="feedbackSize"
                      :current-page="feedbackPage"
                      @current-change="onFeedbackPage"
                    />
                  </el-tab-pane>

                  <el-tab-pane v-if="isRecruiter" :label="`AI 面试题 (${iqState.questionSets.length})`" name="ai">
                    <AiInterviewPanel
                      :state="iqState"
                      :can-generate="canGenerateQuestions"
                      @generate="handleGenerateQuestions"
                      @dismiss-error="iqState.questionError = ''"
                    />
                  </el-tab-pane>
                </el-tabs>
              </section>
            </div>
          </div>
        </template>

        <!-- 未交付：居中单栏一屏表单（去掉大紫套娃横幅与右侧重复清单） -->
        <template v-else>
          <section v-if="canOperate" class="draft-shell">
            <header class="draft-head">
              <div class="draft-head__main">
                <span class="draft-head__name">{{ detail.candidate_name || '未命名候选人' }}</span>
                <span class="draft-head__arrow">→</span>
                <span class="draft-head__job">{{ detail.job_title || '目标岗位' }}</span>
                <span class="status-pill status-pill--warning">待发送</span>
              </div>
              <div class="draft-head__ops">
                <el-button
                  v-if="detail.candidate_id != null"
                  link
                  type="primary"
                  size="small"
                  @click="goCandidateDetail"
                >
                  查看档案
                </el-button>
                <el-button
                  v-if="canRefresh"
                  link
                  type="warning"
                  size="small"
                  :loading="refreshing"
                  :disabled="mutationBusy"
                  @click="refreshContext"
                >
                  刷新上下文
                </el-button>
              </div>
            </header>

            <el-form label-position="top" v-loading="optionsLoading" :disabled="mutationBusy" class="draft-form">
              <div class="draft-grid-2">
                <el-form-item label="发送简历" required>
                  <el-select
                    v-model="prep.resume_id"
                    clearable
                    filterable
                    placeholder="选择已识别正文的简历"
                    style="width: 100%"
                  >
                    <el-option
                      v-for="r in resumeOptions"
                      :key="r.id"
                      :label="resumeOptionWithStatus(r)"
                      :value="r.id"
                    />
                  </el-select>
                  <p v-if="resumeNotParsed" class="draft-field-error">
                    所选简历尚未识别正文，请先
                    <el-button link type="primary" size="small" @click="goCandidateDetail">前往识别</el-button>
                    或更换其他简历。
                  </p>
                </el-form-item>

                <el-form-item required>
                  <template #label>
                    <span class="draft-inline-label">
                      <span>关联沟通记录</span>
                      <el-button link type="primary" size="small" :disabled="mutationBusy" @click="quickCommOpen = true">
                        + 新建
                      </el-button>
                    </span>
                  </template>
                  <el-select
                    v-model="prep.communication_id"
                    clearable
                    filterable
                    placeholder="选择沟通记录或点右上角新建"
                    style="width: 100%"
                  >
                    <el-option
                      v-for="c in communicationOptions"
                      :key="c.id"
                      :label="commOptionLabel(c)"
                      :value="c.id"
                    />
                  </el-select>
                  <p v-if="commIsNotInterested" class="draft-field-error">
                    该沟通记录为「暂无意向」，请更换或新建沟通记录。
                  </p>
                </el-form-item>
              </div>

              <el-form-item label="推荐说明" required>
                <el-input
                  v-model="prep.recommendation_note"
                  type="textarea"
                  :rows="3"
                  maxlength="10000"
                  placeholder="简要说明候选人核心优势、匹配点与到岗意向"
                />
              </el-form-item>

              <div class="draft-grid-auth">
                <el-form-item label="候选人授权说明" required>
                  <el-input
                    v-model="submitForm.share_basis"
                    type="textarea"
                    :rows="2"
                    maxlength="5000"
                    placeholder="记录候选人同意向企业展示简历与联系方式的说明"
                  />
                  <div class="auth-quick-pills">
                    <button
                      v-for="tpl in AUTH_TEMPLATES"
                      :key="tpl.label"
                      type="button"
                      class="auth-pill"
                      @click="submitForm.share_basis = tpl.text"
                    >
                      {{ tpl.label }}
                    </button>
                  </div>
                </el-form-item>
                <el-form-item label="确认时间" required>
                  <el-date-picker
                    v-model="submitForm.share_confirmed_at"
                    type="datetime"
                    value-format="YYYY-MM-DDTHH:mm:ss"
                    placeholder="选择确认时间"
                    style="width: 100%"
                  />
                </el-form-item>
              </div>
            </el-form>

            <footer class="draft-footer">
              <div class="draft-footer__btns">
                <el-button
                  type="primary"
                  :loading="submitting"
                  :disabled="mutationBusy || !canOneClickSend"
                  @click="submit"
                >
                  推荐给企业
                </el-button>
                <el-button
                  plain
                  :loading="saving"
                  :disabled="mutationBusy"
                  @click="savePrep"
                >
                  暂存
                </el-button>
                <el-button
                  link
                  type="danger"
                  class="draft-delete-btn"
                  :loading="deletingDraft"
                  :disabled="mutationBusy && !deletingDraft"
                  @click="deleteDraft"
                >
                  删除
                </el-button>
              </div>
              <span v-if="prepMissingItems.length" class="draft-missing-tip">
                待完善：{{ prepMissingItems.join('、') }}
              </span>
              <span v-else class="draft-ready-tip">材料齐全，可直接发送</span>
            </footer>
          </section>

          <!-- 管理员只读查看未交付草稿（精简单卡） -->
          <el-card v-else-if="userStore.isAdmin" shadow="never" class="draft-shell">
            <p class="draft-readonly-hint">该推荐尚在准备中，仅负责顾问可编辑与发送，管理员仅查看。</p>
            <el-descriptions :column="2" border>
              <el-descriptions-item label="简历">{{ selectedResumeText }}</el-descriptions-item>
              <el-descriptions-item label="沟通记录">{{ selectedCommunicationText }}</el-descriptions-item>
              <el-descriptions-item label="推荐说明" :span="2">
                <span class="wrap">{{ detail.recommendation_note || '（未填写）' }}</span>
              </el-descriptions-item>
            </el-descriptions>
          </el-card>

          <el-alert
            v-if="!detail.can_edit && !userStore.isAdmin"
            type="info"
            :closable="false"
            show-icon
            title="这条推荐已交付给企业，仅可查看，不能再修改。"
            class="mb"
          />
        </template>
      </template>
    </div>

    <QuickCommDrawer
      v-if="detail?.candidate_id != null"
      v-model="quickCommOpen"
      :candidate-id="detail.candidate_id"
      :job-id="detail.job_id ?? null"
      :candidate-name="commCandidateName"
      :job-title="commJobTitle"
      @created="handleCommCreated"
    />
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useUserStore } from '@/stores/user'
import {
  getRecommendation,
  updateRecommendation,
  stageRecommendation,
  refreshRecommendationContext,
  submitRecommendation,
  listFeedbacks,
  addFeedback,
  reopenRecommendation,
  deleteRecommendation,
  downloadRecommendationResume,
  listInterviewQuestions,
  generateInterviewQuestions,
} from '@/api/recommendation'
import { allResumeVersions } from '@/api/resume'
import { listCommunications } from '@/api/communication'
import { listAssignments } from '@/api/assignment'
import {
  createInterviewQuestionState,
  createInterviewQuestionController,
} from './interviewQuestionState'
import QuickCommDrawer from './QuickCommDrawer.vue'
import AiInterviewPanel from './AiInterviewPanel.vue'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

let active = true
let loadSeq = 0
let feedbackSeq = 0

const loading = ref(false)
const loadError = ref('')
const detail = ref(null)
const currentAssignment = ref(null)

const downloading = ref(false)
const saving = ref(false)
const staging = ref(false)
const refreshing = ref(false)
const submitting = ref(false)
const reopening = ref(false)
const deletingDraft = ref(false)

const optionsLoading = ref(false)
const resumeOptions = ref([])
const communicationOptions = ref([])

const prep = reactive({ resume_id: null, communication_id: null, recommendation_note: '' })
const submitForm = reactive({ share_basis: '', share_confirmed_at: '' })
const quickCommOpen = ref(false)

const feedbackLoading = ref(false)
const feedbacks = ref([])
const feedbackPage = ref(1)
const feedbackSize = ref(20)
const feedbackTotal = ref(0)
const feedbackSaving = ref(false)
const feedbackForm = reactive({ content: '' })
const terminalNote = ref('')
const feedbackAction = ref('')

const leftTab = ref('resume')
const rightTab = ref('flow')

const iqState = reactive(createInterviewQuestionState())
const iqController = createInterviewQuestionController(iqState)

const snapshot = computed(() => detail.value?.delivery_snapshot || null)
const isRecruiter = computed(() => userStore.role === 'recruiter')
const pipelineRole = computed(() => {
  if (userStore.role === 'recruiter') return 'recruiter'
  if (userStore.role === 'admin') return 'admin'
  return 'headhunter'
})

const candidate = computed(() => snapshot.value?.candidate || {})
const candidateName = computed(() => detail.value?.candidate_name || candidate.value.name || '姓名未提供')
const targetJobTitle = computed(() => snapshot.value?.job?.title || detail.value?.job_title || '岗位名称暂缺')
const recommendedByName = computed(() => detail.value?.recommended_by_name || snapshot.value?.provider?.name || '信息暂缺')
const showShareBasis = computed(() => (userStore.isHeadhunter || userStore.isAdmin) && Boolean(detail.value?.share_basis))

const resumeText = computed(() => snapshot.value?.resume?.parsed_text || '')
const jobDescription = computed(() => snapshot.value?.job?.description || '')
const jobRequirements = computed(() => snapshot.value?.job?.requirements || '')

const candidateSubline = computed(() => {
  const c = candidate.value
  const parts = []
  if (c.current_position) parts.push(c.current_position)
  if (c.current_company) parts.push(c.current_company)
  if (c.years_of_experience != null) parts.push(`${c.years_of_experience} 年经验`)
  if (c.education) parts.push(c.education)
  return parts.join(' · ')
})

const targetJobMeta = computed(() => {
  const j = snapshot.value?.job || {}
  const parts = []
  if (j.department) parts.push(j.department)
  if (j.location) parts.push(j.location)
  const salary = fmtSalary(j)
  if (salary) parts.push(`薪资 ${salary}`)
  return parts.join(' · ')
})

const candidateMetaItems = computed(() => {
  const c = candidate.value
  const items = []
  const push = (label, value) => {
    if (value == null) return
    const text = String(value).trim()
    if (!text || text === '-' || text === '—') return
    items.push({ label, value: text })
  }
  push('手机', c.phone)
  push('邮箱', c.email)
  push('期望薪资', c.expected_salary)
  push('期望地点', c.expected_location)
  return items
})

// 极简迷你 3 步进度条
const miniSteps = computed(() => {
  const s = detail.value?.status
  if (s === 'passed') {
    return [
      { key: 'recommended', label: '已推荐', state: 'done' },
      { key: 'interviewing', label: '面试中', state: 'done' },
      { key: 'passed', label: '已通过', state: 'done' },
    ]
  }
  if (s === 'rejected') {
    const reachedInterview = reachedStage.value === 'interviewing'
    return [
      { key: 'recommended', label: '已推荐', state: 'done' },
      { key: 'interviewing', label: '面试中', state: reachedInterview ? 'done' : 'pending' },
      { key: 'rejected', label: '不合适', state: 'rejected' },
    ]
  }
  if (s === 'interviewing') {
    return [
      { key: 'recommended', label: '已推荐', state: 'done' },
      { key: 'interviewing', label: '面试中', state: 'current' },
      { key: 'passed', label: '已通过', state: 'pending' },
    ]
  }
  return [
    { key: 'recommended', label: '已推荐', state: 'current' },
    { key: 'interviewing', label: '面试中', state: 'pending' },
    { key: 'passed', label: '已通过', state: 'pending' },
  ]
})

const commCandidateName = computed(() => detail.value?.candidate_name || snapshot.value?.candidate?.name || '')
const commJobTitle = computed(() => detail.value?.job_title || snapshot.value?.job?.title || '')

// 拒收/未通过实际到达的阶段：优先取反馈流水出现过的最深阶段，无记录时回退为已推荐
const REACHED_ORDER = ['pending_contact', 'contacted', 'pending_recommend', 'recommended', 'accepted', 'interviewing']
const reachedStage = computed(() => {
  const seen = []
  for (const row of feedbacks.value) {
    seen.push(row.from_status, row.to_status)
  }
  for (let i = REACHED_ORDER.length - 1; i >= 0; i--) {
    if (seen.includes(REACHED_ORDER[i])) return REACHED_ORDER[i]
  }
  return detail.value?.delivery_snapshot ? 'recommended' : ''
})

const isTerminal = computed(() => ['passed', 'rejected'].includes(detail.value?.status))
const terminalResultText = computed(() => {
  const s = detail.value?.status
  if (s === 'passed') return '面试已通过'
  if (s === 'rejected') return reachedStage.value === 'interviewing' ? '面试未通过' : '未通过筛选'
  return ''
})
const terminalResultDetail = computed(() => {
  for (let i = feedbacks.value.length - 1; i >= 0; i--) {
    const row = feedbacks.value[i]
    if (row.conclusion === 'passed' || row.conclusion === 'rejected') return row.content || ''
  }
  return ''
})

const statusHint = computed(() => {
  const s = detail.value?.status
  if (isRecruiter.value) {
    if (s === 'recommended' || s === 'accepted') return '请查看简历后选择「进入面试」或「不合适」'
    if (s === 'interviewing') return '面试完成后请标记「面试通过」或「不合适」'
    if (s === 'passed') return '面试已通过'
    if (s === 'rejected') return '已标记为不合适'
    return ''
  }
  if (s === 'recommended' || s === 'accepted') return '已推荐给企业，等待安排面试'
  if (s === 'interviewing') return '候选人面试中'
  if (s === 'passed') return '面试已通过'
  if (s === 'rejected') return '企业已标记为不合适'
  return ''
})

// 极简直线 2 选 1 推进（recommended 点「进入面试」自动衔接 accepted -> interviewing）
const ACTION_CONFIG = {
  recommended: [
    { key: 'interviewing', label: '进入面试', type: 'primary', autoAccept: true, feedback_type: 'interview', conclusion: 'interviewing', confirm: '确认进入面试', success: '已进入面试' },
    { key: 'reject', label: '不合适', danger: true, feedback_type: 'recommendation', conclusion: 'rejected', confirm: '确认不合适', success: '已标记为不合适', needsConfirm: true },
  ],
  accepted: [
    { key: 'interviewing', label: '进入面试', type: 'primary', feedback_type: 'interview', conclusion: 'interviewing', confirm: '确认进入面试', success: '已进入面试' },
    // 后端规则：accepted 阶段拒收只能使用 feedback_type='recommendation'
    { key: 'reject', label: '不合适', danger: true, feedback_type: 'recommendation', conclusion: 'rejected', confirm: '确认不合适', success: '已标记为不合适', needsConfirm: true },
  ],
  interviewing: [
    { key: 'passed', label: '面试通过', type: 'success', feedback_type: 'interview', conclusion: 'passed', confirm: '确认面试通过', success: '已标记面试通过', needsConfirm: true },
    { key: 'reject', label: '不合适', danger: true, feedback_type: 'interview', conclusion: 'rejected', confirm: '确认不合适', success: '已标记为不合适', needsConfirm: true },
  ],
}

const actionableActions = computed(() => ACTION_CONFIG[detail.value?.status] || [])
const primaryActions = computed(() => actionableActions.value)
const selectedAction = computed(
  () => actionableActions.value.find((a) => a.key === feedbackAction.value) || actionableActions.value[0] || null,
)
const trimmedFeedbackContent = computed(() => feedbackForm.content.trim())
const canSubmitAction = computed(() => {
  const action = selectedAction.value
  if (!action) return false
  const len = trimmedFeedbackContent.value.length
  if (!len) return false
  if (action.conclusion === 'rejected' && len < 20) return false
  return true
})
const actionSubmitLabel = computed(() => selectedAction.value?.confirm || '提交反馈')
const actionPlaceholder = computed(() => {
  const action = selectedAction.value
  if (!action) return ''
  if (action.conclusion === 'rejected') return '请说明不合适的原因（至少 20 字）'
  if (action.conclusion === 'interviewing') return '请填写面试安排说明（如时间、形式等）'
  if (action.conclusion === 'passed') return '请填写面试通过说明'
  return '填写说明'
})
const actionHint = computed(() => {
  const action = selectedAction.value
  if (!action) return ''
  if (action.conclusion === 'rejected') {
    const len = trimmedFeedbackContent.value.length
    if (len >= 20) return `已填写 ${len} 字，满足要求`
    return `需填写至少 20 字原因（还需 ${20 - len} 字）`
  }
  return '提交后立即更新进度'
})

function selectAction(key) {
  feedbackAction.value = key
}

function defaultActionKeyFor(status) {
  const actions = ACTION_CONFIG[status]
  return actions?.[0]?.key || ''
}

watch(
  () => detail.value?.status,
  (status) => {
    feedbackAction.value = defaultActionKeyFor(status)
    feedbackForm.content = ''
    terminalNote.value = ''
  },
)

// 猎头且草稿才可操作准备/提交（管理员只读）
const canOperate = computed(() => userStore.isHeadhunter && detail.value?.can_edit === true)
const selectedComm = computed(
  () => communicationOptions.value.find((c) => c.id === prep.communication_id) || null,
)
const selectedResume = computed(
  () => resumeOptions.value.find((r) => r.id === prep.resume_id) || null,
)
const commIsNotInterested = computed(() => selectedComm.value?.result === 'not_interested')
const resumeNotParsed = computed(
  () => Boolean(selectedResume.value) && selectedResume.value.parse_status !== 'success',
)
const draftCheckComm = computed(() => Boolean(prep.communication_id) && !commIsNotInterested.value)
const draftCheckResumeAndNote = computed(
  () => Boolean(prep.resume_id) && !resumeNotParsed.value && Boolean(prep.recommendation_note.trim()),
)
const draftCheckAuth = computed(
  () => Boolean(submitForm.share_basis && submitForm.share_basis.trim()) && Boolean(submitForm.share_confirmed_at),
)
const prepCheckItems = computed(() => [
  {
    key: 'comm',
    label: '有效沟通记录',
    done: draftCheckComm.value,
    desc: commIsNotInterested.value
      ? '所选沟通为暂无意向'
      : (prep.communication_id ? '已关联沟通记录' : '尚未选择沟通记录'),
  },
  {
    key: 'resume',
    label: '简历与推荐说明',
    done: draftCheckResumeAndNote.value,
    desc: resumeNotParsed.value
      ? '所选简历尚未识别正文'
      : (!prep.resume_id
        ? '尚未选择简历'
        : (!prep.recommendation_note.trim() ? '尚未填写推荐说明' : '简历与说明已就绪')),
  },
  {
    key: 'auth',
    label: '候选人授权与时间',
    done: draftCheckAuth.value,
    desc: draftCheckAuth.value ? '已记录授权说明与时间' : '需填写授权说明与确认时间',
  },
])
const prepMissingItems = computed(() => {
  const missing = []
  if (!prep.communication_id) missing.push('选择沟通记录')
  else if (commIsNotInterested.value) missing.push('更换意向有效的沟通记录')
  if (!prep.resume_id) missing.push('选择简历')
  else if (resumeNotParsed.value) missing.push('选择已识别正文的简历')
  if (!prep.recommendation_note.trim()) missing.push('填写推荐说明')
  if (!submitForm.share_basis || !submitForm.share_basis.trim()) missing.push('填写授权说明')
  if (!submitForm.share_confirmed_at) missing.push('选择确认时间')
  return missing
})
const canOneClickSend = computed(() => prepMissingItems.value.length === 0)
const draftHeaderHint = computed(() => {
  if (!canOperate.value) return '推荐准备中，仅负责顾问可编辑与发送'
  if (canOneClickSend.value) return '全部材料已就绪，可直接发送给企业'
  return '填齐左侧 3 项后即可一键发送给企业'
})
const canRefresh = computed(() => canOperate.value && currentAssignment.value && (
  currentAssignment.value.job_version !== detail.value.job_version ||
  currentAssignment.value.round_no !== detail.value.assignment_round
))
const mutationBusy = computed(() => saving.value || staging.value || refreshing.value || submitting.value || deletingDraft.value || loading.value)
// 客户对本企业已交付推荐可反馈
const canFeedback = computed(() => userStore.role === 'recruiter' && detail.value?.can_feedback === true)
// 误拒后可撤回：仅企业端已交付且被标记为未通过时可见
const canReopen = computed(() => detail.value?.status === 'rejected' && canFeedback.value)
const canGenerateQuestions = computed(() => (
  userStore.role === 'recruiter'
  && Boolean(detail.value?.delivery_snapshot)
  && ['accepted', 'interviewing'].includes(detail.value?.status)
))

const selectedResumeText = computed(() => {
  const id = detail.value?.resume_id
  if (id == null) return '未选择'
  const resume = resumeOptions.value.find((r) => r.id === id)
  if (resume) return resumeOptionLabel(resume)
  return '已选择'
})

const selectedCommunicationText = computed(() => {
  const id = detail.value?.preparation_communication_id
  if (id == null) return '未选择'
  const record = communicationOptions.value.find((c) => c.id === id)
  if (record) return commOptionLabel(record)
  return '已选择'
})

function statusText(s) {
  return {
    pending_contact: '待发送',
    contacted: '待发送',
    pending_recommend: '待发送',
    recommended: '已推荐',
    accepted: '已推荐',
    interviewing: '面试中',
    passed: '已通过',
    rejected: '不合适',
  }[s] || '已推荐'
}
function statusTag(s) {
  return {
    pending_contact: 'warning',
    contacted: 'warning',
    pending_recommend: 'warning',
    recommended: 'primary',
    accepted: 'primary',
    interviewing: 'warning',
    passed: 'success',
    rejected: 'danger',
  }[s] || 'info'
}
function conclusionLabel(row) {
  const c = row?.conclusion
  if (c === 'rejected') return row?.from_status === 'interviewing' ? '面试未通过' : '未通过筛选'
  return {
    accepted: '进入跟进',
    interviewing: '安排面试',
    passed: '面试通过',
    note: '备注',
  }[c] || '反馈'
}
function conclusionTag(c) {
  return { accepted: 'success', passed: 'success', rejected: 'danger', interviewing: 'warning', note: 'info' }[c] || 'info'
}
function timelineType(c) {
  return { accepted: 'success', passed: 'success', rejected: 'danger', interviewing: 'warning', note: 'info' }[c] || ''
}
function commTypeText(t) {
  return { call: '电话', wechat: '微信', email: '邮件', other: '其他' }[t] || '其他'
}
function commResultText(r) {
  return { considering: '有意向', not_interested: '暂无意向', undecided: '待确认' }[r] || r
}
function resumeParseText(s) {
  return { success: '已识别', pending: '待识别', failed: '识别失败' }[s] || '待识别'
}
function resumeOptionWithStatus(r) {
  const base = resumeOptionLabel(r)
  return `${base}（${resumeParseText(r?.parse_status)}）`
}
function goCandidateDetail() {
  if (detail.value?.candidate_id == null) return
  router.push({ name: 'CandidateDetail', params: { id: detail.value.candidate_id } })
}
function truncateText(text, max = 20) {
  const s = String(text || '').replace(/\s+/g, ' ').trim()
  return s.length > max ? `${s.slice(0, max)}…` : s
}
function resumeOptionLabel(r) {
  if (!r) return '未命名简历'
  const name = r.original_name || '未命名简历'
  return r.version != null ? `第 ${r.version} 版 · ${name}` : name
}
function commOptionLabel(c) {
  if (!c) return '—'
  const time = c.communicated_at ? fmt(c.communicated_at).slice(0, 16) : '时间未填'
  const type = commTypeText(c.comm_type)
  const snippet = truncateText(c.content, 20) || '无内容'
  return `${time} · ${type} · ${snippet}`
}
function fmt(t) {
  return t ? String(t).replace('T', ' ').slice(0, 19) : '—'
}
function formatSize(n) {
  if (n == null) return '—'
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / 1024 / 1024).toFixed(1)} MB`
}
function fmtSalary(job) {
  if (job?.salary_min == null && job?.salary_max == null) return '面议'
  return `${job.salary_min ?? '?'} ~ ${job.salary_max ?? '?'}K`
}
function nowIso() {
  const d = new Date()
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}
function withLocalTimezone(value) {
  if (!value || /(?:Z|[+-]\d{2}:?\d{2})$/i.test(value)) return value
  const offset = -new Date(value).getTimezoneOffset()
  const sign = offset >= 0 ? '+' : '-'
  const hours = String(Math.floor(Math.abs(offset) / 60)).padStart(2, '0')
  const minutes = String(Math.abs(offset) % 60).padStart(2, '0')
  return `${value}${sign}${hours}:${minutes}`
}

const AUTH_TEMPLATES = [
  { label: '已电话确认同意推荐', text: '已与候选人电话沟通，候选人明确同意向该企业推荐并展示简历及联系方式。' },
  { label: '已微信确认同意推荐', text: '已与候选人微信确认，候选人同意向该企业推荐并展示简历与联系方式。' },
]

function reportError(error) {
  if (!active) return
  ElMessage.error(error.message || error)
  if ([403, 404].includes(error.status)) {
    detail.value = null
    resumeOptions.value = []
    communicationOptions.value = []
    feedbacks.value = []
    feedbackTotal.value = 0
    loadError.value = error.message || error
    router.push({ name: 'Recommendations' })
  }
}

async function load() {
  const seq = ++loadSeq
  ++feedbackSeq
  loading.value = true
  loadError.value = ''
  detail.value = null
  currentAssignment.value = null
  resumeOptions.value = []
  communicationOptions.value = []
  feedbackForm.content = ''
  terminalNote.value = ''
  feedbackAction.value = ''
  leftTab.value = 'resume'
  rightTab.value = 'flow'
  feedbacks.value = []
  feedbackTotal.value = 0
  iqController.resetForRecommendation(route.params.id)
  try {
    const data = await getRecommendation(route.params.id)
    if (!active || seq !== loadSeq) return
    detail.value = data
    resetPrepFromDetail()
    if (data?.can_edit && userStore.isHeadhunter) {
      optionsLoading.value = true
      await Promise.all([loadResumeOptions(data.candidate_id, seq), loadCommunicationOptions(data.candidate_id, seq)])
      if (!active || seq !== loadSeq || !detail.value) return
      // 智能预选：未选简历时自动选已识别主简历；未选沟通记录时自动选最近 1 条有效记录
      if (prep.resume_id == null) {
        const parsed = resumeOptions.value.filter((r) => r.parse_status === 'success')
        const preferredResume = parsed.find((r) => r.is_primary) || parsed[0]
        if (preferredResume) prep.resume_id = preferredResume.id
      }
      if (prep.communication_id == null) {
        const validComms = communicationOptions.value.filter((c) => c.result !== 'not_interested')
        if (validComms.length) prep.communication_id = validComms[0].id
      }
      const assignments = await listAssignments()
      if (!active || seq !== loadSeq || !detail.value) return
      currentAssignment.value = assignments.find((assignment) => assignment.id === data.assignment_id) || null
      optionsLoading.value = false
    }
    if (data?.delivery_snapshot) {
      await loadFeedbackPage()
      if (!active || seq !== loadSeq) return
      if (userStore.role === 'recruiter') {
        await loadInterviewQuestions(data.id)
      }
    }
  } catch (e) {
    if (!active || seq !== loadSeq) return
    detail.value = null
    loadError.value = e.message || e
    if ([403, 404].includes(e.status)) {
      ElMessage.error(e.message || e)
      router.push({ name: 'Recommendations' })
    }
  } finally {
    if (active && seq === loadSeq) loading.value = false
  }
}

function resetPrepFromDetail() {
  prep.resume_id = detail.value?.resume_id ?? null
  prep.communication_id = detail.value?.preparation_communication_id ?? null
  prep.recommendation_note = detail.value?.recommendation_note ?? ''
  submitForm.share_basis = ''
  submitForm.share_confirmed_at = nowIso()
}

async function loadResumeOptions(candidateId, seq) {
  try {
    const data = await allResumeVersions(candidateId)
    if (active && seq === loadSeq) resumeOptions.value = data
  } catch (e) {
    if (!active || seq !== loadSeq) return
    reportError(e)
    resumeOptions.value = []
  }
}

async function loadCommunicationOptions(candidateId, seq) {
  const items = []
  try {
    for (let p = 1; ; p++) {
      const data = await listCommunications(candidateId, { page: p, size: 100 })
      if (!active || seq !== loadSeq) return
      items.push(...(data.items || []))
      if (items.length >= data.total || (data.items || []).length === 0) break
      if (p > 50) break
    }
    if (active && seq === loadSeq) communicationOptions.value = items
  } catch (e) {
    if (!active || seq !== loadSeq) return
    reportError(e)
    communicationOptions.value = []
  }
}

async function handleCommCreated(record) {
  if (record?.id != null) prep.communication_id = record.id
  if (!active || detail.value?.candidate_id == null) return
  await loadCommunicationOptions(detail.value.candidate_id, loadSeq)
}

async function savePrep() {
  if (mutationBusy.value || !canOperate.value) return
  saving.value = true
  try {
    await updateRecommendation(detail.value.id, {
      expected_version: detail.value.version,
      resume_id: prep.resume_id ?? null,
      communication_id: prep.communication_id ?? null,
      recommendation_note: prep.recommendation_note || null,
    })
    if (!active) return
    ElMessage.success('已保存准备信息')
    await load()
  } catch (e) {
    reportError(e)
    await load()
  } finally {
    saving.value = false
  }
}

async function stage(status) {
  if (mutationBusy.value || !canOperate.value) return
  if (!prep.communication_id) {
    ElMessage.warning('请先选择沟通记录')
    return
  }
  staging.value = true
  try {
    await stageRecommendation(detail.value.id, {
      expected_version: detail.value.version,
      status,
      communication_id: prep.communication_id,
    })
    if (!active) return
    ElMessage.success(status === 'contacted' ? '已标记为已沟通' : '已进入准备材料阶段')
    await load()
  } catch (e) {
    reportError(e)
    await load()
  } finally {
    staging.value = false
  }
}

async function refreshContext() {
  if (mutationBusy.value || !canRefresh.value) return
  try {
    await ElMessageBox.confirm('刷新将清空已选简历、沟通记录、推荐说明和候选人授权说明，需要重新准备。是否继续？', '确认刷新上下文', {
      type: 'warning',
      confirmButtonText: '刷新',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  refreshing.value = true
  try {
    await refreshRecommendationContext(detail.value.id, {
      expected_version: detail.value.version,
      job_version: currentAssignment.value.job_version,
      assignment_round: currentAssignment.value.round_no,
    })
    if (!active) return
    ElMessage.success('上下文已刷新，请重新准备')
    await load()
  } catch (e) {
    reportError(e)
    await load()
  } finally {
    refreshing.value = false
  }
}

async function submit() {
  if (mutationBusy.value || !canOperate.value) return
  if (prepMissingItems.value.length) {
    ElMessage.warning(`请先${prepMissingItems.value[0]}`)
    return
  }
  submitting.value = true
  try {
    // 1. 先保存最新的简历、沟通与推荐说明，取最新 version 与 status
    const saved = await updateRecommendation(detail.value.id, {
      expected_version: detail.value.version,
      resume_id: prep.resume_id ?? null,
      communication_id: prep.communication_id ?? null,
      recommendation_note: prep.recommendation_note.trim(),
    })
    let ver = saved?.version ?? detail.value.version
    const curStatus = saved?.status ?? detail.value.status

    // 2. 若未进入 pending_recommend，后端支持从 pending_contact / contacted 一步推进
    if (curStatus !== 'pending_recommend') {
      const staged = await stageRecommendation(detail.value.id, {
        expected_version: ver,
        status: 'pending_recommend',
        communication_id: prep.communication_id,
      })
      ver = staged?.version ?? ver
    }

    // 3. 正式提交发送给企业
    await submitRecommendation(detail.value.id, {
      expected_version: ver,
      share_basis: submitForm.share_basis.trim(),
      share_confirmed_at: withLocalTimezone(submitForm.share_confirmed_at),
    })
    if (!active) return
    ElMessage.success('已发送给企业')
    await load()
  } catch (e) {
    reportError(e)
    await load()
  } finally {
    submitting.value = false
  }
}

async function download() {
  if (downloading.value) return
  downloading.value = true
  try {
    await downloadRecommendationResume(detail.value.id, snapshot.value?.resume?.file_name || undefined)
  } catch (e) {
    reportError(e)
  } finally {
    downloading.value = false
  }
}

async function loadFeedbackPage() {
  const seq = ++feedbackSeq
  feedbackLoading.value = true
  try {
    const data = await listFeedbacks(detail.value.id, { page: feedbackPage.value, size: feedbackSize.value })
    if (!active || seq !== feedbackSeq) return
    feedbacks.value = data.items || []
    feedbackTotal.value = data.total || 0
  } catch (e) {
    if (!active || seq !== feedbackSeq) return
    reportError(e)
    feedbacks.value = []
    feedbackTotal.value = 0
  } finally {
    if (active && seq === feedbackSeq) feedbackLoading.value = false
  }
}

function onFeedbackPage(p) {
  feedbackPage.value = p
  loadFeedbackPage()
}

// 成功后直接用响应更新数据：状态以 to_status 为准，版本取新的 recommendation_version
async function applyFeedbackResponse(res, successMessage) {
  const current = detail.value
  if (current) {
    const nextStatus = res?.to_status || current.status
    const nextVersion = res?.recommendation_version != null
      ? res.recommendation_version
      : (typeof current.version === 'number' ? current.version + 1 : current.version)
    detail.value = { ...current, status: nextStatus, version: nextVersion }
  }
  feedbackForm.content = ''
  terminalNote.value = ''
  ElMessage.success(successMessage)
  feedbackPage.value = 1
  await loadFeedbackPage()
}

async function submitActionFeedback() {
  if (feedbackSaving.value || !canFeedback.value) return
  const action = selectedAction.value
  if (!action) return
  const content = trimmedFeedbackContent.value
  if (!content) {
    ElMessage.warning(action.conclusion === 'rejected' ? '请填写未通过原因' : '请填写说明')
    return
  }
  if (action.conclusion === 'rejected' && content.length < 20) {
    ElMessage.warning('拒收或未通过原因至少 20 个字符')
    return
  }
  // 企业端二次确认防手滑：暂不合适 / 面试未通过 / 面试通过
  if (action.needsConfirm) {
    const name = candidateName.value || '该候选人'
    const actionName = action.key === 'reject'
      ? (detail.value?.status === 'interviewing' ? '面试未通过' : '暂不合适')
      : action.label
    const tip = action.conclusion === 'rejected'
      ? '提交后流程将结束为不合适。'
      : '提交后流程将进入已通过状态。'
    try {
      await ElMessageBox.confirm(
        `确认将候选人「${name}」标记为${actionName}吗？${tip}`,
        '操作确认',
        {
          type: 'warning',
          confirmButtonText: `确认${actionName}`,
          cancelButtonText: '取消',
        },
      )
    } catch {
      return
    }
    if (!active) return
    if (feedbackSaving.value || !canFeedback.value) return
  }
  feedbackSaving.value = true
  try {
    let ver = detail.value.version
    if (action.autoAccept && detail.value.status === 'recommended') {
      const accepted = await addFeedback(detail.value.id, {
        expected_version: ver,
        conclusion: 'accepted',
        feedback_type: 'recommendation',
        content,
      })
      ver = accepted?.recommendation_version != null ? accepted.recommendation_version : ver + 1
    }
    const res = await addFeedback(detail.value.id, {
      expected_version: ver,
      conclusion: action.conclusion,
      feedback_type: action.feedback_type,
      content,
    })
    if (!active) return
    await applyFeedbackResponse(res, action.success)
  } catch (e) {
    reportError(e)
    await load()
  } finally {
    feedbackSaving.value = false
  }
}

async function submitTerminalNote() {
  if (feedbackSaving.value || !canFeedback.value) return
  const content = terminalNote.value.trim()
  if (!content) {
    ElMessage.warning('请填写备注内容')
    return
  }
  feedbackSaving.value = true
  try {
    const res = await addFeedback(detail.value.id, {
      expected_version: detail.value.version,
      conclusion: 'note',
      feedback_type: 'interview',
      content,
    })
    if (!active) return
    await applyFeedbackResponse(res, '已补充备注')
  } catch (e) {
    reportError(e)
    await load()
  } finally {
    feedbackSaving.value = false
  }
}

async function handleReopen() {
  if (reopening.value || !canReopen.value || !detail.value?.id) return
  const name = candidateName.value || '该候选人'
  let reason = ''
  try {
    const { value } = await ElMessageBox.prompt(
      `确认重新考虑候选人「${name}」吗？请填写重新考虑的原因，提交后推荐状态将恢复。`,
      '重新考虑',
      {
        confirmButtonText: '确认重新考虑',
        cancelButtonText: '取消',
        inputType: 'textarea',
        inputPlaceholder: '请填写重新考虑的原因（必填）',
        inputValidator: (val) => (String(val ?? '').trim() ? true : '请填写重新考虑的原因'),
      },
    )
    reason = String(value ?? '').trim()
  } catch {
    return
  }
  if (!active || !reason || !detail.value?.id) return
  reopening.value = true
  try {
    await reopenRecommendation(detail.value.id, {
      expected_version: detail.value.version,
      reason,
    })
    if (!active) return
    ElMessage.success('已重新考虑，推荐状态已恢复')
    await load()
  } catch (e) {
    if (!active) return
    if (e?.status === 409) {
      ElMessage.error(e?.message || '推荐状态已变化，请刷新后重试')
      await load()
    } else {
      reportError(e)
    }
  } finally {
    reopening.value = false
  }
}

async function deleteDraft() {
  if (deletingDraft.value || !canOperate.value || detail.value?.delivery_snapshot) return
  const rec = detail.value
  if (!rec?.id) return
  const name = candidateName.value || '该候选人'
  try {
    await ElMessageBox.confirm(
      `确认删除候选人「${name}」的推荐草稿吗？删除后无法恢复。`,
      '删除草稿',
      {
        type: 'warning',
        confirmButtonText: '删除草稿',
        cancelButtonText: '取消',
      },
    )
  } catch {
    return
  }
  if (!active || !detail.value?.id || detail.value?.delivery_snapshot || !canOperate.value) return
  deletingDraft.value = true
  try {
    await deleteRecommendation(detail.value.id)
    if (!active) return
    ElMessage.success('草稿已删除')
    goAfterExit(rec.job_id)
  } catch (e) {
    if (!active) return
    if ([403, 404].includes(e?.status)) {
      reportError(e)
    } else {
      ElMessage.error(e?.message || '删除草稿失败，请稍后重试')
    }
  } finally {
    deletingDraft.value = false
  }
}

const backLabel = computed(() => (
  !userStore.isAdmin && detail.value?.job_id ? '← 返回岗位' : '← 返回列表'
))

function goAfterExit(jobId) {
  if (!userStore.isAdmin && jobId) {
    router.push({ name: 'JobDetail', params: { id: jobId }, query: { tab: 'recommendations' } })
    return
  }
  router.push({ name: userStore.isAdmin ? 'Recommendations' : 'Jobs' })
}

function goBack() {
  goAfterExit(detail.value?.job_id)
}

async function loadInterviewQuestions(recId) {
  if (!recId || userStore.role !== 'recruiter') return
  await iqController.loadList(recId, listInterviewQuestions)
}

async function handleGenerateQuestions() {
  if (!canGenerateQuestions.value || !detail.value?.id) return
  await iqController.generate(
    detail.value.id,
    detail.value.version,
    generateInterviewQuestions,
    {
      onSuccess: (msg) => ElMessage.success(msg),
      onError: (msg) => ElMessage.error(msg),
    },
  )
}

watch(() => route.params.id, () => {
  feedbackPage.value = 1
  load()
}, { immediate: true })
onBeforeUnmount(() => { active = false; ++loadSeq; ++feedbackSeq; iqController.dispose() })
</script>

<style scoped>
.mb {
  margin-bottom: 12px;
}
.page-sub {
  color: var(--app-muted, #64748b);
  font-size: 13px;
  margin: 4px 0 0;
}
.page-head {
  padding-top: 4px;
  margin-bottom: 12px;
}
.draft-head-links {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
  margin-top: 2px;
}
.draft-workspace {
  display: grid;
  grid-template-columns: minmax(0, 62fr) minmax(0, 38fr);
  gap: 16px;
  align-items: start;
}
.draft-col-main {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}
.draft-col-side {
  min-width: 0;
}
.draft-side-sticky {
  position: sticky;
  top: 16px;
}
.draft-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}
.draft-section-title {
  margin: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 15px;
  font-weight: 700;
  color: var(--app-text-title, #0f172a);
}
.draft-step-num {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 700;
  background: #e2e8f0;
  color: #475569;
  flex-shrink: 0;
}
.draft-step-num.is-done {
  background: #16a34a;
  color: #ffffff;
}
.draft-form-item {
  margin-bottom: 14px;
}
.draft-form-item:last-child {
  margin-bottom: 0;
}
.draft-field-error {
  margin: 6px 0 0;
  font-size: 12px;
  line-height: 1.5;
  color: #dc2626;
}
.draft-actions-bar {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.draft-actions-btns {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.draft-missing-tip {
  margin: 0;
  font-size: 12px;
  line-height: 1.5;
  color: #d97706;
}
.draft-ready-tip {
  margin: 0;
  font-size: 12px;
  line-height: 1.5;
  color: #16a34a;
}
.draft-side-title {
  margin: 0 0 12px;
  font-size: 14px;
  font-weight: 700;
  color: var(--app-text-title, #0f172a);
}
.draft-checklist {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.draft-check-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 8px;
  border: 1px solid var(--app-border, #e5eaf2);
  background: #f8fafc;
}
.draft-check-item.is-done {
  background: #f0fdf4;
  border-color: #bbf7d0;
}
.draft-check-dot {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 700;
  background: #e2e8f0;
  color: #64748b;
  flex-shrink: 0;
  margin-top: 1px;
}
.draft-check-item.is-done .draft-check-dot {
  background: #16a34a;
  color: #ffffff;
}
.draft-check-body {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.draft-check-label {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
}
.draft-check-desc {
  font-size: 12px;
  color: #64748b;
}
.draft-preview {
  margin-top: 12px;
  padding: 10px 12px;
  border-radius: 8px;
  border: 1px solid var(--app-border, #e5eaf2);
  background: #ffffff;
}
.draft-preview-head {
  font-size: 12px;
  font-weight: 600;
  color: var(--app-primary-dark, #1d4ed8);
  margin-bottom: 4px;
}
.draft-preview-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #475569;
  margin-bottom: 4px;
  word-break: break-word;
}
.draft-preview-text {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
  color: #334155;
  white-space: pre-wrap;
  word-break: break-word;
}
.draft-side-note {
  margin: 12px 0 0;
  font-size: 12px;
  line-height: 1.5;
  color: #94a3b8;
}
.draft-readonly-hint {
  margin: 0 0 12px;
  font-size: 13px;
  color: #64748b;
}
@media (max-width: 1024px) {
  .draft-workspace {
    grid-template-columns: 1fr;
  }
  .draft-side-sticky {
    position: static;
  }
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 8px 0 16px;
}
.block {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  background: #f8fafc;
  padding: 12px;
  border-radius: 6px;
  font-size: 13px;
  line-height: 1.7;
  max-height: 60vh;
  overflow: auto;
  font-family: inherit;
  color: #1e293b;
}
.wrap {
  white-space: pre-wrap;
  word-break: break-word;
}
.sub {
  color: var(--app-muted, #64748b);
  font-size: 12px;
}
.pager {
  margin-top: 12px;
  justify-content: flex-end;
}

/* 顶部单层抬头 + 迷你 3 步进度条 */
.rec-topbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 16px 24px;
  padding: 16px 20px;
  border-radius: 12px;
  border: 1px solid var(--app-border, #e5eaf2);
  background: #ffffff;
  box-shadow: var(--app-shadow-sm);
}
.rec-topbar__left {
  min-width: 0;
  flex: 1 1 320px;
}
.rec-topbar__title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.rec-candidate-name {
  margin: 0;
  font-size: 20px;
  line-height: 1.3;
  font-weight: 700;
  color: #0f172a;
}
.rec-topbar__sub {
  margin: 4px 0 0;
  font-size: 13px;
  color: #64748b;
}
.rec-topbar__job {
  margin: 6px 0 0;
  font-size: 13px;
  color: #475569;
}
.rec-topbar__job strong {
  color: #0f172a;
  font-weight: 600;
}
.rec-topbar__right {
  flex: 0 0 auto;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 6px;
}
.mini-steps {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  align-items: center;
  gap: 0;
}
.mini-step {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12.5px;
  color: #94a3b8;
  white-space: nowrap;
}
.mini-step__line {
  width: 28px;
  height: 2px;
  background: #e2e8f0;
  margin: 0 8px;
  border-radius: 1px;
}
.mini-step__dot {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 700;
  background: #f1f5f9;
  color: #94a3b8;
}
.mini-step.done { color: #16a34a; font-weight: 500; }
.mini-step.done .mini-step__dot { background: #16a34a; color: #fff; }
.mini-step.done .mini-step__line { background: #16a34a; }
.mini-step.current { color: #2563eb; font-weight: 600; }
.mini-step.current .mini-step__dot { background: #2563eb; color: #fff; }
.mini-step.current .mini-step__line { background: #2563eb; }
.mini-step.rejected { color: #dc2626; font-weight: 600; }
.mini-step.rejected .mini-step__dot { background: #dc2626; color: #fff; }
.mini-step.rejected .mini-step__line { background: #fca5a5; }
.mini-steps__hint {
  margin: 0;
  font-size: 12px;
  color: #64748b;
}

/* 左栏摘要区：去套娃，自然分割线 */
.rec-summary {
  padding: 16px 20px;
}
.rec-summary__note {
  padding-left: 12px;
  border-left: 3px solid var(--app-primary, #2563eb);
}
.rec-meta-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px dashed var(--app-border, #e5eaf2);
  font-size: 13px;
  color: #334155;
}
.rec-meta-item em {
  font-style: normal;
  color: #94a3b8;
  margin-right: 6px;
  font-size: 12px;
}
.rec-file-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px dashed var(--app-border, #e5eaf2);
}

/* 未交付草稿：居中单栏一屏表单 */
.draft-shell {
  max-width: 820px;
  margin: 0 auto;
  padding: 22px 26px;
  background: #ffffff;
  border: 1px solid var(--app-border, #e5eaf2);
  border-radius: 14px;
  box-shadow: var(--app-shadow-sm);
}
.draft-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 16px;
  padding-bottom: 16px;
  margin-bottom: 18px;
  border-bottom: 1px solid #f1f5f9;
}
.draft-head__main {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.draft-head__name {
  font-size: 18px;
  font-weight: 700;
  color: #0f172a;
}
.draft-head__arrow {
  color: #94a3b8;
  font-size: 14px;
}
.draft-head__job {
  font-size: 15px;
  font-weight: 600;
  color: #334155;
}
.draft-head__ops {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-shrink: 0;
}
.draft-grid-2 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 18px;
}
.draft-grid-auth {
  display: grid;
  grid-template-columns: minmax(0, 3fr) minmax(0, 2fr);
  gap: 0 18px;
  align-items: start;
}
.draft-inline-label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.auth-quick-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 6px;
}
.auth-pill {
  padding: 2px 10px;
  border-radius: 999px;
  border: 1px solid #dbeafe;
  background: #eff6ff;
  color: #1d4ed8;
  font-size: 12px;
  cursor: pointer;
  transition: background-color 0.15s ease;
}
.auth-pill:hover {
  background: #dbeafe;
}
.draft-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 8px;
  padding-top: 16px;
  border-top: 1px solid #f1f5f9;
}
.draft-footer__btns {
  display: flex;
  align-items: center;
  gap: 10px;
}
.draft-footer__btns :deep(.el-button + .el-button) {
  margin-left: 0;
}
@media (max-width: 720px) {
  .draft-shell { padding: 16px; }
  .draft-grid-2,
  .draft-grid-auth { grid-template-columns: 1fr; }
  .rec-topbar__right { align-items: flex-start; }
  .mini-step__line { width: 16px; margin: 0 5px; }
}

/* 双栏工作台：左 56% / 右 44% */
.rec-workspace {
  display: grid;
  grid-template-columns: minmax(0, 56fr) minmax(0, 44fr);
  gap: 18px;
  align-items: start;
}
.rec-col-left,
.rec-col-right {
  min-width: 0;
}
.rec-panel {
  padding: 16px 18px;
  border: 1px solid var(--app-border, #e5eaf2);
  border-radius: 10px;
  background: #ffffff;
  box-shadow: var(--app-shadow-sm);
}

/* 推荐理由高亮引用卡 */
.rec-note-card {
  padding: 14px 16px;
  border-radius: 8px;
  border-left: 4px solid var(--app-primary, #2563eb);
  background: var(--app-primary-soft, #eff6ff);
}
.rec-note-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px 12px;
  margin-bottom: 6px;
}
.rec-note-tag {
  font-size: 12px;
  font-weight: 700;
  color: var(--app-primary-dark, #1d4ed8);
}
.rec-note-by {
  font-size: 12px;
  color: #475569;
}
.rec-note-body {
  margin: 0;
  font-size: 14px;
  line-height: 1.7;
  color: #1e293b;
  white-space: pre-wrap;
  word-break: break-word;
}
.rec-note-share {
  margin: 8px 0 0;
  font-size: 12px;
  line-height: 1.6;
  color: #64748b;
  white-space: pre-wrap;
  word-break: break-word;
}

/* 联系方式 / 期望条 */
.rec-info-strip {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px 20px;
  margin-top: 12px;
  padding: 12px 14px;
  border-radius: 8px;
  border: 1px solid var(--app-border, #e5eaf2);
  background: #f8fafc;
}
.rec-info-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.rec-info-label {
  font-size: 12px;
  color: #64748b;
}
.rec-info-value {
  font-size: 13px;
  color: #1e293b;
  overflow-wrap: anywhere;
  word-break: break-word;
}

/* 附件下载条 */
.rec-file-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: 10px;
  padding: 10px 14px;
  border-radius: 8px;
  border: 1px solid var(--app-border, #e5eaf2);
  background: #f8fafc;
}
.rec-file-main {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.rec-file-name {
  font-size: 14px;
  font-weight: 600;
  color: #1e293b;
  overflow-wrap: anywhere;
}
.rec-file-meta {
  font-size: 12px;
  color: #64748b;
}

/* 内置 Tab */
.rec-tabs :deep(.el-tabs__header) {
  margin-bottom: 12px;
}
.rec-job-req-title {
  margin: 0 0 8px;
  font-size: 13px;
  font-weight: 600;
  color: #334155;
}
.rec-job-req-title:not(:first-child) {
  margin-top: 14px;
}

/* 右栏：情境化一键推进 */
.rec-action-card {
  padding: 14px;
  border-radius: 10px;
  border: 1px solid var(--app-border, #e5eaf2);
  background: #f8fafc;
}
.rec-action-buttons {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.rec-action-buttons :deep(.el-button) {
  margin-left: 0;
}
.rec-note-switch {
  margin-left: 4px !important;
}
.rec-action-form {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.rec-action-foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.rec-action-hint {
  font-size: 12px;
  line-height: 1.5;
  color: #94a3b8;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 温和结果条 */
.rec-result-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 10px;
  padding: 10px 14px;
  border-radius: 8px;
  font-size: 13px;
  line-height: 1.6;
}
.rec-result-bar.is-passed {
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  color: #166534;
}
.rec-result-bar.is-rejected {
  background: #fff7ed;
  border: 1px solid #fed7aa;
  color: #9a3412;
}
.rec-result-title {
  font-weight: 700;
  flex-shrink: 0;
}
.rec-result-detail {
  color: #475569;
  overflow-wrap: anywhere;
  word-break: break-word;
}
.rec-reopen-btn {
  margin-left: auto;
  padding: 0 4px;
  height: auto;
  flex-shrink: 0;
}
.draft-delete-btn {
  margin-left: auto !important;
}

/* 反馈时间轴 */
.rec-timeline {
  min-height: 60px;
  padding-top: 4px;
}
.rec-tl-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
}
.rec-tl-actor {
  font-size: 13px;
  font-weight: 600;
  color: #334155;
}
.rec-tl-content {
  margin: 0;
  font-size: 13px;
  line-height: 1.7;
  color: #1e293b;
  white-space: pre-wrap;
  word-break: break-word;
}

@media (max-width: 1024px) {
  .rec-workspace {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 640px) {
  .rec-header {
    padding: 14px 16px;
  }
  .rec-header-side {
    flex-basis: 100%;
  }
  .rec-action-hint {
    white-space: normal;
  }
}
</style>
