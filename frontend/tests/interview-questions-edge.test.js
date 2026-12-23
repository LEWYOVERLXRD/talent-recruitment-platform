import assert from 'node:assert/strict'
import test from 'node:test'
import { createInterviewQuestionController } from '../src/views/recommendation/interviewQuestionState.js'

function deferred() {
  let resolve
  let reject
  const promise = new Promise((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

test('生成失败：写入错误并回调 onError，复位生成态后允许重试成功', async () => {
  const ctrl = createInterviewQuestionController()
  const notices = []
  ctrl.resetForRecommendation(301)

  let attempts = 0
  const failed = ctrl.generate(
    301,
    5,
    async () => {
      attempts++
      throw new Error('模型服务暂不可用')
    },
    {
      onSuccess: () => notices.push('success'),
      onError: (msg) => notices.push({ type: 'error', msg }),
    },
  )
  assert.equal(ctrl.state.questionGenerating, true)
  await failed
  assert.equal(ctrl.state.questionGenerating, false)
  assert.equal(ctrl.state.questionError, '模型服务暂不可用')
  assert.deepEqual(ctrl.state.questionSets, [])
  assert.deepEqual(notices, [{ type: 'error', msg: '模型服务暂不可用' }])

  // 重试成功后清空错误并去重合并到列表头部
  const created = { id: 9001, recommendation_id: 301 }
  await ctrl.generate(
    301,
    5,
    async () => {
      attempts++
      return created
    },
    { onSuccess: (msg) => notices.push({ type: 'success', msg }) },
  )
  assert.equal(attempts, 2)
  assert.equal(ctrl.state.questionError, '')
  assert.equal(ctrl.state.questionGenerating, false)
  assert.deepEqual(ctrl.state.questionSets, [created])
  assert.deepEqual(notices[1], { type: 'success', msg: '已生成面试题组' })
})

test('同一推荐并发 loadList：较早发出的慢响应不覆盖较新列表，加载态由最新请求收尾', async () => {
  const ctrl = createInterviewQuestionController()
  const slow = deferred()
  const fast = deferred()
  ctrl.resetForRecommendation(401)

  const first = ctrl.loadList(401, () => slow.promise)
  const second = ctrl.loadList(401, () => fast.promise)
  assert.equal(ctrl.state.questionLoading, true)

  // 新请求先返回
  fast.resolve({ items: [{ id: 2, recommendation_id: 401 }] })
  await second
  assert.equal(ctrl.state.questionLoading, false)
  assert.deepEqual(ctrl.state.questionSets, [{ id: 2, recommendation_id: 401 }])

  // 旧请求迟到：应被 seq 守卫丢弃，且不得把 loading 重新置为 false 之外的状态
  slow.resolve({ items: [{ id: 1, recommendation_id: 401 }] })
  await first
  assert.deepEqual(ctrl.state.questionSets, [{ id: 2, recommendation_id: 401 }])
  assert.equal(ctrl.state.questionLoading, false)
})

test('dispose 后丢弃迟到响应，且不再发起新的加载或生成请求', async () => {
  const ctrl = createInterviewQuestionController()
  const pending = deferred()
  let generatorCalls = 0
  ctrl.resetForRecommendation(501)
  const loadPromise = ctrl.loadList(501, () => pending.promise)

  ctrl.dispose()
  pending.resolve({ items: [{ id: 10, recommendation_id: 501 }] })
  await loadPromise
  // 组件卸载后的迟到响应不得写入状态
  assert.deepEqual(ctrl.state.questionSets, [])

  await ctrl.generate(501, 1, async () => {
    generatorCalls++
    return { id: 11 }
  })
  await ctrl.loadList(501, async () => ({ items: [{ id: 12 }] }))
  assert.equal(generatorCalls, 0)
  assert.deepEqual(ctrl.state.questionSets, [])
  assert.equal(ctrl.state.questionGenerating, false)
})
