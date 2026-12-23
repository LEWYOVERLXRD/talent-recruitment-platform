<template>
  <div class="dp-bar">
    <template v-if="nodes.length">
      <ol class="dp-bar__track" role="list" aria-label="推荐流程进度">
        <template v-for="(node, i) in nodes" :key="node.key">
          <li
            v-if="i > 0"
            class="dp-bar__link"
            :class="node.state === 'rejected' ? 'is-danger' : node.state === 'done' || node.state === 'current' ? 'is-done' : ''"
            aria-hidden="true"
          ></li>
          <li
            class="dp-bar__node"
            :class="`is-${node.state}`"
            role="listitem"
            :aria-current="node.state === 'current' ? 'step' : undefined"
            :aria-label="`${node.label}：${nodeStateText(node.state)}`"
          >
            <span class="dp-bar__dot" aria-hidden="true">
              <span v-if="node.state === 'done'" class="dp-bar__mark">✓</span>
              <span v-else-if="node.state === 'rejected'" class="dp-bar__mark">×</span>
            </span>
            <span class="dp-bar__label">{{ node.label }}</span>
          </li>
        </template>
      </ol>

      <div class="dp-bar__compact" role="status" aria-live="polite">
        <span class="dp-bar__compact-step">{{ compactStep }}</span>
        <span class="dp-bar__compact-label" :class="{ 'is-danger': compactDanger }">{{ compactLabel }}</span>
      </div>
    </template>
    <div v-else-if="status" class="dp-bar__unknown" role="status">状态待确认</div>
  </div>
</template>

<script setup>
// 极简 3 步直线进度条：已推荐 -> 面试中 -> 已通过 / 不合适
import { computed } from 'vue'

const props = defineProps({
  status: { type: String, default: '' },
  reachedStage: { type: String, default: '' },
  role: { type: String, default: 'headhunter' },
})

const STAGES = [
  { key: 'recommended', label: '已推荐' },
  { key: 'interviewing', label: '面试中' },
  { key: 'passed', label: '已通过' },
]

const normalizedStatus = computed(() => (props.status === 'accepted' ? 'recommended' : props.status))

const nodes = computed(() => {
  if (normalizedStatus.value === 'rejected') {
    const reachedIdx = props.reachedStage === 'interviewing' ? 1 : 0
    const reached = STAGES.slice(0, reachedIdx + 1).map((s) => ({ ...s, state: 'done' }))
    return [...reached, { key: 'rejected', label: '不合适', state: 'rejected' }]
  }
  const idx = STAGES.findIndex((s) => s.key === normalizedStatus.value)
  if (idx === -1) return []
  return STAGES.map((s, i) => ({
    ...s,
    state: i < idx ? 'done' : i === idx ? 'current' : 'pending',
  }))
})

function nodeStateText(state) {
  return { done: '已完成', current: '当前阶段', pending: '未开始', rejected: '未通过' }[state] || state
}

const compactNode = computed(() => {
  const list = nodes.value
  if (!list.length) return null
  return (
    list.find((n) => n.state === 'rejected')
    || list.find((n) => n.state === 'current')
    || list[list.length - 1]
  )
})

const compactLabel = computed(() => compactNode.value?.label || '')

const compactDanger = computed(() => compactNode.value?.state === 'rejected')

const compactStep = computed(() => {
  const active = compactNode.value
  if (!active) return ''
  if (active.state === 'rejected') {
    const reachedIdx = props.reachedStage === 'interviewing' ? 1 : 0
    return `${reachedIdx + 1}/${STAGES.length} 阶段不合适`
  }
  const idx = STAGES.findIndex((s) => s.key === active.key)
  return `第 ${idx + 1} / ${STAGES.length} 步`
})
</script>

<style scoped>
.dp-bar {
  width: 100%;
  padding-bottom: 4px;
}

.dp-bar__track {
  display: flex;
  align-items: flex-start;
  margin: 0;
  padding: 0;
  list-style: none;
}

.dp-bar__node {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 7px;
  flex: 1;
  min-width: 0;
  text-align: center;
}

.dp-bar__dot {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 2px solid #cbd5e1;
  background: #fff;
  flex-shrink: 0;
  transition: background-color 0.2s ease, border-color 0.2s ease, box-shadow 0.2s ease, transform 0.2s ease;
}

.dp-bar__mark {
  font-size: 12px;
  font-weight: 700;
  line-height: 1;
  color: #fff;
}

.dp-bar__node.is-done .dp-bar__dot {
  border-color: #2563eb;
  background: #2563eb;
}

.dp-bar__node.is-current .dp-bar__dot {
  border-color: #2563eb;
  background: #fff;
  box-shadow: 0 0 0 4px rgba(37, 99, 235, 0.16);
  transform: scale(1.14);
}

.dp-bar__node.is-rejected .dp-bar__dot {
  border-color: #dc2626;
  background: #dc2626;
}

.dp-bar__label {
  font-size: 12px;
  font-weight: 500;
  color: #64748b;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.dp-bar__node.is-done .dp-bar__label {
  color: #1d4ed8;
}

.dp-bar__node.is-current .dp-bar__label {
  color: #1d4ed8;
  font-weight: 600;
}

.dp-bar__node.is-rejected .dp-bar__label {
  color: #b91c1c;
  font-weight: 600;
}

.dp-bar__link {
  flex: 1;
  min-width: 16px;
  height: 2px;
  margin-top: 10px;
  border-radius: 2px;
  background: #e2e8f0;
  transition: background-color 0.2s ease;
}

.dp-bar__link.is-done {
  background: #2563eb;
}

.dp-bar__link.is-danger {
  background: #dc2626;
}

.dp-bar__compact {
  display: none;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 13px;
  line-height: 1.5;
}

.dp-bar__compact-step {
  color: #64748b;
  font-size: 12px;
}

.dp-bar__compact-label {
  color: #1d4ed8;
  font-weight: 600;
}

.dp-bar__compact-label.is-danger {
  color: #b91c1c;
}

.dp-bar__unknown {
  font-size: 12px;
  color: #64748b;
  line-height: 1.5;
}

@media (max-width: 640px) {
  .dp-bar__track {
    display: none;
  }

  .dp-bar__compact {
    display: flex;
  }
}
</style>
