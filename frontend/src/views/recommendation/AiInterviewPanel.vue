<template>
  <section class="aip">
    <div class="aip__head">
      <div class="aip__head-left">
        <span class="ai-badge">AI 面试助手</span>
        <h3 class="aip__title">AI 面试题与历史回看</h3>
      </div>
      <div class="aip__head-actions">
        <el-button
          v-if="canGenerate"
          type="primary"
          :loading="state.questionGenerating"
          :disabled="state.questionGenerating || state.questionLoading"
          @click="emit('generate')"
        >
          生成面试题
        </el-button>
        <el-tag v-else type="info" size="small">接收推荐或进入面试后即可生成面试题</el-tag>
      </div>
    </div>
    <p class="aip__sub">
      结合候选人简历与岗位要求智能生成面试题（自动隐去联系方式）
    </p>
    <p v-if="state.questionGenerating" class="aip__wait">正在结合岗位要求和候选人技能生成面试题，通常需要 10–30 秒…</p>

    <el-alert
      v-if="state.questionError"
      :title="state.questionError"
      type="error"
      show-icon
      closable
      class="aip__error"
      @close="emit('dismiss-error')"
    />

    <div v-loading="busy" class="aip__body">
      <el-empty v-if="!busy && state.questionSets.length === 0" :image-size="64">
        <template #description>
          <p class="aip__empty-title">暂无面试题</p>
          <p class="aip__empty-hint">
            {{
              canGenerate
                ? '点击下方按钮，结合候选人简历与岗位要求生成面试题'
                : '接收推荐或进入面试后即可生成面试题'
            }}
          </p>
        </template>
        <el-button
          v-if="canGenerate"
          type="primary"
          :loading="state.questionGenerating"
          :disabled="state.questionGenerating || state.questionLoading"
          @click="emit('generate')"
        >
          生成面试题
        </el-button>
      </el-empty>

      <template v-else-if="currentSet">
        <div v-if="state.questionSets.length > 1" class="aip__set-tabs">
          <button
            v-for="qs in state.questionSets"
            :key="qs.id"
            type="button"
            class="aip__set-tab"
            :class="{ 'is-active': qs.id === currentSet.id }"
            @click="activeSetId = qs.id"
          >
            <span class="aip__set-tab-id">{{ setLabel(qs) }}</span>
          </button>
        </div>

        <div class="aip__set">
          <div class="aip__set-head">
            <div class="aip__set-tags">
              <strong class="aip__set-title">{{ setLabel(currentSet) }}</strong>
              <el-tag
                v-if="currentSet.recommendation_status"
                size="small"
                :type="statusTag(currentSet.recommendation_status)"
              >
                生成于「{{ statusText(currentSet.recommendation_status) }}」阶段
              </el-tag>
              <span v-if="currentSet.created_at" class="aip__set-time">{{ fmt(currentSet.created_at) }}</span>
            </div>
            <el-button size="small" plain @click="copySet(currentSet)">复制全部面试题</el-button>
          </div>

          <p v-if="basisText" class="aip__summary">出题依据：{{ basisText }}</p>

          <article v-for="(item, idx) in currentSet.questions" :key="idx" class="aip__q">
            <div class="aip__q-head">
              <span class="aip__q-num">{{ idx + 1 }}</span>
              <div class="aip__q-main">
                <p class="aip__q-text">{{ item.question }}</p>
                <div v-if="item.purpose" class="aip__q-purpose-row">
                  <span class="aip__q-label">考察点</span>
                  <span class="aip__q-purpose">{{ item.purpose }}</span>
                </div>
                <div class="aip__q-tools">
                  <span class="aip__q-spring"></span>
                  <el-button size="small" text type="primary" @click="togglePoints(idx)">
                    {{ expanded.includes(idx) ? '收起参考要点' : '查看参考要点' }}
                  </el-button>
                  <el-button size="small" text type="primary" @click="copyQuestion(item, idx)">复制本题</el-button>
                </div>
              </div>
            </div>
            <div v-if="expanded.includes(idx)" class="aip__points">
              <span class="aip__points-label">参考要点</span>
              <ul class="aip__points-list">
                <li v-for="(pt, pIdx) in item.key_points" :key="pIdx">{{ pt }}</li>
              </ul>
            </div>
          </article>
        </div>
      </template>
    </div>
  </section>
</template>

<script setup>
// AI 面试题生成与历史回看面板：仅承接展示与交互上报，竞态逻辑仍由父层 interviewQuestionState 驱动
import { ref, computed, watch } from 'vue'
import { ElMessage } from 'element-plus'

const props = defineProps({
  state: { type: Object, required: true },
  canGenerate: { type: Boolean, default: false },
})
const emit = defineEmits(['generate', 'dismiss-error'])

const busy = computed(() => Boolean(props.state.questionLoading) || Boolean(props.state.questionGenerating))

const activeSetId = ref(null)
watch(
  () => props.state.questionSets[0]?.id ?? null,
  (id) => {
    activeSetId.value = id
  },
  { immediate: true },
)

const currentSet = computed(
  () => props.state.questionSets.find((qs) => qs.id === activeSetId.value) || props.state.questionSets[0] || null,
)

const orderedSets = computed(() =>
  [...props.state.questionSets].sort((a, b) => {
    const ta = Date.parse(a?.created_at || '') || 0
    const tb = Date.parse(b?.created_at || '') || 0
    if (ta !== tb) return ta - tb
    return (Number(a?.id) || 0) - (Number(b?.id) || 0)
  }),
)

const basisText = computed(() => {
  const summary = currentSet.value?.input_summary
  if (!summary || typeof summary !== 'object') return ''
  const jobTitle = summary.job?.title
  const currentPosition = summary.candidate_profile?.current_position
  const parts = []
  if (jobTitle) parts.push(`岗位「${jobTitle}」`)
  if (currentPosition) parts.push(`候选人当前职位「${currentPosition}」`)
  return parts.join(' / ')
})

const expanded = ref([])
watch(activeSetId, () => {
  expanded.value = []
})

function togglePoints(idx) {
  const pos = expanded.value.indexOf(idx)
  if (pos >= 0) expanded.value.splice(pos, 1)
  else expanded.value.push(idx)
}

function statusText(s) {
  return {
    pending_contact: '待联系',
    contacted: '已沟通',
    pending_recommend: '准备材料',
    recommended: '已发送企业',
    accepted: '已接收',
    interviewing: '面试中',
    passed: '已通过',
    rejected: '未通过',
  }[s] || s || '—'
}

function statusTag(s) {
  return {
    pending_contact: 'info',
    contacted: 'info',
    pending_recommend: 'warning',
    recommended: 'primary',
    accepted: 'success',
    interviewing: 'warning',
    passed: 'success',
    rejected: 'danger',
  }[s] || 'info'
}

function fmt(t) {
  return t ? String(t).replace('T', ' ').slice(0, 19) : '—'
}

function fmtDay(t) {
  if (!t) return ''
  return String(t).replace('T', ' ').slice(0, 10)
}

function setNo(qs) {
  const idx = orderedSets.value.findIndex((item) => item?.id === qs?.id)
  return idx >= 0 ? idx + 1 : 1
}

function setLabel(qs) {
  const date = fmtDay(qs?.created_at)
  return date ? `第 ${setNo(qs)} 套 · ${date}` : `第 ${setNo(qs)} 套`
}

function buildQuestionText(item, idx) {
  const pts = (item.key_points || []).map((pt) => `   - ${pt}`).join('\n')
  return `${idx + 1}. ${item.question}\n考察点：${item.purpose}\n参考要点：\n${pts}`
}

async function copyToClipboard(text, successMessage) {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success(successMessage)
  } catch {
    ElMessage.warning('当前环境不支持自动剪贴板写入，请手动复制')
  }
}

function copyQuestion(item, idx) {
  copyToClipboard(buildQuestionText(item, idx), '已复制本题')
}

function copySet(qset) {
  const lines = (qset.questions || []).map((item, idx) => buildQuestionText(item, idx))
  const text = `【AI 面试题】\n\n${lines.join('\n\n')}`
  copyToClipboard(text, '已复制面试题到剪贴板')
}
</script>

<style scoped>
.aip {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

.aip__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
}

.aip__head-left {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  min-width: 0;
}

.aip__title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: var(--app-text-title, #0f172a);
}

.aip__head-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.aip__sub {
  margin: 0;
  color: var(--app-muted, #64748b);
  font-size: 13px;
}

.aip__wait {
  margin: 0;
  color: var(--app-ai-text, #5b21b6);
  font-size: 13px;
}

.aip__error {
  margin-bottom: 2px;
}

.aip__body {
  min-height: 120px;
}

.aip__empty-title {
  margin: 0 0 4px;
  font-size: 14px;
  font-weight: 600;
  color: var(--app-text-body, #334155);
}

.aip__empty-hint {
  margin: 0;
  font-size: 13px;
  color: var(--app-muted, #64748b);
}

.aip__set-tabs {
  display: flex;
  gap: 8px;
  overflow-x: auto;
  padding-bottom: 6px;
  margin-bottom: 4px;
}

.aip__set-tab {
  display: inline-flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  flex-shrink: 0;
  padding: 7px 14px;
  border: 1px solid var(--app-border, #e5eaf2);
  border-radius: 10px;
  background: var(--app-surface, #fff);
  cursor: pointer;
  font-family: inherit;
  transition: border-color 0.15s ease, box-shadow 0.2s ease;
}

.aip__set-tab:hover {
  border-color: var(--app-primary, #2563eb);
}

.aip__set-tab.is-active {
  border-color: var(--app-primary, #2563eb);
  background: var(--app-primary-soft, #eff6ff);
  box-shadow: var(--app-shadow-sm);
}

.aip__set-tab-id {
  font-size: 13px;
  font-weight: 600;
  color: var(--app-text-title, #0f172a);
}

.aip__set-tab.is-active .aip__set-tab-id {
  color: var(--app-primary-dark, #1d4ed8);
}

.aip__set-tab-meta {
  font-size: 11px;
  color: var(--app-text-faint, #94a3b8);
}

.aip__set {
  border: 1px solid var(--app-border, #e5eaf2);
  border-radius: 12px;
  background: var(--app-surface, #fff);
  box-shadow: var(--app-shadow-sm);
  padding: 16px 18px;
}

.aip__set-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 10px;
}

.aip__set-tags {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  min-width: 0;
}

.aip__set-title {
  font-size: 14px;
  color: var(--app-text-title, #0f172a);
}

.aip__set-time {
  font-size: 12px;
  color: var(--app-text-faint, #94a3b8);
}

.aip__summary {
  margin: 0 0 12px;
  padding: 8px 12px;
  border-radius: 8px;
  background: #f8fafc;
  color: var(--app-muted, #64748b);
  font-size: 12px;
  line-height: 1.6;
}

.aip__q {
  padding: 12px 0;
  border-top: 1px solid #f1f5f9;
}

.aip__q:first-of-type {
  border-top: none;
  padding-top: 0;
}

.aip__q-head {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}

.aip__q-num {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  background: linear-gradient(135deg, #2563eb, #7c3aed);
  color: #fff;
  font-size: 13px;
  font-weight: 700;
  user-select: none;
}

.aip__q-main {
  flex: 1;
  min-width: 0;
}

.aip__q-text {
  margin: 3px 0 8px;
  font-size: 14px;
  font-weight: 600;
  color: var(--app-text-title, #0f172a);
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.aip__q-purpose-row {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin-bottom: 8px;
}

.aip__q-label {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  padding: 1px 8px;
  border-radius: 999px;
  background: var(--app-ai-soft, #f5f3ff);
  border: 1px solid var(--app-ai-border, #ddd6fe);
  color: var(--app-ai-text, #5b21b6);
  font-size: 11px;
  font-weight: 600;
  line-height: 1.7;
}

.aip__q-purpose {
  color: var(--app-text-body, #334155);
  font-size: 13px;
  line-height: 1.7;
  max-width: 100%;
  overflow-wrap: anywhere;
}

.aip__q-tools {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.aip__q-spring {
  flex: 1;
}

.aip__points {
  margin: 10px 0 0 40px;
  padding: 10px 14px;
  border-radius: 8px;
  background: #f8fafc;
  border: 1px dashed var(--app-border, #e5eaf2);
}

.aip__points-label {
  display: block;
  margin-bottom: 4px;
  font-size: 12px;
  font-weight: 600;
  color: var(--app-muted, #64748b);
}

.aip__points-list {
  margin: 0;
  padding-left: 18px;
  color: var(--app-text-body, #334155);
  font-size: 13px;
  line-height: 1.7;
}

@media (max-width: 640px) {
  .aip__head {
    align-items: flex-start;
    flex-direction: column;
  }

  .aip__points {
    margin-left: 0;
  }
}
</style>
