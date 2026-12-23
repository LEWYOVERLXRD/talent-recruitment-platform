<template>
  <div class="comm-panel">
    <div class="panel-toolbar">
      <el-button v-if="canWrite" type="primary" @click="openAdd">
        <el-icon class="btn-icon"><Plus /></el-icon>追加沟通
      </el-button>
      <el-button plain :loading="loading" @click="load">
        <el-icon class="btn-icon"><Refresh /></el-icon>刷新
      </el-button>
      <span class="toolbar-spring"></span>
      <el-tooltip content="沟通记录由负责猎头维护，管理员仅可查看" placement="top">
        <el-icon class="privacy-hint" aria-label="沟通记录由负责猎头维护，管理员仅可查看"><InfoFilled /></el-icon>
      </el-tooltip>
    </div>

    <el-timeline v-loading="loading" class="comm-timeline">
      <el-timeline-item
        v-for="row in rows"
        :key="row.id"
        :type="timelineType(row.result)"
        :timestamp="fmt(row.communicated_at)"
        placement="top"
      >
        <article class="comm-card">
          <div class="comm-card__head">
            <span class="comm-type">{{ commTypeText(row.comm_type) }}</span>
            <span v-if="row.result" class="status-pill" :class="resultPill(row.result)">
              {{ resultText(row.result) }}
            </span>
            <span class="comm-card__spacer"></span>
            <router-link
              v-if="row.job_id != null"
              class="comm-link"
              :to="{ name: 'JobDetail', params: { id: row.job_id } }"
            >
              {{ row.job_title || '关联岗位' }}
            </router-link>
            <span v-else-if="row.job_title" class="comm-link comm-link--plain">{{ row.job_title }}</span>
            <span class="comm-recorder">记录人 {{ row.created_by_name || '—' }}</span>
          </div>
          <p class="comm-card__content">{{ row.content }}</p>
          <div v-if="row.follow_up_at" class="comm-card__foot" :class="`comm-card__foot--${followUpTone(row.follow_up_at)}`">
            <el-icon class="foot-icon"><Clock /></el-icon>
            {{ followUpText(row.follow_up_at) }}
          </div>
        </article>
      </el-timeline-item>
    </el-timeline>

    <el-pagination
      v-if="total > size"
      class="pager"
      background
      layout="prev, pager, next, total"
      :total="total"
      :page-size="size"
      :current-page="page"
      @current-change="onPage"
    />
    <el-empty
      v-if="!loading && rows.length === 0"
      :description="canWrite ? '暂无沟通记录，记录第一次沟通吧' : '暂无沟通记录'"
    >
      <el-button v-if="canWrite" type="primary" @click="openAdd">
        <el-icon class="btn-icon"><Plus /></el-icon>追加沟通
      </el-button>
    </el-empty>

    <!-- 追加沟通弹窗 -->
    <el-dialog v-model="addVisible" title="追加沟通" width="min(560px, calc(100vw - 32px))">
      <el-form label-width="90px" v-loading="optionsLoading">
        <el-form-item label="关联岗位">
          <el-select v-model="form.job_id" clearable filterable placeholder="不关联岗位" style="width: 100%">
            <el-option
              v-for="j in jobOptions"
              :key="j.id"
              :label="j.job_title || '未命名岗位'"
              :value="j.job_id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="沟通方式" required>
          <el-select v-model="form.comm_type" style="width: 100%">
            <el-option label="电话" value="call" />
            <el-option label="微信" value="wechat" />
            <el-option label="邮件" value="email" />
            <el-option label="其他" value="other" />
          </el-select>
        </el-form-item>
        <el-form-item label="沟通内容" required>
          <el-input v-model="form.content" type="textarea" :rows="4" maxlength="10000" show-word-limit />
        </el-form-item>
        <el-form-item label="意向">
          <el-select v-model="form.result" clearable placeholder="暂不记录" style="width: 100%">
            <el-option label="有意向" value="considering" />
            <el-option label="无意向" value="not_interested" />
            <el-option label="待定" value="undecided" />
          </el-select>
        </el-form-item>
        <el-form-item label="沟通时间" required>
          <el-date-picker v-model="form.communicated_at" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss"
            placeholder="选择沟通时间" style="width: 100%" />
        </el-form-item>
        <el-form-item label="下次跟进">
          <el-date-picker v-model="form.follow_up_at" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss"
            placeholder="可选" style="width: 100%" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="addVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { useUserStore } from '@/stores/user'
import { listCommunications, addCommunication } from '@/api/communication'
import { listAssignments } from '@/api/assignment'

const props = defineProps({
  candidate: { type: Object, required: true },
})
const emit = defineEmits(['access-lost'])

const userStore = useUserStore()
// 猎头可写，管理员只读
const canWrite = computed(() => userStore.isHeadhunter)

let active = true
let listSequence = 0

const loading = ref(false)
const rows = ref([])
const page = ref(1)
const size = ref(20)
const total = ref(0)

const addVisible = ref(false)
const saving = ref(false)
const optionsLoading = ref(false)
const jobOptions = ref([])
const form = reactive({
  job_id: null,
  comm_type: 'wechat',
  content: '',
  result: null,
  communicated_at: '',
  follow_up_at: null,
})

function commTypeText(t) {
  const map = { call: '电话', wechat: '微信', email: '邮件', other: '其他' }
  return map[t] || '其他'
}
function resultText(r) {
  const map = { considering: '有意向', not_interested: '无意向', undecided: '待定' }
  return map[r] || '未知'
}
function resultPill(r) {
  return { considering: 'status-pill--success', not_interested: 'status-pill--danger', undecided: 'status-pill--info' }[r] ||
    'status-pill--neutral'
}
function timelineType(r) {
  return { considering: 'success', not_interested: 'danger', undecided: 'info' }[r] || 'primary'
}
function fmt(t) {
  return t ? String(t).replace('T', ' ').slice(0, 19) : '—'
}
function followUpTone(t) {
  const d = new Date(t)
  if (Number.isNaN(d.getTime())) return 'normal'
  const now = new Date()
  const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const endToday = new Date(startToday.getTime() + 24 * 60 * 60 * 1000)
  if (d < startToday) return 'overdue'
  if (d < endToday) return 'today'
  return 'normal'
}
function followUpText(t) {
  const tone = followUpTone(t)
  if (tone === 'overdue') return `已逾期 · 原计划 ${fmt(t)}`
  if (tone === 'today') return `今日跟进 · ${fmt(t)}`
  return `下次跟进 ${fmt(t)}`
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

function reportError(error) {
  if (!active) return
  ElMessage.error(error.message || error)
  if ([401, 403, 404].includes(error.status)) {
    rows.value = []
    total.value = 0
    jobOptions.value = []
    addVisible.value = false
    emit('access-lost')
  }
}

async function load() {
  const seq = ++listSequence
  loading.value = true
  try {
    const data = await listCommunications(props.candidate.id, { page: page.value, size: size.value })
    if (!active || seq !== listSequence) return
    rows.value = data.items || []
    total.value = data.total || 0
  } catch (e) {
    if (!active || seq !== listSequence) return
    reportError(e)
    rows.value = []
    total.value = 0
  } finally {
    if (active && seq === listSequence) loading.value = false
  }
}

function onPage(p) {
  page.value = p
  load()
}

async function loadJobOptions() {
  jobOptions.value = []
  try {
    const assignments = await listAssignments()
    if (!active) return
    jobOptions.value = (assignments || []).filter(
      (a) =>
        a.status === 'active' &&
        a.has_current_authorization &&
        a.provider_id === props.candidate.provider_id,
    )
  } catch (e) {
    reportError(e)
    jobOptions.value = []
  }
}

async function openAdd() {
  if (!canWrite.value) return
  Object.assign(form, {
    job_id: null,
    comm_type: 'wechat',
    content: '',
    result: null,
    communicated_at: nowIso(),
    follow_up_at: null,
  })
  addVisible.value = true
  optionsLoading.value = true
  await loadJobOptions()
  optionsLoading.value = false
}

async function submit() {
  if (saving.value || !canWrite.value) return
  if (!form.content || !form.content.trim()) {
    ElMessage.warning('请填写沟通内容')
    return
  }
  if (!form.communicated_at) {
    ElMessage.warning('请选择沟通时间')
    return
  }
  saving.value = true
  try {
    await addCommunication(props.candidate.id, {
      job_id: form.job_id ?? null,
      comm_type: form.comm_type,
      content: form.content,
      result: form.result ?? null,
      communicated_at: withLocalTimezone(form.communicated_at),
      follow_up_at: withLocalTimezone(form.follow_up_at),
    })
    if (!active) return
    ElMessage.success('已记录沟通')
    addVisible.value = false
    page.value = 1
    await load()
  } catch (e) {
    reportError(e)
  } finally {
    saving.value = false
  }
}

onMounted(load)
defineExpose({ refresh: load })
onBeforeUnmount(() => { active = false; ++listSequence })
</script>

<style scoped>
.panel-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 14px;
}

.toolbar-spring {
  flex: 1;
}

.btn-icon {
  margin-right: 4px;
}

.privacy-hint {
  color: var(--app-text-faint);
  font-size: 15px;
  cursor: help;
}

.comm-timeline {
  min-height: 120px;
  padding: 6px 4px 0 6px;
}

.comm-card {
  border: 1px solid var(--app-border);
  border-radius: 10px;
  background: var(--app-surface);
  box-shadow: var(--app-shadow-sm);
  padding: 12px 16px;
}

.comm-card__head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.comm-type {
  padding: 2px 10px;
  border-radius: 999px;
  background: #eff6ff;
  color: #1d4ed8;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.6;
}

.comm-card__spacer {
  flex: 1;
}

.comm-link {
  color: var(--app-primary);
  font-size: 12px;
  font-weight: 500;
  text-decoration: none;
}

.comm-link:hover {
  text-decoration: underline;
}

.comm-link--plain {
  color: var(--app-text-secondary, var(--app-muted));
  cursor: default;
}

.comm-link--plain:hover {
  text-decoration: none;
}

.comm-recorder {
  color: var(--app-text-faint);
  font-size: 12px;
}

.comm-card__content {
  margin: 9px 0 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 13px;
  line-height: 1.7;
  color: var(--app-text-body);
}

.comm-card__foot {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 9px;
  padding-top: 9px;
  border-top: 1px dashed var(--app-border);
  color: var(--app-warning);
  font-size: 12px;
}

.comm-card__foot--today {
  color: var(--app-primary);
}

.comm-card__foot--overdue {
  color: var(--app-danger, #dc2626);
  font-weight: 600;
}

.foot-icon {
  font-size: 13px;
}

.pager {
  margin-top: 14px;
  justify-content: flex-end;
}
</style>
