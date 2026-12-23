<template>
  <section class="reader">
    <header class="reader-bar">
      <el-select
        :model-value="resumeId"
        class="reader-bar__select"
        placeholder="选择简历版本"
        filterable
        @change="onSelect"
      >
        <el-option
          v-for="r in resumes"
          :key="r.id"
          :value="r.id"
          :label="versionLabel(r)"
        />
      </el-select>
      <el-button
        class="reader-bar__download"
        type="primary"
        plain
        :loading="downloading"
        :disabled="resumeId == null"
        @click="download"
      >
        <el-icon v-if="!downloading" class="btn-icon"><Download /></el-icon>
        下载
      </el-button>
      <span class="status-pill" :class="statusPill.cls">{{ statusPill.text }}</span>
    </header>

    <div v-loading="detailLoading" class="reader-body">
      <el-alert v-if="detailError" :title="detailError" type="error" :closable="false" show-icon>
        <details v-if="detailErrorDetail" class="parse-error-reason">
          <summary>查看原始原因</summary>
          <span>{{ detailErrorDetail }}</span>
        </details>
      </el-alert>
      <template v-else-if="detail">
        <el-alert
          v-if="detail.parse_status === 'failed'"
          title="正文识别失败，请重试，或上传可复制文本的 PDF / Word 文件"
          type="error"
          :closable="false"
          show-icon
        >
          <details class="parse-error-reason">
            <summary>查看原始原因</summary>
            <span>{{ detail.parse_error || '未知原因' }}</span>
          </details>
        </el-alert>
        <div v-else-if="detail.parse_status === 'pending'" class="reader-placeholder">
          <el-empty
            description="正文尚未识别，请到「简历版本管理」查看正文并点击「识别正文」"
            :image-size="84"
          />
        </div>
        <template v-else-if="detail.parse_status === 'success'">
          <p v-if="showMissTip" class="reader-miss">当前简历中未找到该技能的原文依据，可能已切换或修改了简历版本</p>
          <p v-else-if="segments.matchCount > 1" class="reader-miss reader-multi">该依据在简历中出现 {{ segments.matchCount }} 次，已定位到第 1 处</p>
          <pre v-if="segments.hit" class="reader-text"><template v-for="(part, i) in segments.parts" :key="i"><mark v-if="part.mark" ref="evidenceMark" class="evidence-mark">{{ part.text }}</mark><template v-else>{{ part.text }}</template></template></pre>
          <pre v-else class="reader-text">{{ text }}</pre>
        </template>
        <div v-else class="reader-placeholder">
          <el-empty description="正文尚未识别，请先完成正文识别" :image-size="84" />
        </div>
      </template>
      <div v-else-if="!detailLoading" class="reader-placeholder">
        <el-empty description="选择版本后可阅读简历正文" :image-size="84" />
      </div>
    </div>
  </section>
</template>

<script setup>
import { ref, computed, watch, nextTick, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { getResume, downloadResume } from '@/api/resume'

const props = defineProps({
  resumes: { type: Array, default: () => [] },
  resumeId: { type: Number, default: null },
  highlightEvidence: { type: String, default: '' },
})
const emit = defineEmits(['update:resumeId'])

let active = true
let loadSequence = 0

const detail = ref(null)
const detailLoading = ref(false)
const detailError = ref('')
const detailErrorDetail = ref('')
const downloading = ref(false)
const evidenceMark = ref(null)

const selected = computed(() => props.resumes.find((r) => r.id === props.resumeId) || null)
const text = computed(() => detail.value?.parsed_text || '')

// 证据高亮分段：归一化换行后收集全部非重叠命中，交替渲染原文片段与 mark，禁止 v-html
const segments = computed(() => {
  const rawText = text.value
  const ev = props.highlightEvidence
  if (!ev || detail.value?.parse_status !== 'success' || !rawText) {
    return { hit: false, matchCount: 0, parts: [] }
  }
  const normText = rawText.replace(/\r\n/g, '\n').replace(/\r/g, '\n')
  const normEv = ev.replace(/\r\n/g, '\n').replace(/\r/g, '\n')
  const parts = []
  let matchCount = 0
  if (normEv) {
    let from = 0
    let idx
    while ((idx = normText.indexOf(normEv, from)) !== -1) {
      if (idx > from) parts.push({ mark: false, text: normText.slice(from, idx) })
      parts.push({ mark: true, text: normText.slice(idx, idx + normEv.length) })
      matchCount += 1
      from = idx + normEv.length
    }
    if (matchCount > 0 && from < normText.length) parts.push({ mark: false, text: normText.slice(from) })
  }
  return { hit: matchCount > 0, matchCount, parts }
})
const showMissTip = computed(
  () => !!props.highlightEvidence && detail.value?.parse_status === 'success' && !segments.value.hit,
)

const STATUS_PILLS = {
  pending: { text: '正文识别中', cls: 'status-pill--info' },
  success: { text: '正文已识别', cls: 'status-pill--success' },
  failed: { text: '正文识别失败', cls: 'status-pill--danger' },
}
const statusPill = computed(() => {
  const s = detail.value?.parse_status ?? selected.value?.parse_status
  return STATUS_PILLS[s] || { text: '状态未知', cls: 'status-pill--neutral' }
})

function versionLabel(r) {
  const version = r?.version != null ? `第 ${r.version} 版` : '未命名版本'
  const base = `${version} · ${r?.original_name || '未命名文件'}`
  return r?.is_primary ? `主简历 · ${base}` : base
}

function onSelect(id) {
  emit('update:resumeId', id)
}

// 版本切换即拉取详情；序号守卫防止旧响应覆盖新版本正文
async function loadDetail() {
  const sequence = ++loadSequence
  detailError.value = ''
  detailErrorDetail.value = ''
  detail.value = null
  if (props.resumeId == null) {
    detailLoading.value = false
    return
  }
  detailLoading.value = true
  try {
    const data = await getResume(props.resumeId)
    if (!active || sequence !== loadSequence) return
    detail.value = data
  } catch (e) {
    if (!active || sequence !== loadSequence) return
    // 仅在页内展示一次错误，避免与全局 toast 重复提示
    detailError.value = '正文加载失败，请稍后重试或切换版本'
    detailErrorDetail.value = String(e?.message || e || '')
  } finally {
    if (active && sequence === loadSequence) detailLoading.value = false
  }
}

watch(() => props.resumeId, loadDetail, { immediate: true })
// 同版本在右侧触发解析后，parse_status 变更自动重拉正文，无需手动刷新页面
watch(() => selected.value?.parse_status, (next, prev) => {
  if (next && next !== prev && detail.value?.id === props.resumeId && detail.value?.parse_status !== next) {
    loadDetail()
  }
})

// 证据命中时平滑定位到第 1 处 mark 并重放脉冲动画（重排触发重启）
watch([() => props.highlightEvidence, detail], async () => {
  if (!segments.value.hit) return
  await nextTick()
  const marks = Array.isArray(evidenceMark.value) ? evidenceMark.value : [evidenceMark.value]
  const mark = marks[0]
  if (!mark) return
  mark.scrollIntoView({ behavior: 'smooth', block: 'center' })
  mark.classList.remove('evidence-mark--pulse')
  void mark.offsetWidth
  mark.classList.add('evidence-mark--pulse')
})

async function download() {
  if (downloading.value || props.resumeId == null) return
  downloading.value = true
  try {
    await downloadResume(props.resumeId, selected.value?.original_name || undefined)
  } catch (e) {
    if (active) ElMessage.error(e?.message || e)
  } finally {
    downloading.value = false
  }
}

onBeforeUnmount(() => {
  active = false
  ++loadSequence
})
</script>

<style scoped>
.reader {
  display: flex;
  flex-direction: column;
  min-width: 0;
  background: var(--app-surface);
  border: 1px solid var(--app-border);
  border-radius: 12px;
  box-shadow: var(--app-shadow-sm);
}

.reader-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding: 12px 14px;
  border-bottom: 1px solid var(--app-border);
}

.reader-bar__select {
  flex: 1 1 200px;
  min-width: 180px;
  max-width: 420px;
}

.reader-bar__download {
  flex-shrink: 0;
}

.btn-icon {
  margin-right: 4px;
}

.reader-body {
  position: relative;
  height: calc(100vh - 260px);
  min-height: 420px;
  padding: 16px 18px;
  overflow-y: auto;
}

.reader-text {
  margin: 0;
  font-family: inherit;
  font-size: 13px;
  line-height: 1.85;
  color: var(--app-text-body);
  white-space: pre-wrap;
  word-break: break-word;
}

.evidence-mark {
  padding: 1px 3px;
  border-radius: 2px;
  background: #fef3c7;
  color: #b45309;
}

.evidence-mark--pulse {
  animation: evidence-pulse 1.6s ease-out 1 both;
}

@keyframes evidence-pulse {
  0% {
    background: #fcd34d;
    box-shadow: 0 0 0 5px rgba(251, 191, 36, 0.4);
  }
  100% {
    background: #fef3c7;
    box-shadow: 0 0 0 0 rgba(251, 191, 36, 0);
  }
}

.reader-miss {
  margin: 0 0 12px;
  padding: 6px 12px;
  border: 1px solid #fde68a;
  border-left: 3px solid var(--app-warning);
  border-radius: 8px;
  background: var(--app-warning-bg);
  color: var(--app-warning);
  font-size: 12px;
}

.reader-multi {
  border-color: #dbeafe;
  border-left-color: var(--app-primary);
  background: var(--app-primary-soft);
  color: var(--app-primary-dark);
}

.reader-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 240px;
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

@media (max-width: 900px) {
  .reader-body {
    height: auto;
    min-height: 240px;
    max-height: 70vh;
  }

  .reader-bar__select {
    max-width: none;
  }
}
</style>
