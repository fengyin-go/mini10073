<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>版本</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <template v-for="row in rows" :key="String(row.id)">
          <tr :data-testid="`row-${row.id}`" :data-status="String(row.status)">
            <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
            <td>{{ row.status }}</td>
            <td>{{ row.version }}</td>
            <td class="row-actions">
              <button
                v-for="action in meta.actions"
                :key="action"
                class="link"
                type="button"
                :data-testid="`action-${row.id}-${action}`"
                @click="openAction(action, row)"
              >
                {{ action }}
              </button>
              <button class="link" type="button" :data-testid="`detail-${row.id}`" @click="toggleDetail(row)">
                {{ expandedId === Number(row.id) ? '收起' : '详情' }}
              </button>
            </td>
          </tr>
          <tr v-if="expandedId === Number(row.id)" class="detail-row">
            <td :colspan="meta.fields.length + 3">
              <p class="detail-line">
                <span v-for="field in meta.detailFields" :key="field" class="detail-chip">
                  {{ field }}：{{ row[field] ?? '—' }}
                </span>
              </p>
              <p v-if="detailError" class="error-text">{{ detailError }}</p>
              <p class="detail-title">关联单据（{{ related.length }}）</p>
              <ul class="detail-list">
                <li v-for="item in related" :key="`${item.module}-${item.id}`">
                  {{ item.label }} · {{ item.status }} · {{ item.summary }}
                </li>
                <li v-if="!related.length">暂无关联单据</li>
              </ul>
              <p class="detail-title">操作回执（{{ receipts.length }}）</p>
              <ul class="detail-list">
                <li v-for="item in receipts" :key="item.key">
                  {{ item.action }} · {{ item.operator || '未署名' }} · {{ item.created_at }}
                </li>
                <li v-if="!receipts.length">暂无操作回执</li>
              </ul>
            </td>
          </tr>
        </template>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 3" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label class="create-field">
          <span>登记人</span>
          <input v-model="operator" data-testid="create-operator" placeholder="写明本次登记人" />
        </label>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="pendingAction" class="modal-backdrop" data-testid="action-modal">
      <form class="modal" @submit.prevent="submitAction">
        <h3>{{ pendingAction.action }} · {{ pendingAction.row[meta.fields[0]] }}</h3>
        <label class="create-field">
          <span>操作人</span>
          <input v-model="operator" data-testid="action-operator" placeholder="写明本次操作人" />
        </label>
        <label v-for="field in actionFields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="actionValues[field]" :data-testid="`action-value-${field}`" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="pendingAction = null">取消</button>
          <button class="btn primary" data-testid="submit-action" type="submit" :disabled="acting">
            {{ acting ? '提交中…' : '确认执行' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  createEntry,
  downloadEntries,
  moduleMeta,
  newRequestKey,
  runAction as applyAction,
} from '@/api/backend-service'
import {
  makeLoadDetail,
  makeReload,
  makeToggleDetail,
} from '@/composables/workbench-loaders'
import type { EntryRow, ReceiptRow, RelatedRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const operator = ref('')
const acting = ref(false)
const pendingAction = ref<{ action: string; row: EntryRow } | null>(null)
const actionValues = ref<Record<string, string>>({})
const related = ref<RelatedRow[]>([])
const receipts = ref<ReceiptRow[]>([])
const detailError = ref('')
const expandedId = ref<number | null>(null)

const reload = makeReload(meta, filters, { rows, total, errorMessage })
const loadDetail = makeLoadDetail(meta, { related, receipts, detailError, expandedId })
const toggleDetail = makeToggleDetail({ related, receipts, detailError, expandedId }, loadDetail)

const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === meta.statuses[meta.statuses.length - 1]).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)
const actionFields = computed(() => (pendingAction.value ? meta.detailFields.slice(0, 2) : []))

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(
      meta.key,
      createValues.value,
      operator.value,
      newRequestKey(`${meta.key}-new`),
    )
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

function openAction(action: string, row: EntryRow) {
  pendingAction.value = { action, row }
  actionValues.value = Object.fromEntries(meta.detailFields.slice(0, 2).map((field) => [field, '']))
  errorMessage.value = ''
}

async function submitAction() {
  if (!pendingAction.value) return
  const { action, row } = pendingAction.value
  acting.value = true
  errorMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action, {
      operator: operator.value,
      expectedVersion: Number(row.version),
      requestKey: newRequestKey(`${meta.key}-${row.id}-${action}`),
      values: actionValues.value,
    })
    if (!result.ok) throw new Error(result.message)
    pendingAction.value = null
    await reload()
    if (expandedId.value === Number(row.id)) await loadDetail(row)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  } finally {
    acting.value = false
  }
}

onMounted(reload)
</script>
