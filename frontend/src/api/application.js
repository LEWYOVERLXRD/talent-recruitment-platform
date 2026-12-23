// 投递（Application）接口封装
import request from './request'

// 投递相关既有接口统一由 jobseeker.js 提供，此处原样转出以保持按资源分文件的导入方式可用
export {
  listMyApplications,
  createApplication,
  withdrawMyApplication,
  listApplications,
  updateApplicationStatus,
  reviewApplication,
  createRecommendationFromApplication,
  downloadApplicationResume,
} from './jobseeker'

// 回退投递状态 POST /api/v1/applications/{id}/revert
// 请求体：payload（如 { status }，按后端约定传入）
export function revertApplicationStatus(id, payload = {}) {
  return request.post(`/api/v1/applications/${id}/revert`, payload, {
    businessStatus: true,
  })
}
