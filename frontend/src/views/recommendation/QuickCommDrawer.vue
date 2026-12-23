<template>
  <el-drawer
    :model-value="modelValue"
    :title="title"
    size="min(500px, 94vw)"
    append-to-body
    :close-on-click-modal="!saving"
    @update:model-value="onVisibleChange"
  >
    <p class="qc-context">为「{{ candidateLabel }} · {{ jobLabel }}」补充沟通记录，提交后将同步到候选人沟通记录。</p>
    <el-form ref="formRef" :model="form" :rules="rules" label-width="150px" @submit.prevent>
      <el-form-item label="候选人">
        <span class="qc-readonly" :class="{ 'qc-readonly--muted': !String(candidateName || '').trim() }">{{ candidateLabel }}</span>
      </el-form-item>
      <el-form-item label="关联岗位">
        <span class="qc-readonly" :class="{ 'qc-readonly--muted': !String(jobTitle || '').trim() }">{{ jobLabel }}</span>
      </el-form-item>
      <el-form-item label="沟通方式" prop="comm_type">
        <el-select v-model="form.comm_type" style="width: 100%">
          <el-option label="电话" value="call" />
          <el-option label="微信" value="wechat" />
          <el-option label="邮件" value="email" />
          <el-option label="其他" value="other" />
        </el-select>
      </el-form-item>
      <el-form-item label="沟通内容" prop="content">
        <el-input
          v-model="form.content"
          type="textarea"
          :rows="4"
          maxlength="10000"
          show-word-limit
          placeholder="记录本次沟通要点，例如候选人反馈、意向变化与下一步安排"
        />
      </el-form-item>
      <el-form-item label="候选人对该岗位的意向" prop="result">
        <el-radio-group v-model="form.result" class="qc-result-group">
          <el-radio-button value="considering">有意向</el-radio-button>
          <el-radio-button value="undecided">待定</el-radio-button>
          <el-radio-button value="not_interested">无意向</el-radio-button>
        </el-radio-group>
      </el-form-item>
      <el-form-item label="沟通时间" prop="communicated_at">
        <el-date-picker
          v-model="form.communicated_at"
          type="datetime"
          value-format="YYYY-MM-DDTHH:mm:ss"
          placeholder="选择沟通时间"
          style="width: 100%"
        />
      </el-form-item>
      <el-form-item label="下次跟进" prop="follow_up_at">
        <el-date-picker
          v-model="form.follow_up_at"
          type="datetime"
          value-format="YYYY-MM-DDTHH:mm:ss"
          placeholder="选择下次跟进时间（可不填）"
          clearable
          style="width: 100%"
        />
      </el-form-item>
    </el-form>
    <template #footer>
      <div class="qc-footer-wrap">
        <p v-if="submitError" class="qc-error">{{ submitError }}</p>
        <div class="qc-footer">
          <el-button :disabled="saving" @click="onVisibleChange(false)">取消</el-button>
          <el-button type="primary" :loading="saving" @click="submit">保存记录</el-button>
        </div>
      </div>
    </template>
  </el-drawer>
</template>

<script setup>
// 快速追加沟通抽屉：字段与 @/api/communication 的 addCommunication 入参一一对应
import { ref, reactive, computed, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { addCommunication } from '@/api/communication'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  candidateId: { type: Number, required: true },
  jobId: { type: Number, default: null },
  candidateName: { type: String, default: '' },
  jobTitle: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue', 'created'])

const formRef = ref(null)
const saving = ref(false)
const submitError = ref('')

const form = reactive({
  comm_type: 'wechat',
  content: '',
  result: '',
  communicated_at: '',
  follow_up_at: null,
})

const rules = {
  comm_type: [{ required: true, message: '请选择沟通方式', trigger: 'change' }],
  content: [{ required: true, message: '请填写沟通内容', trigger: 'blur' }],
  result: [{ required: true, message: '请选择候选人对该岗位的意向', trigger: 'change' }],
  communicated_at: [{ required: true, message: '请选择沟通时间', trigger: 'change' }],
}

const candidateLabel = computed(() => String(props.candidateName || '').trim() || '候选人信息缺失')
const jobLabel = computed(() => String(props.jobTitle || '').trim() || '未关联岗位')
const title = computed(() => '记录一次沟通')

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

function fmtFollowUp(value) {
  if (!value) return ''
  return String(value).replace('T', ' ').slice(0, 16)
}

function resetForm() {
  form.comm_type = 'wechat'
  form.content = ''
  form.result = ''
  form.communicated_at = nowIso()
  form.follow_up_at = null
  submitError.value = ''
  formRef.value?.clearValidate()
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) resetForm()
  },
)

function onVisibleChange(visible) {
  if (saving.value && !visible) return
  emit('update:modelValue', visible)
}

async function submit() {
  if (saving.value) return
  submitError.value = ''
  try {
    await formRef.value?.validate()
  } catch {
    return
  }
  saving.value = true
  try {
    const record = await addCommunication(props.candidateId, {
      job_id: props.jobId ?? null,
      comm_type: form.comm_type,
      content: form.content,
      result: form.result,
      communicated_at: withLocalTimezone(form.communicated_at),
      follow_up_at: withLocalTimezone(form.follow_up_at),
    })
    const followUpText = fmtFollowUp(record?.follow_up_at || form.follow_up_at)
    ElMessage.success(followUpText ? `已记录沟通，下次跟进：${followUpText}` : '已记录沟通')
    emit('created', record)
    emit('update:modelValue', false)
  } catch (e) {
    const msg = e?.message || '保存失败，请稍后重试'
    submitError.value = msg
    ElMessage.error(msg)
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.qc-context {
  margin: 0 0 14px;
  padding: 8px 12px;
  border-radius: 8px;
  background: #f8fafc;
  color: var(--app-muted, #64748b);
  font-size: 12px;
  line-height: 1.6;
}

.qc-readonly {
  font-size: 13px;
  font-weight: 600;
  color: var(--app-text-title, #0f172a);
}

.qc-readonly--muted {
  font-weight: 500;
  color: var(--app-text-faint, #94a3b8);
}

.qc-result-group {
  flex-wrap: wrap;
}

.qc-footer-wrap {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.qc-error {
  margin: 0;
  color: var(--el-color-danger, #f56c6c);
  font-size: 12px;
  line-height: 1.5;
}

.qc-footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}
</style>
