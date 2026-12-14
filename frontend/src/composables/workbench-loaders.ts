/** 工作台的列表加载与详情展开逻辑，从共享视图里拆出来，避免表现层继续膨胀。 */
import type { Ref } from 'vue'

import { listEntries, loadReceipts, loadRelated } from '@/api/backend-service'
import type { EntryRow, ModuleMeta, ReceiptRow, RelatedRow } from '@/data/types'

export type DetailState = {
  related: Ref<RelatedRow[]>
  receipts: Ref<ReceiptRow[]>
  detailError: Ref<string>
  expandedId: Ref<number | null>
}

export type ListState = {
  rows: Ref<EntryRow[]>
  total: Ref<number>
  errorMessage: Ref<string>
}

/** 读取某条记录的关联单据与操作回执，失败时把原因写进详情提示。 */
export function makeLoadDetail(meta: ModuleMeta, state: DetailState) {
  return async function loadDetail(row: EntryRow): Promise<void> {
    state.detailError.value = ''
    try {
      state.related.value = await loadRelated(meta.key, Number(row.id))
      state.receipts.value = await loadReceipts(meta.key, Number(row.id))
    } catch (error) {
      state.detailError.value = error instanceof Error ? error.message : '关联单据读取失败'
    }
  }
}

/** 展开或收起某条记录的详情；收起时不再重新读取。 */
export function makeToggleDetail(state: DetailState, loadDetail: (row: EntryRow) => Promise<void>) {
  return async function toggleDetail(row: EntryRow): Promise<void> {
    const id = Number(row.id)
    if (state.expandedId.value === id) {
      state.expandedId.value = null
      return
    }
    state.expandedId.value = id
    await loadDetail(row)
  }
}

/** 按当前筛选条件重新读取列表；只接受最后一次请求的结果，避免乱序覆盖。 */
export function makeReload(
  meta: ModuleMeta,
  filters: Ref<Record<string, string>>,
  state: ListState,
) {
  let requestNumber = 0
  return async function reload(): Promise<void> {
    const current = ++requestNumber
    state.errorMessage.value = ''
    try {
      const payload = await listEntries(meta.key, filters.value)
      if (current !== requestNumber) return
      state.rows.value = payload.items
      state.total.value = payload.total
    } catch (error) {
      if (current === requestNumber) {
        state.errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
      }
    }
  }
}
