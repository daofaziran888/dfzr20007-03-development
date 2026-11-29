/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

// ============================================================
// 督办销项：缺件看板、结转、复核回执与工作台待办
// ============================================================

export type MaterialPacket = {
  version: string
  round: number
  restore_check_id: number
  water_quality_id: number
  issued_at: string | null
  received_at: string
  status: string
}

export type OpenHandover = {
  id: number
  handover_code: string
  applicant: string
  next_shift: string
  requested_at: string
  carry_date: string
  pending_versions: string[]
  status: string
  taken_at: string | null
}

export type BoardReceipt = {
  review_code: string
  material_version: string
  status: string
  next_step: string
  applied_at: string
  used_at: string | null
}

export type BoardItem = {
  rectify_order_id: number
  rectify_code: string
  problem: string
  owner: string
  deadline: string
  days_remaining: number | null
  pack_id: number | null
  material_code: string | null
  pack_status: string
  current_round: number
  phase: string
  packets: MaterialPacket[]
  issued_versions: string[]
  pending_versions: string[]
  missing_items: string[]
  can_apply_review: boolean
  can_request_handover: boolean
  open_handover: OpenHandover | null
  review_receipts: BoardReceipt[]
}

export type BoardResult = {
  items: BoardItem[]
  total: number
  missing_packs: number
  in_transit_packs: number
}

export type ReviewSnapshot = {
  snapshot_at: string
  phase: string
  deadline: string
  packet: MaterialPacket
  restore_check: EntryRow
  water_quality: EntryRow
}

export type CloseoutReview = {
  id: number
  review_code: string
  pack_id: number
  material_code: string
  rectify_order_id: number
  rectify_code: string
  material_version: string
  round: number
  applicant: string
  applied_at: string
  phase: string
  next_step: string
  status: string
  remark: string
  used_at: string | null
  issue_operator?: string
  snapshot: ReviewSnapshot
}

export type ShiftHandover = OpenHandover & {
  pack_id: number
  material_code: string
  rectify_order_id: number
  rectify_code: string
  reason: string
  taker?: string
}

export type WorkbenchTodo = {
  workbench: string
  entry_id: number
  entry_code: string
  owner: string
  rectify_order_id: number
  rectify_code: string
  pack_id: number
  material_code: string
  material_version: string
  round: number
  packet_status: string
  phase: string
  can_continue: boolean
  available_review_codes: string[]
  handover_code: string | null
  handover_status: string | null
  received_at: string
}

export type IssueResult = {
  ok: boolean
  phase: string
  next_step: string
  pack: { id: number; material_code: string; status: string; packets: MaterialPacket[] }
  review: CloseoutReview
  issued_checks: EntryRow[]
  handover: ShiftHandover | null
  rectify_prog: EntryRow | null
}
