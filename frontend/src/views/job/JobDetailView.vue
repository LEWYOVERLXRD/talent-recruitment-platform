<template>
  <div class="app-page">
    <!-- 求职者 C 端职位详情头：与职位广场统一风格，去掉后台标签 -->
    <template v-if="userStore.isJobseeker">
      <div class="js-back-row">
        <el-button link type="primary" class="back-link" @click="router.push({ name: 'Jobs' })">← 返回职位广场</el-button>
      </div>
      <div v-loading="loading" class="job-detail-body">
        <el-alert v-if="loadError" :title="loadError" type="error" :closable="false" show-icon />
        <template v-if="job">
          <section class="js-hero-card">
            <div class="js-hero-card__main">
              <div class="js-hero-card__title-row">
                <h1 class="js-hero-card__title">{{ job.title }}</h1>
                <span class="js-hero-card__salary">{{ seekerSalaryText }}</span>
              </div>
              <div v-if="seekerTags.length" class="js-hero-card__tags">
                <span v-for="tag in seekerTags" :key="tag" class="js-tag">{{ tag }}</span>
              </div>
            </div>
            <div class="js-hero-card__ops">
              <el-button
                v-if="job.receivers?.length && job.status === 'open'"
                type="primary"
                size="large"
                class="js-apply-btn"
                @click="openApply"
              >
                立即投递
              </el-button>
              <span v-else-if="job.status === 'open'" class="apply-empty-note">暂未开放投递</span>
              <span v-else class="status-pill status-pill--neutral">已停止招聘</span>
            </div>
          </section>

          <el-card shadow="never" class="jd-card">
            <div class="jd-section">
              <h5 class="jd-label">岗位职责</h5>
              <p class="jd-text">{{ job.description || '（未填写）' }}</p>
            </div>
            <div class="jd-section">
              <h5 class="jd-label">岗位要求</h5>
              <p class="jd-text">{{ job.requirements || '（未填写）' }}</p>
            </div>
          </el-card>
        </template>
      </div>
    </template>

    <!-- B 端 / 管理员：以岗位为中心的一站式工作台 -->
    <template v-else>
    <div class="page-head job-detail-head">
      <div class="job-detail-head__left">
        <el-button link type="primary" class="back-link job-back-link" @click="router.push({ name: 'Jobs' })">← 返回列表</el-button>
        <div class="job-title-row">
          <h1>{{ job?.title || '招聘需求详情' }}</h1>
          <span v-if="job && salaryText(job)" class="job-head-salary">{{ salaryText(job) }}</span>
          <template v-if="job">
            <span class="status-pill" :class="statusPill(job.status)">{{ statusText(job.status) }}</span>
            <span
              class="status-pill"
              :class="confirmPill(job)"
              :title="confirmTitle(job)"
            >
              {{ confirmText(job) }}
            </span>
          </template>
        </div>
        <p v-if="job && jobHeadSub" class="page-sub job-head-meta">{{ jobHeadSub }}</p>
      </div>

      <div v-if="job" class="page-actions head-actions">
        <!-- 1 个核心主按钮 -->
        <template v-if="isClientManager">
          <el-button
            v-if="!job.confirmed_at && job.status === 'open'"
            type="primary"
            class="head-core-btn"
            @click="doConfirm"
          >
            确认需求
          </el-button>
          <el-button
            v-else-if="job.confirmed_at && job.status === 'open'"
            type="primary"
            class="head-core-btn"
            @click="openInvite"
          >
            <el-icon class="btn-icon"><Share /></el-icon>邀请猎头
          </el-button>
        </template>

        <template v-else-if="userStore.isHeadhunter">
          <el-button
            v-if="pendingInviteAssignment"
            type="primary"
            class="head-core-btn"
            @click="actions.accept(pendingInviteAssignment)"
          >
            接受邀请
          </el-button>
          <el-button
            v-else-if="canCreateRecommendation"
            type="primary"
            class="head-core-btn"
            @click="openCreateRec"
          >
            <el-icon class="btn-icon"><Plus /></el-icon>推荐候选人
          </el-button>
        </template>

        <el-dropdown v-if="moreMenuItems.length" trigger="click" @command="handleMoreCommand">
          <el-button plain>更多 ▾</el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item
                v-for="item in moreMenuItems"
                :key="item.command"
                :command="item.command"
                :divided="item.divided"
                :class="{ 'is-danger-item': item.danger }"
              >
                {{ item.label }}
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </div>

    <div v-loading="loading" class="job-detail-body">
      <el-alert v-if="loadError" :title="loadError" type="error" :closable="false" show-icon />

      <template v-if="job">
        <nav class="workbench-tabs" role="tablist" aria-label="岗位工作台视图">
            <button
              v-for="tab in workbenchTabs"
              :key="tab.value"
              type="button"
              role="tab"
              class="workbench-tab"
              :class="{ 'is-active': activeTab === tab.value }"
              :aria-selected="activeTab === tab.value"
              @click="switchTab(tab.value)"
            >
              <span>{{ tab.label }}</span>
              <span v-if="tab.count != null" class="workbench-tab__count">{{ tab.count }}</span>
              <span v-if="tab.ai" class="workbench-tab__ai">AI</span>
            </button>
          </nav>

          <!-- Tab 1: 招聘看板（看板 / 列表） -->
          <el-card v-if="activeTab === 'recommendations'" shadow="never" class="board-card">
            <div class="tab-toolbar board-toolbar">
              <div v-if="boardMode === 'list'" class="funnel-tabs">
                <button
                  v-for="filter in recFilterTabs"
                  :key="filter.value"
                  type="button"
                  class="funnel-tabs__item"
                  :class="{ 'is-active': recFilter === filter.value }"
                  @click="recFilter = filter.value"
                >
                  {{ filter.label }}
                  <span v-if="filter.count > 0" class="funnel-tabs__count">{{ filter.count }}</span>
                </button>
              </div>
              <div v-else class="board-toolbar__hint">
                <span class="board-toolbar__title">招聘进展</span>
                <span class="board-toolbar__sub">共 {{ recommendations.length }} 条推荐记录</span>
              </div>

              <div class="board-tools">
                <button
                  v-if="userStore.isHeadhunter && rejectedRecommendations.length"
                  type="button"
                  class="rejected-pill"
                  @click="viewRejectedInList"
                >
                  不合适 ({{ rejectedRecommendations.length }})
                </button>
                <div class="view-switch" role="group" aria-label="视图切换">
                  <button
                    type="button"
                    class="view-switch__item"
                    :class="{ 'is-active': boardMode === 'kanban' }"
                    @click="boardMode = 'kanban'"
                  >
                    看板
                  </button>
                  <button
                    type="button"
                    class="view-switch__item"
                    :class="{ 'is-active': boardMode === 'list' }"
                    @click="boardMode = 'list'"
                  >
                    列表
                  </button>
                </div>
              </div>
            </div>

            <!-- F 风格 4 列横向招聘看板 -->
            <div
              v-if="boardMode === 'kanban'"
              v-loading="recLoading || (userStore.isHeadhunter && appsLoading)"
              class="kanban-wrap"
            >
              <!-- 猎头端 4 列 -->
              <div v-if="userStore.isHeadhunter" class="kanban-grid">
                <section class="kanban-column">
                  <header class="kanban-column__head">
                    <span class="kanban-dot kanban-dot--blue"></span>
                    <h4 class="kanban-column__title">新投递</h4>
                    <span class="kanban-column__count">{{ pendingApplications.length }}</span>
                  </header>
                  <div class="kanban-column__body">
                    <article
                      v-for="row in pendingApplications"
                      :key="`app-${row.id}`"
                      class="kanban-card"
                    >
                      <div class="kanban-card__head">
                        <span class="avatar-chip avatar-chip--blue">{{ initial(appCandidateName(row)) }}</span>
                        <div class="kanban-card__text">
                          <span class="kanban-card__name">{{ appCandidateName(row) }}</span>
                          <span class="kanban-card__sub">{{ row.resume_name || '暂无简历附件' }}</span>
                        </div>
                      </div>
                      <div class="kanban-card__actions">
                        <el-button link type="primary" @click="openQuickAppResume(row)">看简历</el-button>
                        <el-button
                          link
                          type="success"
                          :disabled="!canAppRecommend(row)"
                          @click="recommendFromApp(row)"
                        >
                          推荐 →
                        </el-button>
                      </div>
                    </article>
                    <p v-if="!pendingApplications.length" class="kanban-empty">暂无候选人</p>
                  </div>
                </section>

                <section class="kanban-column">
                  <header class="kanban-column__head">
                    <span class="kanban-dot kanban-dot--indigo"></span>
                    <h4 class="kanban-column__title">已推荐</h4>
                    <span class="kanban-column__count">{{ headhunterRecommendedRecs.length }}</span>
                  </header>
                  <div class="kanban-column__body">
                    <article
                      v-for="row in headhunterRecommendedRecs"
                      :key="`rec-${row.id}`"
                      class="kanban-card"
                      :class="{ 'is-clickable': !isDraftRec(row) }"
                      @click="onRecCardClick(row)"
                    >
                      <div class="kanban-card__head">
                        <span class="avatar-chip avatar-chip--violet">{{ initial(recCandidateName(row)) }}</span>
                        <div class="kanban-card__text">
                          <span class="kanban-card__name">{{ recCandidateName(row) }}</span>
                          <span v-if="recCandidatePosition(row)" class="kanban-card__sub">{{ recCandidatePosition(row) }}</span>
                        </div>
                        <span v-if="isDraftRec(row)" class="board-tag board-tag--draft">待发送</span>
                      </div>
                      <div v-if="row.historical_pending_verification" class="kanban-card__note">
                        <span class="status-pill status-pill--warning">待补信息</span>
                      </div>
                      <div v-if="isDraftRec(row)" class="kanban-card__actions" @click.stop>
                        <el-button link type="primary" @click="openRecDetail(row)">继续发送</el-button>
                        <el-button
                          v-if="row.can_edit"
                          link
                          type="danger"
                          :loading="deletingRecId === row.id"
                          @click="handleDeleteDraft(row)"
                        >
                          删除
                        </el-button>
                      </div>
                    </article>
                    <p v-if="!headhunterRecommendedRecs.length" class="kanban-empty">暂无候选人</p>
                  </div>
                </section>

                <section
                  v-for="col in headhunterTailColumns"
                  :key="col.key"
                  class="kanban-column"
                >
                  <header class="kanban-column__head">
                    <span class="kanban-dot" :class="`kanban-dot--${col.tone}`"></span>
                    <h4 class="kanban-column__title">{{ col.title }}</h4>
                    <span class="kanban-column__count">{{ col.items.length }}</span>
                  </header>
                  <div class="kanban-column__body">
                    <article
                      v-for="row in col.items"
                      :key="`${col.key}-${row.id}`"
                      class="kanban-card is-clickable"
                      @click="openRecDetail(row)"
                    >
                      <div class="kanban-card__head">
                        <span class="avatar-chip" :class="col.avatarClass">{{ initial(recCandidateName(row)) }}</span>
                        <div class="kanban-card__text">
                          <span class="kanban-card__name">{{ recCandidateName(row) }}</span>
                          <span v-if="recCandidatePosition(row)" class="kanban-card__sub">{{ recCandidatePosition(row) }}</span>
                        </div>
                        <span class="status-pill" :class="recStatusPill(row.status)">{{ recStatusText(row.status) }}</span>
                      </div>
                      <div v-if="row.historical_pending_verification" class="kanban-card__note">
                        <span class="status-pill status-pill--warning">待补信息</span>
                      </div>
                    </article>
                    <p v-if="!col.items.length" class="kanban-empty">暂无候选人</p>
                  </div>
                </section>
              </div>

              <!-- 企业端 / 管理员 4 列 -->
              <div v-else class="kanban-grid">
                <section
                  v-for="col in enterpriseKanbanColumns"
                  :key="col.key"
                  class="kanban-column"
                >
                  <header class="kanban-column__head">
                    <span class="kanban-dot" :class="`kanban-dot--${col.tone}`"></span>
                    <h4 class="kanban-column__title">{{ col.title }}</h4>
                    <span class="kanban-column__count">{{ col.items.length }}</span>
                  </header>
                  <div class="kanban-column__body">
                    <article
                      v-for="row in col.items"
                      :key="`${col.key}-${row.id}`"
                      class="kanban-card is-clickable"
                      @click="openRecDetail(row)"
                    >
                      <div class="kanban-card__head">
                        <span class="avatar-chip" :class="col.avatarClass">{{ initial(recCandidateName(row)) }}</span>
                        <div class="kanban-card__text">
                          <span class="kanban-card__name">{{ recCandidateName(row) }}</span>
                          <span v-if="recCandidatePosition(row)" class="kanban-card__sub">{{ recCandidatePosition(row) }}</span>
                        </div>
                        <span class="status-pill" :class="recStatusPill(row.status)">{{ recStatusText(row.status) }}</span>
                      </div>
                      <div v-if="row.historical_pending_verification" class="kanban-card__note">
                        <span class="status-pill status-pill--warning">待补信息</span>
                      </div>
                    </article>
                    <p v-if="!col.items.length" class="kanban-empty">暂无候选人</p>
                  </div>
                </section>
              </div>
            </div>

            <!-- 列表模式：保留原有筛选胶囊与 5 列均衡表格 -->
            <template v-else>
              <el-table
                v-loading="recLoading"
                :data="filteredRecommendations"
                class="rec-table"
                style="width: 100%"
                @row-click="openRecDetail"
              >
                <el-table-column label="候选人" min-width="220">
                  <template #default="{ row }">
                    <div class="entity">
                      <span class="avatar-chip avatar-chip--blue">{{ initial(recCandidateName(row)) }}</span>
                      <div class="entity-text">
                        <span class="entity-name">{{ recCandidateName(row) }}</span>
                        <span v-if="recCandidatePosition(row)" class="entity-sub">{{ recCandidatePosition(row) }}</span>
                      </div>
                    </div>
                  </template>
                </el-table-column>
                <el-table-column label="推荐方" min-width="120">
                  <template #default="{ row }">
                    <span class="col-muted">{{ row.recommended_by_name || '—' }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="状态" min-width="110">
                  <template #default="{ row }">
                    <span v-if="row.historical_pending_verification" class="status-pill status-pill--warning">待补信息</span>
                    <span v-else class="status-pill" :class="recStatusPill(row.status)">{{ recStatusText(row.status) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="更新时间" min-width="160">
                  <template #default="{ row }">
                    <span class="col-muted col-date">{{ fmt(row.recommended_at || row.updated_at || row.created_at) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="操作" min-width="140" align="right">
                  <template #default="{ row }">
                    <div class="action-cell action-cell--end" @click.stop>
                      <el-button link type="primary" @click="openRecDetail(row)">
                        {{ isDraftRec(row) ? '继续发送' : '查看' }}
                      </el-button>
                      <el-button
                        v-if="isDraftRec(row) && row.can_edit"
                        link
                        type="danger"
                        :loading="deletingRecId === row.id"
                        @click="handleDeleteDraft(row)"
                      >
                        删除
                      </el-button>
                    </div>
                  </template>
                </el-table-column>
              </el-table>

              <el-empty v-if="!recLoading && !filteredRecommendations.length" :description="recEmptyText" :image-size="72">
                <template v-if="userStore.isHeadhunter && recFilter === 'all'">
                  <el-button v-if="canCreateRecommendation" type="primary" @click="openCreateRec">推荐候选人</el-button>
                  <el-button v-if="canRecallCandidates" plain @click="switchTab('recall')">去 AI 找人</el-button>
                </template>
                <el-button v-else-if="recFilter !== 'all'" @click="recFilter = 'all'">查看全部</el-button>
              </el-empty>
            </template>
          </el-card>

          <!-- Tab: 收到投递（猎头 / 管理员） -->
          <el-card v-else-if="activeTab === 'applications'" shadow="never">
            <div class="tab-toolbar">
              <div class="funnel-tabs">
                <button
                  v-for="f in appFilterTabs"
                  :key="f.value"
                  type="button"
                  class="funnel-tabs__item"
                  :class="{ 'is-active': appFilter === f.value }"
                  @click="appFilter = f.value"
                >
                  {{ f.label }}
                  <span v-if="f.count > 0" class="funnel-tabs__count">{{ f.count }}</span>
                </button>
              </div>
            </div>

            <el-table v-loading="appsLoading" :data="filteredApplications" style="width: 100%">
              <el-table-column label="候选人" min-width="180">
                <template #default="{ row }">
                  <div class="entity">
                    <span class="avatar-chip avatar-chip--teal">{{ initial(appCandidateName(row)) }}</span>
                    <div class="entity-text">
                      <span class="entity-name">{{ appCandidateName(row) }}</span>
                      <span v-if="row.resume_name" class="entity-sub">{{ row.resume_name }}</span>
                    </div>
                  </div>
                </template>
              </el-table-column>
              <el-table-column label="状态" width="118">
                <template #default="{ row }">
                  <span class="status-pill" :class="appUnifiedStatus(row).pill">{{ appUnifiedStatus(row).text }}</span>
                </template>
              </el-table-column>
              <el-table-column label="投递时间" width="168">
                <template #default="{ row }">
                  <span class="col-muted col-date">{{ fmt(row.submitted_at) }}</span>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="210" align="right">
                <template #default="{ row }">
                  <div class="action-cell action-cell--end">
                    <el-button v-if="row.record_kind !== 'duplicate'" link type="primary" @click="openQuickAppResume(row)">
                      看简历
                    </el-button>
                    <el-button
                      v-if="canAppRecommend(row)"
                      link
                      type="success"
                      @click="recommendFromApp(row)"
                    >
                      推荐给企业
                    </el-button>
                    <el-button
                      v-if="canAppReject(row)"
                      link
                      type="danger"
                      @click="rejectFromApp(row)"
                    >
                      不合适
                    </el-button>
                  </div>
                </template>
              </el-table-column>
            </el-table>

            <el-empty v-if="!appsLoading && !filteredApplications.length" :description="appEmptyText" :image-size="72" />
          </el-card>

          <!-- Tab 2: AI 找人（仅管理员或具备有效承接权的猎头可见） -->
          <div v-else-if="activeTab === 'recall' && canRecallCandidates">
            <JobCandidateRecallPanel :job-id="job.id" :can-recall="canRecallCandidates" />
          </div>

          <!-- Tab 3: 岗位详情 -->
          <el-card v-else-if="activeTab === 'info'" shadow="never" class="jd-card">
            <div v-if="overviewPills.length" class="meta-pills">
              <span v-for="pill in overviewPills" :key="pill.label" class="meta-pill">
                <em>{{ pill.label }}</em>{{ pill.value }}
              </span>
            </div>
            <div class="jd-section">
              <h5 class="jd-label">岗位职责</h5>
              <p class="jd-text">{{ job.description || '（未填写）' }}</p>
            </div>
            <div class="jd-section">
              <h5 class="jd-label">岗位要求</h5>
              <p class="jd-text">{{ job.requirements || '（未填写）' }}</p>
            </div>
          </el-card>

          <!-- Tab 4: 合作猎头 / 合作记录 -->
          <el-card v-else-if="activeTab === 'partners'" shadow="never">
            <template #header>
              <div class="card-head">
                <h4 class="card-title">{{ userStore.isHeadhunter ? '合作记录' : '合作猎头' }}</h4>
                <span class="card-sub">
                  {{ assignments.length ? `共 ${assignments.length} 条记录` : '邀请猎头或机构后，合作进展会显示在这里' }}
                </span>
              </div>
            </template>
            <el-table :data="assignments" empty-text="暂无合作记录">
              <el-table-column label="承接猎头/机构" min-width="150">
                <template #default="{ row }">{{ row.provider_name || '—' }}</template>
              </el-table-column>
              <el-table-column label="负责人" min-width="110">
                <template #default="{ row }">{{ ownerLabel(row) }}</template>
              </el-table-column>
              <el-table-column label="状态" min-width="130">
                <template #default="{ row }">
                  <div class="asg-status">
                    <span class="status-pill" :class="asgStatusPill(row)" :title="asgStatusTitle(row)">
                      {{ asgStatusText(row) }}
                    </span>
                    <span v-if="showEndReason(row)" class="asg-end-reason" :title="row.end_reason">{{ row.end_reason }}</span>
                  </div>
                </template>
              </el-table-column>
              <el-table-column label="邀请批次" width="90">
                <template #default="{ row }">第 {{ row.round_no }} 次</template>
              </el-table-column>
              <el-table-column label="邀请时间" width="160">
                <template #default="{ row }">{{ fmt(row.invited_at) }}</template>
              </el-table-column>
              <el-table-column label="操作" min-width="170">
                <template #default="{ row }">
                  <div class="action-cell">
                    <template v-if="isClientManager && row.status === 'active'">
                      <el-button link type="success" @click="actions.complete(row)">确认完成</el-button>
                      <el-button link type="danger" @click="actions.cancel(row, true)">取消授权</el-button>
                    </template>
                    <template v-if="canOperateProvider(row) && row.status === 'invited'">
                      <el-button link type="success" @click="actions.accept(row)">接受</el-button>
                      <el-button link type="danger" @click="actions.decline(row)">拒绝</el-button>
                    </template>
                    <el-button v-if="canTerminate(row)" link type="danger" @click="actions.cancel(row, false)">终止</el-button>
                    <el-button v-if="canAssignOwner(row)" link type="warning" @click="openOwner(row)">分配负责人</el-button>
                    <span v-if="!hasRowAction(row)" class="col-muted">—</span>
                  </div>
                </template>
              </el-table-column>
            </el-table>
          </el-card>
        </template>
      </div>
    </template>

      <!-- 快捷简历预览抽屉（收到投递 Tab 使用） -->
      <QuickResumeDrawer
        v-model="quickAppVisible"
        :title="quickAppTitle"
        :subtitle="job?.title || ''"
        :resume-id="quickAppRow?.resume_id ?? null"
        :parsed-text="quickAppRow?.parsed_text ?? ''"
        :file-name="quickAppRow?.resume_name ?? ''"
        :on-download="quickAppRow ? () => downloadAppResume(quickAppRow) : null"
      />

      <!-- 编辑弹窗 -->
      <el-dialog v-model="editVisible" title="编辑招聘需求" width="min(640px, 94vw)">
        <el-form :model="editForm" label-width="110px">
          <el-form-item label="需求名称" required><el-input v-model="editForm.title" /></el-form-item>
          <el-form-item label="部门"><el-input v-model="editForm.department" /></el-form-item>
          <el-form-item label="工作地点"><el-input v-model="editForm.location" /></el-form-item>
          <el-form-item label="最低薪资(K)"><el-input-number v-model="editForm.salary_min" :min="0" /></el-form-item>
          <el-form-item label="最高薪资(K)"><el-input-number v-model="editForm.salary_max" :min="0" /></el-form-item>
          <el-form-item label="招聘人数"><el-input-number v-model="editForm.hiring_count" :min="1" /></el-form-item>
          <el-form-item label="优先级">
            <el-select v-model="editForm.priority" clearable>
              <el-option label="高" value="high" />
              <el-option label="中" value="normal" />
              <el-option label="低" value="low" />
            </el-select>
          </el-form-item>
          <el-form-item label="客户联系人"><el-input v-model="editForm.contact_person" /></el-form-item>
          <el-form-item label="联系方式"><el-input v-model="editForm.contact_info" /></el-form-item>
          <el-form-item label="岗位职责"><el-input type="textarea" v-model="editForm.description" :rows="3" /></el-form-item>
          <el-form-item label="岗位要求"><el-input type="textarea" v-model="editForm.requirements" :rows="3" /></el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="editVisible = false">取消</el-button>
          <el-button type="primary" :loading="editSaving" @click="saveEdit">保存</el-button>
        </template>
      </el-dialog>

      <!-- 猎头快速推荐候选人弹窗 -->
      <el-dialog v-model="createRecVisible" title="推荐候选人" width="min(520px, 94vw)">
        <el-form label-position="top" v-loading="candidatesLoading">
          <el-form-item label="目标岗位">
            <el-input :model-value="job?.title || ''" disabled />
          </el-form-item>
          <el-form-item label="选择候选人" required>
            <el-select
              v-model="selectedCandidateId"
              filterable
              placeholder="搜索并选择候选人"
              style="width: 100%"
            >
              <el-option
                v-for="c in candidateOptions"
                :key="c.id"
                :label="candidateOptionLabel(c)"
                :value="c.id"
              />
            </el-select>
          </el-form-item>
        </el-form>
        <p class="dialog-tip">创建后将进入推荐准备页，选择简历、推荐说明和授权信息即可发送给企业。</p>
        <template #footer>
          <el-button @click="createRecVisible = false">取消</el-button>
          <el-button type="primary" :loading="creatingRec" @click="submitCreateRec">下一步</el-button>
        </template>
      </el-dialog>

      <!-- 定向邀请弹窗 -->
      <el-dialog v-model="inviteVisible" title="邀请猎头或机构" width="min(560px, 94vw)">
        <div class="hint-panel invite-hint">仅受邀的猎头或机构可处理邀请，一条需求可以同时邀请多家猎头/机构。</div>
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
              >
                邀请
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-dialog>

      <!-- 分配负责人弹窗（机构主管） -->
      <el-dialog v-model="ownerVisible" title="分配合作负责人" width="min(480px, 94vw)">
        <div class="hint-panel invite-hint">
          将「{{ ownerTarget?.provider_name || '该合作方' }}」的负责人调整为本机构成员。
        </div>
        <el-form label-width="90px">
          <el-form-item label="新负责人" required>
            <el-select v-model="selectedOwner" filterable placeholder="选择本机构成员" style="width: 100%">
              <el-option
                v-for="m in memberOptions"
                :key="m.user_id"
                :label="`${m.real_name || '未命名成员'}（${m.role === 'manager' ? '主管' : '顾问'}）`"
                :value="m.user_id"
              />
            </el-select>
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="ownerVisible = false">取消</el-button>
          <el-button type="primary" :loading="ownerSaving" @click="submitOwner">确定</el-button>
        </template>
      </el-dialog>

      <!-- 投递弹窗（求职者） -->
      <el-dialog v-model="applyVisible" title="投递岗位" width="min(520px, 94vw)">
        <el-empty v-if="!(job?.receivers || []).length" description="暂无可投递的猎头" :image-size="60" />
        <el-form v-else label-position="top">
          <el-form-item label="选择负责猎头" required>
            <el-select v-model="applyAssignmentId" style="width: 100%" placeholder="请选择接收本次投递的猎头">
              <el-option
                v-for="receiver in job?.receivers || []"
                :key="receiver.assignment_id"
                :value="receiver.assignment_id"
                :label="receiver.provider_kind === 'agency' ? `${receiver.headhunter_name} · ${receiver.provider_name}` : receiver.headhunter_name"
              />
            </el-select>
          </el-form-item>
        </el-form>
        <div class="hint-panel apply-hint">投递将由所选猎头筛选，企业仅能看到猎头推荐后的简历。</div>
        <template v-if="resumes.length">
          <el-radio-group v-model="applyResumeId" class="apply-resume-group">
            <el-radio v-for="row in resumes" :key="row.id" :value="row.id" border class="resume-option">
              {{ row.original_name || '未命名简历' }}{{ row.is_primary ? '（主简历）' : '' }}
            </el-radio>
          </el-radio-group>
        </template>
        <el-alert v-else type="warning" :closable="false" show-icon title="还没有上传简历，上传后才能投递">
          <template #default>
            <el-button link type="primary" @click="goUploadResume">去上传简历</el-button>
          </template>
        </el-alert>
        <template #footer>
          <el-button @click="applyVisible = false">取消</el-button>
          <el-button
            type="primary"
            :loading="applying"
            :disabled="!applyResumeId || !applyAssignmentId || !(job?.receivers || []).length"
            @click="apply"
          >
            确认投递
          </el-button>
        </template>
      </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useUserStore } from '@/stores/user'
import { getJob, updateJob, confirmJob, changeJobStatus, inviteProvider } from '@/api/job'
import {
  listMyResumes,
  createApplication,
  listApplications,
  reviewApplication,
  createRecommendationFromApplication,
  downloadApplicationResume,
} from '@/api/jobseeker'
import { listServiceProviders, listAssignments, transferOwner } from '@/api/assignment'
import { getAgencyContext, listMembers } from '@/api/agency'
import { listCandidates } from '@/api/candidate'
import {
  listRecommendations,
  createRecommendation,
  deleteRecommendation,
} from '@/api/recommendation'
import { useAssignmentActions } from '@/composables/assignmentActions'
import JobCandidateRecallPanel from './JobCandidateRecallPanel.vue'
import QuickResumeDrawer from '@/components/QuickResumeDrawer.vue'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const isClientManager = computed(() => userStore.isClientManager)

// 猎头机构上下文
const agencyCtx = ref({ agency: null, membership: null, invitations: [] })
const contextLoaded = ref(false)
const isIndependent = computed(
  () => contextLoaded.value && userStore.isHeadhunter && agencyCtx.value.membership == null,
)
const isAgencyManager = computed(
  () =>
    userStore.isHeadhunter &&
    agencyCtx.value.agency?.status === 'active' &&
    agencyCtx.value.membership?.role === 'manager',
)

const loading = ref(false)
const job = ref(null)
const assignments = ref([])
const recommendations = ref([])
const recLoading = ref(false)
const recFilter = ref('all')
const boardMode = ref('kanban')
const deletingRecId = ref(null)
const jobApplications = ref([])
const appsLoading = ref(false)
const appFilter = ref('all')
const quickAppVisible = ref(false)
const quickAppRow = ref(null)
const loadError = ref('')
let loadSequence = 0

// 求职者 C 端职位头信息
const seekerSalaryText = computed(() => salaryText(job.value) || '薪资面议')
const seekerTags = computed(() => {
  const j = job.value
  if (!j) return []
  return [
    j.client_company_name,
    j.location,
    j.department,
    j.hiring_count != null ? `招 ${j.hiring_count} 人` : '',
  ].filter(Boolean)
})

// 求职者投递弹窗状态
const applyVisible = ref(false)
const applying = ref(false)
const applyResumeId = ref(null)
const applyAssignmentId = ref(null)
const resumes = ref([])

// 有效承接记录（用于猎头创建推荐与 AI 召回）
const activeAuthorizedAssignment = computed(() =>
  assignments.value.find((a) => a.status === 'active' && a.has_current_authorization) || null,
)
const pendingInviteAssignment = computed(() =>
  assignments.value.find((a) => a.status === 'invited' && canOperateProvider(a)) || null,
)
const canRecallCandidates = computed(() =>
  userStore.role === 'admin' ||
  (userStore.role === 'headhunter' &&
    job.value?.status !== 'closed' &&
    assignments.value.some((a) => a.has_current_authorization)),
)
const canCreateRecommendation = computed(() =>
  userStore.isHeadhunter &&
  job.value?.status === 'open' &&
  !!job.value?.confirmed_at &&
  !!activeAuthorizedAssignment.value,
)

// ===== 顶层工作台 Tab =====
const VALID_TABS = ['recommendations', 'applications', 'recall', 'info', 'partners']
const activeTab = ref(VALID_TABS.includes(route.query.tab) ? route.query.tab : 'recommendations')

const workbenchTabs = computed(() => {
  const tabs = [
    { value: 'recommendations', label: '招聘看板', count: recommendations.value.length },
  ]
  if (userStore.isHeadhunter || userStore.isAdmin) {
    tabs.push({ value: 'applications', label: '收到投递', count: jobApplications.value.length })
  }
  if (canRecallCandidates.value) {
    tabs.push({ value: 'recall', label: 'AI 找人', ai: true })
  }
  tabs.push({ value: 'info', label: '岗位详情' })
  tabs.push({
    value: 'partners',
    label: userStore.isHeadhunter ? '合作记录' : '合作猎头',
    count: assignments.value.length,
  })
  return tabs
})

watch(workbenchTabs, (tabs) => {
  if (!tabs.some((t) => t.value === activeTab.value)) {
    activeTab.value = 'recommendations'
  }
})

watch(
  () => route.query.tab,
  (tab) => {
    if (tab && VALID_TABS.includes(tab) && tab !== activeTab.value) {
      activeTab.value = tab
    }
  },
)

function switchTab(value) {
  if (activeTab.value === value) return
  activeTab.value = value
  const nextQuery = { ...route.query }
  if (value === 'recommendations') delete nextQuery.tab
  else nextQuery.tab = value
  router.replace({ path: route.path, query: nextQuery })
}

// ===== 顶部精简信息与「更多 ▾」菜单 =====
const jobHeadSub = computed(() => {
  const j = job.value
  if (!j) return ''
  const parts = []
  if (j.client_company_name) parts.push(j.client_company_name)
  if (j.location) parts.push(j.location)
  if (j.department) parts.push(j.department)
  if (j.hiring_count != null && j.hiring_count !== '') parts.push(`招 ${j.hiring_count} 人`)
  return parts.join(' · ')
})

function canEdit(j) {
  if (!j || j.status === 'closed') return false
  if (userStore.isAdmin) return true
  if (userStore.role === 'recruiter') {
    if (j.client_company_id !== userStore.user?.company_id) return false
    return j.ever_confirmed_at == null || userStore.isClientManager
  }
  return userStore.role === 'headhunter' && j.ever_confirmed_at == null && j.created_by === userStore.user?.id
}

const moreMenuItems = computed(() => {
  const j = job.value
  if (!j) return []
  const items = []
  if (canEdit(j)) items.push({ command: 'edit', label: '编辑岗位' })
  if (isClientManager.value) {
    if (j.status === 'open') items.push({ command: 'suspend', label: '暂停招聘' })
    else if (j.status === 'suspended') items.push({ command: 'open', label: '恢复招聘' })
    if (j.status !== 'closed') {
      items.push({ command: 'closed', label: '关闭岗位', danger: true, divided: items.length > 0 })
    }
  }
  if (pendingInviteAssignment.value) {
    items.push({ command: 'decline-invite', label: '拒绝邀请', danger: true, divided: items.length > 0 })
  }
  return items
})

function handleMoreCommand(cmd) {
  if (cmd === 'edit') openEdit()
  else if (cmd === 'suspend') doStatus('suspended')
  else if (cmd === 'open') doStatus('open')
  else if (cmd === 'closed') doStatus('closed')
  else if (cmd === 'decline-invite') {
    if (pendingInviteAssignment.value) actions.decline(pendingInviteAssignment.value)
  }
}

// ===== 推荐候选人 Tab 辅助 =====
const DRAFT_STATUSES = new Set(['pending_contact', 'contacted', 'pending_recommend'])
function isDraftRec(row) {
  return DRAFT_STATUSES.has(row?.status)
}
function recCandidateName(row) {
  return row?.candidate_name || row?.delivery_snapshot?.candidate?.name || '未命名候选人'
}
function recCandidatePosition(row) {
  return row?.candidate_position || row?.delivery_snapshot?.candidate?.current_position || ''
}
function recStatusText(s) {
  return {
    pending_contact: '待发送',
    contacted: '待发送',
    pending_recommend: '待发送',
    recommended: '已推荐',
    accepted: '已推荐',
    interviewing: '面试中',
    passed: '已通过',
    rejected: '不合适',
  }[s] || '已推荐'
}
function recStatusPill(s) {
  return {
    pending_contact: 'status-pill--warning',
    contacted: 'status-pill--warning',
    pending_recommend: 'status-pill--warning',
    recommended: 'status-pill--info',
    accepted: 'status-pill--info',
    interviewing: 'status-pill--indigo',
    passed: 'status-pill--success',
    rejected: 'status-pill--neutral',
  }[s] || 'status-pill--neutral'
}
function matchesRecFilter(row, filter) {
  if (filter === 'all') return true
  if (filter === 'draft') return isDraftRec(row)
  if (filter === 'recommended') return row.status === 'recommended' || row.status === 'accepted'
  return row.status === filter
}
const recFilterTabs = computed(() => {
  const list = recommendations.value
  const count = (f) => list.filter((r) => matchesRecFilter(r, f)).length
  const tabs = [{ value: 'all', label: '全部', count: list.length }]
  if (userStore.isHeadhunter || userStore.isAdmin) {
    tabs.push({ value: 'draft', label: '待发送', count: count('draft') })
  }
  tabs.push(
    { value: 'recommended', label: '已推荐', count: count('recommended') },
    { value: 'interviewing', label: '面试中', count: count('interviewing') },
    { value: 'passed', label: '已通过', count: count('passed') },
    { value: 'rejected', label: '不合适', count: count('rejected') },
  )
  return tabs
})
const filteredRecommendations = computed(() =>
  recommendations.value.filter((r) => matchesRecFilter(r, recFilter.value)),
)
const recEmptyText = computed(() => {
  if (recFilter.value !== 'all') return '当前筛选条件下没有推荐记录'
  return userStore.isHeadhunter ? '本岗位还没有推荐记录' : '暂未收到猎头推荐的候选人'
})

// ===== 招聘看板（4 列横向看板 / 列表切换）=====
function isRecommendedStatus(status) {
  return status === 'recommended' || status === 'accepted'
}
const pendingApplications = computed(() =>
  jobApplications.value.filter((row) => appBucket(row) === 'pending'),
)
const headhunterRecommendedRecs = computed(() =>
  recommendations.value.filter((r) => isDraftRec(r) || isRecommendedStatus(r?.status)),
)
const enterpriseRecommendedRecs = computed(() =>
  recommendations.value.filter((r) => isRecommendedStatus(r?.status)),
)
const interviewingRecommendations = computed(() =>
  recommendations.value.filter((r) => r?.status === 'interviewing'),
)
const passedRecommendations = computed(() =>
  recommendations.value.filter((r) => r?.status === 'passed'),
)
const rejectedRecommendations = computed(() =>
  recommendations.value.filter((r) => r?.status === 'rejected'),
)
const headhunterTailColumns = computed(() => [
  {
    key: 'interviewing',
    title: '面试中',
    tone: 'amber',
    avatarClass: 'avatar-chip--amber',
    items: interviewingRecommendations.value,
  },
  {
    key: 'passed',
    title: '已通过',
    tone: 'green',
    avatarClass: 'avatar-chip--teal',
    items: passedRecommendations.value,
  },
])
const enterpriseKanbanColumns = computed(() => [
  {
    key: 'recommended',
    title: '已推荐',
    tone: 'indigo',
    avatarClass: 'avatar-chip--violet',
    items: enterpriseRecommendedRecs.value,
  },
  {
    key: 'interviewing',
    title: '面试中',
    tone: 'amber',
    avatarClass: 'avatar-chip--amber',
    items: interviewingRecommendations.value,
  },
  {
    key: 'passed',
    title: '已通过',
    tone: 'green',
    avatarClass: 'avatar-chip--teal',
    items: passedRecommendations.value,
  },
  {
    key: 'rejected',
    title: '不合适',
    tone: 'gray',
    avatarClass: 'avatar-chip--cyan',
    items: rejectedRecommendations.value,
  },
])

function viewRejectedInList() {
  boardMode.value = 'list'
  recFilter.value = 'rejected'
}
function onRecCardClick(row) {
  if (!row || isDraftRec(row)) return
  openRecDetail(row)
}

function openRecDetail(row) {
  if (!row?.id) return
  router.push({ name: 'RecommendationDetail', params: { id: row.id } })
}

async function handleDeleteDraft(row) {
  if (!row?.id || deletingRecId.value != null) return
  const name = recCandidateName(row)
  try {
    await ElMessageBox.confirm(`确认删除「${name}」的推荐草稿吗？删除后无法恢复。`, '删除草稿', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  deletingRecId.value = row.id
  try {
    await deleteRecommendation(row.id)
    ElMessage.success('草稿已删除')
    await loadRecommendationsForJob(job.value.id, loadSequence)
  } catch (e) {
    ElMessage.error(e?.message || e || '删除失败')
  } finally {
    deletingRecId.value = null
  }
}

// ===== 猎头快捷推荐弹窗 =====
const createRecVisible = ref(false)
const candidatesLoading = ref(false)
const creatingRec = ref(false)
const candidateOptions = ref([])
const selectedCandidateId = ref(null)

function candidateOptionLabel(c) {
  const parts = [c.name || '未命名候选人']
  if (c.current_position) parts.push(c.current_position)
  if (c.current_company) parts.push(c.current_company)
  return parts.join(' · ')
}

async function openCreateRec() {
  if (!activeAuthorizedAssignment.value) {
    ElMessage.warning('当前岗位暂无有效合作授权，暂时无法发起推荐')
    return
  }
  selectedCandidateId.value = null
  createRecVisible.value = true
  candidatesLoading.value = true
  try {
    const data = await listCandidates({ page: 1, size: 100 })
    candidateOptions.value = Array.isArray(data?.items) ? data.items : []
  } catch (e) {
    candidateOptions.value = []
    ElMessage.error(e?.message || e)
  } finally {
    candidatesLoading.value = false
  }
}

async function submitCreateRec() {
  if (!selectedCandidateId.value) {
    ElMessage.warning('请选择候选人')
    return
  }
  const asg = activeAuthorizedAssignment.value
  if (!asg) {
    ElMessage.warning('当前岗位暂无有效合作授权')
    return
  }
  creatingRec.value = true
  try {
    const created = await createRecommendation({
      assignment_id: asg.id,
      candidate_id: selectedCandidateId.value,
    })
    createRecVisible.value = false
    if (created?.id) {
      ElMessage.success('已创建推荐草稿')
      router.push({ name: 'RecommendationDetail', params: { id: created.id } })
    } else {
      await loadRecommendationsForJob(job.value.id, loadSequence)
    }
  } catch (e) {
    ElMessage.error(e?.message || e)
  } finally {
    creatingRec.value = false
  }
}

// ===== 通用状态文案 =====
function initial(text) {
  const t = String(text || '').trim()
  return t ? t.slice(0, 1) : '·'
}
function statusText(s) {
  return { open: '寻访中', suspended: '暂停', closed: '已关闭' }[s] || s
}
function statusPill(s) {
  return { open: 'status-pill--success', suspended: 'status-pill--warning', closed: 'status-pill--neutral' }[s] || 'status-pill--neutral'
}
function confirmText(j) {
  if (j.confirmed_at) return '已确认'
  return j.ever_confirmed_at ? '待重新确认' : '待企业确认'
}
function confirmTitle(j) {
  if (j.confirmed_at) return '客户企业已确认当前招聘条件'
  return j.ever_confirmed_at
    ? '招聘条件已变更，需客户企业重新确认'
    : '等待客户企业确认招聘条件'
}
function confirmPill(j) {
  if (j.confirmed_at) return 'status-pill--success'
  return j.ever_confirmed_at ? 'status-pill--warning' : 'status-pill--neutral'
}
function sourceText(s) {
  return { client_published: '企业发布', headhunter_created: '猎头代建' }[s] || s
}
function ownerLabel(row) {
  if (row.owner_name) return row.owner_name
  return row.owner_user_id == null ? '未分配' : '—'
}
function priorityText(p) {
  return { high: '高', normal: '中', low: '低' }[p] || (p || '-')
}
function salaryText(j) {
  if (!j) return ''
  const min = j.salary_min
  const max = j.salary_max
  if (min == null && max == null) return ''
  if (min != null && max != null) return `${min}-${max}K`
  if (min != null) return `${min}K 起`
  return `${max}K 以内`
}
const overviewPills = computed(() => {
  const j = job.value
  if (!j) return []
  const pills = []
  const push = (label, value) => {
    if (value == null) return
    const text = String(value).trim()
    if (!text || text === '-') return
    pills.push({ label, value: text })
  }
  push('客户企业', j.client_company_name)
  if (j.source) push('来源', sourceText(j.source))
  push('部门', j.department)
  push('地点', j.location)
  push('薪资', salaryText(j))
  if (j.hiring_count != null) push('招聘人数', `${j.hiring_count} 人`)
  if (j.priority) push('优先级', priorityText(j.priority))
  push('联系人', j.contact_person)
  push('联系方式', j.contact_info)
  return pills
})
function asgStatusText(row) {
  if (row.status === 'active') return row.has_current_authorization ? '合作中' : '授权已失效'
  return { invited: '待接受', active: '合作中', declined: '已拒绝', cancelled: '已取消', completed: '已完成' }[row.status] || row.status
}
function asgStatusPill(row) {
  if (row.status === 'active' && !row.has_current_authorization) return 'status-pill--warning'
  return {
    invited: 'status-pill--warning',
    active: 'status-pill--success',
    declined: 'status-pill--neutral',
    cancelled: 'status-pill--danger',
    completed: 'status-pill--info',
  }[row.status] || 'status-pill--neutral'
}
function asgStatusTitle(row) {
  if (row.status === 'active' && !row.has_current_authorization) {
    return '当前授权已过期或被企业取消，请联系客户企业重新确认合作'
  }
  if (showEndReason(row)) return row.end_reason
  return ''
}
function showEndReason(row) {
  return ['declined', 'cancelled', 'completed'].includes(row.status) && !!row.end_reason
}
function canOperateProvider(row) {
  return (row.provider_kind === 'individual' && isIndependent.value) ||
    (row.provider_kind === 'agency' && isAgencyManager.value)
}
function canTerminate(row) {
  return row.status === 'active' && canOperateProvider(row)
}
function canAssignOwner(row) {
  return isAgencyManager.value && row.provider_kind === 'agency' && !!row.has_current_authorization
}
function hasRowAction(row) {
  if (isClientManager.value && row.status === 'active') return true
  if (canOperateProvider(row) && row.status === 'invited') return true
  if (canTerminate(row) || canAssignOwner(row)) return true
  return false
}
function fmt(t) {
  return t ? String(t).replace('T', ' ').slice(0, 16) : '—'
}

// ===== 数据加载 =====
async function load() {
  const sequence = ++loadSequence
  const id = route.params.id
  loading.value = true
  job.value = null
  assignments.value = []
  recommendations.value = []
  jobApplications.value = []
  loadError.value = ''
  try {
    const data = await getJob(id)
    if (sequence !== loadSequence) return
    job.value = data
    if (!userStore.isJobseeker) {
      const tasks = [
        loadAssignments(data.id, sequence),
        loadRecommendationsForJob(data.id, sequence),
      ]
      if (userStore.isHeadhunter || userStore.isAdmin) {
        tasks.push(loadApplicationsForJob(data.id, sequence))
      }
      await Promise.all(tasks)
    }
  } catch (e) {
    if (sequence !== loadSequence) return
    job.value = null
    assignments.value = []
    recommendations.value = []
    jobApplications.value = []
    editVisible.value = inviteVisible.value = ownerVisible.value = createRecVisible.value = false
    ownerTarget.value = null
    loadError.value = String(e)
    ElMessage.error(e)
  } finally {
    if (sequence === loadSequence) loading.value = false
  }
}

// ===== 收到投递 Tab（猎头 / 管理员）=====
async function loadApplicationsForJob(jobId, sequence) {
  appsLoading.value = true
  try {
    const all = await listApplications()
    if (sequence === loadSequence) {
      const items = Array.isArray(all) ? all : []
      jobApplications.value = items.filter((a) => a?.job_id === jobId)
    }
  } catch {
    if (sequence === loadSequence) jobApplications.value = []
  } finally {
    if (sequence === loadSequence) appsLoading.value = false
  }
}

function appCandidateName(row) {
  const name = String(row?.candidate_name || '').trim()
  if (!name || /^候选人\s*#\s*\d+$/.test(name)) {
    return row?.record_kind === 'duplicate' ? '已有人才库档案' : '未命名候选人'
  }
  return name
}
function appBucket(row) {
  if (row.record_kind === 'duplicate' || ['withdrawn', 'rejected'].includes(row.status) || row.review_status === 'not_recommended') return 'ended'
  if (['recommended', 'recommendation_draft'].includes(row.review_status)) return 'recommended'
  return 'pending'
}
function appUnifiedStatus(row) {
  if (row.record_kind === 'duplicate') return { text: '已入库', pill: 'status-pill--neutral' }
  if (row.status === 'withdrawn') return { text: '已撤回', pill: 'status-pill--neutral' }
  if (row.status === 'rejected' || row.review_status === 'not_recommended') return { text: '不合适', pill: 'status-pill--neutral' }
  if (['recommended', 'recommendation_draft'].includes(row.review_status)) return { text: '已推荐', pill: 'status-pill--info' }
  return { text: '待处理', pill: 'status-pill--warning' }
}
const appFilterTabs = computed(() => {
  const list = jobApplications.value
  const count = (b) => list.filter((r) => appBucket(r) === b).length
  return [
    { value: 'all', label: '全部', count: list.length },
    { value: 'pending', label: '待处理', count: count('pending') },
    { value: 'recommended', label: '已推荐', count: count('recommended') },
    { value: 'ended', label: '已结束', count: count('ended') },
  ]
})
const filteredApplications = computed(() => {
  if (appFilter.value === 'all') return jobApplications.value
  return jobApplications.value.filter((r) => appBucket(r) === appFilter.value)
})
const appEmptyText = computed(() =>
  appFilter.value === 'all' ? '暂未收到该岗位的求职者投递' : '当前筛选下没有投递记录',
)
const quickAppTitle = computed(() => (quickAppRow.value ? appCandidateName(quickAppRow.value) : '简历预览'))

function openQuickAppResume(row) {
  if (!row || row.record_kind === 'duplicate') return
  quickAppRow.value = row
  quickAppVisible.value = true
}
async function downloadAppResume(row) {
  try {
    await downloadApplicationResume(row.id, row.resume_name || undefined)
  } catch (e) {
    ElMessage.error(e?.message || '简历下载失败')
  }
}
function canAppRecommend(row) {
  return (
    userStore.isHeadhunter &&
    !!row &&
    row.record_kind !== 'duplicate' &&
    row.status !== 'withdrawn' &&
    !!row.can_recommend
  )
}
function canAppReject(row) {
  return (
    userStore.isHeadhunter &&
    !!row &&
    row.record_kind !== 'duplicate' &&
    row.status !== 'withdrawn' &&
    row.review_status === 'pending'
  )
}
async function recommendFromApp(row) {
  if (!canAppRecommend(row)) return
  const match = assignments.value.find(
    (a) => a.id === row.assignment_id && a.status === 'active' && a.has_current_authorization,
  ) || activeAuthorizedAssignment.value
  if (!match) {
    ElMessage.warning('当前岗位暂无有效合作授权，暂时无法发起推荐')
    return
  }
  try {
    const rec = await createRecommendationFromApplication(row.id, { assignment_id: match.id })
    ElMessage.success('已创建推荐草稿')
    if (rec?.id) {
      router.push({ name: 'RecommendationDetail', params: { id: rec.id } })
    } else {
      await Promise.all([
        loadApplicationsForJob(job.value.id, loadSequence),
        loadRecommendationsForJob(job.value.id, loadSequence),
      ])
    }
  } catch (e) {
    ElMessage.error(e?.message || '创建推荐失败')
  }
}
async function rejectFromApp(row) {
  if (!canAppReject(row)) return
  let reason = ''
  try {
    const res = await ElMessageBox.prompt(
      `请填写「${appCandidateName(row)}」不合适的原因：`,
      '标记为不合适',
      {
        confirmButtonText: '确认',
        cancelButtonText: '取消',
        inputPlaceholder: '例如：经验年限暂不匹配岗位要求',
        inputValidator: (v) => (String(v ?? '').trim() ? true : '请填写原因'),
      },
    )
    reason = String(res.value || '').trim()
  } catch {
    return
  }
  try {
    await reviewApplication(row.id, { decision: 'not_recommended', review_note: reason })
    ElMessage.success('已标记为不合适')
    await loadApplicationsForJob(job.value.id, loadSequence)
  } catch (e) {
    ElMessage.error(e?.message || '操作失败')
  }
}

async function loadAssignments(jobId, sequence) {
  try {
    const all = await listAssignments()
    if (sequence === loadSequence) assignments.value = all.filter((a) => a.job_id === jobId)
  } catch (e) {
    if (sequence === loadSequence) {
      assignments.value = []
      ElMessage.error(e)
    }
  }
}

async function loadRecommendationsForJob(jobId, sequence) {
  recLoading.value = true
  try {
    const size = 100
    const all = []
    for (let page = 1; page <= 10; page += 1) {
      const data = await listRecommendations({ page, size })
      const items = Array.isArray(data?.items) ? data.items : []
      all.push(...items)
      const totalCount = Number(data?.total ?? all.length)
      if (!items.length || all.length >= totalCount || items.length < size) break
    }
    if (sequence === loadSequence) {
      recommendations.value = all.filter((r) => (r?.job_id ?? r?.delivery_snapshot?.job?.id) === jobId)
    }
  } catch {
    if (sequence === loadSequence) recommendations.value = []
  } finally {
    if (sequence === loadSequence) recLoading.value = false
  }
}

// ===== 求职者投递 =====
async function openApply() {
  try {
    const data = await listMyResumes()
    resumes.value = data.items || []
    applyAssignmentId.value = job.value.receivers?.length === 1 ? job.value.receivers[0].assignment_id : null
    applyResumeId.value = resumes.value.find((row) => row.is_primary)?.id || resumes.value[0]?.id || null
    applyVisible.value = true
  } catch (e) { ElMessage.error(e.message || e) }
}
async function goUploadResume() {
  applyVisible.value = false
  router.push({ name: 'JobseekerResume' })
}
async function apply() {
  if (!applyResumeId.value || !applyAssignmentId.value || applying.value) return
  applying.value = true
  try {
    await createApplication({ job_id: job.value.id, resume_id: applyResumeId.value, assignment_id: applyAssignmentId.value })
    ElMessage.success('投递成功，可在“我的投递”查看进度')
    applyVisible.value = false
  } catch (e) { ElMessage.error(e.message || e) } finally { applying.value = false }
}

const actions = useAssignmentActions(load)

// ===== 分配负责人（机构主管）=====
const ownerVisible = ref(false)
const ownerSaving = ref(false)
const ownerTarget = ref(null)
const selectedOwner = ref(null)
const members = ref([])
const memberOptions = computed(() =>
  members.value.filter((m) => m.status === 'active' && m.enabled !== false),
)
async function openOwner(row) {
  if (!canAssignOwner(row)) return
  ownerTarget.value = row
  selectedOwner.value = row.owner_user_id ?? null
  members.value = []
  ownerVisible.value = true
  try {
    members.value = await listMembers(agencyCtx.value.agency.id)
  } catch (e) {
    ElMessage.error(e)
  }
}
async function submitOwner() {
  const row = ownerTarget.value
  if (!row) return
  if (!selectedOwner.value) {
    ElMessage.warning('请选择新负责人')
    return
  }
  ownerSaving.value = true
  try {
    await transferOwner(row.id, {
      expected_round: row.round_no,
      expected_owner_user_id: row.owner_user_id ?? null,
      owner_user_id: selectedOwner.value,
    })
    ElMessage.success('已分配负责人')
    ownerVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e)
    await load()
  } finally {
    ownerSaving.value = false
  }
}

async function doConfirm() {
  try {
    await confirmJob(job.value.id, job.value.version)
    ElMessage.success('已确认需求')
    await load()
  } catch (e) {
    ElMessage.error(e)
    await load()
  }
}

async function doStatus(target) {
  const needReason = target !== 'open'
  let reason = null
  if (needReason) {
    const label = target === 'suspended' ? '暂停' : '关闭'
    try {
      const r = await ElMessageBox.prompt(`请输入${label}原因`, '变更需求状态', {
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
    await changeJobStatus(job.value.id, { expected_version: job.value.version, status: target, reason })
    ElMessage.success('状态已更新')
    await load()
  } catch (e) {
    ElMessage.error(e)
    await load()
  }
}

// ===== 定向邀请 =====
const inviteVisible = ref(false)
const inviteLoading = ref(false)
const invitingKey = ref(null)
const inviteKeyword = ref('')
const providers = ref([])
const filteredProviders = computed(() => {
  const kw = inviteKeyword.value.trim().toLowerCase()
  if (!kw) return providers.value
  return providers.value.filter((p) => String(p.display_name || '').toLowerCase().includes(kw))
})
function providerKey(row) {
  return `${row.kind}:${row.target_id}`
}
async function openInvite() {
  inviteVisible.value = true
  inviteKeyword.value = ''
  inviteLoading.value = true
  try {
    providers.value = await listServiceProviders()
  } catch (e) {
    ElMessage.error(e)
  } finally {
    inviteLoading.value = false
  }
}
async function doInvite(row) {
  if (invitingKey.value != null) return
  invitingKey.value = providerKey(row)
  try {
    await inviteProvider(job.value.id, {
      provider_kind: row.kind,
      target_id: row.target_id,
      expected_version: job.value.version,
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

// ===== 编辑 =====
const editVisible = ref(false)
const editSaving = ref(false)
const editForm = reactive({
  title: '', department: '', location: '', salary_min: undefined, salary_max: undefined,
  hiring_count: undefined, priority: '', contact_person: '', contact_info: '',
  description: '', requirements: '',
})
function openEdit() {
  Object.assign(editForm, {
    title: job.value.title,
    department: job.value.department || '',
    location: job.value.location || '',
    salary_min: job.value.salary_min,
    salary_max: job.value.salary_max,
    hiring_count: job.value.hiring_count,
    priority: job.value.priority || '',
    contact_person: job.value.contact_person || '',
    contact_info: job.value.contact_info || '',
    description: job.value.description || '',
    requirements: job.value.requirements || '',
  })
  editVisible.value = true
}
async function saveEdit() {
  if (!editForm.title || !editForm.title.trim()) {
    ElMessage.warning('请填写需求名称')
    return
  }
  const prevVersion = job.value.version
  editSaving.value = true
  try {
    const data = {
      expected_version: job.value.version,
      title: editForm.title.trim(),
      department: editForm.department || null,
      description: editForm.description || null,
      requirements: editForm.requirements || null,
      salary_min: editForm.salary_min ?? null,
      salary_max: editForm.salary_max ?? null,
      location: editForm.location || null,
      contact_person: editForm.contact_person || null,
      contact_info: editForm.contact_info || null,
      hiring_count: editForm.hiring_count ?? null,
      priority: editForm.priority || null,
    }
    const updated = await updateJob(job.value.id, data)
    if ((updated.version ?? prevVersion) > prevVersion) {
      ElMessage.warning('招聘条件已更新，需客户企业重新确认，并重新邀请已承接的猎头/机构')
    } else {
      ElMessage.success('已更新')
    }
    editVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e)
    editVisible.value = false
    await load()
  } finally {
    editSaving.value = false
  }
}

onMounted(async () => {
  if (!userStore.isHeadhunter) return
  try {
    agencyCtx.value = await getAgencyContext()
    contextLoaded.value = true
  } catch (e) {
    ElMessage.error(e)
  }
})

watch(() => route.params.id, () => {
  editVisible.value = inviteVisible.value = ownerVisible.value = createRecVisible.value = false
  ownerTarget.value = null
  recFilter.value = 'all'
  boardMode.value = 'kanban'
  load()
}, { immediate: true })
</script>

<style scoped>
.btn-icon { margin-right: 6px; }
.page-head.job-detail-head {
  align-items: center;
  gap: 16px;
  padding: 16px 20px;
  background: #fff;
  border: 1px solid #e6e9f0;
  border-radius: 16px;
}
.job-detail-head__left { min-width: 0; flex: 1; }
.job-back-link { margin-bottom: 4px; padding: 0; }
.job-title-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 10px; }
.job-title-row h1 { margin: 0; font-size: 24px; line-height: 1.3; overflow-wrap: anywhere; }
.job-head-salary {
  color: #ea580c;
  font-size: 17px;
  font-weight: 700;
  line-height: 1.4;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.job-head-meta { margin-top: 5px; color: #64748b; font-size: 13px; }
.head-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; flex-shrink: 0; }
.head-actions :deep(.el-button + .el-button) { margin-left: 0; }
.head-actions :deep(.el-button) { border-radius: 999px; }
.head-core-btn {
  --el-button-bg-color: #4f46e5;
  --el-button-border-color: #4f46e5;
  --el-button-hover-bg-color: #6366f1;
  --el-button-hover-border-color: #6366f1;
  --el-button-active-bg-color: #4338ca;
  --el-button-active-border-color: #4338ca;
  padding: 0 18px;
  font-weight: 600;
}
.apply-btn { font-weight: 600; }
.apply-empty-note { color: #94a3b8; font-size: 12.5px; }

.status-pill--indigo {
  --dot-color: #4f46e5;
  background: #eef2ff;
  color: #4338ca;
  border-color: #e0e7ff;
}

.workbench-tabs {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  padding: 5px;
  margin-bottom: 16px;
  background: #f1f5f9;
  border-radius: 12px;
}
.workbench-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 16px;
  border: 0;
  border-radius: 9px;
  background: transparent;
  color: #475569;
  font-size: 13.5px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.16s ease;
}
.workbench-tab:hover { color: #0f172a; }
.workbench-tab.is-active {
  background: #fff;
  color: #0f172a;
  font-weight: 600;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.08);
}
.workbench-tab__count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 999px;
  background: #e2e8f0;
  color: #475569;
  font-size: 11.5px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.workbench-tab.is-active .workbench-tab__count {
  background: #eef2ff;
  color: var(--app-primary);
}
.workbench-tab__ai {
  padding: 1px 5px;
  border-radius: 4px;
  background: #eef2ff;
  color: #4f46e5;
  font-size: 10.5px;
  font-weight: 700;
}

.tab-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 14px;
}
.funnel-tabs__count {
  margin-left: 4px;
  font-size: 11.5px;
  opacity: 0.72;
  font-variant-numeric: tabular-nums;
}
.board-card :deep(.el-card__body) { padding: 16px 18px; }
.board-toolbar { margin-bottom: 14px; }
.board-toolbar__hint { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 8px; }
.board-toolbar__title { color: #0f172a; font-size: 14px; font-weight: 600; }
.board-toolbar__sub { color: #94a3b8; font-size: 12.5px; }
.board-tools { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-left: auto; }
.rejected-pill {
  display: inline-flex;
  align-items: center;
  padding: 4px 11px;
  border: 1px solid #e6e9f0;
  border-radius: 999px;
  background: #fff;
  color: #64748b;
  font-family: inherit;
  font-size: 12px;
  line-height: 1.5;
  white-space: nowrap;
  cursor: pointer;
  transition: all 0.16s ease;
}
.rejected-pill:hover { border-color: #cbd5e1; color: #0f172a; }
.view-switch {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 3px;
  background: #f1f5f9;
  border-radius: 999px;
}
.view-switch__item {
  padding: 5px 14px;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: #64748b;
  font-family: inherit;
  font-size: 12.5px;
  font-weight: 500;
  line-height: 1.4;
  cursor: pointer;
  transition: all 0.16s ease;
}
.view-switch__item:hover { color: #0f172a; }
.view-switch__item.is-active {
  background: #fff;
  color: #4338ca;
  font-weight: 600;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.08);
}
.kanban-wrap { min-height: 180px; }
.kanban-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  align-items: start;
}
.kanban-column {
  min-width: 0;
  padding: 10px;
  background: #eef1f6;
  border-radius: 14px;
}
.kanban-column__head {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 2px 2px 10px;
}
.kanban-dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; background: #94a3b8; }
.kanban-dot--blue { background: #2563eb; }
.kanban-dot--indigo { background: #4f46e5; }
.kanban-dot--amber { background: #d97706; }
.kanban-dot--green { background: #16a34a; }
.kanban-dot--gray { background: #94a3b8; }
.kanban-column__title { margin: 0; color: #0f172a; font-size: 13.5px; font-weight: 600; line-height: 1.4; }
.kanban-column__count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 22px;
  height: 20px;
  margin-left: auto;
  padding: 0 7px;
  border-radius: 999px;
  background: #fff;
  color: #64748b;
  font-size: 11.5px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.kanban-column__body { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.kanban-card {
  display: flex;
  flex-direction: column;
  gap: 9px;
  min-width: 0;
  padding: 11px 12px;
  background: #fff;
  border: 1px solid #e6e9f0;
  border-radius: 10px;
  transition: transform 0.16s ease, border-color 0.16s ease;
}
.kanban-card:hover { transform: translateY(-1px); border-color: #d3dae6; }
.kanban-card.is-clickable { cursor: pointer; }
.kanban-card__head { display: flex; align-items: flex-start; gap: 9px; min-width: 0; }
.kanban-card__head .avatar-chip { width: 30px; height: 30px; font-size: 12.5px; }
.kanban-card__text { display: flex; flex-direction: column; gap: 2px; flex: 1; min-width: 0; }
.kanban-card__name { color: #0f172a; font-size: 13.5px; font-weight: 600; line-height: 1.4; overflow-wrap: anywhere; }
.kanban-card__sub { color: #94a3b8; font-size: 12px; line-height: 1.4; overflow-wrap: anywhere; }
.kanban-card__head .status-pill { flex-shrink: 0; }
.kanban-card__note { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.kanban-card__actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 7px;
  border-top: 1px solid #f1f5f9;
}
.kanban-card__actions :deep(.el-button + .el-button) { margin-left: 0; }
.board-tag {
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
  padding: 1px 7px;
  border: 1px solid transparent;
  border-radius: 999px;
  font-size: 11px;
  line-height: 1.5;
  white-space: nowrap;
}
.board-tag--draft { background: #fffbeb; border-color: #fef3c7; color: #b45309; }
.kanban-empty {
  margin: 0;
  padding: 18px 8px;
  color: #a8b3c4;
  font-size: 12.5px;
  line-height: 1.6;
  text-align: center;
}
.rec-table :deep(.el-table__row) { cursor: pointer; }
.entity { display: flex; align-items: center; gap: 10px; min-width: 0; }
.entity-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.entity-name { font-weight: 600; color: #0f172a; font-size: 13.5px; line-height: 1.4; }
.entity-sub { font-size: 12px; color: #94a3b8; line-height: 1.3; }
.col-muted { color: #64748b; }
.col-date { font-size: 12.5px; font-variant-numeric: tabular-nums; white-space: nowrap; }
.action-cell--end { justify-content: flex-end; }

.card-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 12px; }
.card-sub { color: #94a3b8; font-size: 12px; }
.asg-status { display: flex; flex-direction: column; align-items: flex-start; gap: 4px; }
.asg-end-reason {
  max-width: 190px;
  color: #94a3b8;
  font-size: 12px;
  line-height: 1.4;
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}
.action-cell { display: flex; align-items: center; flex-wrap: nowrap; gap: 8px; }
.action-cell :deep(.el-button + .el-button) { margin-left: 0; }
.meta-pills { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 18px; }
.meta-pill { display: inline-flex; align-items: center; gap: 7px; padding: 4px 12px; border-radius: 999px; background: #f8fafc; border: 1px solid var(--app-border); color: #334155; font-size: 12.5px; line-height: 1.5; white-space: nowrap; }
.meta-pill em { font-style: normal; color: #94a3b8; font-size: 12px; }
.mb-inline { margin-bottom: 12px; }
.jd-card :deep(.el-card__body) { padding: 20px 24px; }
.jd-section + .jd-section { margin-top: 18px; padding-top: 18px; border-top: 1px dashed var(--app-border); }
.jd-label { display: flex; align-items: center; gap: 8px; margin: 0 0 8px; font-size: 13px; font-weight: 600; color: #0f172a; }
.jd-label::before { content: ''; width: 3px; height: 12px; border-radius: 2px; background: var(--app-primary); flex-shrink: 0; }
.jd-text { margin: 0; max-width: 76ch; font-size: 13.5px; line-height: 1.8; color: #334155; white-space: pre-wrap; overflow-wrap: anywhere; }
.dialog-tip { margin: 0; font-size: 12.5px; color: #64748b; line-height: 1.6; }
.invite-hint { margin-bottom: 14px; }
.apply-hint { margin-bottom: 14px; }
.apply-resume-group { display: flex; flex-direction: column; align-items: stretch; gap: 8px; }
.resume-option { margin: 0; height: auto; padding: 9px 14px; }
/* 求职者 C 端职位头卡 */
.js-back-row { margin-bottom: 10px; }
.js-hero-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 16px 24px;
  padding: 24px 28px;
  margin-bottom: 18px;
  background: #fff;
  border: 1px solid #eef2f7;
  border-radius: 16px;
  box-shadow: 0 4px 16px rgba(15, 23, 42, 0.05);
}
.js-hero-card__main { min-width: 0; flex: 1 1 360px; }
.js-hero-card__title-row { display: flex; flex-wrap: wrap; align-items: baseline; gap: 8px 16px; }
.js-hero-card__title { margin: 0; font-size: 24px; font-weight: 700; color: #0f172a; line-height: 1.3; }
.js-hero-card__salary { font-size: 22px; font-weight: 700; color: #f97316; font-variant-numeric: tabular-nums; }
.js-hero-card__tags { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
.js-tag {
  display: inline-flex;
  align-items: center;
  padding: 4px 12px;
  border-radius: 999px;
  background: #f1f5f9;
  color: #475569;
  font-size: 13px;
}
.js-hero-card__ops { flex-shrink: 0; }
.js-apply-btn {
  --el-button-bg-color: #4f46e5;
  --el-button-border-color: #4f46e5;
  --el-button-hover-bg-color: #6366f1;
  --el-button-hover-border-color: #6366f1;
  padding: 12px 28px;
  font-size: 15px;
  font-weight: 600;
  border-radius: 10px;
}

:deep(.is-danger-item) { color: #dc2626; }
@media (max-width: 1024px) {
  .kanban-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 800px) {
  .page-head.job-detail-head { align-items: flex-start; flex-direction: column; }
  .head-actions { width: 100%; }
  .workbench-tabs { width: 100%; overflow-x: auto; flex-wrap: nowrap; }
}
@media (max-width: 640px) {
  .kanban-grid { grid-template-columns: 1fr; }
  .board-tools { width: 100%; justify-content: space-between; }
  .view-switch__item { padding: 5px 12px; }
}
</style>
