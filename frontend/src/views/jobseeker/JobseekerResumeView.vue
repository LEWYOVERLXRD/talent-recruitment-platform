<template>
  <div class="app-page js-resume-page">
    <div class="js-page-head">
      <div>
        <h1>我的简历</h1>
        <p class="js-page-sub">完善个人资料并管理附件简历，投递时默认发送标为「默认」的那一份</p>
      </div>
    </div>

    <div class="js-resume-grid" v-loading="loading">
      <!-- 左栏：在线求职名片（默认展示态）+ 编辑弹窗 -->
      <div class="js-resume-main">
        <section class="js-panel js-card-panel">
          <div class="js-card-head">
            <span class="js-card-avatar">{{ nameInitial }}</span>
            <div class="js-card-identity">
              <div class="js-card-name-row">
                <h2>{{ form.name || '未填写姓名' }}</h2>
                <span v-if="salaryBadge" class="js-card-salary">{{ salaryBadge }}</span>
              </div>
            </div>
            <el-button class="js-edit-btn" plain @click="openEdit">编辑资料</el-button>
          </div>

          <div v-if="infoItems.length" class="js-info-list">
            <div v-for="item in infoItems" :key="item.label" class="js-info-row">
              <span class="js-info-label">{{ item.label }}</span>
              <span class="js-info-value">{{ item.value }}</span>
            </div>
          </div>
          <p v-if="infoItems.length < 3" class="js-card-hint">
            资料尚未完善，点击右上角「编辑资料」补充
          </p>
        </section>
      </div>

      <!-- 右栏：附件简历管理（干净清爽，隐藏后台版本号与识别状态词） -->
      <aside class="js-resume-side">
        <section class="js-panel js-attach-panel">
          <div class="js-panel-head">
            <div>
              <h3>附件简历 <span v-if="resumes.length" class="js-count">{{ resumes.length }}</span></h3>
              <p>PDF / Word / TXT，不超过 10 MB</p>
            </div>
            <el-upload
              :show-file-list="false"
              :disabled="uploading"
              accept=".pdf,.docx,.txt"
              :before-upload="beforeUpload"
              :http-request="upload"
            >
              <el-button type="primary" size="small" class="js-indigo-btn" :loading="uploading">
                {{ uploading ? '上传中…' : '+ 上传简历' }}
              </el-button>
            </el-upload>
          </div>

          <div v-if="resumes.length" class="js-attach-list">
            <article
              v-for="row in resumes"
              :key="row.id"
              class="js-attach-card"
              :class="{ 'is-primary': row.is_primary }"
            >
              <div class="js-attach-card__top">
                <span class="js-doc-icon"><el-icon><Document /></el-icon></span>
                <div class="js-attach-card__info">
                  <div class="js-attach-name" :title="resumeName(row)">{{ resumeName(row) }}</div>
                  <div class="js-attach-meta">
                    <span v-if="formatSize(row?.file_size)">{{ formatSize(row.file_size) }}</span>
                    <span v-if="formatDate(row?.created_at)">{{ formatDate(row.created_at) }} 上传</span>
                  </div>
                </div>
                <span v-if="row.is_primary" class="js-default-badge">默认</span>
              </div>

              <div v-if="row?.parse_status === 'failed'" class="js-attach-warn">
                暂无法在线预览，文件仍可正常下载投递
              </div>

              <div class="js-attach-ops">
                <el-button
                  v-if="!row.is_primary"
                  link
                  type="primary"
                  size="small"
                  :loading="primarySavingId === row.id"
                  :disabled="primarySavingId != null && primarySavingId !== row.id"
                  @click="setPrimary(row)"
                >
                  设为默认
                </el-button>
                <el-button
                  link
                  type="primary"
                  size="small"
                  :loading="previewingId === row.id"
                  @click="previewResume(row)"
                >
                  预览
                </el-button>
                <el-button
                  link
                  size="small"
                  :loading="downloadingId === row.id"
                  @click="downloadResume(row)"
                >
                  下载
                </el-button>
              </div>
            </article>
          </div>

          <el-upload
            v-else
            drag
            class="js-empty-upload"
            :show-file-list="false"
            :disabled="uploading"
            accept=".pdf,.docx,.txt"
            :before-upload="beforeUpload"
            :http-request="upload"
          >
            <span class="js-empty-icon"><el-icon><Upload /></el-icon></span>
            <p class="js-empty-title">上传你的第一份简历</p>
            <p class="js-empty-sub">拖拽文件到此处，或点击选择文件</p>
          </el-upload>
        </section>
      </aside>
    </div>

    <!-- 编辑资料弹窗 -->
    <el-dialog
      v-model="editVisible"
      title="编辑资料"
      width="min(720px, 94vw)"
      class="js-edit-dialog"
      append-to-body
      @closed="onEditClosed"
    >
      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        label-position="top"
        class="js-profile-form"
        @submit.prevent
      >
        <div class="js-form-grid">
          <el-form-item label="姓名" prop="name">
            <el-input v-model="form.name" maxlength="50" placeholder="请输入姓名" />
          </el-form-item>
          <el-form-item label="手机号" prop="phone">
            <el-input v-model="form.phone" maxlength="20" clearable placeholder="如 13800138000" />
          </el-form-item>
          <el-form-item label="邮箱" prop="email">
            <el-input v-model="form.email" maxlength="100" clearable placeholder="如 name@example.com" />
          </el-form-item>
          <el-form-item label="期望城市" prop="expected_location">
            <el-input v-model="form.expected_location" maxlength="100" clearable placeholder="如：上海 / 杭州" />
          </el-form-item>
          <el-form-item label="当前公司" prop="current_company">
            <el-input v-model="form.current_company" maxlength="100" clearable placeholder="选填" />
          </el-form-item>
          <el-form-item label="当前职位" prop="current_position">
            <el-input v-model="form.current_position" maxlength="100" clearable placeholder="选填" />
          </el-form-item>
          <el-form-item label="最高学历" prop="education">
            <el-select
              v-model="form.education"
              clearable
              filterable
              allow-create
              default-first-option
              placeholder="请选择最高学历"
              style="width: 100%"
            >
              <el-option v-for="item in EDUCATION_OPTIONS" :key="item" :label="item" :value="item" />
            </el-select>
          </el-form-item>
          <el-form-item label="工作年限" prop="years_of_experience">
            <el-input-number
              v-model="form.years_of_experience"
              :min="0"
              :max="60"
              :step="1"
              controls-position="right"
              style="width: 100%"
            />
          </el-form-item>
        </div>

        <el-form-item label="期望薪资" prop="expected_salary" class="js-salary-item">
          <div class="salary-field">
            <el-radio-group v-model="salaryMode" size="small">
              <el-radio-button value="range">薪资区间</el-radio-button>
              <el-radio-button value="negotiable">面议</el-radio-button>
              <el-radio-button value="text">自定义</el-radio-button>
            </el-radio-group>
            <div v-if="salaryMode === 'range'" class="salary-range">
              <el-input-number v-model="salary.min" :min="0" :max="999" :step="1" controls-position="right" />
              <span class="salary-sep">至</span>
              <el-input-number v-model="salary.max" :min="0" :max="999" :step="1" controls-position="right" />
              <span class="salary-unit">K/月</span>
            </div>
            <el-input
              v-else-if="salaryMode === 'text'"
              v-model="salary.text"
              maxlength="50"
              clearable
              placeholder="如 15K/月"
            />
            <span v-else class="salary-negotiable">投递时将展示为“面议”</span>
          </div>
        </el-form-item>
      </el-form>

      <template #footer>
        <div class="js-dialog-foot">
          <span v-if="isDirty" class="unsaved-hint">有未保存修改</span>
          <el-button @click="editVisible = false">取消</el-button>
          <el-button
            type="primary"
            class="js-indigo-btn"
            :loading="saving"
            :disabled="saving || !isDirty"
            @click="saveProfile"
          >
            保存资料
          </el-button>
        </div>
      </template>
    </el-dialog>

    <el-dialog v-model="previewVisible" :title="previewTitle" width="min(720px, 94vw)" append-to-body>
      <div v-loading="previewLoading" class="preview-body">
        <pre v-if="previewText" class="preview-text">{{ previewText }}</pre>
        <el-empty v-else-if="!previewLoading" description="暂无可在线预览的正文内容，你可以直接下载查看" :image-size="72" />
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getProfile, updateProfile, listMyResumes, uploadMyResume, setMyPrimaryResume, parseMyResume } from '@/api/jobseeker'
import { downloadResume as downloadResumeFile, getResume as getResumeDetail } from '@/api/resume'

const loading = ref(false)
const uploading = ref(false)
const resumes = ref([])
const profile = ref(null)
const primarySavingId = ref(null)
const downloadingId = ref(null)
const previewingId = ref(null)
const saving = ref(false)
const formRef = ref(null)
const baseline = ref('')
const salaryMode = ref('range')
const salary = reactive({ min: null, max: null, text: '' })
const editVisible = ref(false)
const previewVisible = ref(false)
const previewLoading = ref(false)
const previewTitle = ref('简历预览')
const previewText = ref('')

const EDUCATION_OPTIONS = ['高中及以下', '大专', '本科', '硕士', '博士', '其他']

const form = reactive({
  name: '',
  phone: '',
  email: '',
  current_company: '',
  current_position: '',
  education: '',
  years_of_experience: null,
  expected_salary: '',
  expected_location: '',
})

const nameInitial = computed(() => (String(form.name || '').trim() || '我').slice(0, 1))
const salaryBadge = computed(() => salaryValue())

// 展示态：仅列出有值的只读字段
const infoItems = computed(() => {
  const items = []
  const companyRole = [form.current_position, form.current_company]
    .map((v) => String(v || '').trim())
    .filter(Boolean)
    .join(' · ')
  if (companyRole) items.push({ label: '当前公司/职位', value: companyRole })
  if (form.years_of_experience != null) {
    items.push({ label: '工作年限', value: `${form.years_of_experience} 年` })
  }
  if (String(form.education || '').trim()) {
    items.push({ label: '最高学历', value: String(form.education).trim() })
  }
  if (String(form.expected_location || '').trim()) {
    items.push({ label: '期望城市', value: String(form.expected_location).trim() })
  }
  if (String(form.phone || '').trim()) {
    items.push({ label: '手机号', value: String(form.phone).trim() })
  }
  if (String(form.email || '').trim()) {
    items.push({ label: '邮箱', value: String(form.email).trim() })
  }
  return items
})

function pad2(value) { return String(value).padStart(2, '0') }
function formatDate(value) {
  if (value === null || value === undefined || value === '') return ''
  const date = value instanceof Date ? value : new Date(value)
  if (Number.isNaN(date.getTime())) return String(value).replace('T', ' ').slice(0, 10)
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`
}
function formatSize(bytes) {
  const size = Number(bytes)
  if (!Number.isFinite(size) || size <= 0) return ''
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${Math.round(size / 1024)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}
function resumeName(row) {
  const name = String(row?.original_name || '').trim()
  return name || '未命名简历'
}

const SALARY_RANGE_RE = /^(\d+(?:\.\d+)?)\s*(?:[-~～至]\s*(\d+(?:\.\d+)?))?\s*(?:[Kk千])?(?:\s*\/?\s*月)?$/
function setSalaryFrom(value) {
  const text = String(value ?? '').trim()
  if (!text) {
    salaryMode.value = 'range'
    Object.assign(salary, { min: null, max: null, text: '' })
    return
  }
  if (text.includes('面议')) {
    salaryMode.value = 'negotiable'
    Object.assign(salary, { min: null, max: null, text: '' })
    return
  }
  const match = text.match(SALARY_RANGE_RE)
  const min = match ? Number(match[1]) : NaN
  const max = match && match[2] != null ? Number(match[2]) : null
  const validRange = match && Number.isFinite(min) && min <= 999 && (max == null || (Number.isFinite(max) && max <= 999))
  if (validRange) {
    salaryMode.value = 'range'
    salary.min = min
    salary.max = max
    salary.text = ''
    return
  }
  salaryMode.value = 'text'
  salary.min = null
  salary.max = null
  salary.text = text
}
function salaryValue() {
  if (salaryMode.value === 'negotiable') return '面议'
  if (salaryMode.value === 'text') return String(salary.text || '').trim()
  const min = salary.min
  const max = salary.max
  if (min == null && max == null) return ''
  if (min != null && max != null) return `${Math.min(min, max)}-${Math.max(min, max)}K`
  return `${min != null ? min : max}K`
}

function buildPayload() {
  return {
    name: String(form.name || '').trim(),
    phone: String(form.phone || '').trim() || null,
    email: String(form.email || '').trim() || null,
    current_company: String(form.current_company || '').trim() || null,
    current_position: String(form.current_position || '').trim() || null,
    education: String(form.education || '').trim() || null,
    years_of_experience: form.years_of_experience ?? null,
    expected_salary: salaryValue() || null,
    expected_location: String(form.expected_location || '').trim() || null,
  }
}
const isDirty = computed(() => baseline.value !== '' && JSON.stringify(buildPayload()) !== baseline.value)

function fill(data) {
  profile.value = data || null
  const source = data || {}
  Object.assign(form, {
    name: source.name ?? '',
    phone: source.phone ?? '',
    email: source.email ?? '',
    current_company: source.current_company ?? '',
    current_position: source.current_position ?? '',
    education: source.education ?? '',
    years_of_experience: source.years_of_experience ?? null,
    expected_salary: source.expected_salary ?? '',
    expected_location: source.expected_location ?? '',
  })
  setSalaryFrom(form.expected_salary)
  baseline.value = JSON.stringify(buildPayload())
  nextTick(() => formRef.value?.clearValidate?.())
}

function openEdit() {
  fill(profile.value)
  editVisible.value = true
}
function onEditClosed() {
  fill(profile.value)
}

function validateName(rule, value, callback) {
  if (!String(value ?? '').trim()) return callback(new Error('请填写姓名'))
  callback()
}
function validatePhone(rule, value, callback) {
  const text = String(value ?? '').trim()
  if (text && !/^1[3-9]\d{9}$/.test(text)) return callback(new Error('请输入 11 位手机号'))
  callback()
}
function validateEmail(rule, value, callback) {
  const text = String(value ?? '').trim()
  if (text && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(text)) return callback(new Error('请输入正确的邮箱地址'))
  callback()
}
const rules = {
  name: [{ validator: validateName, trigger: 'blur' }],
  phone: [{ validator: validatePhone, trigger: 'blur' }],
  email: [{ validator: validateEmail, trigger: 'blur' }],
}

function beforeUpload(file) {
  if (!/\.(pdf|docx|txt)$/i.test(file?.name || '')) {
    ElMessage.warning('仅支持 PDF、DOCX、TXT 格式')
    return false
  }
  if (!file?.size) {
    ElMessage.warning('文件内容为空，请重新选择')
    return false
  }
  if (file.size > 10 * 1024 * 1024) {
    ElMessage.warning('文件不能超过 10 MB')
    return false
  }
  return true
}

async function loadResumes() {
  const page = await listMyResumes()
  resumes.value = page?.items || []
}

async function load() {
  loading.value = true
  try {
    fill(await getProfile())
    await loadResumes()
  } catch (e) {
    ElMessage.error(e?.message || e || '资料加载失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

async function saveProfile() {
  if (saving.value || !formRef.value) return
  try {
    await formRef.value.validate()
  } catch {
    ElMessage.warning('请先修正表单中标出的内容')
    return
  }
  if (!isDirty.value) return
  saving.value = true
  try {
    fill(await updateProfile(buildPayload()))
    ElMessage.success('个人资料已保存')
    editVisible.value = false
  } catch (e) {
    ElMessage.error(e?.message || e || '保存失败')
  } finally {
    saving.value = false
  }
}

async function upload({ file }) {
  if (uploading.value) return
  uploading.value = true
  try {
    const uploaded = await uploadMyResume(file)
    ElMessage.success('简历已上传')
    await loadResumes()
    // 后台静默自动解析，不打扰求职者
    if (uploaded?.id != null) {
      parseMyResume(uploaded.id).then(() => loadResumes()).catch(() => loadResumes())
    }
  } catch (e) {
    ElMessage.error(e?.message || e || '上传失败')
  } finally {
    uploading.value = false
  }
}

async function setPrimary(row) {
  if (primarySavingId.value != null) return
  primarySavingId.value = row.id
  try {
    await setMyPrimaryResume(row.id, resumes.value.find((item) => item.is_primary)?.id ?? null)
    ElMessage.success('已设为默认简历')
    await loadResumes()
  } catch (e) {
    ElMessage.error(e?.message || e || '设置失败')
  } finally {
    primarySavingId.value = null
  }
}

async function downloadResume(row) {
  if (downloadingId.value != null) return
  downloadingId.value = row.id
  try {
    await downloadResumeFile(row.id, resumeName(row))
  } catch (e) {
    ElMessage.error(e?.message || e || '下载失败')
  } finally {
    downloadingId.value = null
  }
}

// 点击预览时若尚未解析，自动静默解析后直接展示正文
async function previewResume(row) {
  previewTitle.value = resumeName(row)
  previewText.value = ''
  previewVisible.value = true
  previewLoading.value = true
  previewingId.value = row.id
  try {
    if (row.parse_status !== 'success') {
      try {
        await parseMyResume(row.id)
        await loadResumes()
      } catch {
        // 静默失败，下方展示下载提示
      }
    }
    const detail = await getResumeDetail(row.id)
    previewText.value = detail?.parsed_text || ''
  } catch (e) {
    ElMessage.error(e?.message || e || '加载失败，请稍后重试')
  } finally {
    previewLoading.value = false
    previewingId.value = null
  }
}

onMounted(load)
</script>

<style scoped>
.js-page-head {
  margin-bottom: 0;
}
.js-page-head h1 {
  margin: 0;
  font-size: 26px;
  font-weight: 600;
  color: #0f172a;
}
.js-page-sub {
  margin: 7px 0 0;
  font-size: 14px;
  color: #64748b;
}

.js-resume-grid {
  display: grid;
  grid-template-columns: minmax(0, 62fr) minmax(0, 38fr);
  gap: 20px;
  align-items: start;
}
.js-resume-main {
  display: flex;
  flex-direction: column;
  gap: 18px;
  min-width: 0;
}
.js-resume-side {
  min-width: 0;
}

/* 清爽展示态求职名片 */
.js-card-panel {
  padding: 22px 24px;
}
.js-card-head {
  display: flex;
  align-items: center;
  gap: 14px;
}
.js-card-avatar {
  width: 52px;
  height: 52px;
  border-radius: 50%;
  background: #eef2ff;
  color: #4f46e5;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 20px;
  font-weight: 700;
  flex-shrink: 0;
}
.js-card-identity {
  flex: 1;
  min-width: 0;
}
.js-card-name-row {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 6px 12px;
}
.js-card-name-row h2 {
  margin: 0;
  font-size: 19px;
  font-weight: 600;
  color: #0f172a;
}
.js-card-salary {
  font-size: 14px;
  font-weight: 600;
  color: #ea580c;
  font-variant-numeric: tabular-nums;
}
.js-edit-btn {
  flex-shrink: 0;
  border-radius: 999px;
  border-color: #e2e8f0;
  color: #334155;
  background: #fff;
}
.js-edit-btn:hover,
.js-edit-btn:focus {
  border-color: #cbd5e1;
  color: #0f172a;
  background: #f8fafc;
}

.js-info-list {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px 24px;
  margin-top: 20px;
  padding-top: 18px;
  border-top: 1px solid #f1f5f9;
}
.js-info-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.js-info-label {
  font-size: 12px;
  color: #94a3b8;
}
.js-info-value {
  font-size: 14px;
  color: #0f172a;
  overflow-wrap: anywhere;
}
.js-card-hint {
  margin: 18px 0 0;
  padding-top: 14px;
  border-top: 1px solid #f1f5f9;
  font-size: 13px;
  color: #94a3b8;
}
.js-info-list + .js-card-hint {
  margin-top: 16px;
}

.js-panel {
  background: #fff;
  border: 1px solid #e6e9f0;
  border-radius: 14px;
  padding: 20px 22px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}
.js-panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
}
.js-panel-head h3 {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: #0f172a;
}
.js-panel-head p {
  margin: 4px 0 0;
  font-size: 12.5px;
  color: #94a3b8;
}
.js-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 20px;
  padding: 0 6px;
  margin-left: 4px;
  border-radius: 999px;
  background: #eef2ff;
  color: #4f46e5;
  font-size: 12px;
  font-weight: 600;
}
.js-indigo-btn {
  --el-button-bg-color: #4f46e5;
  --el-button-border-color: #4f46e5;
  --el-button-hover-bg-color: #4338ca;
  --el-button-hover-border-color: #4338ca;
  --el-button-disabled-bg-color: #c7d2fe;
  --el-button-disabled-border-color: #c7d2fe;
}

.js-form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 16px;
}
.js-salary-item {
  margin-bottom: 0;
}
.salary-field {
  display: flex;
  flex-direction: column;
  gap: 10px;
  width: 100%;
}
.salary-range {
  display: flex;
  align-items: center;
  gap: 8px;
}
.salary-range :deep(.el-input-number) {
  width: 112px;
}
.salary-sep,
.salary-unit,
.salary-negotiable {
  font-size: 13px;
  color: #64748b;
}
.js-dialog-foot {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
}
.unsaved-hint {
  font-size: 12px;
  color: #d97706;
  margin-right: auto;
}

/* 右栏附件简历卡片 */
.js-attach-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.js-attach-card {
  padding: 14px;
  border-radius: 12px;
  border: 1px solid #e6e9f0;
  background: #fbfcfe;
  transition: border-color 0.16s ease, background-color 0.16s ease;
}
.js-attach-card.is-primary {
  background: #eef2ff;
  border-color: #c7d2fe;
}
.js-attach-card__top {
  display: flex;
  align-items: center;
  gap: 10px;
}
.js-doc-icon {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: #fff;
  border: 1px solid #e6e9f0;
  color: #4f46e5;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 18px;
  flex-shrink: 0;
}
.js-attach-card__info {
  flex: 1;
  min-width: 0;
}
.js-attach-name {
  font-size: 13.5px;
  font-weight: 600;
  color: #0f172a;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.js-attach-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  margin-top: 2px;
  font-size: 12px;
  color: #94a3b8;
}
.js-default-badge {
  flex-shrink: 0;
  padding: 2px 8px;
  border-radius: 999px;
  background: #4f46e5;
  color: #fff;
  font-size: 11px;
  font-weight: 600;
}
.js-attach-warn {
  margin-top: 8px;
  font-size: 12px;
  color: #d97706;
}
.js-attach-ops {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px dashed #e6e9f0;
}
.js-attach-ops :deep(.el-button + .el-button) {
  margin-left: 0;
}

.js-empty-upload :deep(.el-upload-dragger) {
  padding: 32px 16px;
  border-radius: 12px;
  border-color: #d8dce6;
  background: #fbfcfe;
}
.js-empty-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 44px;
  height: 44px;
  border-radius: 50%;
  background: #eef2ff;
  color: #4f46e5;
  font-size: 20px;
  margin-bottom: 10px;
}
.js-empty-title {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: #0f172a;
}
.js-empty-sub {
  margin: 4px 0 0;
  font-size: 12px;
  color: #94a3b8;
}

.preview-body {
  min-height: 160px;
}
.preview-text {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: inherit;
  font-size: 13.5px;
  line-height: 1.75;
  color: #1e293b;
  max-height: 62vh;
  overflow: auto;
}

@media (max-width: 960px) {
  .js-resume-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 600px) {
  .js-form-grid {
    grid-template-columns: 1fr;
  }
  .js-info-list {
    grid-template-columns: 1fr;
  }
  .js-card-panel {
    padding: 16px;
  }
}
</style>
