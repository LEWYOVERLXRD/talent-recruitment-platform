<template>
  <div class="match-panel">
    <div class="panel-bar">
      <el-button v-if="canGenerate" type="primary" :disabled="running || optionsLoading" @click="openGenerate">
        <el-icon class="btn-icon"><MagicStick /></el-icon>生成匹配
      </el-button>
    </div>

    <!-- 历史匹配卡片列表 -->
    <div class="match-list" v-loading="loading">
      <article v-for="row in matches" :key="row.id" class="match-card">
        <div
          class="score-badge"
          :class="`score-badge--${scoreLevel(row.match_score)}`"
          :title="row.match_score == null ? '未给出' : `匹配得分 ${row.match_score}`"
        >
          <span v-if="row.match_score != null">{{ row.match_score }}</span>
          <span v-else>—</span>
        </div>
        <div class="match-card__main">
          <div class="match-card__title">{{ row.job_title || '岗位信息暂缺' }}</div>
          <div class="match-card__meta">
            <span>{{ row.resume_name || '未命名简历' }}</span>
            <span v-if="row.model_used" class="model-mini">AI 分析</span>
          </div>
          <div class="match-card__time">{{ fmt(row.created_at) }}</div>
        </div>
        <el-button link type="primary" @click="openDetail(row)">查看详情</el-button>
      </article>
    </div>

    <el-pagination
      v-if="total > size"
      class="pager"
      layout="prev, pager, next, total"
      :total="total"
      :page-size="size"
      :current-page="page"
      @current-change="onPage"
    />
    <el-empty v-if="!loading && matches.length === 0" description="暂无匹配记录" />

    <!-- 生成匹配弹窗 -->
    <el-dialog
      v-model="genVisible"
      title="生成匹配"
      width="min(560px, calc(100vw - 32px))"
      :close-on-click-modal="!running"
      :close-on-press-escape="!running"
      :show-close="!running"
    >
      <el-form label-width="90px" v-loading="optionsLoading">
        <el-form-item label="目标岗位" required>
          <el-select v-model="form.job_id" filterable placeholder="选择目标岗位" style="width: 100%">
            <el-option
              v-for="j in jobOptions"
              :key="j.id"
              :label="j.title || '未命名岗位'"
              :value="j.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="简历版本" required>
          <el-select v-model="form.resume_id" filterable placeholder="选择简历版本" style="width: 100%">
            <el-option
              v-for="r in resumeOptions"
              :key="r.id"
              :label="r.original_name ? `第 ${r.version} 版 · ${r.original_name}` : `第 ${r.version} 版`"
              :value="r.id"
              :disabled="r.parse_status !== 'success'"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <div class="gen-tip">
        结果仅供参考，不自动改变推荐状态。
      </div>
      <p v-if="running" class="gen-wait-tip">AI 正在综合岗位要求与候选人履历分析，通常需 10–30 秒，请耐心等待…</p>
      <template #footer>
        <el-button :disabled="running" @click="genVisible = false">取消</el-button>
        <el-button type="primary" :loading="running" :disabled="optionsLoading" @click="submitGenerate">执行匹配</el-button>
      </template>
    </el-dialog>

    <!-- 匹配详情：可解释评估计分卡 -->
    <el-dialog
      v-model="detailVisible"
      title="AI 人岗匹配评估"
      width="min(880px, calc(100vw - 32px))"
      top="5vh"
    >
      <div v-loading="detailLoading" class="detail-body">
        <template v-if="detail">
          <el-alert v-if="historicalVersion" class="mb" type="warning" :closable="false"
            title="岗位要求已更新，此结果基于更新前的要求生成。" />

          <!-- 顶部：环形得分仪表盘 + 概览 -->
          <div class="scorecard-top">
            <div class="gauge">
              <svg viewBox="0 0 100 100" class="gauge__svg" aria-hidden="true">
                <circle class="gauge__track" cx="50" cy="50" r="42" />
                <circle
                  class="gauge__arc"
                  cx="50"
                  cy="50"
                  r="42"
                  transform="rotate(-90 50 50)"
                  :stroke="gaugeColor"
                  :stroke-dasharray="GAUGE_C"
                  :stroke-dashoffset="gaugeOffset"
                />
              </svg>
              <div class="gauge__center">
                <template v-if="detail.match_score != null">
                  <b :style="{ color: gaugeColor }">{{ detail.match_score }}</b>
                  <span class="gauge__total">/100</span>
                </template>
                <span v-else class="gauge__na">未给出</span>
              </div>
            </div>
            <div class="scorecard-facts">
              <span v-if="detail.model_used" class="ai-badge">AI 分析</span>
              <div class="fact-row">
                <span class="fact-label">目标岗位</span>
                <span class="fact-value">{{ detail.job_title || '岗位信息暂缺' }}</span>
              </div>
              <div class="fact-row">
                <span class="fact-label">简历</span>
                <span class="fact-value">{{ detailResumeName }}</span>
              </div>
              <div class="fact-row">
                <span class="fact-label">执行人 / 时间</span>
                <span class="fact-value">
                  {{ detail.executed_by_name || '系统成员' }} · {{ fmt(detail.created_at) }}
                </span>
              </div>
            </div>
          </div>

          <!-- 中部：结构化字段存在时红绿双栏对比，否则单张分析卡 -->
          <div v-if="hasStructured" class="duo">
            <section class="point-card point-card--match">
              <h4 class="point-card__title">核心匹配点</h4>
              <ul v-if="matchPointList.length" class="point-list">
                <li v-for="(p, i) in matchPointList" :key="i">{{ p }}</li>
              </ul>
              <p v-else class="point-empty">—</p>
            </section>
            <section class="point-card point-card--gap">
              <h4 class="point-card__title">差距与风险</h4>
              <ul v-if="mismatchPointList.length" class="point-list">
                <li v-for="(p, i) in mismatchPointList" :key="i">{{ p }}</li>
              </ul>
              <p v-else class="point-empty">—</p>
            </section>
          </div>
          <section v-else class="point-card point-card--match">
            <h4 class="point-card__title">匹配分析</h4>
            <pre class="point-text">{{ detail.analysis_text ?? '—' }}</pre>
          </section>

          <!-- 抽取技能依据：模型匹配时提取的关键技能 -->
          <section v-if="extractedSkillList.length" class="skill-evidence">
            <h4 class="skill-evidence__title">抽取技能依据</h4>
            <div class="skill-evidence__tags">
              <span v-for="(s, i) in extractedSkillList" :key="i" class="skill-evidence__tag">{{ s }}</span>
            </div>
          </section>

          <!-- 底部：AI 建议追问问题 -->
          <section v-if="detail.questions_to_ask" class="ask-card">
            <div class="ask-card__head">
              <h4 class="ask-card__title">AI 建议追问问题</h4>
              <el-button size="small" type="primary" plain @click="copyQuestions">
                <el-icon class="btn-icon"><CopyDocument /></el-icon>一键复制
              </el-button>
            </div>
            <ol v-if="questionList.length" class="ask-list">
              <li v-for="(q, i) in questionList" :key="i">{{ q }}</li>
            </ol>
            <p v-else class="point-text">{{ detail.questions_to_ask }}</p>
          </section>

          <!-- 原始分析详情（折叠技术信息） -->
          <el-collapse class="raw-collapse">
            <el-collapse-item title="查看原始分析详情" name="raw">
              <div class="raw-block">
                <h5 class="raw-title">匹配要点</h5>
                <pre class="block">{{ detail.match_points ?? '—' }}</pre>
              </div>
              <div class="raw-block">
                <h5 class="raw-title">差距与风险</h5>
                <pre class="block">{{ detail.mismatch_points ?? '—' }}</pre>
              </div>
              <div class="raw-block">
                <h5 class="raw-title">建议追问</h5>
                <pre class="block">{{ detail.questions_to_ask ?? '—' }}</pre>
              </div>
              <div class="raw-block">
                <h5 class="raw-title">分析全文</h5>
                <pre class="block">{{ detail.analysis_text ?? '—' }}</pre>
              </div>
              <div v-if="detail.input_snapshot?.system_prompt" class="raw-block">
                <h5 class="raw-title">分析技术详情</h5>
                <pre class="block">{{ detail.input_snapshot.system_prompt }}{{ '\n\n' }}{{ detail.input_snapshot.user_prompt }}</pre>
              </div>
              <div class="raw-block">
                <h5 class="raw-title">原始记录数据</h5>
                <pre v-if="detail.input_snapshot" class="block">{{ JSON.stringify(detail.input_snapshot, null, 2) }}</pre>
                <el-empty v-else description="早期记录未保存分析详情" :image-size="60" />
              </div>
            </el-collapse-item>
          </el-collapse>
          <div class="gen-tip detail-tip">结果仅供参考，不自动改变推荐状态。</div>
        </template>
      </div>
      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, onBeforeUnmount, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { listMatches, getMatch, runMatch } from '@/api/match'
import { listAssignments } from '@/api/assignment'
import { getJob } from '@/api/job'
import { allResumeVersions } from '@/api/resume'

const props = defineProps({
  candidate: { type: Object, required: true },
  canGenerate: { type: Boolean, default: false },
})
const emit = defineEmits(['access-lost'])
let active = true
let listSequence = 0
let detailSequence = 0
let optionSequence = 0

const loading = ref(false)
const matches = ref([])
const page = ref(1)
const size = ref(20)
const total = ref(0)

const genVisible = ref(false)
const running = ref(false)
const form = reactive({ job_id: null, resume_id: null })
const jobOptions = ref([])
const resumeOptions = ref([])
const optionsLoading = ref(false)

const detailVisible = ref(false)
const detailLoading = ref(false)
const detail = ref(null)
const currentJobVersion = ref(null)
const historicalVersion = computed(() => detail.value?.job_version != null &&
  currentJobVersion.value != null && detail.value.job_version !== currentJobVersion.value)

// 得分分级：>=80 绿 / 60-79 琥珀 / <60 红 / 未给出 灰，列表徽章与详情仪表盘共用
const SCORE_COLORS = { high: '#16a34a', mid: '#d97706', low: '#dc2626', none: '#94a3b8' }
function scoreLevel(score) {
  if (score == null) return 'none'
  if (score >= 80) return 'high'
  if (score >= 60) return 'mid'
  return 'low'
}

// 后端把模型输出的数组用中文分号连接落库，这里按分号还原逐条展示；拆不开则视为整段文本
function splitPoints(text) {
  if (!text) return []
  return String(text).split('；').map((s) => s.trim()).filter(Boolean)
}

const hasStructured = computed(() => detail.value?.match_points != null || detail.value?.mismatch_points != null)
const detailResumeName = computed(() => {
  const d = detail.value
  if (!d) return '—'
  if (d.resume_name) return d.resume_name
  if (d.resume_id != null) return '未命名简历'
  return '早期记录未保存简历信息'
})
const matchPointList = computed(() => splitPoints(detail.value?.match_points))
const mismatchPointList = computed(() => splitPoints(detail.value?.mismatch_points))
const questionList = computed(() => splitPoints(detail.value?.questions_to_ask))
// 抽取技能依据：兼容数组与分号连接字符串（后端落库为分号串）
const extractedSkillList = computed(() => {
  const raw = detail.value?.extracted_skills
  if (Array.isArray(raw)) return raw.map((s) => String(s).trim()).filter(Boolean)
  return splitPoints(raw)
})

// 环形得分仪表盘：周长固定，进度环用 stroke-dashoffset 表达百分比
const GAUGE_R = 42
const GAUGE_C = 2 * Math.PI * GAUGE_R
const gaugeAnimated = ref(false)
const gaugeColor = computed(() => SCORE_COLORS[scoreLevel(detail.value?.match_score)])
const gaugeOffset = computed(() => {
  const score = detail.value?.match_score
  if (score == null || !gaugeAnimated.value) return GAUGE_C
  const clamped = Math.min(Math.max(score, 0), 100)
  return GAUGE_C * (1 - clamped / 100)
})

async function copyQuestions() {
  const text = questionList.value.length ? questionList.value.join('\n') : detail.value?.questions_to_ask
  if (!text) return
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制')
  } catch {
    ElMessage.error('复制失败，请手动选择复制')
  }
}

function reportError(error) {
  if (!active) return
  ElMessage.error(error.message || error)
  if ([401, 403, 404].includes(error.status)) {
    matches.value = []; total.value = 0; detail.value = null
    jobOptions.value = []; resumeOptions.value = []
    genVisible.value = detailVisible.value = false
    emit('access-lost')
  }
}

function fmt(t) {
  return t ? String(t).replace('T', ' ').slice(0, 19) : '—'
}

async function loadMatches() {
  const request = ++listSequence
  loading.value = true
  try {
    const data = await listMatches({
      candidate_id: props.candidate.id,
      page: page.value,
      size: size.value,
    })
    if (!active || request !== listSequence) return
    matches.value = data.items || []
    total.value = data.total || 0
  } catch (e) {
    if (!active || request !== listSequence) return
    reportError(e)
    matches.value = []
    total.value = 0
  } finally {
    if (active && request === listSequence) loading.value = false
  }
}

function onPage(p) {
  page.value = p
  loadMatches()
}

async function loadResumeOptions() {
  try {
    const data = await allResumeVersions(props.candidate.id)
    if (active) resumeOptions.value = data
  } catch (e) {
    reportError(e)
    resumeOptions.value = []
  }
}

async function loadJobOptions() {
  jobOptions.value = []
  try {
    const assignments = await listAssignments()
    const accepted = (assignments || []).filter(
      (a) =>
        a.status === 'active' &&
        a.has_current_authorization &&
        a.provider_id === props.candidate.provider_id,
    )
    const jobs = []
    for (const a of accepted) {
      try {
        const job = await getJob(a.job_id)
        if (job.status === 'open' && job.confirmed_at && job.version === a.job_version) {
          jobs.push(job)
        }
      } catch {
        // 无权限或已失效的岗位跳过
      }
    }
    if (active) jobOptions.value = jobs
  } catch (e) {
    reportError(e)
    jobOptions.value = []
  }
}

async function openGenerate() {
  if (running.value || optionsLoading.value || !props.canGenerate) return
  form.job_id = null
  form.resume_id = null
  genVisible.value = true
  await loadOptions()
  // 自动默认选中已识别正文的主简历（或第一份已识别简历）
  const parsed = resumeOptions.value.filter((r) => r.parse_status === 'success')
  const preferred = parsed.find((r) => r.is_primary) || parsed[0]
  if (preferred) form.resume_id = preferred.id
}

async function loadOptions() {
  const request = ++optionSequence
  optionsLoading.value = true
  jobOptions.value = []; resumeOptions.value = []
  try {
    await Promise.all([loadJobOptions(), loadResumeOptions()])
  } finally {
    if (request === optionSequence) optionsLoading.value = false
  }
}

async function submitGenerate() {
  if (running.value || optionsLoading.value || !props.canGenerate) return
  if (!form.job_id) {
    ElMessage.warning('请选择目标岗位')
    return
  }
  if (!form.resume_id) {
    ElMessage.warning('请选择简历版本')
    return
  }
  const job = jobOptions.value.find((j) => j.id === form.job_id)
  const resume = resumeOptions.value.find((r) => r.id === form.resume_id)
  if (!job || !resume) {
    ElMessage.warning('岗位或简历版本已失效，请重新选择')
    return
  }
  running.value = true
  try {
    await runMatch({
      job_id: job.id,
      candidate_id: props.candidate.id,
      resume_id: resume.id,
      expected_job_version: job.version,
      expected_skill_revision: resume.skill_revision,
    })
    if (!active) return
    ElMessage.success('匹配完成')
    genVisible.value = false
    page.value = 1
    await loadMatches()
  } catch (e) {
    reportError(e)
    // 冲突/失效后刷新版本与岗位上下文，重置旧选择，避免重复提交过期输入
    form.job_id = null
    form.resume_id = null
    genVisible.value = false
    await loadMatches()
  } finally {
    running.value = false
  }
}

async function openDetail(row) {
  const request = ++detailSequence
  detailVisible.value = true
  detailLoading.value = true
  detail.value = null
  currentJobVersion.value = null
  gaugeAnimated.value = false
  try {
    const data = await getMatch(row.id)
    const job = await getJob(row.job_id).catch(() => null)
    if (!active || request !== detailSequence) return
    detail.value = data
    currentJobVersion.value = job?.version ?? null
    // 下一帧再填充进度环，触发 stroke-dashoffset 过渡动画
    requestAnimationFrame(() => {
      if (active && request === detailSequence) gaugeAnimated.value = true
    })
  } catch (e) {
    if (request === detailSequence) reportError(e)
  } finally {
    if (active && request === detailSequence) detailLoading.value = false
  }
}

onMounted(loadMatches)
defineExpose({ refresh: loadMatches })
onBeforeUnmount(() => { active = false; ++listSequence; ++detailSequence; ++optionSequence })
</script>

<style scoped>
.panel-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 14px;
}
.btn-icon {
  margin-right: 6px;
}
.mb {
  margin-bottom: 12px;
}
.pager {
  margin-top: 14px;
  justify-content: flex-end;
}
.gen-tip {
  color: #909399;
  font-size: 12px;
  line-height: 1.6;
}
.detail-tip {
  margin-top: 12px;
  color: #b0b6c0;
}
.gen-wait-tip {
  margin: 8px 0 0;
  color: var(--app-ai-text, #5b21b6);
  font-size: 12px;
  line-height: 1.6;
}

/* 详情：抽取技能依据标签 */
.skill-evidence {
  background: var(--app-ai-soft, #f5f3ff);
  border: 1px solid var(--app-ai-border, #ddd6fe);
  border-radius: 12px;
  padding: 16px 18px;
  margin-bottom: 14px;
}
.skill-evidence__title {
  margin: 0 0 10px;
  font-size: 14px;
  font-weight: 600;
  color: var(--app-ai-text, #5b21b6);
}
.skill-evidence__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.skill-evidence__tag {
  padding: 2px 10px;
  border-radius: 999px;
  background: var(--app-surface, #fff);
  border: 1px solid var(--app-ai-border, #ddd6fe);
  color: var(--app-ai-text, #5b21b6);
  font-size: 12px;
  font-weight: 500;
  line-height: 1.7;
  overflow-wrap: anywhere;
}

/* 历史匹配卡片列表 */
.match-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 60px;
}
.match-card {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  padding: 14px 18px;
  background: var(--app-surface);
  border: 1px solid var(--app-border);
  border-radius: 12px;
  box-shadow: var(--app-shadow-sm);
  transition: box-shadow 0.2s ease, transform 0.2s ease;
}
.match-card:hover {
  box-shadow: var(--app-shadow-md);
  transform: translateY(-1px);
}
.score-badge {
  width: 42px;
  height: 42px;
  border-radius: 50%;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 14px;
  font-weight: 700;
  color: #fff;
  background: #94a3b8;
  border: 3px solid #e2e8f0;
  font-variant-numeric: tabular-nums;
  line-height: 1;
}
.score-badge--high {
  background: #16a34a;
  border-color: #dcfce7;
}
.score-badge--mid {
  background: #d97706;
  border-color: #fef3c7;
}
.score-badge--low {
  background: #dc2626;
  border-color: #fee2e2;
}
.score-badge--none {
  background: #cbd5e1;
  border-color: #f1f5f9;
  color: #64748b;
  font-size: 15px;
}
.match-card__main {
  flex: 1;
  min-width: 220px;
}
.match-card__title {
  font-size: 14px;
  font-weight: 600;
  color: var(--app-text-title);
  line-height: 1.4;
}
.match-card__meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 4px;
  font-size: 12px;
  color: #94a3b8;
}
.model-mini {
  font-family: ui-monospace, SFMono-Regular, Consolas, 'Courier New', monospace;
  color: #5b21b6;
  background: #f5f3ff;
  border: 1px solid #ddd6fe;
  border-radius: 999px;
  padding: 0 8px;
  font-size: 11px;
  max-width: 220px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.match-card__time {
  margin-top: 2px;
  font-size: 12px;
  color: #94a3b8;
}

/* 详情：顶部得分仪表盘 + 概览 */
.detail-body {
  min-height: 120px;
}
.scorecard-top {
  display: flex;
  align-items: center;
  gap: 28px;
  flex-wrap: wrap;
  padding: 18px 22px;
  margin-bottom: 14px;
  background: linear-gradient(180deg, #fbfcfe, #ffffff);
  border: 1px solid var(--app-border);
  border-radius: 12px;
}
.gauge {
  position: relative;
  width: 148px;
  height: 148px;
  flex-shrink: 0;
}
.gauge__svg {
  width: 100%;
  height: 100%;
}
.gauge__track {
  fill: none;
  stroke: #e5eaf2;
  stroke-width: 10;
}
.gauge__arc {
  fill: none;
  stroke-width: 10;
  stroke-linecap: round;
  transition: stroke-dashoffset 0.9s cubic-bezier(0.22, 1, 0.36, 1);
}
.gauge__center {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
}
.gauge__center b {
  font-size: 30px;
  font-weight: 700;
  line-height: 1;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.02em;
}
.gauge__total {
  font-size: 12px;
  color: #94a3b8;
}
.gauge__na {
  font-size: 14px;
  font-weight: 500;
  color: #94a3b8;
}
.scorecard-facts {
  flex: 1;
  min-width: 220px;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 9px;
}
.fact-row {
  display: flex;
  align-items: baseline;
  gap: 10px;
  font-size: 13px;
}
.fact-label {
  flex-shrink: 0;
  min-width: 66px;
  color: #94a3b8;
}
.fact-value {
  color: var(--app-text-body);
  font-weight: 500;
  overflow-wrap: anywhere;
}

/* 详情：红绿双栏对比 */
.duo {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 14px;
  margin-bottom: 14px;
}
.point-card {
  border-radius: 12px;
  padding: 16px 18px;
  border: 1px solid transparent;
}
.point-card--match {
  background: #f0fdf4;
  border-color: #dcfce7;
}
.point-card--gap {
  background: #fffbeb;
  border-color: #fef3c7;
}
.point-card__title {
  margin: 0 0 10px;
  font-size: 14px;
  font-weight: 600;
}
.point-card--match .point-card__title {
  color: #15803d;
}
.point-card--gap .point-card__title {
  color: #b45309;
}
.point-list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.point-list li {
  position: relative;
  padding-left: 18px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--app-text-body);
}
.point-card--match .point-list li::before {
  content: '✓';
  position: absolute;
  left: 0;
  color: #16a34a;
  font-weight: 700;
}
.point-card--gap .point-list li::before {
  content: '!';
  position: absolute;
  left: 2px;
  color: #d97706;
  font-weight: 700;
}
.point-empty {
  margin: 0;
  color: #94a3b8;
  font-size: 13px;
}
.point-text {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: inherit;
  font-size: 13px;
  line-height: 1.7;
  color: var(--app-text-body);
}

/* 详情：AI 建议追问问题 */
.ask-card {
  background: #eff6ff;
  border: 1px solid #2563eb;
  border-radius: 12px;
  padding: 16px 18px;
  margin-bottom: 14px;
}
.ask-card__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}
.ask-card__title {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: #1d4ed8;
}
.ask-list {
  margin: 0;
  padding-left: 20px;
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.ask-list li {
  font-size: 13px;
  line-height: 1.6;
  color: #1e3a8a;
}

/* 详情：原始字段折叠区（弱化收拢） */
.raw-collapse {
  border-top: none;
}
.raw-collapse :deep(.el-collapse-item__header) {
  height: 36px;
  line-height: 36px;
  font-size: 12px;
  font-weight: 400;
  color: #a0a6b0;
  background: transparent;
}
.raw-collapse :deep(.el-collapse-item__wrap) {
  border-bottom: none;
}
.raw-block {
  margin-bottom: 12px;
}
.raw-block:last-child {
  margin-bottom: 0;
}
.raw-title {
  margin: 0 0 6px;
  font-size: 12px;
  font-weight: 600;
  color: var(--app-muted);
}
.block {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  background: #f5f7fa;
  padding: 12px;
  border-radius: 8px;
  font-size: 13px;
  line-height: 1.7;
  max-height: 40vh;
  overflow: auto;
}

@media (max-width: 800px) {
  .scorecard-top {
    flex-direction: column;
    align-items: center;
  }
  .scorecard-facts {
    width: 100%;
  }
}
</style>
