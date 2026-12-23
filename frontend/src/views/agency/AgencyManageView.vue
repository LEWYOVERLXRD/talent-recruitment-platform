<template>
  <div class="app-page">
    <div class="page-head">
      <div>
        <h1>机构管理</h1>
        <p class="page-sub">管理猎头机构的启停与主管指定，机构成员协作由机构主管在“我的机构”中处理。</p>
      </div>
      <div class="page-actions">
        <el-button type="primary" @click="openCreate">创建机构</el-button>
      </div>
    </div>

    <el-card shadow="never">
      <el-table :data="rows" v-loading="loading">
        <el-table-column prop="name" label="机构名称" min-width="180" />
        <el-table-column v-if="hasManagerColumn" label="主管" min-width="140">
          <template #default="{ row }">{{ managerText(row) }}</template>
        </el-table-column>
        <el-table-column v-if="hasMemberCountColumn" label="成员数" width="100">
          <template #default="{ row }">{{ formatCount(row?.member_count) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <span
              :class="[
                'status-pill',
                row.status === 'active' ? 'status-pill--success' : 'status-pill--neutral',
              ]"
            >
              {{ row.status === 'active' ? '运营中' : '已停用' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column v-if="hasCreatedAtColumn" label="创建时间" min-width="170">
          <template #default="{ row }">{{ formatTime(row?.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="160">
          <template #default="{ row }">
            <el-button
              v-if="row.status === 'active'"
              link
              type="danger"
              @click="toggleStatus(row, 'disabled')"
            >
              停用
            </el-button>
            <el-button v-else link type="success" @click="toggleStatus(row, 'active')">
              恢复
            </el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无机构，可按需创建猎头机构">
            <el-button type="primary" @click="openCreate">创建机构</el-button>
          </el-empty>
        </template>
      </el-table>

      <el-pagination
        class="pager"
        background
        layout="total, prev, pager, next"
        :total="total"
        :page-size="query.size"
        v-model:current-page="query.page"
        @current-change="load"
      />

      <!-- 创建机构弹窗 -->
      <el-dialog v-model="dialogVisible" title="创建机构" width="min(440px, calc(100vw - 32px))">
        <el-form :model="form" label-width="130px">
          <el-form-item label="机构名称" required>
            <el-input v-model="form.name" placeholder="请填写机构名称" />
          </el-form-item>
          <el-form-item label="首任主管账号" required>
            <el-input-number
              v-model="form.manager_user_id"
              :min="1"
              placeholder="请输入首任主管账号编号"
              style="width: 100%"
            />
            <div class="form-tip">
              请填写首任主管的平台账号编号，创建后由该账号担任机构主管并管理成员。
            </div>
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="dialogVisible = false">取消</el-button>
          <el-button type="primary" :loading="saving" @click="save">创建</el-button>
        </template>
      </el-dialog>
    </el-card>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { listAgencies, createAgency, setAgencyStatus } from '@/api/agency'

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const query = reactive({ page: 1, size: 20 })

const hasManagerColumn = computed(() =>
  rows.value.some((row) => row?.manager_name || row?.manager_username || row?.manager_real_name),
)
const hasMemberCountColumn = computed(() =>
  rows.value.some((row) => row?.member_count != null),
)
const hasCreatedAtColumn = computed(() => rows.value.some((row) => row?.created_at))

function managerText(row) {
  return row?.manager_name || row?.manager_username || row?.manager_real_name || '未指定'
}

function formatCount(value) {
  return value == null ? '—' : `${value} 人`
}

function formatTime(t) {
  return t ? String(t).replace('T', ' ').slice(0, 19) : '—'
}

const dialogVisible = ref(false)
const saving = ref(false)
const form = reactive({ name: '', manager_user_id: undefined })

async function load() {
  loading.value = true
  try {
    const data = await listAgencies({ page: query.page, size: query.size })
    rows.value = data.items
    total.value = data.total
  } catch (e) {
    ElMessage.error(e)
  } finally {
    loading.value = false
  }
}

function openCreate() {
  form.name = ''
  form.manager_user_id = undefined
  dialogVisible.value = true
}

async function save() {
  if (!form.name.trim()) {
    ElMessage.warning('请填写机构名称')
    return
  }
  if (!form.manager_user_id) {
    ElMessage.warning('请填写首任主管账号编号')
    return
  }
  saving.value = true
  try {
    await createAgency({ name: form.name.trim(), manager_user_id: form.manager_user_id })
    ElMessage.success('已创建机构')
    dialogVisible.value = false
    load()
  } catch (e) {
    ElMessage.error(e)
  } finally {
    saving.value = false
  }
}

async function toggleStatus(row, status) {
  const isRestore = status === 'active'
  const action = isRestore ? '恢复' : '停用'
  const message = isRestore
    ? `恢复后，机构「${row.name}」的成员将可重新使用机构协作功能。确定恢复吗？`
    : `停用后，机构「${row.name}」的成员将无法继续使用机构协作功能。确定停用吗？`
  try {
    await ElMessageBox.confirm(message, `${action}机构`, {
      type: 'warning',
      confirmButtonText: action,
      cancelButtonText: '取消',
    })
    await setAgencyStatus(row.id, status)
    ElMessage.success(`已${action}`)
    load()
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') {
      ElMessage.error(e)
    }
  }
}

onMounted(load)
</script>

<style scoped>
.form-tip {
  font-size: 12px;
  color: var(--app-text-faint);
  line-height: 1.4;
}
</style>
