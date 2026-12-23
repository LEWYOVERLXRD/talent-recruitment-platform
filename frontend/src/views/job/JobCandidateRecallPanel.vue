<template>
  <el-card v-if="canRecall" shadow="never" class="recall-card">
    <template #header>
      <div class="recall-head">
        <span class="ai-badge">AI 智能推荐</span>
        <h4 class="card-title">智能候选人推荐（以岗找人）</h4>
      </div>
    </template>

    <!-- 顶部工具条：推荐方式分段器 + 推荐人数选择 + 主按钮 -->
    <div class="recall-toolbar">
      <div class="recall-controls">
        <div class="recall-control">
          <span class="recall-control__label">推荐方式</span>
          <el-segmented v-model="mode" :options="MODE_OPTIONS" />
        </div>
        <div class="recall-control">
          <span class="recall-control__label">推荐人数</span>
          <el-radio-group v-model="topK">
            <el-radio-button v-for="k in TOP_K_OPTIONS" :key="k" :value="k">推荐 {{ k }} 人</el-radio-button>
          </el-radio-group>
        </div>
      </div>
      <el-button type="primary" :loading="running" @click="runRecall">
        <el-icon class="btn-icon"><MagicStick /></el-icon>开始推荐
      </el-button>
    </div>

    <p v-if="running" class="recall-wait-tip">AI 正在从可访问的候选人中筛选匹配人选，通常几秒内完成…</p>

    <!-- 错误态：展示后端错误信息，可直接重新点击「开始推荐」重试 -->
    <el-alert v-if="error" class="recall-error" type="error" :title="error" :closable="false" show-icon />

    <!-- 推荐结果摘要条：引擎状态 + 岗位关键词 -->
    <div v-if="result" class="recall-summary">
      <div class="recall-summary__line">
        <span class="status-pill status-pill--info">{{ modeText(result.mode) }}</span>
        <span class="recall-summary__stat">
          已从候选人库为您推荐 {{ result.items?.length ?? 0 }} 位匹配人选
        </span>
      </div>
      <div v-if="keywordPills.length" class="recall-keywords">
        <span class="recall-keywords__label">岗位关键词</span>
        <span v-for="kw in keywordPills" :key="kw" class="recall-keyword">{{ kw }}</span>
        <span
          v-if="keywordExtra > 0"
          class="recall-keyword recall-keyword--more"
          :title="keywordRest.join('、')"
        >+{{ keywordExtra }}</span>
      </div>
    </div>

    <!-- 推荐结果卡片流（按排名） -->
    <div v-if="result" class="recall-results">
      <article v-for="(row, index) in result.items || []" :key="row.candidate_id" class="recall-item">
        <span class="recall-rank" :class="{ 'recall-rank--top': index < 3 }">{{ index + 1 }}</span>

        <!-- 左侧：候选人基础画像 -->
        <div class="recall-item__info">
          <div class="recall-name">{{ row.candidate_name }}</div>
          <p class="recall-line">
            <span class="recall-line__label">现职</span>
            {{ row.current_position || '未填写' }}<template v-if="row.current_company"> · {{ row.current_company }}</template>
          </p>
          <p class="recall-line">
            <span class="recall-line__label">背景</span>
            {{ row.years_of_experience != null ? `${row.years_of_experience} 年经验` : '经验未填' }} · {{ row.education || '学历未填' }} · 期望 {{ row.expected_location || '不限' }}
          </p>
        </div>

        <!-- 中部：综合匹配度徽章 + 三项进度条 + 命中技能标签 + 推荐理由 -->
        <div class="recall-item__eval">
          <div
            class="recall-score"
            :class="`recall-score--${scoreLevel(row.hybrid_score)}`"
            :title="`综合匹配度 ${fmtScore(row.hybrid_score)}`"
          >
            <b>{{ fmtScore(row.hybrid_score) }}</b>
            <span>综合匹配度</span>
          </div>
          <div class="recall-eval__main">
            <div class="recall-bars">
              <div class="recall-bar">
                <span class="recall-bar__label">语义匹配</span>
                <div class="recall-bar__track"><i class="recall-bar__fill recall-bar__fill--semantic" :style="{ width: pct(row.semantic_score) }"></i></div>
                <em class="recall-bar__value">{{ fmtScore(row.semantic_score) }}</em>
              </div>
              <div class="recall-bar">
                <span class="recall-bar__label">技能匹配</span>
                <div class="recall-bar__track"><i class="recall-bar__fill recall-bar__fill--skill" :style="{ width: pct(row.skill_score) }"></i></div>
                <em class="recall-bar__value">{{ fmtScore(row.skill_score) }}</em>
              </div>
              <div class="recall-bar">
                <span class="recall-bar__label">基础条件</span>
                <div class="recall-bar__track"><i class="recall-bar__fill recall-bar__fill--meta" :style="{ width: pct(row.meta_score) }"></i></div>
                <em class="recall-bar__value">{{ fmtScore(row.meta_score) }}</em>
              </div>
            </div>
            <div class="recall-skills">
              <span
                v-for="s in row.matched_confirmed_skills || []"
                :key="`c-${s}`"
                class="skill-tag skill-tag--confirmed"
                :title="`已确认技能：${s}`"
              ><i class="skill-tag__flag">已确认</i>{{ s }}</span>
              <span
                v-for="s in row.matched_unreviewed_skills || []"
                :key="`u-${s}`"
                class="skill-tag skill-tag--unreviewed"
                :title="`待确认技能：${s}`"
              ><i class="skill-tag__flag">待确认</i>{{ s }}</span>
              <span
                v-for="s in row.excluded_rejected_skills || []"
                :key="`r-${s}`"
                class="skill-tag skill-tag--rejected"
                :title="`已排除技能：${s}`"
              ><i class="skill-tag__flag">已排除</i>{{ s }}</span>
            </div>
            <p class="recall-reason">{{ row.reason_summary }}</p>
          </div>
        </div>

        <!-- 右侧：档案查看 + 发起推荐 + 直达 AI 深度匹配 -->
        <div class="recall-item__actions">
          <el-button plain @click="goProfile(row)">查看档案</el-button>
          <template v-if="userStore.isHeadhunter">
            <el-button
              type="success"
              plain
              :loading="recommendingId === row.candidate_id"
              :disabled="recommendDisabled || recommendingId != null"
              :title="recommendTitle"
              @click="startRecommendation(row)"
            >发起推荐</el-button>
            <span
              v-if="!assignmentLoading && !effectiveAssignmentId"
              class="recall-action-tip"
            >本岗位暂无有效承接</span>
          </template>
          <el-button type="primary" @click="goMatch(row)">AI 深度匹配</el-button>
        </div>
      </article>

      <!-- 候选人池为空：引导去候选人管理建档 -->
      <el-empty v-if="!(result.items?.length)" description="暂无可推荐的候选人，可先到候选人管理中建档">
        <el-button type="primary" plain @click="router.push({ name: 'Candidates' })">去候选人管理建档</el-button>
      </el-empty>

      <!-- 推荐引导 -->
      <p v-if="result.items?.length" class="recall-guide">
        找到合适人选后，可直接点击右侧「发起推荐」，或进入候选人档案发起推荐交付。
      </p>
    </div>

    <!-- 未触发时引导空态 -->
    <el-empty
      v-if="!result && !error && !running"
      description="点击「开始推荐」，根据岗位要求从候选人库中为您推荐匹配人选"
    />
  </el-card>
</template>

<script setup>
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { recallJobCandidates } from '@/api/job'
import { listAssignments } from '@/api/assignment'
import { createRecommendation } from '@/api/recommendation'
import { useUserStore } from '@/stores/user'

const props = defineProps({
  jobId: { type: Number, required: true },
  canRecall: { type: Boolean, default: false },
  // 可选：由父页面直接传入本岗位当前有效承接 ID；未传时自动查找 active 承接
  assignmentId: { type: Number, default: null },
})

const router = useRouter()
const userStore = useUserStore()

// 推荐模式：智能推荐（语义 + 已确认技能 + 基础条件）/ 语义匹配 / 关键词匹配
const MODE_OPTIONS = [
  { label: '智能推荐', value: 'hybrid' },
  { label: '语义匹配', value: 'semantic' },
  { label: '关键词匹配', value: 'lexical' },
]
const MODE_TEXT = { hybrid: '智能推荐', semantic: '语义匹配', lexical: '关键词匹配' }
const TOP_K_OPTIONS = [5, 10, 20]

const mode = ref('hybrid')
const topK = ref(10)
const running = ref(false)
const error = ref('')
const result = ref(null)
let recallSequence = 0
let active = true

// 引擎标识：本机语义引擎 → 浅灰小字；关键词降级 → 同样轻量展示，技术细节收进 hover 提示
const backendLabel = computed(() =>
  result.value?.retrieval_backend === 'bge_local' ? '本机语义引擎' : '关键词匹配引擎',
)
const backendTitle = computed(() =>
  result.value?.retrieval_backend === 'bge_local'
    ? '本机语义模型 BGE-small-zh-v1.5'
    : '关键词检索（降级方案）',
)

// 岗位关键词 pill（最多展示前 8 个，其余以 +N 折叠）
const keywordPills = computed(() => (result.value?.job_keywords || []).slice(0, 8))
const keywordExtra = computed(() => Math.max((result.value?.job_keywords || []).length - 8, 0))
const keywordRest = computed(() => (result.value?.job_keywords || []).slice(8))

// 耗时展示为秒（保留 1 位小数，如 0.2秒）
const elapsedText = computed(() => {
  const sec = (Number(result.value?.elapsed_ms) || 0) / 1000
  return `${sec.toFixed(1)}秒`
})
const engineText = computed(() => `${backendLabel.value} · ${elapsedText.value}`)

function modeText(m) {
  return MODE_TEXT[m] || m || '-'
}

// 综合得分分级配色：>=80 绿 / 60-79 琥珀 / <60 红
function scoreLevel(score) {
  if (score == null) return 'none'
  if (score >= 80) return 'high'
  if (score >= 60) return 'mid'
  return 'low'
}

// 分值统一保留 1 位小数展示
function fmtScore(score) {
  return Number(score ?? 0).toFixed(1)
}

// 进度条宽度：得分 clamp 到 0-100
function pct(score) {
  return `${Math.min(Math.max(Number(score) || 0, 0), 100)}%`
}

// 执行召回：候选人池的权限过滤由后端完成，失败展示错误信息可重试
async function runRecall() {
  if (running.value || !props.canRecall) return
  const sequence = ++recallSequence
  running.value = true
  error.value = ''
  try {
    const data = await recallJobCandidates(props.jobId, { top_k: topK.value, mode: mode.value })
    if (!active || sequence !== recallSequence) return
    result.value = data
    if (!data.items?.length) ElMessage.warning('候选人库暂无候选人，可先去候选人管理中建档')
  } catch (e) {
    if (!active || sequence !== recallSequence) return
    result.value = null
    error.value = e?.message || String(e)
  } finally {
    if (active && sequence === recallSequence) running.value = false
  }
}

// 查看候选人档案
function goProfile(row) {
  router.push(`/candidates/${row.candidate_id}`)
}

// 直达该候选人的「AI 人岗匹配」Tab 做深度匹配
function goMatch(row) {
  router.push(`/candidates/${row.candidate_id}?tab=matches`)
}

// ===== 发起推荐：优先使用父组件传入的 assignmentId，否则按需查找本岗位有效 active 承接 =====
const propAssignmentId = computed(() => {
  const id = Number(props.assignmentId)
  return Number.isFinite(id) && id > 0 ? id : null
})
const autoAssignmentId = ref(null)
const assignmentLoading = ref(false)
let assignmentLoadedJobId = null
let assignmentSequence = 0

const effectiveAssignmentId = computed(() => propAssignmentId.value || autoAssignmentId.value)
const recommendDisabled = computed(() => assignmentLoading.value || !effectiveAssignmentId.value)
const recommendTitle = computed(() => {
  if (assignmentLoading.value) return '正在确认本岗位承接状态'
  if (!effectiveAssignmentId.value) return '仅本岗位存在有效承接时可发起推荐'
  return '创建推荐草稿并进入推荐详情'
})

async function ensureActiveAssignment() {
  // 已由父组件传入有效 ID，直接复用；非猎头不需要发起推荐
  if (!userStore.isHeadhunter || propAssignmentId.value) return
  if (assignmentLoadedJobId === props.jobId) return
  const jobId = props.jobId
  const sequence = ++assignmentSequence
  assignmentLoadedJobId = jobId
  assignmentLoading.value = true
  autoAssignmentId.value = null
  try {
    const assignments = await listAssignments()
    if (!active || sequence !== assignmentSequence || jobId !== props.jobId) return
    const found = (assignments || []).find(
      (item) =>
        Number(item?.job_id) === Number(jobId) &&
        item?.status === 'active' &&
        item?.has_current_authorization,
    )
    autoAssignmentId.value = found?.id ?? null
  } catch {
    if (active && sequence === assignmentSequence) autoAssignmentId.value = null
  } finally {
    if (active && sequence === assignmentSequence) assignmentLoading.value = false
  }
}

const recommendingId = ref(null)

async function startRecommendation(row) {
  if (recommendingId.value != null) return
  if (!userStore.isHeadhunter) {
    ElMessage.warning('仅猎头账号可发起推荐')
    return
  }
  if (assignmentLoading.value) return
  const aid = effectiveAssignmentId.value
  if (!aid) {
    ElMessage.warning('本岗位暂无有效承接，暂不能发起推荐')
    return
  }
  const candidateId = row?.candidate_id
  if (candidateId == null) return
  recommendingId.value = candidateId
  try {
    const res = await createRecommendation({ assignment_id: aid, candidate_id: candidateId })
    if (!active) return
    ElMessage.success('已创建推荐草稿，正在打开推荐详情继续完善')
    if (res?.id) {
      router.push({ name: 'RecommendationDetail', params: { id: res.id } })
    } else {
      router.push({ name: 'Recommendations' })
    }
  } catch (e) {
    if (!active) return
    const status = e?.status
    const msg = e?.message || (typeof e === 'string' ? e : '')
    const isConflict =
      status === 409 || /已有推荐|重复|已存在|冲突|生命周期|duplicate|conflict/i.test(msg)
    if (isConflict) {
      ElMessage.warning(`${msg || '该候选人已有推荐记录'}，已为您前往候选人推荐列表查看`)
      router.push({ name: 'Recommendations' })
    } else {
      ElMessage.error(msg || '发起推荐失败，请稍后重试')
    }
  } finally {
    if (recommendingId.value === candidateId) recommendingId.value = null
  }
}

// 切换岗位时清空旧召回结果与承接状态，避免跨岗位数据残留
watch(
  () => props.jobId,
  () => {
    ++recallSequence
    running.value = false
    error.value = ''
    result.value = null
    ++assignmentSequence
    assignmentLoadedJobId = null
    autoAssignmentId.value = null
    assignmentLoading.value = false
    recommendingId.value = null
  },
)

// 召回结果出现后按需加载本岗位承接；切换岗位或 prop 变化时重置
watch(
  () => [result.value?.items?.length || 0, props.jobId, userStore.isHeadhunter, propAssignmentId.value],
  () => {
    if (!userStore.isHeadhunter || propAssignmentId.value) return
    if ((result.value?.items?.length || 0) > 0) ensureActiveAssignment()
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  active = false
  ++recallSequence
  ++assignmentSequence
})
</script>

<style scoped>
.recall-card {
  min-width: 0;
}

.recall-head {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

/* 顶部工具条 */
.recall-toolbar {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 14px 18px;
  flex-wrap: wrap;
}

.recall-controls {
  display: flex;
  align-items: flex-end;
  gap: 20px;
  flex-wrap: wrap;
}

.recall-control {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.recall-control__label {
  font-size: 12px;
  font-weight: 500;
  color: var(--app-text-faint);
}

.btn-icon {
  margin-right: 6px;
}

.recall-wait-tip {
  margin: 10px 0 0;
  color: var(--app-ai-text, #5b21b6);
  font-size: 12px;
  line-height: 1.6;
}

.recall-error {
  margin-top: 14px;
}

/* 召回结果摘要条 */
.recall-summary {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 16px;
  padding: 12px 16px;
  background: #f8fafc;
  border: 1px solid var(--app-border);
  border-radius: 10px;
}

.recall-summary__line {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.recall-engine {
  color: var(--app-text-faint);
  font-size: 11.5px;
  letter-spacing: 0.2px;
  font-variant-numeric: tabular-nums;
  cursor: default;
}

.recall-summary__stat {
  color: var(--app-text-muted);
  font-size: 12.5px;
  font-variant-numeric: tabular-nums;
}

.recall-keywords {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.recall-keywords__label {
  font-size: 12px;
  color: var(--app-text-faint);
}

.recall-keyword {
  padding: 1px 9px;
  border-radius: 999px;
  background: var(--app-ai-soft, #f5f3ff);
  border: 1px solid var(--app-ai-border, #ddd6fe);
  color: var(--app-ai-text, #5b21b6);
  font-size: 11.5px;
  font-weight: 500;
  line-height: 1.7;
  max-width: 160px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.recall-keyword--more {
  color: var(--app-text-muted);
  background: #f1f5f9;
  border-color: #e2e8f0;
  cursor: default;
}

/* 召回结果卡片流 */
.recall-results {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 16px;
}

.recall-item {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  flex-wrap: wrap;
  padding: 14px 16px;
  background: linear-gradient(180deg, #fbfcfe, #ffffff);
  border: 1px solid var(--app-border);
  border-radius: 12px;
  box-shadow: var(--app-shadow-sm);
  transition: box-shadow 0.2s ease, transform 0.2s ease;
}

.recall-item:hover {
  box-shadow: var(--app-shadow-md);
  transform: translateY(-1px);
}

.recall-rank {
  width: 30px;
  height: 30px;
  margin-top: 2px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  background: #f1f5f9;
  color: #64748b;
  border: 1px solid #e2e8f0;
  font-size: 13px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.recall-rank--top {
  background: linear-gradient(135deg, var(--app-primary), #7c3aed);
  border: none;
  color: #fff;
}

/* 左侧：基础画像 */
.recall-item__info {
  display: flex;
  flex-direction: column;
  gap: 4px;
  flex: 1;
  min-width: 200px;
}

.recall-name {
  font-size: 14.5px;
  font-weight: 600;
  color: var(--app-text-title);
  overflow-wrap: anywhere;
}

.recall-line {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--app-text-muted);
  overflow-wrap: anywhere;
}

.recall-line__label {
  display: inline-block;
  margin-right: 7px;
  color: var(--app-text-faint);
}

.recall-line__label::after {
  content: '·';
  margin-left: 7px;
  color: #cbd5e1;
}

/* 中部：评分与可解释依据 */
.recall-item__eval {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  flex: 2.2;
  min-width: 320px;
}

.recall-score {
  width: 58px;
  height: 58px;
  border-radius: 50%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 1px;
  flex-shrink: 0;
  color: #fff;
  background: #cbd5e1;
  border: 3px solid #f1f5f9;
}

.recall-score b {
  font-size: 15px;
  font-weight: 700;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}

.recall-score span {
  font-size: 8.5px;
  font-weight: 500;
  opacity: 0.85;
  line-height: 1;
  white-space: nowrap;
}

.recall-score--high {
  background: #16a34a;
  border-color: #dcfce7;
}

.recall-score--mid {
  background: #d97706;
  border-color: #fef3c7;
}

.recall-score--low {
  background: #dc2626;
  border-color: #fee2e2;
}

.recall-eval__main {
  display: flex;
  flex-direction: column;
  gap: 8px;
  flex: 1;
  min-width: 0;
}

.recall-bars {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.recall-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 11.5px;
}

.recall-bar__label {
  width: 54px;
  color: var(--app-text-faint);
  flex-shrink: 0;
  white-space: nowrap;
}

.recall-bar__track {
  flex: 1;
  height: 6px;
  border-radius: 999px;
  background: #eef2f7;
  overflow: hidden;
}

.recall-bar__fill {
  display: block;
  height: 100%;
  border-radius: 999px;
  transition: width 0.5s cubic-bezier(0.22, 1, 0.36, 1);
}

.recall-bar__fill--semantic {
  background: linear-gradient(90deg, #7c3aed, #a78bfa);
}

.recall-bar__fill--skill {
  background: linear-gradient(90deg, #16a34a, #4ade80);
}

.recall-bar__fill--meta {
  background: linear-gradient(90deg, #2563eb, #60a5fa);
}

.recall-bar__value {
  width: 38px;
  text-align: right;
  color: var(--app-text-muted);
  font-style: normal;
  font-variant-numeric: tabular-nums;
  flex-shrink: 0;
}

.recall-skills {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.skill-tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 1px 9px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 500;
  line-height: 1.7;
  overflow-wrap: anywhere;
}

.skill-tag__flag {
  font-style: normal;
  font-size: 10.5px;
  font-weight: 600;
  opacity: 0.75;
}

/* 已核对（绿色） */
.skill-tag--confirmed {
  background: #f0fdf4;
  color: #15803d;
  border: 1px solid #dcfce7;
}

/* 待核对（浅蓝） */
.skill-tag--unreviewed {
  background: #eff6ff;
  color: #1d4ed8;
  border: 1px solid #dbeafe;
}

/* 已驳回排除（灰色删除线） */
.skill-tag--rejected {
  background: #f1f5f9;
  color: #94a3b8;
  border: 1px solid #e2e8f0;
  text-decoration: line-through;
}

.recall-reason {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--app-text-muted);
  overflow-wrap: anywhere;
}

.recall-guide {
  margin: 2px 0 0;
  font-size: 12px;
  line-height: 1.7;
  color: var(--app-text-faint);
}

/* 右侧：操作按钮 */
.recall-item__actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
  align-items: stretch;
  flex-shrink: 0;
  margin-left: auto;
}

.recall-item__actions .el-button {
  margin: 0;
}

.recall-action-tip {
  font-size: 11px;
  line-height: 1.4;
  color: var(--app-text-faint);
  text-align: center;
}

/* 窄屏适配：竖排堆叠，按钮横排 */
@media (max-width: 800px) {
  .recall-toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .recall-item {
    flex-direction: column;
    align-items: stretch;
  }

  .recall-item__info {
    min-width: 0;
  }

  .recall-item__eval {
    min-width: 0;
    flex-direction: column;
    gap: 12px;
  }

  .recall-item__actions {
    flex-direction: row;
    margin-left: 0;
  }

  .recall-item__actions .el-button {
    flex: 1;
  }
}
</style>
