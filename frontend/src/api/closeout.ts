import { request } from './client'
import type {
  BoardResult,
  CloseoutReview,
  IssueResult,
  ShiftHandover,
  WorkbenchTodo,
} from '@/data/types'

async function postJson<T>(path: string, body: Record<string, unknown>): Promise<T> {
  const response = await request(path, {
    method: 'POST',
    body: JSON.stringify(body),
  })
  const payload = await response.json()
  if (!response.ok) {
    throw new Error(payload?.detail ?? '销项流程操作失败')
  }
  return payload as T
}

async function getJson<T>(path: string): Promise<T> {
  const response = await request(path)
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new Error(payload?.detail ?? '销项数据读取失败')
  }
  return (await response.json()) as T
}

/** 销项缺件看板：按督办单列出材料签发进度。 */
export function fetchCloseoutBoard(): Promise<BoardResult> {
  return getJson('/api/closeout/board')
}

/** 从缺件直接发起销项复核，取得带材料快照的回执。 */
export function applyCloseoutReview(
  packId: number,
  applicant: string,
  materialVersion?: string,
  remark = '',
): Promise<CloseoutReview> {
  return postJson('/api/closeout/reviews', {
    pack_id: packId,
    applicant,
    material_version: materialVersion ?? null,
    remark,
  })
}

/** 报告签发之前申请当日结转。 */
export function requestShiftHandover(
  packId: number,
  applicant: string,
  nextShift: string,
  reason = '',
): Promise<ShiftHandover> {
  return postJson('/api/closeout/handovers', {
    pack_id: packId,
    applicant,
    next_shift: nextShift,
    reason,
  })
}

export function fetchHandovers(onlyOpen = false): Promise<{ items: ShiftHandover[]; total: number }> {
  return getJson(`/api/closeout/handovers?only_open=${onlyOpen}`)
}

export function fetchReviews(): Promise<{ items: CloseoutReview[]; total: number }> {
  return getJson('/api/closeout/reviews')
}

/** 按当时的材料和办理时点回查回执。 */
export function fetchReview(reviewId: number): Promise<CloseoutReview> {
  return getJson(`/api/closeout/reviews/${reviewId}`)
}

/** 修复验收凭销项复核回执继续签发本次补正。 */
export function issueCorrectionWithReceipt(
  packId: number,
  reviewId: number,
  operator: string,
): Promise<IssueResult> {
  return postJson('/api/closeout/issues', {
    pack_id: packId,
    review_id: reviewId,
    operator,
  })
}

export function fetchWorkbenchTodos(workbench: string): Promise<{
  workbench: string
  total: number
  items: WorkbenchTodo[]
}> {
  return getJson(`/api/closeout/workbench/${workbench}`)
}
