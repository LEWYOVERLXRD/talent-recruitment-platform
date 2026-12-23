<template>
  <div class="app-page">
    <div class="page-head">
      <div>
        <h1>人才库</h1>
      </div>
      <div class="page-actions">
        <el-button type="primary" @click="openCreate">
          <el-icon class="btn-icon"><Plus /></el-icon>录入候选人
        </el-button>
      </div>
    </div>

    <el-card shadow="never">
      <div class="filter-bar">
        <el-input
          v-model="query.keyword"
          placeholder="按姓名/公司/职位检索"
          clearable
          class="filter-search"
          @keyup.enter="searchNow"
          @clear="searchNow"
          @input="onKeywordInput"
        >
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
      </div>

      <div v-loading="loading" class="candidate-list">
        <el-empty
          v-if="!loading && !rows.length"
          :image-size="72"
          :description="query.keyword ? '没有符合检索条件的候选人' : '暂无候选人档案'"
        >
          <el-button v-if="query.keyword" @click="resetSearch">清空筛选</el-button>
          <el-button v-else type="primary" @click="openCreate">录入候选人</el-button>
        </el-empty>

        <article
          v-for="row in rows"
          :key="row.id"
          class="candidate-card-row"
          @click="goDetail(row)"
        >
          <div class="entity">
            <span class="avatar-chip" :class="chipVariant(row.id)">{{ initial(row.name) }}</span>
            <div class="entity-text">
              <span class="entity-name">{{ row.name }}</span>
              <span class="entity-sub">来源：{{ sourceText(row.source) }}</span>
            </div>
          </div>

          <div class="candidate-col">
            <span class="col-label">当前任职</span>
            <div v-if="row.current_company || row.current_position" class="entity-text">
              <span v-if="row.current_company" class="entity-name">{{ row.current_company }}</span>
              <span v-if="row.current_position" class="entity-sub">{{ row.current_position }}</span>
            </div>
            <span v-else class="col-muted">待完善</span>
          </div>

          <div class="candidate-col candidate-col--edu">
            <span class="col-label">学历 / 年限</span>
            <div v-if="row.education || row.years_of_experience != null" class="entity-text">
              <span v-if="row.education" class="entity-name">{{ row.education }}</span>
              <span v-if="row.years_of_experience != null" class="entity-sub">{{ row.years_of_experience }} 年</span>
            </div>
            <span v-else class="col-muted">—</span>
          </div>

          <div class="candidate-col candidate-col--pill">
            <span class="status-pill" :class="ownershipPill(row)">{{ ownershipText(row) }}</span>
          </div>

          <div class="candidate-col candidate-col--owner">
            <span class="col-label">负责人</span>
            <span class="col-muted">{{ ownerText(row) }}</span>
          </div>

          <div class="row-actions" @click.stop>
            <el-button link type="primary" @click.stop="openQuickResume(row)">看简历</el-button>
            <el-button link type="primary" @click.stop="goDetail(row)">详情</el-button>
          </div>
        </article>
      </div>

      <el-pagination
        class="pager"
        background
        layout="total, prev, pager, next"
        :total="total"
        :page-size="query.size"
        v-model:current-page="query.page"
        @current-change="load"
      />

      <!-- 录入候选人弹窗 -->
      <el-dialog v-model="dialogVisible" title="录入候选人" width="min(620px, calc(100vw - 32px))">
        <el-form :model="form" label-width="110px">
          <el-form-item v-if="isHeadhunter" label="归属" required>
            <el-radio-group v-model="form.ownership">
              <el-radio value="individual">个人档案</el-radio>
              <el-radio value="agency" :disabled="!activeAgency">本机构档案</el-radio>
            </el-radio-group>
            <div v-if="!activeAgency" class="form-tip">
              你尚未加入机构，当前只能创建个人档案。
            </div>
          </el-form-item>
          <el-form-item v-if="isAdmin" label="负责人" required>
            <el-select
              v-if="!ownerLoadFailed"
              v-model="form.owner_user_id"
              filterable
              remote
              clearable
              :remote-method="searchHeadhunters"
              :loading="ownerLoading"
              placeholder="按姓名或账号搜索猎头"
              style="width: 100%"
            >
              <el-option
                v-for="u in ownerOptions"
                :key="u.id"
                :label="ownerOptionLabel(u)"
                :value="u.id"
              />
            </el-select>
            <el-input-number v-else v-model="form.owner_user_id" :min="1" style="width: 100%" />
            <div class="form-tip">
              {{ ownerLoadFailed ? '成员列表加载失败，请填写负责人账号编号' : '请选择负责该候选人的猎头' }}
            </div>
          </el-form-item>
          <el-form-item label="姓名" required>
            <el-input v-model="form.name" placeholder="候选人姓名" />
          </el-form-item>
          <el-form-item label="性别">
            <el-select
              v-model="form.gender"
              placeholder="选填"
              clearable
              filterable
              allow-create
              default-first-option
              style="width: 100%"
            >
              <el-option v-for="g in GENDER_OPTIONS" :key="g" :label="g" :value="g" />
            </el-select>
          </el-form-item>
          <el-form-item label="手机号">
            <el-input v-model="form.phone" placeholder="选填" />
          </el-form-item>
          <el-form-item label="邮箱">
            <el-input v-model="form.email" placeholder="选填" />
          </el-form-item>
          <el-form-item label="当前公司">
            <el-input v-model="form.current_company" placeholder="选填" />
          </el-form-item>
          <el-form-item label="当前职位">
            <el-input v-model="form.current_position" placeholder="选填" />
          </el-form-item>
          <el-form-item label="工作年限">
            <el-input-number v-model="form.years_of_experience" :min="0" />
          </el-form-item>
          <el-form-item label="最高学历">
            <el-input v-model="form.education" placeholder="如：硕士" />
          </el-form-item>
          <el-form-item label="期望薪资">
            <el-input v-model="form.expected_salary" placeholder="选填" />
          </el-form-item>
          <el-form-item label="期望工作地">
            <el-input v-model="form.expected_location" placeholder="选填" />
          </el-form-item>
          <el-form-item label="来源">
            <el-select v-model="form.source" style="width: 100%">
              <el-option label="手动录入" value="manual" />
              <el-option label="自助投递" value="self_apply" />
            </el-select>
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="dialogVisible = false">取消</el-button>
          <el-button type="primary" :loading="saving" @click="save">保存</el-button>
        </template>
      </el-dialog>
    </el-card>

    <QuickResumeDrawer
      v-model="quickDrawer.visible"
      :title="quickDrawer.title"
      :subtitle="quickDrawer.subtitle"
      :resume-id="quickDrawer.resumeId"
      :candidate-id="quickDrawer.candidateId"
      :loading="quickDrawer.loading"
      :file-name="quickDrawer.fileName"
      :actions="Boolean(quickDrawer.resumeId)"
      @download="handleQuickDownload"
    >
      <template #footer>
        <div v-if="!quickDrawer.loading && !quickDrawer.resumeId" class="quick-empty-tip">
          该候选人暂无简历，可前往候选人档案上传简历。
        </div>
        <div class="quick-footer-actions">
          <el-button v-if="quickDrawer.candidateId" plain @click="goDetailById(quickDrawer.candidateId)">
            查看完整档案
          </el-button>
          <el-button @click="quickDrawer.visible = false">关闭</el-button>
        </div>
      </template>
    </QuickResumeDrawer>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useUserStore } from '@/stores/user'
import { listCandidates, createCandidate } from '@/api/candidate'
import { getAgencyContext } from '@/api/agency'
import { listUsers } from '@/api/users'
import { listResumeVersions, downloadResume } from '@/api/resume'
import QuickResumeDrawer from '@/components/QuickResumeDrawer.vue'

const router = useRouter()
const userStore = useUserStore()
const isAdmin = userStore.role === 'admin'
const isHeadhunter = userStore.role === 'headhunter'

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const query = reactive({ page: 1, size: 20, keyword: '' })

// 当前猎头是否为有效机构成员（决定能否创建本机构档案）
const activeAgency = ref(false)

const GENDER_OPTIONS = ['男', '女', '其他', '保密']

// 管理员录入候选人时，可搜索选择负责人（同平台启用中的猎头账号）
const ownerOptions = ref([])
const ownerLoading = ref(false)
const ownerLoadFailed = ref(false)
let ownerSearchTimer = null

const dialogVisible = ref(false)
const saving = ref(false)
const emptyForm = () => ({
  ownership: 'individual',
  owner_user_id: undefined,
  name: '',
  gender: '',
  phone: '',
  email: '',
  current_company: '',
  current_position: '',
  years_of_experience: undefined,
  education: '',
  expected_salary: '',
  expected_location: '',
  source: 'manual',
})
const form = reactive(emptyForm())

function ownershipText(row) {
  if (row.provider_kind === 'agency') return '机构候选人'
  if (row.provider_kind === 'individual') return '个人档案'
  return '归属待确认'
}
function ownerText(row) {
  return row?.owner_name || row?.owner_username || '—'
}
// 纯展示：归属胶囊配色（agency=warning / individual=success / 其他=info，与原 el-tag 映射一致）
function ownershipPill(row) {
  if (row.provider_kind === 'agency') return 'status-pill--warning'
  if (row.provider_kind === 'individual') return 'status-pill--success'
  return 'status-pill--info'
}
function sourceText(s) {
  return { manual: '手动录入', self_apply: '自助投递' }[s] || s || '-'
}

// 纯展示：首字头像按 row.id 稳定取色
const CHIP_VARIANTS = ['avatar-chip--blue', 'avatar-chip--violet', 'avatar-chip--teal', 'avatar-chip--amber', 'avatar-chip--rose', 'avatar-chip--cyan']
function chipVariant(id) {
  return CHIP_VARIANTS[Number(id) % CHIP_VARIANTS.length] || CHIP_VARIANTS[0]
}
function initial(text) {
  const t = String(text || '').trim()
  return t ? t.slice(0, 1) : '·'
}

let searchTimer = null
function clearSearchTimer() {
  if (searchTimer != null) {
    clearTimeout(searchTimer)
    searchTimer = null
  }
}
function search() {
  query.page = 1
  load()
}
function searchNow() {
  clearSearchTimer()
  query.page = 1
  load()
}
function onKeywordInput() {
  clearSearchTimer()
  searchTimer = setTimeout(() => {
    searchTimer = null
    query.page = 1
    load()
  }, 300)
}

function resetSearch() {
  query.keyword = ''
  search()
}

function ownerOptionLabel(u) {
  const name = u?.real_name || u?.username || '未命名账号'
  return u?.real_name && u?.username ? `${u.real_name}（${u.username}）` : name
}

async function loadHeadhunters(keyword = '') {
  if (!isAdmin) return
  ownerLoading.value = true
  try {
    const data = await listUsers({
      page: 1,
      size: 50,
      keyword: keyword?.trim() || undefined,
      role: 'headhunter',
      enabled: true,
    })
    const items = Array.isArray(data?.items) ? data.items : []
    ownerOptions.value = items.filter((u) => u?.role === 'headhunter' && u?.enabled !== false)
    ownerLoadFailed.value = false
  } catch (e) {
    // 成员列表接口不可用时退回手动输入，避免无法录入
    if (!ownerOptions.value.length) ownerLoadFailed.value = true
  } finally {
    ownerLoading.value = false
  }
}

function searchHeadhunters(keyword) {
  if (ownerSearchTimer) clearTimeout(ownerSearchTimer)
  ownerSearchTimer = setTimeout(() => loadHeadhunters(keyword), 250)
}

async function load() {
  loading.value = true
  try {
    const data = await listCandidates({
      page: query.page,
      size: query.size,
      keyword: query.keyword || undefined,
    })
    rows.value = data.items
    total.value = data.total
  } catch (e) {
    ElMessage.error(e)
  } finally {
    loading.value = false
  }
}

async function loadAgencyContext() {
  if (!isHeadhunter) return
  try {
    const ctx = await getAgencyContext()
    activeAgency.value = ctx.agency?.status === 'active' && ctx.membership?.status === 'active'
  } catch (e) {
    activeAgency.value = false
  }
}

function openCreate() {
  Object.assign(form, emptyForm())
  if (isAdmin) {
    ownerOptions.value = []
    ownerLoadFailed.value = false
    loadHeadhunters('')
  }
  dialogVisible.value = true
}

async function save() {
  if (!form.name.trim()) {
    ElMessage.warning('请填写候选人姓名')
    return
  }
  if (isAdmin && !form.owner_user_id) {
    ElMessage.warning('请选择负责人')
    return
  }
  saving.value = true
  try {
    const payload = {
      ownership: isAdmin ? 'individual' : form.ownership,
      name: form.name.trim(),
      gender: form.gender || undefined,
      phone: form.phone || undefined,
      email: form.email || undefined,
      current_company: form.current_company || undefined,
      current_position: form.current_position || undefined,
      years_of_experience: form.years_of_experience ?? undefined,
      education: form.education || undefined,
      expected_salary: form.expected_salary || undefined,
      expected_location: form.expected_location || undefined,
      source: form.source,
    }
    if (isAdmin && form.owner_user_id) {
      payload.owner_user_id = form.owner_user_id
    }
    const created = await createCandidate(payload)
    ElMessage.success('已录入候选人')
    dialogVisible.value = false
    const createdId = created?.id ?? created?.data?.id ?? created?.data?.data?.id
    if (createdId != null) {
      router.push({ name: 'CandidateDetail', params: { id: createdId }, query: { tab: 'resumes' } })
    } else {
      load()
    }
  } catch (e) {
    ElMessage.error(e)
  } finally {
    saving.value = false
  }
}

function goDetail(row) {
  if (row?.id == null) return
  router.push({ name: 'CandidateDetail', params: { id: row.id } })
}

function goDetailById(id) {
  if (id == null) return
  quickDrawer.visible = false
  router.push({ name: 'CandidateDetail', params: { id } })
}

// 快览简历抽屉：先查候选人简历列表，优先主简历，其次最新/第一份
const quickDrawer = reactive({
  visible: false,
  loading: false,
  candidateId: null,
  resumeId: null,
  title: '',
  subtitle: '',
  fileName: '',
})
let quickLoadSeq = 0

function pickResume(items) {
  const list = Array.isArray(items) ? items.filter((r) => r && r.id != null) : []
  if (!list.length) return null
  const primary = list.find((r) => r.is_primary)
  if (primary) return primary
  const sorted = [...list].sort((a, b) => {
    const verDiff = (Number(b?.version) || 0) - (Number(a?.version) || 0)
    if (verDiff) return verDiff
    return String(b?.created_at || '').localeCompare(String(a?.created_at || ''))
  })
  return sorted[0] || null
}

async function handleRowCommand(command, row) {
  if (command === 'quick-resume') {
    await openQuickResume(row)
  }
}

async function openQuickResume(row) {
  if (!row || row.id == null) return
  const seq = ++quickLoadSeq
  quickDrawer.visible = true
  quickDrawer.loading = true
  quickDrawer.candidateId = row.id
  quickDrawer.resumeId = null
  quickDrawer.fileName = ''
  quickDrawer.title = row.name || '候选人的简历'
  const company = row.current_company || ''
  const position = row.current_position || ''
  const subtitle = [position, company].filter(Boolean).join(' · ')
  quickDrawer.subtitle = subtitle || '候选人简历快览'
  try {
    const data = await listResumeVersions(row.id, { page: 1, size: 100 })
    if (seq !== quickLoadSeq) return
    const picked = pickResume(data?.items)
    quickDrawer.resumeId = picked?.id ?? null
    quickDrawer.fileName = picked?.original_name || ''
  } catch (e) {
    if (seq !== quickLoadSeq) return
    quickDrawer.resumeId = null
    ElMessage.error(e?.message || e || '加载候选人简历失败')
  } finally {
    if (seq === quickLoadSeq) quickDrawer.loading = false
  }
}

async function handleQuickDownload() {
  if (!quickDrawer.resumeId) return
  try {
    await downloadResume(quickDrawer.resumeId, quickDrawer.fileName || undefined)
  } catch (e) {
    ElMessage.error(e?.message || e || '下载简历失败')
  }
}

onMounted(() => {
  load()
  loadAgencyContext()
})

onBeforeUnmount(() => {
  if (ownerSearchTimer) clearTimeout(ownerSearchTimer)
})
</script>

<style scoped>
.btn-icon { margin-right: 6px; }
.filter-search { width: 280px; }

/* 清爽的圆角卡片列表行 */
.candidate-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-height: 120px;
}

.candidate-card-row {
  display: grid;
  grid-template-columns: minmax(200px, 1.4fr) minmax(150px, 1fr) 120px 116px 110px auto;
  align-items: center;
  gap: 16px;
  padding: 14px 16px;
  background: #ffffff;
  border: 1px solid #eef0f5;
  border-radius: 12px;
  cursor: pointer;
  transition: border-color 0.16s ease, background-color 0.16s ease;
}

.candidate-card-row:hover {
  border-color: #dfe4ee;
  background: #fbfcff;
}

.entity { display: flex; align-items: center; gap: 10px; min-width: 0; }
.entity-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.entity-name { font-weight: 600; color: #0f172a; font-size: 13.5px; line-height: 1.4; overflow-wrap: anywhere; }
.entity-sub { font-size: 12px; color: #94a3b8; line-height: 1.3; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.candidate-col { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.candidate-col--pill { align-items: flex-start; }
.col-label { display: none; font-size: 11px; color: #94a3b8; }
.col-muted { color: #64748b; font-size: 13px; }
.form-tip { margin-top: 4px; font-size: 12px; color: #909399; line-height: 1.5; }
.row-actions { display: flex; align-items: center; justify-content: flex-end; gap: 8px; white-space: nowrap; }
.row-actions :deep(.el-button + .el-button) { margin-left: 0; }
.more-btn { padding: 0; }
.more-caret { font-size: 11px; margin-left: 2px; }
.quick-empty-tip { font-size: 12px; color: #909399; line-height: 1.6; }
.quick-footer-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 10px; }

@media (max-width: 1100px) {
  .candidate-card-row {
    grid-template-columns: minmax(180px, 1.3fr) minmax(140px, 1fr) 110px auto;
  }

  .candidate-col--edu,
  .candidate-col--owner {
    display: none;
  }
}

@media (max-width: 800px) {
  .filter-search { flex: 1; width: auto; }

  .candidate-card-row {
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 10px 12px;
    padding: 14px;
  }

  .candidate-col {
    grid-column: 1 / 2;
  }

  .candidate-col--pill {
    grid-column: 1 / -1;
    flex-direction: row;
    align-items: center;
  }

  .candidate-col--edu,
  .candidate-col--owner {
    display: flex;
  }

  .col-label {
    display: inline;
  }

  .row-actions {
    grid-column: 2 / 3;
    grid-row: 1 / 2;
    align-self: start;
  }
}

@media (prefers-reduced-motion: reduce) {
  .candidate-card-row { transition: none; }
}
</style>
