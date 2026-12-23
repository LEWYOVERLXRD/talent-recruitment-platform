// 注册页表单校验纯函数（与视图解耦，便于单元测试）
// 与后端 SECURITY_QUESTIONS 保持一致的题目文案
export const SECURITY_QUESTIONS = [
  { code: 'primary_school', text: '你就读的第一所小学叫什么名字？' },
  { code: 'mother_name', text: '你母亲的姓名是什么？' },
  { code: 'birth_city', text: '你出生的城市是哪个？' },
]

// 该题目是否已被其他行占用（保证密保问题不重复）
export function hasDuplicateQuestion(answers, code, currentIndex) {
  return (answers || []).some(
    (item, index) => index !== currentIndex && item.question_code === code,
  )
}

// 确认密码校验：一致返回空串，否则返回错误文案
export function validateConfirmPassword(password, confirmPassword) {
  return password === confirmPassword ? '' : '两次输入的密码不一致'
}

// 手机号校验：选填，填写时须为 11 位大陆手机号
export function validatePhone(value) {
  const text = String(value || '').trim()
  if (!text || /^1[3-9]\d{9}$/.test(text)) return ''
  return '请输入 11 位手机号'
}

// 企业名称校验：招聘方选择「创建企业」时必填
export function validateCompanyName({ role, company_join_mode, company_name }) {
  if (role === 'recruiter' && company_join_mode === 'create' && !company_name?.trim()) {
    return '请输入所属企业名称'
  }
  return ''
}
