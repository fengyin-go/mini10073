/** 工作台的记录、分页结果、关联单据与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  version: number
  [field: string]: string | number | boolean
}

export type ModuleLink = {
  label: string
  module: string
  field: string
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  detailFields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
  links: ModuleLink[]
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
  entry?: EntryRow | null
  version?: number | null
}

export type RelatedRow = {
  module: string
  label: string
  id: number
  status: string
  summary: string
}

export type ReceiptRow = {
  key: string
  action: string
  operator: string
  payload: Record<string, string | number>
  created_at: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
