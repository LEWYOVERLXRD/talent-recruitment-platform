<template>
  <el-drawer
    :model-value="modelValue"
    size="min(620px, 95vw)"
    append-to-body
    @update:model-value="onVisibleChange"
  >
    <template #header>
      <div class="qr-head">
        <div class="qr-head__main">
          <div class="qr-head__title-row">
            <span class="qr-head__title" :title="displayTitle">{{ displayTitle }}</span>
            <span v-if="isBusy" class="qr-head__loading">
              <el-icon class="is-loading"><Loading /></el-icon>
              加载中
            </span>
          </div>
          <div v-if="subtitleText" class="qr-head__subtitle" :title="subtitleText">{{ subtitleText }}</div>
          <div v-if="displayFileName" class="qr-head__file">
            <el-icon><Document /></el-icon>
            <span class="qr-head__file-name" :title="displayFileName">{{ displayFileName }}</span>
          </div>
        </div>
        <div class="qr-head__actions">
          <el-button
            v-if="canDownload"
            type="primary"
            plain
            size="small"
            :loading="downloading"
            @click="onDownload"
          >
            <el-icon v-if="!downloading"><Download /></el-icon>
            下载简历
          </el-button>
          <slot name="header-actions" />
        </div>
      </div>
    </template>

    <div class="qr-body">
      <div v-if="isBusy" class="qr-loading" aria-busy="true" aria-live="polite">
        <p class="qr-loading__tip">
          <el-icon class="is-loading"><Loading /></el-icon>
          正在加载简历正文…
        </p>
        <el-skeleton :rows="10" animated />
      </div>

      <pre v-else-if="displayText" class="qr-paper">{{ displayText }}</pre>

      <div v-else-if="error" class="qr-state">
        <el-alert :title="error" type="error" :closable="false" show-icon />
        <div class="qr-state__actions">
          <el-button type="primary" plain size="small" :loading="isBusy" @click="retry">
            <el-icon><Refresh /></el-icon>
            重新加载
          </el-button>
        </div>
      </div>

      <div v-else-if="parseStatus === 'failed'" class="qr-state">
        <el-alert
          title="简历正文识别失败，可前往候选人档案重新识别后查看"
          type="error"
          :closable="false"
          show-icon
        >
          <p v-if="parseError" class="qr-state__reason">原因：{{ parseError }}</p>
        </el-alert>
        <div class="qr-state__actions">
          <el-button type="primary" plain size="small" :loading="isBusy" @click="retry">
            <el-icon><Refresh /></el-icon>
            重新加载
          </el-button>
        </div>
      </div>

      <el-empty
        v-else-if="parseStatus === 'pending'"
        description="简历正文尚未识别，请前往候选人档案完成正文识别后查看"
        :image-size="84"
      />

      <el-empty
        v-else-if="!hasResumeId"
        description="暂无可预览的简历内容"
        :image-size="84"
      />

      <el-empty
        v-else
        description="该简历暂无可展示的正文内容"
        :image-size="84"
      />
    </div>

    <template v-if="actions" #footer>
      <div class="qr-footer">
        <slot name="footer">
          <el-button @click="close">关闭</el-button>
        </slot>
      </div>
    </template>
  </el-drawer>
</template>

<script setup>
// 右侧快捷简历预览抽屉：支持直接传入正文（parsedText）或按 resumeId 自动拉取 getResume
import { ref, computed, reactive, watch, onBeforeUnmount, getCurrentInstance } from 'vue'
import { ElMessage } from 'element-plus'
import { Download, Document, Loading, Refresh } from '@element-plus/icons-vue'
import { getResume, downloadResume } from '@/api/resume'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  resumeId: { type: [Number, String], default: null },
  candidateId: { type: [Number, String], default: null },
  applicationId: { type: [Number, String], default: null },
  loading: { type: Boolean, default: false },
  parsedText: { type: String, default: '' },
  fileName: { type: String, default: '' },
  actions: { type: Boolean, default: true },
})

const emit = defineEmits(['update:modelValue', 'download'])

const instance = getCurrentInstance()

let active = true
let loadSequence = 0
let loadingKey = null

// 按 resumeId 缓存已拉取的简历详情，避免重复请求；重新加载/失败时强制刷新
const cache = reactive(new Map())
const internalLoading = ref(false)
const error = ref('')
const downloading = ref(false)

const hasResumeId = computed(() => props.resumeId != null && props.resumeId !== '')
const hasParsedProp = computed(() => Boolean(props.parsedText && props.parsedText.trim()))
const isBusy = computed(() => Boolean(props.loading) || internalLoading.value)

const detail = computed(() => {
  if (!hasResumeId.value) return null
  return cache.get(String(props.resumeId)) || null
})

const displayTitle = computed(() => String(props.title || '').trim() || '简历预览')
const subtitleText = computed(() => String(props.subtitle || '').trim())

const displayText = computed(() => {
  if (hasParsedProp.value) return props.parsedText
  const d = detail.value
  if (!d) return ''
  const fields = [d.parsed_text, d.parsedText, d.text, d.content]
  for (const value of fields) {
    if (typeof value === 'string' && value.trim()) return value
  }
  return ''
})

const displayFileName = computed(() => {
  if (String(props.fileName || '').trim()) return String(props.fileName).trim()
  const d = detail.value
  if (!d) return ''
  return String(d.original_name || d.originalName || d.file_name || d.filename || '').trim()
})

const parseStatus = computed(() => {
  const d = detail.value
  return String(d?.parse_status || d?.parseStatus || '').trim()
})

const parseError = computed(() => {
  const d = detail.value
  return String(d?.parse_error || d?.parseError || '').trim()
})

const canDownload = computed(
  () =>
    hasResumeId.value ||
    Boolean(displayFileName.value) ||
    props.candidateId != null ||
    props.applicationId != null,
)

async function loadResume(force = false) {
  if (!hasResumeId.value || hasParsedProp.value) return
  const key = String(props.resumeId)
  if (!force) {
    if (cache.has(key)) return
    if (internalLoading.value && loadingKey === key) return
  }
  const seq = ++loadSequence
  loadingKey = key
  internalLoading.value = true
  error.value = ''
  try {
    const data = await getResume(props.resumeId)
    if (!active || seq !== loadSequence) return
    if (data) cache.set(key, data)
  } catch (e) {
    if (!active || seq !== loadSequence) return
    error.value = e?.message || '简历正文加载失败，请稍后重试'
  } finally {
    if (seq === loadSequence) {
      internalLoading.value = false
      loadingKey = null
    }
  }
}

function retry() {
  if (isBusy.value) return
  loadResume(true)
}

function onVisibleChange(visible) {
  emit('update:modelValue', visible)
}

function close() {
  emit('update:modelValue', false)
}

function hasDownloadListener() {
  const vnodeProps = instance?.vnode?.props
  return Boolean(vnodeProps && typeof vnodeProps.onDownload === 'function')
}

async function onDownload() {
  if (downloading.value) return
  const payload = {
    resumeId: props.resumeId ?? null,
    candidateId: props.candidateId ?? null,
    applicationId: props.applicationId ?? null,
    fileName: displayFileName.value || undefined,
  }
  emit('download', payload)
  // 调用方未监听 download 事件时，若持有 resumeId 则走默认下载（resume.js 的 downloadResume）
  if (hasDownloadListener() || !hasResumeId.value) return
  downloading.value = true
  try {
    await downloadResume(props.resumeId, displayFileName.value || undefined)
  } catch (e) {
    ElMessage.error(e?.message || '简历下载失败，请稍后重试')
  } finally {
    downloading.value = false
  }
}

watch(
  () => props.modelValue,
  (open) => {
    if (!open) return
    error.value = ''
    loadResume(false)
  },
  { immediate: true },
)

watch(
  () => props.resumeId,
  () => {
    error.value = ''
    if (props.modelValue) loadResume(false)
  },
)

onBeforeUnmount(() => {
  active = false
  loadSequence++
})
</script>

<style scoped>
.qr-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  flex: 1;
  min-width: 0;
  padding-right: 4px;
}

.qr-head__main {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  flex: 1;
}

.qr-head__title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.qr-head__title {
  font-size: 16px;
  font-weight: 600;
  line-height: 1.4;
  color: var(--app-text-title, #0f172a);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.qr-head__loading {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
  font-size: 12px;
  color: var(--app-muted, #64748b);
}

.qr-head__subtitle {
  font-size: 12.5px;
  line-height: 1.5;
  color: var(--app-muted, #64748b);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.qr-head__file {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
  font-size: 12px;
  color: var(--app-text-faint, #94a3b8);
}

.qr-head__file-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.qr-head__actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8px;
  flex-shrink: 0;
}

.qr-body {
  display: flex;
  flex-direction: column;
  min-height: 100%;
}

.qr-loading {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.qr-loading__tip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin: 0;
  font-size: 12.5px;
  color: var(--app-muted, #64748b);
}

.qr-paper {
  margin: 0;
  padding: 18px 20px;
  border: 1px solid var(--app-border, #e5eaf2);
  border-radius: 10px;
  background: var(--app-surface, #ffffff);
  color: var(--app-text-body, #334155);
  font-family: inherit;
  font-size: 13.5px;
  line-height: 1.8;
  white-space: pre-wrap;
  word-break: break-word;
  overflow-wrap: anywhere;
}

.qr-state {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 4px 0;
}

.qr-state__reason {
  margin: 6px 0 0;
  font-size: 12px;
  line-height: 1.6;
  word-break: break-word;
}

.qr-state__actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.qr-footer {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8px;
}
</style>
