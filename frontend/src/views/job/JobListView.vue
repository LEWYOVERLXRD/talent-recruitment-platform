<template>
  <div class="app-page">
    <div v-if="isJobseeker" class="job-square">
      <section class="square-search">
        <div class="square-search__bar">
          <el-input
            v-model="query.keyword"
            placeholder="搜索职位关键词，如「Java」「产品经理」"
            clearable
            size="large"
            class="square-search__input"
            @keyup.enter="search"
            @clear="search"
          >
            <template #prefix><el-icon><Search /></el-icon></template>
          </el-input>
          <el-button type="primary" size="large" class="btn-indigo" @click="search">
            <el-icon class="btn-icon"><Search /></el-icon>查询
          </el-button>
        </div>
        <p class="square-search__total">共找到 {{ total }} 个在招职位</p>
      </section>

      <div v-loading="loading" class="square-body">
        <div v-if="rows.length" class="job-grid">
          <article v-for="row in rows" :key="row.id" class="job-card">
            <div class="job-card__head">
              <h3 class="job-card__title" :title="row.title">{{ row.title }}</h3>
              <span class="job-card__salary">{{ salaryText(row) }}</span>
            </div>
            <div v-if="jobTags(row).length" class="job-card__tags">
              <span v-for="tag in jobTags(row)" :key="tag" class="tag-pill">{{ tag }}</span>
            </div>
            <div class="job-card__foot">
              <div class="job-card__company">
                <span class="avatar-chip">{{ initial(row.client_company_name || row.title) }}</span>
                <span class="job-card__company-name">{{ row.client_company_name || '企业未公开' }}</span>
              </div>
              <div class="job-card__ops">
                <el-button size="small" type="primary" class="btn-indigo" @click="goDetail(row)">查看详情</el-button>
              </div>
            </div>
          </article>
        </div>
        <div v-else-if="!loading" class="square-empty">
          <el-empty description="暂无在招职位，换个关键词试试" />
        </div>
      </div>

      <el-pagination
        class="pager"
        background
        layout="total, prev, pager, next"
        :total="total"
        :page-size="query.size"
        v-model:current-page="query.page"
        @current-change="handlePageChange"
      />
    </div>

    <template v-else>
      <div class="page-head job-list-head">
        <div class="job-list-head__title">
          <h1>招聘需求</h1>
        </div>
        <div class="page-actions job-list-head__tools">
          <el-input
            v-model="query.keyword"
            :placeholder="isHeadhunter ? '按岗位/企业检索' : '按岗位名称检索'"
            clearable
            class="toolbar-search"
            @keyup.enter="searchNow"
            @clear="searchNow"
            @input="onKeywordInput"
          >
            <template #prefix><el-icon><Search /></el-icon></template>
          </el-input>
          <el-button type="primary" class="new-job-btn" @click="openCreate">
            <el-icon class="btn-icon"><Plus /></el-icon>新建岗位
          </el-button>
        </div>
      </div>

      <div class="job-list-body">
        <div class="job-list-toolbar">
          <div class="funnel-tabs">
            <template v-if="isHeadhunter">
              <button
                v-for="tab in headhunterTabs"
                :key="tab.value"
                type="button"
                class="funnel-tabs__item"
                :class="{ 'is-active': hhTab === tab.value }"
                @click="setHhTab(tab.value)"
              >
                {{ tab.label }}
              </button>
            </template>
            <template v-else>
              <button
                v-for="tab in statusTabs"
                :key="tab.value"
                type="button"
                class="funnel-tabs__item"
                :class="{ 'is-active': query.status === tab.value }"
                @click="setStatusTab(tab.value)"
              >
                {{ tab.label }}
              </button>
            </template>
          </div>
        </div>

        <div v-loading="loading" class="job-card-list">
          <article
            v-for="(row, index) in displayRows"
            :key="rowKey(row, index)"
            class="job-row-card"
          >
            <div class="job-row-card__main">
              <div class="job-row-card__head">
                <button type="button" class="job-row-card__title" @click="goDetail(row)">
                  {{ jobTitle(row) }}
                </button>
                <span v-if="salarySummary(row)" class="job-row-card__salary">{{ salarySummary(row) }}</span>
              </div>
              <div class="job-row-card__meta">
                <span v-if="jobMetaParts(row).length" class="job-meta-text">{{ jobMetaParts(row).join(' · ') }}</span>

                <!-- 猎头端 -->
                <template v-if="isHeadhunter">
                  <span v-if="hhTab === 'invited'" class="status-pill status-pill--warning">待接受</span>
                  <template v-else>
                    <span class="status-pill" :class="hhStatus(row).pill">{{ hhStatus(row).text }}</span>
                    <span class="job-meta-chip">{{ hhSourceText(row) }}</span>
                    <span v-if="hhOwnerHint(row)" class="job-meta-chip">负责顾问：{{ hhOwnerHint(row) }}</span>
                  </template>
                </template>

                <!-- 企业端 / 管理员 -->
                <template v-else>
                  <span class="status-pill" :class="statusPill(row.status)">{{ statusText(row.status) }}</span>
                  <span v-if="isAdmin" class="status-pill" :class="confirmPill(row)">{{ confirmText(row) }}</span>
                  <span
                    v-if="currentAssignments(row).length"
                    class="job-meta-chip"
                    :title="partnerTooltip(row)"
                  >
                    {{ partnerName(row) }} · {{ partnerStatus(row).text }}
                  </span>
                  <span v-else class="job-meta-chip">暂未指派猎头</span>
                </template>
              </div>
            </div>

            <div class="job-row-card__right">
              <!-- 猎头端：待接受邀请 -->
              <template v-if="isHeadhunter && hhTab === 'invited'">
                <div class="invite-cell">
                  <span class="invite-time">邀请时间 {{ fmtTime(row.invited_at) }}</span>
                  <div class="action-cell action-cell--end">
                    <el-button link type="success" @click="actions.accept(row)">接受</el-button>
                    <el-button link type="danger" @click="actions.decline(row)">拒绝</el-button>
                    <el-button link type="primary" @click="goDetail(row)">详情</el-button>
                  </div>
                </div>
              </template>

              <!-- 猎头端：寻访中 / 历史已结束 4 格招聘漏斗 -->
              <div v-else-if="isHeadhunter" class="funnel-stats">
                <button
                  type="button"
                  class="funnel-stat funnel-stat--blue"
                  :class="{ 'is-active': appStat(row) > 0 }"
                  @click="goJobApplications(row)"
                >
                  <span class="funnel-stat__label">新投递</span>
                  <span class="funnel-stat__num">{{ appStat(row) }}</span>
                </button>
                <button
                  type="button"
                  class="funnel-stat funnel-stat--indigo"
                  :class="{ 'is-active': hhRecommendedCount(row) > 0 }"
                  @click="goJobRecommendations(row)"
                >
                  <span class="funnel-stat__label">已推荐</span>
                  <span class="funnel-stat__num">{{ hhRecommendedCount(row) }}</span>
                </button>
                <button
                  type="button"
                  class="funnel-stat funnel-stat--amber"
                  :class="{ 'is-active': recStat(row).interviewing > 0 }"
                  @click="goJobRecommendations(row)"
                >
                  <span class="funnel-stat__label">面试中</span>
                  <span class="funnel-stat__num">{{ recStat(row).interviewing }}</span>
                </button>
                <button
                  type="button"
                  class="funnel-stat funnel-stat--green"
                  :class="{ 'is-active': recStat(row).passed > 0 }"
                  @click="goJobRecommendations(row)"
                >
                  <span class="funnel-stat__label">已通过</span>
                  <span class="funnel-stat__num">{{ recStat(row).passed }}</span>
                </button>
              </div>

              <!-- 企业端 / 管理员 4 格招聘漏斗 -->
              <div v-else class="funnel-stats">
                <button
                  type="button"
                  class="funnel-stat funnel-stat--indigo"
                  :class="{ 'is-active': recStat(row).pending > 0 }"
                  title="待处理推荐"
                  @click="goJobRecommendations(row)"
                >
                  <span class="funnel-stat__label">已推荐</span>
                  <span class="funnel-stat__num">{{ recStat(row).pending }}</span>
                </button>
                <button
                  type="button"
                  class="funnel-stat funnel-stat--amber"
                  :class="{ 'is-active': recStat(row).interviewing > 0 }"
                  @click="goJobRecommendations(row)"
                >
                  <span class="funnel-stat__label">面试中</span>
                  <span class="funnel-stat__num">{{ recStat(row).interviewing }}</span>
                </button>
                <button
                  type="button"
                  class="funnel-stat funnel-stat--green"
                  :class="{ 'is-active': recStat(row).passed > 0 }"
                  @click="goJobRecommendations(row)"
                >
                  <span class="funnel-stat__label">已通过</span>
                  <span class="funnel-stat__num">{{ recStat(row).passed }}</span>
                </button>
                <button
                  type="button"
                  class="funnel-stat funnel-stat--gray"
                  :class="{ 'is-active': recStat(row).rejected > 0 }"
                  @click="goJobRecommendations(row)"
                >
                  <span class="funnel-stat__label">不合适</span>
                  <span class="funnel-stat__num">{{ recStat(row).rejected }}</span>
                </button>
              </div>

              <!-- 更多操作 -->
              <el-dropdown
                v-if="isHeadhunter && hhTab !== 'invited' && canEditJob(row)"
                trigger="click"
                @command="(cmd) => handleHhCommand(cmd, row)"
              >
                <el-button link type="primary" class="more-trigger">更多 ▾</el-button>
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item command="edit">编辑</el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
              <el-dropdown
                v-else-if="!isHeadhunter && hasRecruiterMore(row)"
                trigger="click"
                @command="(cmd) => handleRecruiterCommand(cmd, row)"
              >
                <el-button link type="primary" class="more-trigger">更多 ▾</el-button>
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item v-if="canEditJob(row)" command="edit">编辑</el-dropdown-item>
                    <el-dropdown-item v-if="canInvite(row)" command="invite">定向邀请</el-dropdown-item>
                    <el-dropdown-item
                      v-if="canPauseResume(row)"
                      :command="row.status === 'open' ? 'suspend' : 'resume'"
                    >
                      {{ row.status === 'open' ? '暂停' : '恢复' }}
                    </el-dropdown-item>
                    <el-dropdown-item v-if="canCloseJob(row)" command="close">关闭</el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
            </div>
          </article>

          <el-empty
            v-if="!loading && !displayRows.length"
            class="job-empty"
            :description="emptyDescription"
          />
        </div>

        <el-pagination
          class="pager"
          background
          layout="total, prev, pager, next"
          :total="displayTotal"
          :page-size="query.size"
          v-model:current-page="query.page"
          @current-change="handlePageChange"
        />
      </div>

      <!-- 新建/编辑弹窗 -->
      <el-dialog v-model="dialogVisible" :title="editingId ? '编辑岗位' : '新建岗位'" width="min(640px, 94vw)">
        <el-form :model="form" label-width="110px">
          <el-form-item label="岗位名称" required>
            <el-input v-model="form.title" placeholder="请填写岗位名称" />
          </el-form-item>
          <el-form-item v-if="!editingId && showClientCompany" label="客户企业" required>
            <el-select v-model="form.client_company_id" filterable placeholder="请选择客户企业" style="width: 100%">
              <el-option v-for="c in companyOptions" :key="c.id" :label="c.name" :value="c.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="部门"><el-input v-model="form.department" /></el-form-item>
          <el-form-item label="工作地点"><el-input v-model="form.location" /></el-form-item>
          <el-form-item label="最低薪资(K)"><el-input-number v-model="form.salary_min" :min="0" /></el-form-item>
          <el-form-item label="最高薪资(K)"><el-input-number v-model="form.salary_max" :min="0" /></el-form-item>
          <el-form-item label="招聘人数"><el-input-number v-model="form.hiring_count" :min="1" /></el-form-item>
          <el-form-item label="优先级">
            <el-select v-model="form.priority" clearable placeholder="请选择">
              <el-option label="高" value="high" />
              <el-option label="中" value="normal" />
              <el-option label="低" value="low" />
            </el-select>
          </el-form-item>
          <el-form-item label="客户联系人"><el-input v-model="form.contact_person" /></el-form-item>
          <el-form-item label="联系方式"><el-input v-model="form.contact_info" /></el-form-item>
          <el-form-item label="岗位职责"><el-input type="textarea" v-model="form.description" :rows="3" /></el-form-item>
          <el-form-item label="岗位要求"><el-input type="textarea" v-model="form.requirements" :rows="3" /></el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="dialogVisible = false">取消</el-button>
          <el-button type="primary" :loading="saving" @click="save">保存</el-button>
        </template>
      </el-dialog>

      <!-- 定向邀请弹窗 -->
      <el-dialog
        v-model="inviteVisible"
        :title="inviteJob ? `定向邀请 · ${inviteJob.title}` : '定向邀请'"
        width="min(560px, 94vw)"
      >
        <div class="hint-panel invite-hint">仅受邀的猎头或机构可处理邀请，同一岗位可同时邀请多家猎头/机构。</div>
        <el-input v-model="inviteKeyword" class="mb-inline" clearable placeholder="按机构或猎头名称搜索" />
        <el-table :data="filteredProviders" max-height="400" v-loading="inviteLoading" empty-text="没有匹配的猎头或机构">
          <el-table-column label="类型" width="110">
            <template #default="{ row }">
              <el-tag :type="row.kind === 'agency' ? 'warning' : 'info'">
                {{ row.kind === 'agency' ? '机构' : '独立猎头' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="display_name" label="名称" min-width="180" />
          <el-table-column label="操作" width="90">
            <template #default="{ row }">
              <el-button
                link
                type="primary"
                :loading="invitingKey === providerKey(row)"
                :disabled="invitingKey != null && invitingKey !== providerKey(row)"
                @click="doInvite(row)"
              >邀请</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-dialog>
    </template>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useUserStore } from '@/stores/user'
import {
  listJobs,
  createJob,
  updateJob,
  changeJobStatus,
  inviteProvider,
} from '@/api/job'
import { listCompanyOptions } from '@/api/company'
import { listAssignments, listServiceProviders } from '@/api/assignment'
import { listRecommendations } from '@/api/recommendation'
import { listApplications } from '@/api/jobseeker'
import { getAgencyContext } from '@/api/agency'
import { useAssignmentActions } from '@/composables/assignmentActions'

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()

const isJobseeker = computed(() => userStore.role === 'jobseeker')
const isHeadhunter = computed(() => userStore.role === 'headhunter')
const isAdmin = computed(() => userStore.role === 'admin')

// headhunter / admin 代建岗位时必须选择客户企业；招聘方由账号企业自动归属
const showClientCompany = computed(() => userStore.role === 'headhunter' || userStore.role === 'admin')

function canEditJob(row) {
  if (!row || row.status === 'closed' || row._synthetic) return false
  if (userStore.isAdmin) return true
  if (userStore.role === 'recruiter') {
    if (userStore.user?.company_id == null || row.client_company_id !== userStore.user.company_id) return false
    return row.ever_confirmed_at == null || userStore.isClientManager
  }
  return userStore.role === 'headhunter' && row.ever_confirmed_at == null && row.created_by === userStore.user?.id
}

function isOwnCompanyManager(row) {
  return (
    userStore.role === 'recruiter' &&
    userStore.isClientManager &&
    userStore.user?.company_id != null &&
    row?.client_company_id === userStore.user.company_id
  )
}
function canManageJobStatus(row) {
  if (!row || row.status === 'closed') return false
  if (userStore.isAdmin) return true
  return isOwnCompanyManager(row)
}
function canPauseResume(row) {
  return canManageJobStatus(row) && (row.status === 'open' || row.status === 'suspended')
}
function canCloseJob(row) {
  return canManageJobStatus(row) && row.status !== 'closed'
}
function canInvite(row) {
  if (!row || row.status !== 'open' || row.confirmed_at == null) return false
  return isOwnCompanyManager(row)
}
function hasRecruiterMore(row) {
  return canEditJob(row) || canInvite(row) || canPauseResume(row) || canCloseJob(row)
}

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const query = reactive({ page: 1, size: 20, status: '', keyword: '' })

if (isJobseeker.value && typeof route.query.keyword === 'string' && route.query.keyword) {
  query.keyword = route.query.keyword
}

// B 端合作记录 / 猎头端聚合数据 / 推荐与投递进展聚合
const assignments = ref([])
const recommendations = ref([])
const hhApplications = ref([])
const hhJobs = ref([])
const agencyCtx = ref({ agency: null, membership: null, invitations: [] })
const hhTab = ref(
  route.query.tab === 'invited' ? 'invited' : route.query.tab === 'history' ? 'history' : 'active',
)

const companyOptions = ref([])
const dialogVisible = ref(false)
const saving = ref(false)
const editingId = ref(null)
const editingVersion = ref(null)

const emptyForm = () => ({
  title: '',
  client_company_id: undefined,
  department: '',
  location: '',
  salary_min: undefined,
  salary_max: undefined,
  hiring_count: undefined,
  priority: '',
  contact_person: '',
  contact_info: '',
  description: '',
  requirements: '',
  job_profile_content: '',
})
const form = reactive(emptyForm())

// 状态胶囊 Tab：仅企业端/管理员使用，请求语义不变
const statusTabs = [
  { label: '全部', value: '' },
  { label: '寻访中', value: 'open' },
  { label: '暂停', value: 'suspended' },
  { label: '已关闭', value: 'closed' },
]

function setStatusTab(value) {
  if (query.status === value) return
  query.status = value
  query.page = 1
  load()
}

function setHhTab(value) {
  if (hhTab.value === value) return
  hhTab.value = value
  query.page = 1
  const nextQuery = { ...route.query }
  if (value === 'invited') nextQuery.tab = 'invited'
  else if (value === 'history') nextQuery.tab = 'history'
  else delete nextQuery.tab
  if ((route.query.tab || '') !== (nextQuery.tab || '')) {
    router.replace({ path: route.path, query: nextQuery })
  }
}

function resetSearch() {
  query.keyword = ''
  query.status = ''
  query.page = 1
  if (route.query.keyword != null) {
    router.replace({ query: { ...route.query, keyword: undefined } })
  }
  load()
}

function asArray(value) {
  return Array.isArray(value) ? value : []
}
function timeValue(v) {
  const t = Date.parse(v || '')
  return Number.isNaN(t) ? 0 : t
}
function fmtTime(t) {
  return t ? String(t).replace('T', ' ').slice(0, 16) : ''
}

function statusText(s) {
  return { open: '寻访中', suspended: '暂停', closed: '已关闭' }[s] || s || ''
}
function statusPill(s) {
  return { open: 'status-pill--success', suspended: 'status-pill--warning', closed: 'status-pill--neutral' }[s] || 'status-pill--neutral'
}
function confirmText(row) {
  if (row.confirmed_at) return '企业已确认'
  return row.ever_confirmed_at ? '岗位已变更，需企业重新确认' : '待企业确认'
}
function confirmPill(row) {
  if (row.confirmed_at) return 'status-pill--success'
  return row.ever_confirmed_at ? 'status-pill--warning' : 'status-pill--neutral'
}
function sourceText(s) {
  return { client_published: '企业发布', headhunter_created: '猎头代建' }[s] || s || ''
}
function priorityText(p) {
  return { high: '高', normal: '中', low: '低' }[p] || p || ''
}

// 纯展示辅助：头像变体与主副两行排版
const CHIP_VARIANTS = ['avatar-chip--blue', 'avatar-chip--violet', 'avatar-chip--teal', 'avatar-chip--amber', 'avatar-chip--rose', 'avatar-chip--cyan']
function chipVariant(index) {
  return CHIP_VARIANTS[index % CHIP_VARIANTS.length]
}
function initial(text) {
  const t = String(text || '').trim()
  return t ? t.slice(0, 1) : '·'
}

function jobTitle(row) {
  return row?.job_title || row?.title || row?.job_snapshot?.title || '未命名岗位'
}

function salarySummary(row) {
  const min = row?.salary_min ?? row?.job_snapshot?.salary_min
  const max = row?.salary_max ?? row?.job_snapshot?.salary_max
  if (min == null && max == null) return ''
  if (min != null && max != null) return `${min}-${max}K`
  if (min != null) return `${min}K 起`
  return `最高 ${max}K`
}

function jobMetaParts(row) {
  const snap = row?.job_snapshot || {}
  const parts = []
  const company = row?.client_company_name
  const location = row?.location ?? snap.location
  const department = row?.department ?? snap.department
  if (company) parts.push(company)
  if (location) parts.push(location)
  if (department) parts.push(department)
  return parts
}

function rowKey(row, index) {
  if (isHeadhunter.value && hhTab.value === 'invited') return `assignment-${row?.id ?? index}`
  return `job-${row?.id ?? row?.job_id ?? index}`
}

// 岗位名称下的紧凑浅灰副信息：仅在字段有值时展示，不再输出空占位符
function jobSubInfo(row) {
  const parts = []
  const company = row?.client_company_name
  const department = row?.department ?? row?.job_snapshot?.department
  const location = row?.location ?? row?.job_snapshot?.location
  const salary = salarySummary(row)
  const hiring = row?.hiring_count ?? row?.job_snapshot?.hiring_count
  const priority = row?.priority ? priorityText(row.priority) : ''
  if (company) parts.push(company)
  if (department) parts.push(department)
  if (location) parts.push(location)
  if (salary) parts.push(salary)
  if (hiring != null && hiring !== '') parts.push(`招 ${hiring} 人`)
  if (priority) parts.push(`优先级 ${priority}`)
  return parts.join(' · ')
}

// 求职者卡片沿用历史展示字段
function salaryText(row) {
  if (row.salary_min == null && row.salary_max == null) return '薪资面议'
  if (row.salary_min != null && row.salary_max != null) return `${row.salary_min} ~ ${row.salary_max}K`
  if (row.salary_min != null) return `${row.salary_min}K 起`
  return `最高 ${row.salary_max}K`
}
function jobTags(row) {
  return [row.location, row.department].filter(Boolean)
}

// ===== 合作记录聚合 =====
const assignmentsByJob = computed(() => {
  const map = new Map()
  for (const a of asArray(assignments.value)) {
    if (a?.job_id == null) continue
    if (!map.has(a.job_id)) map.set(a.job_id, [])
    map.get(a.job_id).push(a)
  }
  return map
})

const invitedAssignments = computed(() =>
  asArray(assignments.value).filter((a) => a?.status === 'invited'),
)
const isAgencyMember = computed(() => !!agencyCtx.value?.membership)

// ===== 企业端 / 管理员：合作猎头列 =====
function currentAssignments(row) {
  if (!row?.id) return []
  const list = (assignmentsByJob.value.get(row.id) || []).filter(
    (a) => a.status === 'active' || a.status === 'invited',
  )
  return [...list].sort((a, b) => {
    const rank = (s) => (s === 'active' ? 0 : 1)
    const diff = rank(a.status) - rank(b.status)
    return diff !== 0 ? diff : (b.id || 0) - (a.id || 0)
  })
}
function partnerName(row) {
  const list = currentAssignments(row)
  if (!list.length) return ''
  const first = list[0]
  const name = first.provider_name || (first.provider_kind === 'agency' ? '合作机构' : '合作猎头')
  return list.length > 1 ? `${name} 等 ${list.length} 位` : name
}
function partnerStatus(row) {
  const list = currentAssignments(row)
  if (!list.length) return { text: '暂未指派', pill: 'status-pill--neutral' }
  if (list.some((a) => a.status === 'active')) return { text: '合作中', pill: 'status-pill--success' }
  return { text: '待对方接受', pill: 'status-pill--warning' }
}
function partnerTooltip(row) {
  const list = currentAssignments(row)
  if (!list.length) return ''
  return list
    .map((a) => `${a.provider_name || '未命名合作方'}（${a.status === 'active' ? '合作中' : '待对方接受'}）`)
    .join('、')
}

// ===== 猎头端：岗位聚合与状态 =====
function syntheticJobFromAssignment(a) {
  const snap = a?.job_snapshot || {}
  return {
    id: a.job_id,
    title: a.job_title || snap.title || '未命名岗位',
    client_company_name: a.client_company_name || null,
    department: snap.department ?? null,
    location: snap.location ?? null,
    salary_min: snap.salary_min ?? null,
    salary_max: snap.salary_max ?? null,
    hiring_count: snap.hiring_count ?? null,
    priority: null,
    status: null,
    source: null,
    version: null,
    client_company_id: null,
    created_by: null,
    confirmed_at: null,
    ever_confirmed_at: null,
    _synthetic: true,
  }
}

function endedAssignmentFor(asgs) {
  return (
    asgs
      .filter((a) => ['completed', 'declined', 'cancelled'].includes(a.status))
      .sort((a, b) => timeValue(b.ended_at || b.invited_at) - timeValue(a.ended_at || a.invited_at))[0] || null
  )
}

const hhEnrichedJobs = computed(() => {
  const jobsById = new Map()
  for (const job of asArray(hhJobs.value)) {
    if (job?.id != null) jobsById.set(job.id, job)
  }
  // 历史已结束 / 授权失效的承接任务可能不再出现在 listJobs 中，用承接快照补全
  for (const a of asArray(assignments.value)) {
    if (a?.job_id == null || jobsById.has(a.job_id)) continue
    jobsById.set(a.job_id, syntheticJobFromAssignment(a))
  }
  const result = []
  for (const job of jobsById.values()) {
    const asgs = assignmentsByJob.value.get(job.id) || []
    const active = asgs.find((a) => a.status === 'active') || null
    const invited = asgs.find((a) => a.status === 'invited') || null
    const ended = endedAssignmentFor(asgs)
    const relevant = active || invited || ended || null
    let bucket = 'active'
    if (job.status === 'closed') bucket = 'history'
    else if (active) bucket = 'active'
    else if (invited) bucket = 'invited'
    else if (ended) bucket = 'history'
    else if (job._synthetic) bucket = 'history'
    result.push({ ...job, _assignments: asgs, _assignment: relevant, _bucket: bucket })
  }
  return result
})

function hhMatchesKeyword(row) {
  const kw = query.keyword.trim().toLowerCase()
  if (!kw) return true
  return [
    jobTitle(row),
    row.client_company_name,
    row.provider_name,
    row.owner_name,
    row.source ? sourceText(row.source) : '',
  ]
    .filter(Boolean)
    .some((text) => String(text).toLowerCase().includes(kw))
}

const hhActiveRows = computed(() =>
  hhEnrichedJobs.value.filter((row) => row._bucket === 'active' && hhMatchesKeyword(row)),
)
const hhHistoryRows = computed(() =>
  hhEnrichedJobs.value
    .filter((row) => row._bucket === 'history' && hhMatchesKeyword(row))
    .sort((a, b) => timeValue(b._assignment?.ended_at) - timeValue(a._assignment?.ended_at)),
)
const hhInvitedRows = computed(() =>
  invitedAssignments.value.filter((row) => hhMatchesKeyword(row)),
)

const headhunterTabs = computed(() => [
  { value: 'active', label: '寻访中' },
  { value: 'invited', label: `待接受邀请 (${invitedAssignments.value.length})` },
  { value: 'history', label: '历史已结束' },
])

function pageSlice(list) {
  const start = (query.page - 1) * query.size
  return list.slice(start, start + query.size)
}

const displayRows = computed(() => {
  if (!isHeadhunter.value) return rows.value
  if (hhTab.value === 'invited') return pageSlice(hhInvitedRows.value)
  if (hhTab.value === 'history') return pageSlice(hhHistoryRows.value)
  return pageSlice(hhActiveRows.value)
})
const displayTotal = computed(() => {
  if (!isHeadhunter.value) return total.value
  if (hhTab.value === 'invited') return hhInvitedRows.value.length
  if (hhTab.value === 'history') return hhHistoryRows.value.length
  return hhActiveRows.value.length
})

const emptyDescription = computed(() => {
  const hasKeyword = !!query.keyword.trim()
  if (isHeadhunter.value) {
    if (hhTab.value === 'invited') return hasKeyword ? '没有符合条件的待接受邀请' : '暂无待接受的邀请'
    if (hhTab.value === 'history') return hasKeyword ? '没有符合条件的历史已结束记录' : '暂无已结束的合作记录'
    return hasKeyword ? '没有符合当前筛选的岗位' : '暂无寻访中的岗位'
  }
  return query.keyword || query.status ? '没有符合当前筛选的岗位' : '暂无招聘岗位'
})

function hhStatus(row) {
  if (row.status === 'closed') return { text: '已关闭', pill: 'status-pill--neutral' }
  const asg = row._assignment
  if (asg) {
    if (asg.status === 'active') {
      if (asg.has_current_authorization === false) return { text: '授权已过期', pill: 'status-pill--warning' }
      return { text: '合作中', pill: 'status-pill--success' }
    }
    if (asg.status === 'invited') return { text: '待接受', pill: 'status-pill--warning' }
    if (asg.status === 'completed') return { text: '已完成', pill: 'status-pill--info' }
    if (asg.status === 'declined') return { text: '已拒绝', pill: 'status-pill--neutral' }
    if (asg.status === 'cancelled') return { text: '已取消', pill: 'status-pill--danger' }
  }
  if (row.ever_confirmed_at == null && row.created_by === userStore.user?.id) {
    if (row.status === 'suspended') return { text: '暂停', pill: 'status-pill--warning' }
    return { text: '待企业确认', pill: 'status-pill--neutral' }
  }
  return { text: statusText(row.status), pill: statusPill(row.status) }
}

function hhSourceText(row) {
  if (row?.source) return sourceText(row.source)
  if (row?._assignment || (row?._assignments || []).length) return '定向邀请'
  return '自主发布'
}

// 仅在机构成员且负责顾问不是当前用户时显示负责顾问名（避免重复出现同一姓名）
function hhOwnerHint(row) {
  if (!isAgencyMember.value) return ''
  const asg = row?._assignment
  if (!asg || asg.owner_user_id == null) return ''
  if (asg.owner_user_id === userStore.user?.id) return ''
  const name = String(asg.owner_name || '').trim()
  if (!name) return ''
  if (/^[^\d#]*#\s*\d+$/.test(name)) return ''
  if (name === userStore.user?.real_name || name === userStore.user?.username) return ''
  return name
}

// ===== 推荐进展聚合（按 job_id 汇总）=====
const DRAFT_STATUSES = new Set(['pending_contact', 'contacted', 'pending_recommend'])
const PENDING_REVIEW_STATUSES = new Set(['recommended', 'accepted'])
const recStatsByJob = computed(() => {
  const map = new Map()
  for (const r of asArray(recommendations.value)) {
    const jobId = r?.job_id ?? r?.delivery_snapshot?.job?.id
    if (jobId == null) continue
    if (!map.has(jobId)) {
      map.set(jobId, { total: 0, drafts: 0, pending: 0, interviewing: 0, passed: 0, rejected: 0 })
    }
    const stat = map.get(jobId)
    stat.total += 1
    if (DRAFT_STATUSES.has(r.status)) stat.drafts += 1
    else if (PENDING_REVIEW_STATUSES.has(r.status)) stat.pending += 1
    else if (r.status === 'interviewing') stat.interviewing += 1
    else if (r.status === 'passed') stat.passed += 1
    else if (r.status === 'rejected') stat.rejected += 1
  }
  return map
})
function recStat(row) {
  const id = row?.job_id ?? row?.id
  return recStatsByJob.value.get(id) || { total: 0, drafts: 0, pending: 0, interviewing: 0, passed: 0, rejected: 0 }
}
function hhRecommendedCount(row) {
  const stat = recStat(row)
  return stat.drafts + stat.pending
}

const pendingAppsByJob = computed(() => {
  const map = new Map()
  for (const a of asArray(hhApplications.value)) {
    if (!a || a.job_id == null) continue
    if (a.record_kind === 'duplicate' || ['withdrawn', 'rejected'].includes(a.status)) continue
    if (['recommended', 'recommendation_draft', 'not_recommended'].includes(a.review_status)) continue
    map.set(a.job_id, (map.get(a.job_id) || 0) + 1)
  }
  return map
})
function appStat(row) {
  const id = row?.job_id ?? row?.id
  return pendingAppsByJob.value.get(id) || 0
}

// ===== 数据加载 =====
let keywordTimer = null
function clearKeywordTimer() {
  if (keywordTimer != null) {
    clearTimeout(keywordTimer)
    keywordTimer = null
  }
}
function search() {
  query.page = 1
  load()
}
function searchNow() {
  clearKeywordTimer()
  query.page = 1
  if (isHeadhunter.value) return
  load()
}
function onKeywordInput() {
  clearKeywordTimer()
  if (isHeadhunter.value) {
    query.page = 1
    return
  }
  keywordTimer = setTimeout(() => {
    keywordTimer = null
    query.page = 1
    load()
  }, 300)
}

async function fetchAllRecommendationsSafe() {
  const size = 100
  const all = []
  try {
    for (let page = 1; page <= 10; page += 1) {
      const data = await listRecommendations({ page, size })
      const items = asArray(data?.items)
      all.push(...items)
      const totalCount = Number(data?.total ?? all.length)
      if (!items.length || all.length >= totalCount || items.length < size) break
    }
  } catch {
    return []
  }
  return all
}

async function fetchAllJobs() {
  const size = 100
  const all = []
  for (let page = 1; page <= 20; page += 1) {
    const data = await listJobs({ page, size })
    const items = asArray(data?.items)
    all.push(...items)
    const totalCount = Number(data?.total ?? all.length)
    if (!items.length || all.length >= totalCount || items.length < size) break
  }
  return all
}

async function loadPublicJobs() {
  loading.value = true
  try {
    const data = await listJobs({
      page: query.page,
      size: query.size,
      status: query.status || undefined,
      keyword: query.keyword || undefined,
    })
    rows.value = asArray(data?.items)
    total.value = data?.total ?? 0
  } catch (e) {
    ElMessage.error(e)
  } finally {
    loading.value = false
  }
}

async function loadServerJobs() {
  loading.value = true
  try {
    const [jobsRes, asgRes, recRes] = await Promise.allSettled([
      listJobs({
        page: query.page,
        size: query.size,
        status: query.status || undefined,
        keyword: query.keyword || undefined,
      }),
      listAssignments(),
      fetchAllRecommendationsSafe(),
    ])
    if (jobsRes.status === 'fulfilled') {
      rows.value = asArray(jobsRes.value?.items)
      total.value = jobsRes.value?.total ?? 0
    } else {
      rows.value = []
      total.value = 0
      ElMessage.error(jobsRes.reason)
    }
    if (asgRes.status === 'fulfilled') {
      assignments.value = asArray(asgRes.value)
    } else {
      assignments.value = []
      ElMessage.error(asgRes.reason)
    }
    recommendations.value = recRes.status === 'fulfilled' ? asArray(recRes.value) : []
  } finally {
    loading.value = false
  }
}

async function loadHeadhunterJobs() {
  loading.value = true
  try {
    const [jobsRes, asgRes, ctxRes, recRes, appRes] = await Promise.allSettled([
      fetchAllJobs(),
      listAssignments(),
      getAgencyContext(),
      fetchAllRecommendationsSafe(),
      listApplications(),
    ])
    if (jobsRes.status === 'fulfilled') {
      hhJobs.value = asArray(jobsRes.value)
    } else {
      hhJobs.value = []
      ElMessage.error(jobsRes.reason)
    }
    if (asgRes.status === 'fulfilled') {
      assignments.value = asArray(asgRes.value)
    } else {
      assignments.value = []
      ElMessage.error(asgRes.reason)
    }
    if (ctxRes.status === 'fulfilled' && ctxRes.value) {
      agencyCtx.value = {
        agency: ctxRes.value.agency ?? null,
        membership: ctxRes.value.membership ?? null,
        invitations: asArray(ctxRes.value.invitations),
      }
    } else {
      agencyCtx.value = { agency: null, membership: null, invitations: [] }
    }
    recommendations.value = recRes.status === 'fulfilled' ? asArray(recRes.value) : []
    hhApplications.value = appRes.status === 'fulfilled' ? asArray(appRes.value) : []
  } finally {
    loading.value = false
  }
}

async function load() {
  if (isJobseeker.value) return loadPublicJobs()
  if (isHeadhunter.value) return loadHeadhunterJobs()
  return loadServerJobs()
}

function handlePageChange(page) {
  if (typeof page === 'number') query.page = page
  if (isHeadhunter.value) return
  load()
}

watch(
  () => route.query.keyword,
  (kw) => {
    if (!isJobseeker.value) return
    const next = typeof kw === 'string' ? kw : ''
    if (next === query.keyword) return
    query.keyword = next
    query.page = 1
    load()
  },
)

watch(
  () => route.query.tab,
  (tab) => {
    if (!isHeadhunter.value) return
    const next = tab === 'invited' ? 'invited' : tab === 'history' ? 'history' : 'active'
    if (hhTab.value === next) return
    hhTab.value = next
    query.page = 1
  },
)

async function loadCompanies() {
  if (!showClientCompany.value) return
  try {
    companyOptions.value = await listCompanyOptions()
  } catch (e) {
    ElMessage.error(e)
  }
}

// ===== 跳转 =====
function goDetail(row) {
  if (isHeadhunter.value && row?._synthetic && row._assignment) {
    router.push({ name: 'AssignmentDetail', params: { id: row._assignment.id } })
    return
  }
  const jobId = row?.job_id ?? row?.id
  router.push({ name: 'JobDetail', params: { id: jobId } })
}

function goJobRecommendations(row) {
  if (isHeadhunter.value && row?._synthetic && row._assignment) {
    router.push({ name: 'AssignmentDetail', params: { id: row._assignment.id } })
    return
  }
  const jobId = row?.job_id ?? row?.id
  router.push({ name: 'JobDetail', params: { id: jobId }, query: { tab: 'recommendations' } })
}

function goJobApplications(row) {
  const jobId = row?.job_id ?? row?.id
  if (!jobId) return
  router.push({ name: 'JobDetail', params: { id: jobId }, query: { tab: 'applications' } })
}

// ===== 新建 / 编辑 =====
function openCreate() {
  editingId.value = null
  editingVersion.value = null
  Object.assign(form, emptyForm())
  dialogVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  editingVersion.value = row.version
  Object.assign(form, {
    title: row.title,
    client_company_id: undefined,
    department: row.department || '',
    location: row.location || '',
    salary_min: row.salary_min,
    salary_max: row.salary_max,
    hiring_count: row.hiring_count,
    priority: row.priority || '',
    contact_person: row.contact_person || '',
    contact_info: row.contact_info || '',
    description: row.description || '',
    requirements: row.requirements || '',
    job_profile_content: '',
  })
  dialogVisible.value = true
}

async function save() {
  if (!form.title || !form.title.trim()) {
    ElMessage.warning('请填写岗位名称')
    return
  }
  if (!editingId.value && showClientCompany.value && !form.client_company_id) {
    ElMessage.warning('请选择客户企业')
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      const data = {
        expected_version: editingVersion.value,
        title: form.title.trim(),
        department: form.department || null,
        description: form.description || null,
        requirements: form.requirements || null,
        salary_min: form.salary_min ?? null,
        salary_max: form.salary_max ?? null,
        location: form.location || null,
        contact_person: form.contact_person || null,
        contact_info: form.contact_info || null,
        hiring_count: form.hiring_count ?? null,
        priority: form.priority || null,
      }
      const updated = await updateJob(editingId.value, data)
      if ((updated.version ?? editingVersion.value) > editingVersion.value) {
        ElMessage.warning('岗位信息已更新，需客户企业重新确认，并重新邀请已合作猎头/机构')
      } else {
        ElMessage.success('已更新')
      }
    } else {
      const data = {
        title: form.title.trim(),
        department: form.department || undefined,
        description: form.description || undefined,
        requirements: form.requirements || undefined,
        salary_min: form.salary_min ?? undefined,
        salary_max: form.salary_max ?? undefined,
        location: form.location || undefined,
        hiring_count: form.hiring_count ?? undefined,
        priority: form.priority || undefined,
        contact_person: form.contact_person || undefined,
        contact_info: form.contact_info || undefined,
        job_profile_content: form.job_profile_content || undefined,
      }
      if (showClientCompany.value) data.client_company_id = form.client_company_id
      await createJob(data)
      ElMessage.success('已创建')
    }
    dialogVisible.value = false
    load()
  } catch (e) {
    ElMessage.error(e)
    if (editingId.value) dialogVisible.value = false
    load()
  } finally {
    saving.value = false
  }
}

// ===== 状态变更（暂停 / 恢复 / 关闭）=====
async function setJobStatus(row, target) {
  const labels = { suspended: '暂停', closed: '关闭', open: '恢复' }
  const label = labels[target] || '变更'
  let reason = null
  if (target === 'open') {
    try {
      await ElMessageBox.confirm('确定恢复该岗位为寻访中状态吗？', '恢复岗位', {
        type: 'info',
        confirmButtonText: '确定',
        cancelButtonText: '取消',
      })
    } catch {
      return
    }
  } else {
    const message = target === 'closed'
      ? '请输入关闭原因（关闭后，合作中的猎头将自动取消）'
      : '请输入暂停原因'
    try {
      const r = await ElMessageBox.prompt(message, `${label}岗位`, {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        inputPattern: /\S+/,
        inputErrorMessage: '原因不能为空',
      })
      reason = r.value
    } catch {
      return
    }
  }
  try {
    await changeJobStatus(row.id, {
      expected_version: row.version,
      status: target,
      reason,
    })
    ElMessage.success('岗位状态已更新')
    await load()
  } catch (e) {
    ElMessage.error(e)
    await load()
  }
}

function handleRecruiterCommand(command, row) {
  if (command === 'edit') openEdit(row)
  else if (command === 'invite') openInvite(row)
  else if (command === 'suspend') setJobStatus(row, 'suspended')
  else if (command === 'resume') setJobStatus(row, 'open')
  else if (command === 'close') setJobStatus(row, 'closed')
}

function handleHhCommand(command, row) {
  if (command === 'edit') openEdit(row)
}

// ===== 定向邀请 =====
const inviteVisible = ref(false)
const inviteLoading = ref(false)
const invitingKey = ref(null)
const inviteKeyword = ref('')
const inviteJob = ref(null)
const providers = ref([])

const filteredProviders = computed(() => {
  const kw = inviteKeyword.value.trim().toLowerCase()
  if (!kw) return providers.value
  return providers.value.filter((p) => String(p.display_name || '').toLowerCase().includes(kw))
})

function providerKey(row) {
  return `${row.kind}:${row.target_id}`
}

async function openInvite(row) {
  inviteJob.value = row
  inviteVisible.value = true
  inviteKeyword.value = ''
  inviteLoading.value = true
  try {
    providers.value = asArray(await listServiceProviders())
  } catch (e) {
    providers.value = []
    ElMessage.error(e)
  } finally {
    inviteLoading.value = false
  }
}

async function doInvite(row) {
  if (!inviteJob.value || invitingKey.value != null) return
  invitingKey.value = providerKey(row)
  try {
    await inviteProvider(inviteJob.value.id, {
      provider_kind: row.kind,
      target_id: row.target_id,
      expected_version: inviteJob.value.version,
    })
    ElMessage.success('已发送邀请')
    await load()
  } catch (e) {
    ElMessage.error(e)
    await load()
  } finally {
    invitingKey.value = null
  }
}

// ===== 承接动作（猎头端待接受邀请：接受 / 拒绝，带二次确认与刷新）=====
const actions = useAssignmentActions(load)

onMounted(() => {
  load()
  loadCompanies()
})
onBeforeUnmount(() => {
  clearKeywordTimer()
})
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
.toolbar-tools { display: flex; align-items: center; gap: 8px; }
.toolbar-search { width: 240px; }
.entity { display: flex; align-items: center; gap: 10px; min-width: 0; }
.entity--clickable { cursor: pointer; }
.entity--clickable:hover .entity-name { color: var(--app-primary); }
.entity-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.entity-name { font-weight: 600; color: #0f172a; font-size: 13px; line-height: 1.4; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; transition: color 0.15s ease; }
.progress-pills { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; }
.rec-stat-btn {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  padding: 2px 4px;
  margin-left: -4px;
  border: 0;
  background: transparent;
  cursor: pointer;
  border-radius: 6px;
  font: inherit;
  text-align: left;
  transition: background-color 0.15s ease;
}
.rec-stat-btn:hover { background: #f1f5f9; }
.rec-stat-total { font-size: 13px; font-weight: 600; color: #0f172a; }
.entity-sub { font-size: 12px; color: #94a3b8; line-height: 1.3; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.col-muted { color: #64748b; }
.col-num { color: #334155; font-variant-numeric: tabular-nums; }
.partner-cell { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; min-width: 0; }
.partner-name { font-weight: 500; color: #0f172a; font-size: 13px; }
.partner-dot { color: #cbd5e1; }
.source-cell { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.action-cell { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 8px; }
.action-cell--end { justify-content: flex-end; flex-wrap: nowrap; }
.action-cell :deep(.el-button + .el-button) { margin-left: 0; }
.invite-hint { margin-bottom: 14px; }
.mb-inline { margin-bottom: 12px; }

/* B 端岗位卡片列表 */
.page-head.job-list-head { align-items: center; gap: 14px; }
.job-list-head__title { min-width: 0; }
.job-list-head__tools { gap: 10px; }
.toolbar-search { width: 260px; }
.new-job-btn {
  --el-button-bg-color: #4f46e5;
  --el-button-border-color: #4f46e5;
  --el-button-hover-bg-color: #6366f1;
  --el-button-hover-border-color: #6366f1;
  --el-button-active-bg-color: #4338ca;
  --el-button-active-border-color: #4338ca;
  border-radius: 999px;
  padding: 0 18px;
  font-weight: 600;
}
.job-list-body { display: flex; flex-direction: column; gap: 14px; }
.job-list-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.job-card-list { display: flex; flex-direction: column; gap: 12px; min-height: 160px; }
.job-row-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding: 16px 20px;
  background: #fff;
  border: 1px solid #e6e9f0;
  border-radius: 14px;
  transition: transform 0.16s ease, border-color 0.16s ease;
}
.job-row-card:hover {
  transform: translateY(-1px);
  border-color: #d3dae6;
}
.job-row-card__main { display: flex; flex-direction: column; gap: 8px; min-width: 0; flex: 1; }
.job-row-card__head { display: flex; align-items: baseline; flex-wrap: wrap; gap: 6px 12px; min-width: 0; }
.job-row-card__title {
  padding: 0;
  border: 0;
  background: transparent;
  color: #0f172a;
  font-family: inherit;
  font-size: 17px;
  font-weight: 700;
  line-height: 1.4;
  text-align: left;
  cursor: pointer;
  overflow-wrap: anywhere;
  transition: color 0.15s ease;
}
.job-row-card__title:hover { color: #4f46e5; }
.job-row-card__salary {
  color: #ea580c;
  font-size: 15px;
  font-weight: 700;
  line-height: 1.4;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.job-row-card__meta { display: flex; align-items: center; flex-wrap: wrap; gap: 6px 8px; min-width: 0; }
.job-meta-text { color: #94a3b8; font-size: 12.5px; line-height: 1.5; overflow-wrap: anywhere; }
.job-meta-chip {
  display: inline-flex;
  align-items: center;
  padding: 2px 9px;
  border: 1px solid #e6e9f0;
  border-radius: 999px;
  background: #f8fafc;
  color: #64748b;
  font-size: 12px;
  line-height: 1.5;
  white-space: nowrap;
}
.job-row-card__right { display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: 12px; flex-shrink: 0; }
.funnel-stats { display: flex; align-items: stretch; gap: 8px; }
.funnel-stat {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 3px;
  min-width: 64px;
  padding: 7px 10px;
  border: 1px solid #eef2f7;
  border-radius: 10px;
  background: #f8fafc;
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease;
}
.funnel-stat:hover { background: #fff; border-color: #dbe2ee; }
.funnel-stat__label { color: #64748b; font-size: 11.5px; line-height: 1.3; white-space: nowrap; }
.funnel-stat__num {
  color: #94a3b8;
  font-size: 17px;
  font-weight: 700;
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
}
.funnel-stat--blue.is-active .funnel-stat__num { color: #2563eb; }
.funnel-stat--indigo.is-active .funnel-stat__num { color: #4f46e5; }
.funnel-stat--amber.is-active .funnel-stat__num { color: #d97706; }
.funnel-stat--green.is-active .funnel-stat__num { color: #16a34a; }
.funnel-stat--gray.is-active .funnel-stat__num { color: #64748b; }
.invite-cell { display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: 12px; }
.invite-time { color: #94a3b8; font-size: 12.5px; line-height: 1.5; white-space: nowrap; font-variant-numeric: tabular-nums; }
.more-trigger { white-space: nowrap; }
.job-empty { background: #fff; border: 1px solid #e6e9f0; border-radius: 14px; }
.job-list-body .pager { justify-content: center; }
.job-list-body :deep(.el-pagination) { --el-color-primary: #4f46e5; }
@media (max-width: 960px) {
  .job-row-card { align-items: flex-start; flex-direction: column; }
  .job-row-card__right { width: 100%; justify-content: space-between; }
}
@media (max-width: 800px) {
  .table-toolbar { flex-direction: column; align-items: stretch; }
  .toolbar-tools { width: 100%; }
  .toolbar-search { flex: 1; width: auto; }
  .funnel-tabs { flex-wrap: nowrap; overflow-x: auto; }
  .action-cell { flex-wrap: nowrap; }
  .page-head.job-list-head { align-items: stretch; flex-direction: column; }
  .job-list-head__tools { width: 100%; }
  .job-list-head__tools .toolbar-search { flex: 1; width: auto; min-width: 160px; }
  .funnel-stats { flex-wrap: wrap; }
}

.job-square {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.square-search {
  padding: 16px 18px 14px;
  background: #fff;
  border: 1px solid #e6e9f0;
  border-radius: 14px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}
.square-search__bar {
  display: flex;
  align-items: center;
  gap: 12px;
}
.square-search__bar .el-button + .el-button {
  margin-left: 0;
}
.square-search__input {
  flex: 1;
  max-width: 640px;
}
.square-search__total {
  margin: 10px 0 0;
  font-size: 12.5px;
  color: #94a3b8;
  font-variant-numeric: tabular-nums;
}
.square-search :deep(.el-input) {
  --el-input-focus-border-color: #4f46e5;
}
.square-body {
  min-height: 240px;
}
.job-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}
.job-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px 18px 14px;
  background: #fff;
  border: 1px solid #e6e9f0;
  border-radius: 14px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
  transition: border-color 0.16s ease;
}
.job-card:hover {
  border-color: #d5dbe6;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}
.job-card__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
}
.job-card__title {
  flex: 1;
  min-width: 0;
  margin: 0;
  font-size: 15.5px;
  font-weight: 600;
  line-height: 1.5;
  color: #0f172a;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.job-card__salary {
  flex-shrink: 0;
  font-size: 14.5px;
  font-weight: 600;
  color: #ea580c;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.job-card__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.tag-pill {
  display: inline-flex;
  align-items: center;
  padding: 2px 9px;
  border-radius: 999px;
  background: #f1f5f9;
  color: #64748b;
  font-size: 12px;
  line-height: 1.5;
  white-space: nowrap;
}
.job-card__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: auto;
  padding-top: 12px;
  border-top: 1px solid #f1f5f9;
}
.job-card__company {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.job-card__company-name {
  font-size: 13px;
  font-weight: 500;
  color: #334155;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.job-card__ops {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}
.job-square .avatar-chip {
  --chip-bg: #eef2ff;
  color: #4f46e5;
}
.job-square .btn-indigo {
  --el-button-bg-color: #4f46e5;
  --el-button-border-color: #4f46e5;
  --el-button-hover-bg-color: #4338ca;
  --el-button-hover-border-color: #4338ca;
  --el-button-active-bg-color: #4338ca;
  --el-button-active-border-color: #4338ca;
  --el-button-disabled-bg-color: #a5b4fc;
  --el-button-disabled-border-color: #a5b4fc;
}
.job-square .pager {
  justify-content: center;
}
.job-square :deep(.el-pagination) {
  --el-color-primary: #4f46e5;
}
.square-empty {
  background: #fff;
  border: 1px solid #e6e9f0;
  border-radius: 14px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}
@media (max-width: 820px) {
  .job-grid {
    grid-template-columns: 1fr;
  }
  .square-search__bar {
    flex-wrap: wrap;
  }
  .square-search__input {
    min-width: 180px;
  }
}
</style>
