import assert from 'node:assert/strict'
import test from 'node:test'
import {
  SECURITY_QUESTIONS,
  hasDuplicateQuestion,
  validateCompanyName,
  validateConfirmPassword,
  validatePhone,
} from '../src/utils/authValidation.js'

test('密保问题查重与确认密码校验：自身行不算占用，同题被其他行占用时禁用', () => {
  assert.deepEqual(
    SECURITY_QUESTIONS.map((q) => q.code),
    ['primary_school', 'mother_name', 'birth_city'],
  )
  const answers = [
    { question_code: 'primary_school', answer: 'a' },
    { question_code: 'mother_name', answer: 'b' },
    { question_code: 'birth_city', answer: 'c' },
  ]
  // 当前行自身的题目不算被占用
  assert.equal(hasDuplicateQuestion(answers, 'primary_school', 0), false)
  assert.equal(hasDuplicateQuestion(answers, 'mother_name', 1), false)
  // 第 2 行改成与第 1 行相同：应视为占用（禁用）
  assert.equal(hasDuplicateQuestion(answers, 'primary_school', 1), true)
  // 未使用的题目不占用
  assert.equal(hasDuplicateQuestion(answers.slice(0, 1), 'birth_city', 1), false)
  assert.equal(hasDuplicateQuestion([], 'primary_school', 0), false)

  assert.equal(validateConfirmPassword('secret123', 'secret123'), '')
  assert.equal(validateConfirmPassword('secret123', 'secret124'), '两次输入的密码不一致')
  assert.equal(validateConfirmPassword('', ''), '')
})

test('手机号校验：选填；填写时须为 11 位大陆手机号，允许首尾空白', () => {
  assert.equal(validatePhone(''), '')
  assert.equal(validatePhone(undefined), '')
  assert.equal(validatePhone('   '), '')
  assert.equal(validatePhone('13800138000'), '')
  assert.equal(validatePhone(' 19912345678 '), '')
  assert.equal(validatePhone('12800138000'), '请输入 11 位手机号')
  assert.equal(validatePhone('1380013800'), '请输入 11 位手机号')
  assert.equal(validatePhone('138001380001'), '请输入 11 位手机号')
  assert.equal(validatePhone('1380013800a'), '请输入 11 位手机号')
})

test('企业名称条件必填：仅招聘方「创建企业」时要求非空白，加入企业或其他身份不要求', () => {
  assert.equal(
    validateCompanyName({ role: 'recruiter', company_join_mode: 'create', company_name: '' }),
    '请输入所属企业名称',
  )
  assert.equal(
    validateCompanyName({ role: 'recruiter', company_join_mode: 'create', company_name: '   ' }),
    '请输入所属企业名称',
  )
  assert.equal(
    validateCompanyName({ role: 'recruiter', company_join_mode: 'create', company_name: '示例科技' }),
    '',
  )
  // 加入已有企业时无需填写企业名称
  assert.equal(
    validateCompanyName({ role: 'recruiter', company_join_mode: 'join', company_name: '' }),
    '',
  )
  // 猎头 / 求职者不要求企业名称
  assert.equal(
    validateCompanyName({ role: 'headhunter', company_join_mode: 'create', company_name: '' }),
    '',
  )
  assert.equal(
    validateCompanyName({ role: 'jobseeker', company_join_mode: 'create', company_name: undefined }),
    '',
  )
})
