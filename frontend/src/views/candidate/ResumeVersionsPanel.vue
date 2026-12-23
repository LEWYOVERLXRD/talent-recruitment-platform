<template>
  <div class="resume-panel">
    <div class="panel-toolbar">
      <el-upload
        v-if="canMutate"
        class="upload-box"
        :disabled="uploading"
        :show-file-list="false"
        accept=".pdf,.docx,.txt"
        :before-upload="beforeUpload"
        :http-request="doUpload"
      >
        <el-button type="primary" :loading="uploading">
          <el-icon v-if="!uploading" class="btn-icon"><Upload /></el-icon>
          上传新版本
        </el-button>
      </el-upload>
      <span v-if="canMutate" class="hint">支持 PDF、Word（DOCX）、TXT，单个文件不超过 10MB（上传后自动解析）</span>
    </div>

    <div v-loading="loading" class="version-list">
      <article
        v-for="row in pagedRows"
        :key="row.id"
        class="version-card"
        :class="{ 'is-primary': row.is_primary }"
      >
        <div class="version-card__main">
          <div class="version-card__head">
            <span class="file-name" :title="row.original_name">{{ row.original_name ?? '未命名简历' }}</span>
            <span v-if="row.is_primary" class="primary-flag">主简历</span>
          </div>
          <div class="version-card__meta">
            <span class="version-facts">
              {{ (row.file_type ?? '文件').toUpperCase() }} · {{ formatSize(row.file_size) }} ·
              {{ fmt(row.created_at).slice(0, 16) }}
            </span>
            <span
              v-if="row.parse_status === 'failed'"
              class="status-pill status-pill--danger"
            >识别失败，点击预览重试</span>
          </div>
        </div>
        <div class="version-card__actions">
          <el-button link type="primary" @click="openText(row)">
            <el-icon class="btn-icon"><Document /></el-icon>预览
          </el-button>
          <el-button
            v-if="canMutate && !row.is_primary"
            link
            type="success"
            :loading="row._setting"
            :disabled="setting"
            @click="setPrimary(row)"
          >
            设为主简历
          </el-button>
          <el-button link :loading="row._downloading" @click="download(row)">下载</el-button>
        </div>
      </article>
      <el-empty
        v-if="!loading && rows.length === 0"
        :description="canMutate ? '暂无简历版本，点击上方「上传新版本」上传第一份简历' : '暂无简历版本'"
      />
    </div>
    <el-pagination
      v-if="rows.length > 0"
      class="pager"
      background
      layout="total, sizes, prev, pager, next"
      :page-sizes="[10, 20, 50]"
      v-model:current-page="page"
      v-model:page-size="pageSize"
      :total="rows.length"
      @size-change="page = 1"
    />

    <!-- 查看正文弹窗 -->
    <el-dialog
      v-model="textVisible"
      :title="dialogTitle"
      width="min(720px, calc(100vw - 32px))"
      top="6vh"
    >
      <div v-loading="textLoading" class="text-body">
        <el-alert
          v-if="detail && detail.parse_status === 'failed'"
          title="正文识别失败，请重试，或上传可复制文本的 PDF / Word 文件"
          type="error"
          :closable="false"
          show-icon
          class="mb"
        >
          <details class="parse-error-reason">
            <summary>查看原始原因</summary>
            <span>{{ detail.parse_error || '未知原因' }}</span>
          </details>
        </el-alert>
        <template v-if="detail && detail.parse_status === 'success'">
          <pre class="parsed-text">{{ detail.parsed_text }}</pre>
          <div class="frozen-tip">正文识别完成后不可直接修改，如需修改请上传新版本简历。</div>
        </template>
        <el-empty
          v-else-if="detail && detail.parse_status !== 'failed'"
          description="正文尚未识别，可点击下方「识别正文」开始识别"
        />
      </div>
      <template #footer>
        <el-button @click="textVisible = false">关闭</el-button>
        <el-button
          v-if="canMutate && detail && detail.parse_status !== 'success'"
          type="primary"
          :loading="textLoading"
          @click="doParse(detail)"
        >
          {{ detail.parse_status === 'failed' ? '重新识别' : '识别正文' }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  uploadResume,
  allResumeVersions,
  getResume,
  parseResume,
  setPrimaryResume,
  downloadResume,
} from '@/api/resume'

const props = defineProps({
  candidate: { type: Object, required: true },
  canMutate: { type: Boolean, default: false },
})
const emit = defineEmits(['open-skills', 'access-lost'])

const loading = ref(false)
const uploading = ref(false)
const rows = ref([])
const page = ref(1)
const pageSize = ref(20)
const setting = ref(false)
let active = true
let loadSequence = 0
let textSequence = 0

const textVisible = ref(false)
const textLoading = ref(false)
const detail = ref(null)

const pagedRows = computed(() =>
  rows.value.slice((page.value - 1) * pageSize.value, page.value * pageSize.value),
)
const dialogTitle = computed(() => {
  const version = detail.value?.version
  return version != null ? `正文 · 第 ${version} 版` : '正文'
})

function reportError(error) {
  if (!active) return
  ElMessage.error(error.message || error)
  if ([401, 403, 404].includes(error.status)) {
    rows.value = []
    detail.value = null
    textVisible.value = false
    emit('access-lost')
  }
}

function parseText(s) {
  return { pending: '正文识别中', success: '正文已识别', failed: '正文识别失败' }[s] || '状态未知'
}
function extractionText(s) {
  return { pending: '识别中', success: '已完成', failed: '识别失败' }[s] || '状态未知'
}
function parsePill(s) {
  return { pending: 'status-pill--info', success: 'status-pill--success', failed: 'status-pill--danger' }[s] ||
    'status-pill--neutral'
}
function fmt(t) {
  return t ? String(t).replace('T', ' ').slice(0, 19) : '未知'
}
function formatSize(n) {
  if (n == null) return '未知'
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / 1024 / 1024).toFixed(1)} MB`
}

async function load() {
  const sequence = ++loadSequence
  loading.value = true
  try {
    const data = await allResumeVersions(props.candidate.id)
    if (!active || sequence !== loadSequence) return
    rows.value = data.map((r) => ({ ...r, _setting: false, _downloading: false }))
    page.value = Math.min(page.value, Math.max(1, Math.ceil(rows.value.length / pageSize.value)))
  } catch (e) {
    if (!active || sequence !== loadSequence) return
    reportError(e)
    rows.value = []
  } finally {
    if (active && sequence === loadSequence) loading.value = false
  }
}

function beforeUpload(file) {
  const name = (file.name || '').toLowerCase()
  const okType = /\.(pdf|docx|txt)$/.test(name)
  if (!okType) {
    ElMessage.warning('仅支持 PDF、Word（DOCX）、TXT 文件')
    return false
  }
  if (file.size > 10 * 1024 * 1024) {
    ElMessage.warning('单个文件不能超过 10MB')
    return false
  }
  return true
}

async function doUpload({ file }) {
  if (uploading.value) return
  uploading.value = true
  try {
    const created = await uploadResume(props.candidate.id, file)
    if (!active) return
    ElMessage.success('上传成功，正在后台识别正文')
    await load()
    // 自动静默解析正文，业务人员无需再手动点「识别正文」
    const targetId = created?.id ?? rows.value[0]?.id
    if (targetId != null) {
      parseResume(targetId).then(() => load()).catch(() => load())
    }
  } catch (e) {
    reportError(e)
  } finally {
    uploading.value = false
  }
}

async function openText(row) {
  const sequence = ++textSequence
  textVisible.value = true
  textLoading.value = true
  detail.value = null
  try {
    const data = await getResume(row.id)
    if (active && sequence === textSequence) detail.value = data
  } catch (e) {
    if (sequence === textSequence) reportError(e)
  } finally {
    if (active && sequence === textSequence) textLoading.value = false
  }
}

async function doParse(row) {
  if (textLoading.value) return
  textLoading.value = true
  const sequence = ++textSequence
  try {
    const d = await parseResume(row.id)
    if (!active || sequence !== textSequence) return
    detail.value = d
    ElMessage.success('正文识别完成')
    await load()
  } catch (e) {
    if (!active || sequence !== textSequence) return
    reportError(e)
    if (![401, 403, 404].includes(e.status)) {
      const data = await getResume(row.id).catch(reportError)
      if (active && sequence === textSequence && data) detail.value = data
      await load()
    }
  } finally {
    textLoading.value = false
  }
}

async function setPrimary(row) {
  if (setting.value) return
  setting.value = true
  // 乐观锁：携带当前主简历 id，服务端校验通过才切换
  const currentPrimary = rows.value.find((r) => r.is_primary)
  row._setting = true
  try {
    await setPrimaryResume(row.id, currentPrimary ? currentPrimary.id : null)
    ElMessage.success('已切换主简历')
    await load()
  } catch (e) {
    reportError(e)
    await load()
  } finally {
    row._setting = false
    setting.value = false
  }
}

async function download(row) {
  if (row._downloading) return
  row._downloading = true
  try {
    await downloadResume(row.id, row.original_name || undefined)
  } catch (e) {
    reportError(e)
  } finally {
    row._downloading = false
  }
}

function openSkills(row) {
  emit('open-skills', row.id)
}

onMounted(load)
defineExpose({ refresh: load })
onBeforeUnmount(() => { active = false; ++loadSequence; ++textSequence })
</script>

<style scoped>
.panel-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 14px;
}

.upload-box {
  display: inline-flex;
}

.hint {
  color: var(--app-muted);
  font-size: 12px;
}

.toolbar-spring {
  flex: 1;
}

.btn-icon {
  margin-right: 4px;
}

.version-list {
  min-height: 120px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.version-card {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
  padding: 14px 16px;
  border: 1px solid var(--app-border);
  border-radius: 10px;
  background: var(--app-surface);
}

.version-card.is-primary {
  border-color: #c7d9fb;
  background: #f8faff;
  box-shadow: inset 3px 0 0 0 var(--app-primary);
}

.version-card__main {
  flex: 1;
  min-width: 220px;
}

.version-card__head {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.version-badge {
  flex-shrink: 0;
  padding: 2px 8px;
  border-radius: 6px;
  background: #f1f5f9;
  color: #475569;
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.primary-flag {
  flex-shrink: 0;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--app-primary);
  color: #fff;
  font-size: 11px;
  font-weight: 600;
  line-height: 1.5;
}

.file-name {
  font-weight: 600;
  color: var(--app-text-title);
  font-size: 13px;
  overflow-wrap: anywhere;
}

.version-card__meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 9px;
}

.version-facts {
  color: var(--app-muted);
  font-size: 12px;
}

.version-card__actions {
  display: flex;
  align-items: center;
  flex-shrink: 0;
  margin-left: auto;
}

.pager {
  margin-top: 14px;
  justify-content: flex-end;
}

.text-body {
  min-height: 160px;
}

.mb {
  margin-bottom: 12px;
}

.parsed-text {
  margin: 0;
  max-height: 46vh;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-word;
  background: #f8fafc;
  border: 1px solid var(--app-border);
  padding: 12px 14px;
  border-radius: 8px;
  font-family: inherit;
  font-size: 13px;
  line-height: 1.7;
}

.frozen-tip {
  margin-top: 8px;
  color: var(--app-muted);
  font-size: 12px;
}

.parse-error-reason {
  margin-top: 6px;
  font-size: 12px;
  line-height: 1.6;
}

.parse-error-reason summary {
  cursor: pointer;
  user-select: none;
}

.parse-error-reason span {
  display: block;
  margin-top: 4px;
  overflow-wrap: anywhere;
  opacity: 0.85;
}
</style>
