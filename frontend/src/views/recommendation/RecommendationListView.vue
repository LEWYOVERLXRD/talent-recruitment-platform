<template>
  <div class="app-page">
    <div class="page-head">
      <div>
        <h1>{{ title }}</h1>
        <p class="page-sub">{{ hint }}</p>
      </div>
      <div class="page-actions">
        <el-button v-if="userStore.isHeadhunter" type="primary" @click="openCreate">
          <el-icon class="btn-icon"><Plus /></el-icon>新建推荐
        </el-button>
      </div>
    </div>

    <el-card shadow="never" v-loading="loading">
      <el-alert v-if="loadError" :title="loadError" type="error" :closable="false" show-icon class="mb" />

      <template v-if="!loadError">
        <div class="table-toolbar">
          <div class="funnel-tabs">
            <button
              v-for="tab in statusTabs"
              :key="tab.value"
              type="button"
              class="funnel-tabs__item"
              :class="{ 'is-active': effectiveTab === tab.value }"
              @click="activeTab = tab.value"
            >
              {{ tab.label }}
            </button>
          </div>
          <el-input
            v-model="keyword"
            placeholder="搜索候选人 / 岗位（当前页）"
            clearable
            class="toolbar-search"
          >
            <template #prefix><el-icon><Search /></el-icon></template>
          </el-input>
        </div>

        <div v-if="hasFilter" class="filter-scope-tip">
          筛选仅作用于当前页已加载的记录，如未找到可翻页查看其他页。
        </div>

        <div class="table-scroll">
          <el-table :data="filteredRows" class="rec-table" @row-click="openDetail">
            <el-table-column label="候选人" min-width="240">
              <template #default="{ row, $index }">
                <div class="entity">
                  <span class="avatar-chip" :class="chipVariant($index)">{{ initial(candidateName(row)) }}</span>
                  <div class="entity-text">
                    <span class="entity-name">{{ candidateName(row) }}</span>
                    <span class="entity-sub">应聘岗位：{{ jobTitle(row) }}</span>
                  </div>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="状态" min-width="150">
              <template #default="{ row }">
                <span v-if="row.historical_pending_verification" class="status-pill status-pill--warning">早期记录（待补信息）</span>
                <span v-else class="status-pill" :class="statusPill(row.status)">{{ statusText(row.status) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="推荐时间" width="170">
              <template #default="{ row }"><span class="col-muted">{{ fmt(row.recommended_at) }}</span></template>
            </el-table-column>
            <el-table-column label="待你处理" width="120">
              <template #default="{ row }">
                <span v-if="row.can_edit" class="status-pill status-pill--info">待完善</span>
                <span v-else-if="row.can_feedback" class="status-pill status-pill--warning">待你反馈</span>
                <span v-else class="col-muted">—</span>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="110" align="right">
              <template #default="{ row }">
                <span v-if="row?.can_edit === true" class="row-actions" @click.stop>
                  <el-dropdown
                    trigger="click"
                    :disabled="deletingId === row.id"
                    @command="(cmd) => onRowCommand(cmd, row)"
                  >
                    <el-button text size="small" class="more-btn" :loading="deletingId === row.id">
                      更多 ▾
                    </el-button>
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item command="delete" class="danger-item">
                          <el-icon><Delete /></el-icon>删除草稿
                        </el-dropdown-item>
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                </span>
                <span v-else class="col-muted">—</span>
              </template>
            </el-table-column>
          </el-table>
        </div>

        <el-pagination
          v-if="!loading && filteredRows.length > 0 && total > size"
          class="pager"
          layout="prev, pager, next, total"
          :total="total"
          :page-size="size"
          :current-page="page"
          @current-change="onPage"
        />
        <el-empty
          v-if="!loading && filteredRows.length === 0"
          :description="emptyDescription"
        >
          <div class="empty-actions">
            <el-button v-if="hasFilter" @click="clearFilter">清空筛选</el-button>
            <el-button v-if="userStore.isHeadhunter" type="primary" @click="openCreate">新建推荐</el-button>
          </div>
        </el-empty>
      </template>

      <!-- 新建推荐弹窗（仅猎头） -->
      <el-dialog v-model="createVisible" title="新建推荐" width="min(560px, calc(100vw - 32px))">
        <el-form label-width="110px" v-loading="optionsLoading">
          <el-form-item label="可推荐岗位" required>
            <el-select v-model="form.assignment_id" filterable placeholder="选择要推荐的岗位" style="width: 100%" @change="onAssignmentChange">
              <el-option
                v-for="a in assignmentOptions"
                :key="a.id"
                :label="assignmentLabel(a)"
                :value="a.id"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="候选人" required>
            <el-select v-model="form.candidate_id" filterable placeholder="选择候选人" style="width: 100%">
              <el-option
                v-for="c in candidateOptions"
                :key="c.id"
                :label="c.name || '姓名未提供'"
                :value="c.id"
              />
            </el-select>
          </el-form-item>
        </el-form>
        <div class="gen-tip">只能选择你正在负责的岗位和自己负责的候选人；同一候选人与同一岗位已在流程中时会提示。</div>
        <template #footer>
          <el-button @click="createVisible = false">取消</el-button>
          <el-button type="primary" :loading="creating" @click="submitCreate">创建</el-button>
        </template>
      </el-dialog>
    </el-card>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useUserStore } from '@/stores/user'
import {
  listRecommendations,
  createRecommendation,
  deleteRecommendation,
} from '@/api/recommendation'
import { listAssignments } from '@/api/assignment'
import { listCandidates } from '@/api/candidate'

const router = useRouter()
const userStore = useUserStore()

let active = true
let listSequence = 0

const loading = ref(false)
const loadError = ref('')
const rows = ref([])
const page = ref(1)
const size = ref(20)
const total = ref(0)

const createVisible = ref(false)
const creating = ref(false)
const optionsLoading = ref(false)
const assignmentOptions = ref([])
const candidateOptions = ref([])
const form = reactive({ assignment_id: null, candidate_id: null })

const isRecruiter = computed(() => userStore.role === 'recruiter')

const deletingId = ref(null)

// 页面大标题与左侧菜单严格统一：管理员=推荐记录，企业/猎头=候选人推荐
const title = computed(() => {
  if (userStore.isAdmin) return '推荐记录'
  return '候选人推荐'
})
const hint = computed(() => {
  if (userStore.isAdmin) return '查看平台上的推荐记录与处理进展，仅可查看，不代替猎头或企业操作。'
  if (userStore.isHeadhunter) return '从正在合作的岗位发起推荐，完善候选人资料后发送给企业。'
  return '查看本企业收到的候选人推荐，可接收、拒收并填写面试反馈。'
})

const STATUS_LABELS = {
  pending_contact: '待发送',
  contacted: '待发送',
  pending_recommend: '待发送',
  recommended: '已推荐',
  accepted: '已推荐',
  interviewing: '面试中',
  passed: '已通过',
  rejected: '不合适',
}
function statusText(s) {
  return STATUS_LABELS[s] || '已推荐'
}
function statusPill(s) {
  return {
    pending_contact: 'status-pill--warning',
    contacted: 'status-pill--warning',
    pending_recommend: 'status-pill--warning',
    recommended: 'status-pill--purple',
    accepted: 'status-pill--purple',
    interviewing: 'status-pill--info',
    passed: 'status-pill--success',
    rejected: 'status-pill--danger',
  }[s] || 'status-pill--neutral'
}
function fmt(t) {
  return t ? String(t).replace('T', ' ').slice(0, 19) : '—'
}

// 纯展示辅助：状态 Tab 与关键字为当前页客户端过滤，不改变任何请求与分页
const ALL_STATUS_TABS = [
  { label: '全部', value: 'all' },
  { label: '待发送', value: 'preparing' },
  { label: '已推荐', value: 'recommended' },
  { label: '面试中', value: 'interviewing' },
  { label: '已通过', value: 'passed' },
  { label: '不合适', value: 'rejected' },
]
const statusTabs = computed(() =>
  isRecruiter.value ? ALL_STATUS_TABS.filter((tab) => tab.value !== 'preparing') : ALL_STATUS_TABS,
)
const activeTab = ref('all')
const keyword = ref('')

// 企业端不展示“待发送”，若当前选中项对企业端不可见则回退到“全部”
const effectiveTab = computed(() => {
  if (activeTab.value === 'all') return 'all'
  return statusTabs.value.some((tab) => tab.value === activeTab.value) ? activeTab.value : 'all'
})

function statusBucket(s) {
  if (['pending_contact', 'contacted', 'pending_recommend'].includes(s)) return 'preparing'
  if (['recommended', 'accepted'].includes(s)) return 'recommended'
  if (s === 'interviewing') return 'interviewing'
  if (s === 'passed') return 'passed'
  if (s === 'rejected') return 'rejected'
  return 'other'
}

function candidateName(row) {
  return row?.candidate_name || row?.delivery_snapshot?.candidate?.name || '候选人'
}
function jobTitle(row) {
  return row?.job_title || row?.delivery_snapshot?.job?.title || '未命名岗位'
}
function assignmentLabel(a) {
  const company = a?.client_company_name || '企业信息暂缺'
  const job = a?.job_title || a?.job_snapshot?.title || '未命名岗位'
  const provider = a?.provider_name ? ` · 服务机构：${a.provider_name}` : ''
  return `${company} · ${job}${provider}`
}

const hasFilter = computed(() => effectiveTab.value !== 'all' || !!keyword.value.trim())

const filteredRows = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return rows.value.filter((row) => {
    if (effectiveTab.value !== 'all' && statusBucket(row.status) !== effectiveTab.value) return false
    if (!kw) return true
    return [
      row.candidate_name,
      row.delivery_snapshot?.candidate?.name,
      row.job_title,
      row.delivery_snapshot?.job?.title,
      row.recommended_by_name,
    ]
      .filter(Boolean)
      .some((text) => String(text).toLowerCase().includes(kw))
  })
})

const emptyDescription = computed(() => {
  if (hasFilter.value) {
    return rows.value.length
      ? '当前页没有符合条件的记录，可翻页查看或清空筛选'
      : '没有符合条件的推荐记录'
  }
  if (userStore.isHeadhunter) return '暂无推荐记录，可点击“新建推荐”发起第一条推荐'
  return '暂无推荐记录'
})

function clearFilter() {
  activeTab.value = 'all'
  keyword.value = ''
}

const CHIP_VARIANTS = ['avatar-chip--blue', 'avatar-chip--violet', 'avatar-chip--teal', 'avatar-chip--amber', 'avatar-chip--rose', 'avatar-chip--cyan']
function chipVariant(index) {
  return CHIP_VARIANTS[index % CHIP_VARIANTS.length]
}
function initial(text) {
  const t = String(text || '').trim()
  return t ? t.slice(0, 1) : '·'
}

function reportError(error) {
  if (!active) return
  ElMessage.error(error.message || error)
  if ([401, 403, 404].includes(error.status)) {
    rows.value = []
    total.value = 0
    loadError.value = error.message || error
  }
}

async function load() {
  const seq = ++listSequence
  loading.value = true
  loadError.value = ''
  try {
    const data = await listRecommendations({ page: page.value, size: size.value })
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

function openDetail(row) {
  router.push({ name: 'RecommendationDetail', params: { id: row.id } })
}

// 行尾操作收口：仅未交付草稿（can_edit === true）可删除
async function onRowCommand(command, row) {
  if (command !== 'delete') return
  if (!row?.can_edit || deletingId.value) return
  const name = candidateName(row)
  const job = jobTitle(row)
  try {
    await ElMessageBox.confirm(
      `确定删除候选人「${name}」在岗位「${job}」下的未交付推荐草稿吗？删除后不可恢复。`,
      '删除推荐草稿',
      {
        confirmButtonText: '删除草稿',
        cancelButtonText: '取消',
        type: 'warning',
        confirmButtonClass: 'el-button--danger',
      },
    )
  } catch {
    return
  }
  deletingId.value = row.id
  try {
    await deleteRecommendation(row.id)
    if (!active) return
    ElMessage.success('已删除推荐草稿')
    await refreshAfterDelete()
  } catch (e) {
    reportError(e)
  } finally {
    if (active) deletingId.value = null
  }
}

async function refreshAfterDelete() {
  // 当前页仅剩被删记录时回退上一页，避免停留在空页
  if (rows.value.length <= 1 && page.value > 1) page.value -= 1
  await load()
  // 并发删除等极端情况下当前页仍为空但总数大于 0，继续回退重拉
  if (active && rows.value.length === 0 && total.value > 0 && page.value > 1) {
    page.value -= 1
    await load()
  }
}

async function loadAssignmentOptions() {
  try {
    const assignments = await listAssignments()
    if (!active) return
    assignmentOptions.value = (assignments || []).filter(
      (a) => a.status === 'active' && a.has_current_authorization,
    )
  } catch (e) {
    reportError(e)
    assignmentOptions.value = []
  }
}

async function loadAllCandidates() {
  const items = []
  for (let p = 1; ; p++) {
    const data = await listCandidates({ page: p, size: 100 })
    items.push(...(data.items || []))
    if (items.length >= data.total || (data.items || []).length === 0) break
    if (p > 50) break
  }
  return items
}

async function onAssignmentChange(id) {
  form.candidate_id = null
  candidateOptions.value = []
  const assignment = assignmentOptions.value.find((a) => a.id === id)
  if (!assignment) return
  try {
    const all = await loadAllCandidates()
    if (!active) return
    candidateOptions.value = all.filter((c) => c.provider_id === assignment.provider_id)
  } catch (e) {
    reportError(e)
    candidateOptions.value = []
  }
}

async function openCreate() {
  if (!userStore.isHeadhunter) return
  form.assignment_id = null
  form.candidate_id = null
  candidateOptions.value = []
  createVisible.value = true
  optionsLoading.value = true
  await loadAssignmentOptions()
  optionsLoading.value = false
}

async function submitCreate() {
  if (creating.value || !userStore.isHeadhunter) return
  if (!form.assignment_id) {
    ElMessage.warning('请选择要推荐的岗位')
    return
  }
  if (!form.candidate_id) {
    ElMessage.warning('请选择候选人')
    return
  }
  creating.value = true
  try {
    const created = await createRecommendation({
      assignment_id: form.assignment_id,
      candidate_id: form.candidate_id,
    })
    if (!active) return
    ElMessage.success('已创建，请继续完善推荐信息')
    createVisible.value = false
    if (created?.id) {
      router.push({ name: 'RecommendationDetail', params: { id: created.id } })
    } else {
      page.value = 1
      await load()
    }
  } catch (e) {
    reportError(e)
    createVisible.value = false
    page.value = 1
    await load()
  } finally {
    creating.value = false
  }
}

onMounted(load)
onBeforeUnmount(() => { active = false; ++listSequence })
</script>

<style scoped>
.btn-icon { margin-right: 6px; }
.table-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}
.toolbar-search { width: 240px; }
.filter-scope-tip {
  color: #94a3b8;
  font-size: 12px;
  line-height: 1.5;
  margin: -6px 0 12px;
}
.table-scroll {
  width: 100%;
  overflow-x: auto;
}
.rec-table { min-width: 790px; }
.row-actions { display: inline-flex; align-items: center; justify-content: flex-end; }
.more-btn { font-weight: 500; }
.danger-item { color: #dc2626; }
.danger-item :deep(.el-icon) { margin-right: 4px; }
.entity { display: flex; align-items: center; gap: 10px; min-width: 0; }
.entity-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.entity-name { font-weight: 600; color: #0f172a; font-size: 13px; line-height: 1.4; }
.entity-sub { font-size: 12px; color: #94a3b8; line-height: 1.3; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.col-muted { color: #64748b; }
.rec-table :deep(.el-table__row) { cursor: pointer; }
.mb { margin-bottom: 12px; }
.pager { margin-top: 12px; justify-content: flex-end; }
.empty-actions {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}
.gen-tip {
  color: #94a3b8;
  font-size: 12px;
  line-height: 1.6;
}
@media (max-width: 800px) {
  .table-toolbar { flex-direction: column; align-items: stretch; }
  .toolbar-search { width: 100%; }
  .funnel-tabs { flex-wrap: nowrap; overflow-x: auto; }
}
</style>
