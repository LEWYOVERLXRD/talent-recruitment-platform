<template>
  <div class="skill-panel">
    <!-- 顶部极简状态与操作条（不再重复放简历下拉框与刷新按钮） -->
    <div class="skill-toolbar">
      <div class="skill-filters">
        <button
          type="button"
          class="filter-pill"
          :class="{ 'is-active': activeFilter === 'all' }"
          @click="activeFilter = 'all'"
        >
          全部 <span>{{ totalCount }}</span>
        </button>
        <button
          type="button"
          class="filter-pill filter-pill--warning"
          :class="{ 'is-active': activeFilter === 'unreviewed' }"
          @click="toggleFilter('unreviewed')"
        >
          待核对 <span>{{ statCounts.unreviewed }}</span>
        </button>
        <button
          type="button"
          class="filter-pill filter-pill--success"
          :class="{ 'is-active': activeFilter === 'confirmed' }"
          @click="toggleFilter('confirmed')"
        >
          已确认 <span>{{ statCounts.confirmed }}</span>
        </button>
        <button
          v-if="statCounts.rejected > 0 || activeFilter === 'rejected'"
          type="button"
          class="filter-pill filter-pill--neutral"
          :class="{ 'is-active': activeFilter === 'rejected' }"
          @click="toggleFilter('rejected')"
        >
          已驳回 <span>{{ statCounts.rejected }}</span>
        </button>
      </div>

      <div v-if="canMutate && skills" class="skill-toolbar__ops">
        <el-button
          v-if="statCounts.unreviewed > 0"
          size="small"
          type="success"
          plain
          :loading="batchConfirming"
          :disabled="!canChange && !batchConfirming"
          @click="doConfirmAll"
        >
          全部确认
        </el-button>
        <el-button
          v-if="skills.skill_revision != null"
          size="small"
          type="primary"
          :loading="extracting"
          :disabled="!canChange"
          @click="doExtract"
        >
          {{ skills.extraction_status === 'success' ? '重新识别' : '识别技能' }}
        </el-button>
        <el-button
          size="small"
          plain
          :disabled="!canChange"
          @click="openAdd"
        >
          + 新增
        </el-button>
      </div>
    </div>

    <el-alert
      v-if="selectedResume && selectedResume.parse_status !== 'success'"
      class="mb"
      title="请先在「简历版本管理」完成正文识别，再识别或核对技能。"
      type="info"
      :closable="false"
    />

    <div v-if="extracting" class="extract-hint">
      <el-icon class="is-loading"><Loading /></el-icon>
      正在识别简历中的技能与原文依据，通常几秒内完成…
    </div>

    <el-alert
      v-if="skills?.extraction_status === 'failed'"
      type="warning"
      :closable="false"
      show-icon
      class="mb"
    >
      <template #title>技能识别失败，请稍后重试（不影响已有人工技能）</template>
      <details v-if="skills.extraction_error" class="extract-error-detail">
        <summary>查看原因</summary>
        <div class="extract-error-text">{{ skills.extraction_error }}</div>
      </details>
    </el-alert>

    <!-- 轻量紧凑单列列表（每条只显示 1 个状态胶囊，去重去噪） -->
    <template v-if="skills">
      <div v-loading="skillsLoading" class="skill-list">
        <article
          v-for="row in displayItems"
          :key="row.id"
          class="skill-row"
          :class="`is-${cardStatusKey(row.review_status)}`"
          @mouseenter="onRowEnter(row)"
          @mouseleave="onRowLeave"
          @click="onRowClick(row)"
        >
          <div class="skill-row__top">
            <div class="skill-row__title">
              <strong class="skill-row__name">{{ row.name }}</strong>
              <span class="status-pill" :class="reviewPill(row.review_status)">
                {{ reviewText(row.review_status) }}
              </span>
              <span v-if="row.category" class="skill-row__cat">{{ row.category }}</span>
            </div>

            <div v-if="canMutate" class="skill-row__actions" @click.stop>
              <el-button
                v-if="row.review_status !== 'confirmed'"
                link
                type="success"
                size="small"
                :loading="reviewingId === row.id && reviewingAction === 'confirm'"
                :disabled="!canChange"
                @click="doConfirm(row)"
              >
                确认
              </el-button>
              <el-button
                v-if="row.review_status !== 'rejected'"
                link
                type="danger"
                size="small"
                :loading="reviewingId === row.id && reviewingAction === 'reject'"
                :disabled="!canChange"
                @click="doReject(row)"
              >
                拒绝
              </el-button>
              <el-button
                link
                size="small"
                class="skill-row__edit"
                :disabled="!canChange"
                @click="openEditEvidence(row)"
              >
                改依据
              </el-button>
            </div>
          </div>

          <p
            class="skill-row__evidence"
            :class="{ 'is-open': expandedIds.has(row.id) }"
            :title="auditTitle(row)"
          >
            {{ row.evidence || '（暂无原文依据）' }}
          </p>
        </article>

        <el-empty
          v-if="!skillsLoading && !displayItems.length"
          :description="emptyDescription"
          :image-size="60"
        />
      </div>

      <p v-if="modelFooterTip" class="skill-footer-tip" :title="modelFooterTitle">
        {{ modelFooterTip }}
      </p>
    </template>

    <el-empty
      v-else-if="!skillsLoading && !selectedResumeId"
      description="请先在「简历版本管理」上传简历"
      :image-size="60"
    />

    <!-- 新增技能弹窗 -->
    <el-dialog v-model="addVisible" title="新增技能" width="min(520px, calc(100vw - 32px))">
      <el-form label-position="top">
        <el-form-item label="技能名称" required>
          <el-input v-model="addForm.name" maxlength="100" placeholder="如：Python、Redis、Kubernetes" />
        </el-form-item>
        <el-form-item label="分类（选填）">
          <el-input v-model="addForm.category" maxlength="100" placeholder="如：后端、数据库、工程工具" />
        </el-form-item>
        <el-form-item label="原文依据" required>
          <el-input
            v-model="addForm.evidence"
            type="textarea"
            :rows="3"
            maxlength="5000"
            placeholder="引用简历中的原文句子"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="addVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitAdd">添加并确认</el-button>
      </template>
    </el-dialog>

    <!-- 修正依据弹窗 -->
    <el-dialog
      v-model="reviewVisible"
      :title="`修改原文依据 · ${reviewForm.name}`"
      width="min(520px, calc(100vw - 32px))"
    >
      <el-form label-position="top">
        <el-form-item label="原文依据">
          <el-input
            v-model="reviewForm.evidence"
            type="textarea"
            :rows="3"
            maxlength="5000"
            placeholder="请引用简历中的原文句子"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="reviewVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitReview">保存并确认</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, onBeforeUnmount, watch, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  allResumeVersions,
  getResumeSkills,
  extractSkills,
  addSkill,
  reviewSkill,
} from '@/api/resume'

const props = defineProps({
  candidate: { type: Object, required: true },
  canMutate: { type: Boolean, default: false },
  initialResumeId: { type: Number, default: null },
  resumeId: { type: Number, default: null },
})
const emit = defineEmits(['access-lost', 'select-resume', 'highlight-evidence'])
let active = true
let sequence = 0
let enterTimer = null

const resumeVersions = ref([])
const selectedResumeId = ref(null)
const skills = ref(null)
const skillsLoading = ref(false)
const extracting = ref(false)
const saving = ref(false)
const batchConfirming = ref(false)
const reviewingId = ref(null)
const reviewingAction = ref(null)

const selectedResume = computed(() =>
  resumeVersions.value.find((r) => r.id === selectedResumeId.value),
)
const canChange = computed(
  () =>
    props.canMutate &&
    skills.value &&
    !skillsLoading.value &&
    !saving.value &&
    !extracting.value &&
    !batchConfirming.value &&
    reviewingId.value == null &&
    selectedResume.value?.parse_status === 'success',
)

const addVisible = ref(false)
const addForm = reactive({ name: '', category: '', evidence: '' })
const reviewVisible = ref(false)
const reviewForm = reactive({ relationId: null, name: '', evidence: '' })

const expandedIds = ref(new Set())
const activeFilter = ref('all')

const totalCount = computed(() => (skills.value?.items || []).length)
const statCounts = computed(() => {
  const counts = { confirmed: 0, unreviewed: 0, rejected: 0 }
  for (const item of skills.value?.items || []) {
    const key = item.review_status || 'unreviewed'
    if (counts[key] != null) counts[key] += 1
  }
  return counts
})
const displayItems = computed(() => {
  const items = skills.value?.items || []
  if (activeFilter.value === 'all') return items
  return items.filter((item) => (item.review_status || 'unreviewed') === activeFilter.value)
})
const emptyDescription = computed(() =>
  activeFilter.value !== 'all'
    ? '当前筛选下暂无技能'
    : '未识别到技能，可点击「识别技能」或手动新增',
)

const latestModelUsed = computed(() => {
  const items = skills.value?.items || []
  for (let i = items.length - 1; i >= 0; i -= 1) {
    if (items[i].model_used) return items[i].model_used
  }
  return null
})
const modelFooterTip = computed(() => {
  const raw = latestModelUsed.value
  if (!raw) return ''
  return /rbt3|lora|local|本机|本地/i.test(String(raw))
    ? '提示：技能由本机微调模型识别提取，悬停任意行可在左侧定位原文'
    : '提示：技能由 AI 模型识别提取，悬停任意行可在左侧定位原文'
})
const modelFooterTitle = computed(() =>
  latestModelUsed.value ? `识别模型：${latestModelUsed.value}` : '',
)

function reviewText(s) {
  return { unreviewed: '待核对', confirmed: '已确认', rejected: '已驳回' }[s] || '待核对'
}
function reviewPill(s) {
  return {
    unreviewed: 'status-pill--warning',
    confirmed: 'status-pill--success',
    rejected: 'status-pill--neutral',
  }[s] || 'status-pill--neutral'
}
function cardStatusKey(s) {
  return ['confirmed', 'unreviewed', 'rejected'].includes(s) ? s : 'unreviewed'
}
function formatTime(value) {
  return value ? String(value).replace('T', ' ').slice(0, 16) : ''
}
function auditTitle(row) {
  const parts = []
  if (row.model_used) parts.push(`来源：${row.model_used}`)
  if (row.reviewed_by_name) parts.push(`核对人：${row.reviewed_by_name}`)
  if (row.reviewed_at) parts.push(`核对时间：${formatTime(row.reviewed_at)}`)
  return parts.join(' · ')
}
function toggleExpand(row) {
  const next = new Set(expandedIds.value)
  if (next.has(row.id)) next.delete(row.id)
  else next.add(row.id)
  expandedIds.value = next
}
function toggleFilter(status) {
  activeFilter.value = activeFilter.value === status ? 'all' : status
}

function reportError(error) {
  if (!active) return
  ElMessage.error(error?.message || error)
  if ([401, 403, 404].includes(error?.status)) {
    skills.value = null
    resumeVersions.value = []
    addVisible.value = reviewVisible.value = false
    emit('access-lost')
  }
}

async function loadVersions() {
  try {
    const data = await allResumeVersions(props.candidate.id)
    if (active) resumeVersions.value = data
  } catch (e) {
    reportError(e)
    resumeVersions.value = []
  }
}

async function loadSkills(id) {
  const request = ++sequence
  skills.value = null
  expandedIds.value = new Set()
  if (!id) return
  skillsLoading.value = true
  try {
    const data = await getResumeSkills(id)
    if (active && request === sequence) skills.value = data
  } catch (e) {
    if (request === sequence) reportError(e)
  } finally {
    if (active && request === sequence) skillsLoading.value = false
  }
}

async function refresh() {
  if (saving.value || extracting.value || batchConfirming.value) return
  await loadVersions()
  if (!active) return
  const preferredId = props.resumeId ?? props.initialResumeId ?? selectedResumeId.value
  if (preferredId && resumeVersions.value.some((r) => r.id === preferredId)) {
    selectedResumeId.value = preferredId
  } else {
    selectedResumeId.value =
      resumeVersions.value.find((r) => r.is_primary)?.id || resumeVersions.value[0]?.id || null
  }
  await loadSkills(selectedResumeId.value)
}

async function doExtract() {
  if (!canChange.value) return
  const id = selectedResumeId.value
  extracting.value = true
  try {
    const data = await extractSkills(id, skills.value.skill_revision)
    if (!active || selectedResumeId.value !== id) return
    skills.value = data
    ElMessage.success('技能识别完成')
    await loadVersions()
  } catch (e) {
    reportError(e)
    if (active && ![401, 403, 404].includes(e?.status)) await loadSkills(id)
  } finally {
    extracting.value = false
  }
}

// 批量确认所有待核对技能：严格串行提交，携带最新 skill_revision 防止乐观锁冲突
async function doConfirmAll() {
  if (!canChange.value) return
  const pending = (skills.value?.items || []).filter(
    (item) => (item.review_status || 'unreviewed') === 'unreviewed',
  )
  if (!pending.length) return
  try {
    await ElMessageBox.confirm(
      `确认将当前 ${pending.length} 项待核对技能全部标记为「已确认」吗？`,
      '全部确认',
      {
        type: 'info',
        confirmButtonText: '全部确认',
        cancelButtonText: '取消',
      },
    )
  } catch {
    return
  }
  if (!active) return
  const targetResumeId = selectedResumeId.value
  batchConfirming.value = true
  let latest = skills.value
  let doneCount = 0
  try {
    for (const item of pending) {
      if (!active || selectedResumeId.value !== targetResumeId) break
      const data = await reviewSkill(targetResumeId, item.id, {
        expected_skill_revision: latest.skill_revision,
        review_status: 'confirmed',
        evidence: null,
      })
      latest = data
      skills.value = data
      doneCount += 1
    }
    if (active && doneCount > 0) {
      ElMessage.success(`已确认 ${doneCount} 项技能`)
      await loadVersions()
    }
  } catch (e) {
    reportError(e)
    if (active && ![401, 403, 404].includes(e?.status)) await loadSkills(targetResumeId)
  } finally {
    batchConfirming.value = false
  }
}

function openAdd() {
  if (!canChange.value) return
  addForm.name = ''
  addForm.category = ''
  addForm.evidence = ''
  addVisible.value = true
}

async function submitAdd() {
  if (!canChange.value) return
  if (!addForm.name.trim()) {
    ElMessage.warning('请填写技能名称')
    return
  }
  if (!addForm.evidence.trim()) {
    ElMessage.warning('请填写原文依据')
    return
  }
  saving.value = true
  try {
    const data = await addSkill(selectedResumeId.value, {
      expected_skill_revision: skills.value.skill_revision,
      name: addForm.name.trim(),
      category: addForm.category.trim() || null,
      evidence: addForm.evidence,
    })
    if (!active) return
    skills.value = data
    ElMessage.success('已新增')
    addVisible.value = false
    await loadVersions()
  } catch (e) {
    reportError(e)
    addVisible.value = false
    if (active && ![401, 403, 404].includes(e?.status)) await loadSkills(selectedResumeId.value)
  } finally {
    saving.value = false
  }
}

async function doConfirm(row) {
  if (!canChange.value) return
  reviewingId.value = row.id
  reviewingAction.value = 'confirm'
  try {
    const data = await reviewSkill(selectedResumeId.value, row.id, {
      expected_skill_revision: skills.value.skill_revision,
      review_status: 'confirmed',
      evidence: null,
    })
    if (!active) return
    skills.value = data
    ElMessage.success('已确认')
    await loadVersions()
  } catch (e) {
    reportError(e)
    if (active && ![401, 403, 404].includes(e?.status)) await loadSkills(selectedResumeId.value)
  } finally {
    reviewingId.value = null
    reviewingAction.value = null
  }
}

async function doReject(row) {
  if (!canChange.value) return
  reviewingId.value = row.id
  reviewingAction.value = 'reject'
  try {
    const data = await reviewSkill(selectedResumeId.value, row.id, {
      expected_skill_revision: skills.value.skill_revision,
      review_status: 'rejected',
      evidence: null,
    })
    if (!active) return
    skills.value = data
    ElMessage.success('已驳回，可随时点确认恢复')
    await loadVersions()
  } catch (e) {
    reportError(e)
    if (active && ![401, 403, 404].includes(e?.status)) await loadSkills(selectedResumeId.value)
  } finally {
    reviewingId.value = null
    reviewingAction.value = null
  }
}

function openEditEvidence(row) {
  if (!canChange.value) return
  reviewForm.relationId = row.id
  reviewForm.name = row.name
  reviewForm.evidence = row.evidence || ''
  reviewVisible.value = true
}

async function submitReview() {
  if (!canChange.value) return
  saving.value = true
  try {
    const data = await reviewSkill(selectedResumeId.value, reviewForm.relationId, {
      expected_skill_revision: skills.value.skill_revision,
      review_status: 'confirmed',
      evidence: reviewForm.evidence.trim() || null,
    })
    if (!active) return
    skills.value = data
    ElMessage.success('已保存并确认')
    reviewVisible.value = false
    await loadVersions()
  } catch (e) {
    reportError(e)
    reviewVisible.value = false
    if (active && ![401, 403, 404].includes(e?.status)) await loadSkills(selectedResumeId.value)
  } finally {
    saving.value = false
  }
}

function onRowEnter(row) {
  if (!row?.evidence) return
  clearTimeout(enterTimer)
  enterTimer = setTimeout(() => {
    if (active) emit('highlight-evidence', row.evidence)
  }, 120)
}
function onRowLeave() {
  clearTimeout(enterTimer)
}
function onRowClick(row) {
  clearTimeout(enterTimer)
  if (active && row?.evidence) emit('highlight-evidence', row.evidence)
  toggleExpand(row)
}

onMounted(() => {
  selectedResumeId.value = props.resumeId ?? props.initialResumeId
  return refresh()
})
defineExpose({ refresh })
onBeforeUnmount(() => {
  active = false
  ++sequence
  clearTimeout(enterTimer)
})

watch(
  () => props.resumeId ?? props.initialResumeId,
  async (id) => {
    if (id && id !== selectedResumeId.value) {
      selectedResumeId.value = id
      addVisible.value = reviewVisible.value = false
      await loadSkills(id)
    }
  },
)
</script>

<style scoped>
.skill-panel {
  min-width: 0;
}
.skill-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px 12px;
  margin-bottom: 12px;
}
.skill-filters {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.filter-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 10px;
  border: 1px solid #e2e8f0;
  border-radius: 999px;
  background: #fff;
  color: #475569;
  font-size: 12.5px;
  cursor: pointer;
  transition: all 0.15s ease;
}
.filter-pill span {
  font-variant-numeric: tabular-nums;
  opacity: 0.75;
}
.filter-pill:hover {
  border-color: #cbd5e1;
  color: #0f172a;
}
.filter-pill.is-active {
  background: #eff6ff;
  border-color: #93c5fd;
  color: #1d4ed8;
  font-weight: 600;
}
.filter-pill--warning.is-active {
  background: #fffbeb;
  border-color: #fcd34d;
  color: #b45309;
}
.filter-pill--success.is-active {
  background: #f0fdf4;
  border-color: #86efac;
  color: #15803d;
}
.skill-toolbar__ops {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.skill-toolbar__ops :deep(.el-button + .el-button) {
  margin-left: 0;
}
.mb {
  margin-bottom: 12px;
}
.extract-hint {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 10px;
  color: #2563eb;
  font-size: 12.5px;
}
.extract-error-detail {
  margin-top: 6px;
  font-size: 12px;
}
.extract-error-text {
  margin-top: 4px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.skill-list {
  background: #fff;
  border: 1px solid var(--app-border);
  border-radius: 12px;
  overflow: hidden;
  min-height: 80px;
}
.skill-row {
  padding: 12px 14px;
  border-bottom: 1px solid #f1f5f9;
  cursor: pointer;
  transition: background-color 0.14s ease;
}
.skill-row:last-child {
  border-bottom: 0;
}
.skill-row:hover {
  background: #f8fafc;
}
.skill-row.is-rejected {
  opacity: 0.72;
}
.skill-row__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.skill-row__title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  min-width: 0;
}
.skill-row__name {
  font-size: 14px;
  font-weight: 600;
  color: #0f172a;
}
.skill-row__cat {
  font-size: 11.5px;
  color: #94a3b8;
}
.skill-row__actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}
.skill-row__actions :deep(.el-button + .el-button) {
  margin-left: 0;
}
.skill-row__edit {
  color: #64748b;
}
.skill-row__edit:hover {
  color: var(--app-primary);
}
.skill-row__evidence {
  margin: 6px 0 0;
  font-size: 12.5px;
  line-height: 1.55;
  color: #64748b;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.skill-row__evidence.is-open {
  display: block;
  overflow: visible;
}
.skill-footer-tip {
  margin: 10px 2px 0;
  font-size: 12px;
  color: #94a3b8;
}
</style>
