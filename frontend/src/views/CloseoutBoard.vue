<template>
  <section class="page" data-module="closeout">
    <header class="page-head">
      <div>
        <h2>销项缺件看板</h2>
        <p class="page-desc">
          按督办单列出材料签发进度，接班人可从缺件直接发起销项复核并取得回执；
          结转在途材料、回查回执、凭回执继续签发补正均在此办理。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="refresh-board" type="button" @click="reloadAll">刷新看板</button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">督办单</span>
        <strong class="stat-value">{{ board?.total ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">在途材料包</span>
        <strong class="stat-value">{{ board?.in_transit_packs ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">有待补正缺件</span>
        <strong class="stat-value">{{ board?.missing_packs ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">待接续结转</span>
        <strong class="stat-value">{{ openHandovers.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已签发复核回执</span>
        <strong class="stat-value">{{ reviews.length }}</strong>
      </article>
    </div>

    <h3 class="section-title">一、按督办单的材料签发进度</h3>
    <table class="data-table" data-testid="board-table">
      <thead>
        <tr>
          <th>督办单</th>
          <th>责任人</th>
          <th>整改期限</th>
          <th>材料包/状态</th>
          <th>阶段判定</th>
          <th>材料版本与签发进度</th>
          <th>缺件说明</th>
          <th>回执</th>
          <th>办理</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="item in boardItems" :key="item.rectify_order_id" :data-testid="`board-row-${item.rectify_order_id}`">
          <td>
            <div>{{ item.rectify_code }}</div>
            <div class="cell-sub">{{ item.problem }}</div>
          </td>
          <td data-testid="board-owner">{{ item.owner || '—' }}</td>
          <td>
            <div>{{ item.deadline || '—' }}</div>
            <div class="cell-sub" :class="{ 'warn-text': (item.days_remaining ?? 0) <= 1 }">
              剩余 {{ item.days_remaining ?? '—' }} 天
            </div>
          </td>
          <td>
            <div>{{ item.material_code ?? '未建包' }}</div>
            <span class="badge" :class="item.pack_status === '已销项' ? 'badge-ok' : 'badge-warn'">
              {{ item.pack_status }}
            </span>
            <div class="cell-sub">第 {{ item.current_round }} 轮</div>
          </td>
          <td>
            <span class="badge" :class="item.phase === '到期后复核' ? 'badge-danger' : 'badge-info'">
              {{ item.phase }}
            </span>
          </td>
          <td>
            <div v-for="packet in item.packets" :key="packet.version" class="packet-line">
              <span class="badge" :class="packet.status === '已签发' ? 'badge-ok' : 'badge-warn'">
                {{ packet.version }}（第{{ packet.round }}轮）
              </span>
              <span class="cell-sub">{{ packet.status }}</span>
            </div>
            <span v-if="!item.packets.length" class="cell-sub">尚无材料</span>
          </td>
          <td>
            <ul class="missing-list">
              <li v-for="text in item.missing_items" :key="text">{{ text }}</li>
              <li v-if="!item.missing_items.length" class="ok-text">材料齐备</li>
            </ul>
          </td>
          <td>
            <div v-for="receipt in item.review_receipts" :key="receipt.review_code" class="receipt-line">
              <button class="link" type="button" @click="openReceipt(receipt.review_code)">
                {{ receipt.review_code }}
              </button>
              <div class="cell-sub">{{ receipt.material_version }} · {{ receipt.next_step }}</div>
            </div>
            <span v-if="!item.review_receipts.length" class="cell-sub">—</span>
          </td>
          <td class="row-actions cell-vertical">
            <button
              class="btn small"
              type="button"
              :data-testid="`apply-review-${item.rectify_order_id}`"
              :disabled="!item.can_apply_review"
              @click="openReviewModal(item)"
            >
              发起销项复核
            </button>
            <button
              class="btn small"
              type="button"
              :data-testid="`handover-${item.rectify_order_id}`"
              :disabled="!item.can_request_handover"
              @click="openHandoverModal(item)"
            >
              申请当日结转
            </button>
            <span v-if="item.open_handover" class="cell-sub">
              结转 {{ item.open_handover.handover_code }} · {{ item.open_handover.status }}
            </span>
          </td>
        </tr>
      </tbody>
    </table>

    <h3 class="section-title">二、跨班结转队列（下一班接续在途材料）</h3>
    <table class="data-table" data-testid="handover-table">
      <thead>
        <tr>
          <th>结转号</th><th>督办单</th><th>材料包</th><th>结转版本</th>
          <th>申请人</th><th>接班班次</th><th>申请时点</th><th>状态</th><th>接续时点</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="handover in handovers" :key="handover.id" :data-testid="`handover-row-${handover.id}`">
          <td>{{ handover.handover_code }}</td>
          <td>{{ handover.rectify_code }}</td>
          <td>{{ handover.material_code }}</td>
          <td>{{ handover.pending_versions.join('、') }}</td>
          <td>{{ handover.applicant }}</td>
          <td>{{ handover.next_shift }}</td>
          <td>{{ handover.requested_at }}</td>
          <td>
            <span class="badge" :class="handover.status === '已接续' ? 'badge-ok' : 'badge-warn'">
              {{ handover.status }}
            </span>
          </td>
          <td>{{ handover.taken_at ?? '—' }}</td>
        </tr>
        <tr v-if="!handovers.length">
          <td colspan="9" class="empty-state">暂无结转记录</td>
        </tr>
      </tbody>
    </table>

    <h3 class="section-title">三、两处工作台待办（交班后重新打开办理材料）</h3>
    <div class="tab-row">
      <button
        v-for="wb in workbenches"
        :key="wb.key"
        class="btn"
        type="button"
        :class="{ primary: activeWorkbench === wb.key }"
        :data-testid="`tab-${wb.key}`"
        @click="switchWorkbench(wb.key)"
      >
        {{ wb.label }}待办（{{ todoCounts[wb.key] ?? 0 }}）
      </button>
    </div>
    <table class="data-table" data-testid="todo-table">
      <thead>
        <tr>
          <th>材料编号</th><th>督办单</th><th>责任人</th><th>版本/轮次</th>
          <th>材料状态</th><th>阶段</th><th>此次申请能否继续</th>
          <th>可用复核号</th><th>结转号</th><th>办理</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="todo in todos" :key="`${todo.workbench}-${todo.entry_id}`" :data-testid="`todo-row-${todo.entry_id}`">
          <td>{{ todo.entry_code }}</td>
          <td>{{ todo.rectify_code }}</td>
          <td data-testid="todo-owner">{{ todo.owner }}</td>
          <td>{{ todo.material_version }} / 第{{ todo.round }}轮</td>
          <td><span class="badge badge-warn">{{ todo.packet_status }}</span></td>
          <td>{{ todo.phase }}</td>
          <td data-testid="todo-continue">
            <span class="badge" :class="todo.can_continue ? 'badge-ok' : 'badge-danger'">
              {{ todo.can_continue ? '可继续办理' : '不可继续' }}
            </span>
          </td>
          <td data-testid="todo-reviews">
            <span v-if="todo.available_review_codes.length">
              {{ todo.available_review_codes.join('、') }}
            </span>
            <span v-else class="cell-sub">暂无可用回执</span>
          </td>
          <td>{{ todo.handover_code ?? '—' }}</td>
          <td>
            <button
              v-if="activeWorkbench === 'restore_check'"
              class="btn small primary"
              type="button"
              :disabled="!todo.available_review_codes.length"
              :data-testid="`issue-${todo.entry_id}`"
              @click="issueFromTodo(todo)"
            >
              凭回执签发补正
            </button>
            <span v-else class="cell-sub">检测员核对复测结果</span>
          </td>
        </tr>
        <tr v-if="!todos.length">
          <td colspan="10" class="empty-state">该工作台暂无在途材料待办</td>
        </tr>
      </tbody>
    </table>

    <h3 class="section-title">四、销项复核回执（按当时材料和办理时点回查）</h3>
    <table class="data-table" data-testid="review-table">
      <thead>
        <tr>
          <th>复核号</th><th>督办单</th><th>材料版本</th><th>阶段</th><th>下一步</th>
          <th>申请人</th><th>办理时点</th><th>使用状态</th><th>回查</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="review in reviews" :key="review.id" :data-testid="`review-row-${review.id}`">
          <td>{{ review.review_code }}</td>
          <td>{{ review.rectify_code }}</td>
          <td>{{ review.material_version }}（第{{ review.round }}轮）</td>
          <td>{{ review.phase }}</td>
          <td>{{ review.next_step }}</td>
          <td>{{ review.applicant }}</td>
          <td>{{ review.applied_at }}</td>
          <td>
            <span class="badge" :class="review.used_at ? 'badge-ok' : 'badge-info'">
              {{ review.used_at ? `已于${review.used_at}使用` : '待使用' }}
            </span>
          </td>
          <td>
            <button class="link" type="button" :data-testid="`lookup-${review.id}`" @click="openReceipt(review.review_code)">
              回查快照
            </button>
          </td>
        </tr>
        <tr v-if="!reviews.length">
          <td colspan="9" class="empty-state">暂无销项复核回执</td>
        </tr>
      </tbody>
    </table>

    <!-- 发起销项复核 -->
    <div v-if="reviewModal.show" class="modal-backdrop" data-testid="review-modal">
      <form class="modal" @submit.prevent="submitReview">
        <h3>发起销项复核（{{ reviewModal.item?.rectify_code }}）</h3>
        <p class="modal-tip">
          只能引用该督办已签发的完整验收材料；报告与水质复测须同版，回执将固化办理时点的材料快照。
        </p>
        <label class="create-field">
          <span>复核材料版本（仅已签发可选）</span>
          <select v-model="reviewModal.version" data-testid="review-version">
            <option v-for="version in reviewModal.item?.issued_versions ?? []" :key="version" :value="version">
              {{ version }}（已签发）
            </option>
          </select>
        </label>
        <label class="create-field">
          <span>申请人</span>
          <input v-model="reviewModal.applicant" data-testid="review-applicant" required />
        </label>
        <label class="create-field">
          <span>备注</span>
          <input v-model="reviewModal.remark" data-testid="review-remark" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="reviewModal.show = false">取消</button>
          <button class="btn primary" data-testid="submit-review" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '签发复核回执' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 申请当日结转 -->
    <div v-if="handoverModal.show" class="modal-backdrop" data-testid="handover-modal">
      <form class="modal" @submit.prevent="submitHandover">
        <h3>申请当日结转（{{ handoverModal.item?.material_code }}）</h3>
        <p class="modal-tip">
          在途版本：{{ handoverModal.item?.pending_versions.join('、') }}；
          结转请求可在报告签发之前到达，下一班须接续该笔材料。
        </p>
        <label class="create-field">
          <span>申请人</span>
          <input v-model="handoverModal.applicant" data-testid="handover-applicant" required />
        </label>
        <label class="create-field">
          <span>接班班次</span>
          <input v-model="handoverModal.nextShift" data-testid="handover-next-shift" placeholder="如：夜班-王五" required />
        </label>
        <label class="create-field">
          <span>结转原因</span>
          <input v-model="handoverModal.reason" data-testid="handover-reason" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="handoverModal.show = false">取消</button>
          <button class="btn primary" data-testid="submit-handover" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '确认结转' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 回执快照回查 -->
    <div v-if="receiptModal.review" class="modal-backdrop" data-testid="receipt-modal">
      <div class="modal modal-wide">
        <h3>销项复核回执 {{ receiptModal.review.review_code }}</h3>
        <dl class="detail-grid">
          <dt>督办单</dt><dd>{{ receiptModal.review.rectify_code }}</dd>
          <dt>材料版本</dt><dd>{{ receiptModal.review.material_version }}（第{{ receiptModal.review.round }}轮）</dd>
          <dt>办理时点</dt><dd data-testid="receipt-time">{{ receiptModal.review.applied_at }}</dd>
          <dt>快照时点</dt><dd>{{ receiptModal.review.snapshot.snapshot_at }}</dd>
          <dt>阶段/下一步</dt><dd>{{ receiptModal.review.phase }} → {{ receiptModal.review.next_step }}</dd>
          <dt>整改期限</dt><dd>{{ receiptModal.review.snapshot.deadline }}</dd>
        </dl>
        <h4 class="section-title">快照内验收报告</h4>
        <dl class="detail-grid">
          <dt>登记编号</dt><dd>{{ receiptModal.review.snapshot.restore_check['登记编号'] }}</dd>
          <dt>状态</dt><dd>{{ receiptModal.review.snapshot.restore_check.status }}</dd>
          <dt>水质复测</dt><dd>{{ receiptModal.review.snapshot.restore_check['水质复测'] }}</dd>
          <dt>材料版本</dt><dd>{{ receiptModal.review.snapshot.restore_check['_material_version'] }}</dd>
        </dl>
        <h4 class="section-title">快照内水质复测结果</h4>
        <dl class="detail-grid">
          <dt>登记编号</dt><dd>{{ receiptModal.review.snapshot.water_quality['登记编号'] }}</dd>
          <dt>状态</dt><dd>{{ receiptModal.review.snapshot.water_quality.status }}</dd>
          <dt>pH / 溶解氧 / 氨氮</dt>
          <dd>
            {{ receiptModal.review.snapshot.water_quality['pH值'] }} /
            {{ receiptModal.review.snapshot.water_quality['溶解氧'] }} /
            {{ receiptModal.review.snapshot.water_quality['氨氮浓度'] }}
          </dd>
          <dt>材料版本</dt><dd>{{ receiptModal.review.snapshot.water_quality['_material_version'] }}</dd>
        </dl>
        <div class="page-actions">
          <button class="btn primary" type="button" @click="receiptModal.review = null">关闭</button>
        </div>
      </div>
    </div>

    <footer class="page-foot">
      <span v-if="message" class="ok-text" data-testid="board-message">{{ message }}</span>
      <span v-if="errorMessage" class="error-text" data-testid="board-error">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import {
  applyCloseoutReview,
  fetchCloseoutBoard,
  fetchHandovers,
  fetchReview,
  fetchReviews,
  fetchWorkbenchTodos,
  issueCorrectionWithReceipt,
  requestShiftHandover,
} from '@/api/closeout'
import type {
  BoardItem,
  BoardResult,
  CloseoutReview,
  ShiftHandover,
  WorkbenchTodo,
} from '@/data/types'

const workbenches = [
  { key: 'restore_check', label: '修复验收' },
  { key: 'water_quality', label: '水质检测' },
] as const

const board = ref<BoardResult | null>(null)
const handovers = ref<ShiftHandover[]>([])
const reviews = ref<CloseoutReview[]>([])
const todos = ref<WorkbenchTodo[]>([])
const activeWorkbench = ref<(typeof workbenches)[number]['key']>('restore_check')
const errorMessage = ref('')
const message = ref('')
const submitting = ref(false)

const boardItems = computed(() => board.value?.items ?? [])
const openHandovers = computed(() => handovers.value.filter((h) => h.status === '已申请'))
const todoCounts = reactive<Record<string, number>>({ restore_check: 0, water_quality: 0 })

const reviewModal = reactive<{
  show: boolean
  item: BoardItem | null
  version: string
  applicant: string
  remark: string
}>({ show: false, item: null, version: '', applicant: '', remark: '' })

const handoverModal = reactive<{
  show: boolean
  item: BoardItem | null
  applicant: string
  nextShift: string
  reason: string
}>({ show: false, item: null, applicant: '', nextShift: '', reason: '' })

const receiptModal = reactive<{ review: CloseoutReview | null }>({ review: null })

async function reloadAll() {
  errorMessage.value = ''
  try {
    const [boardData, handoverData, reviewData, todoData] = await Promise.all([
      fetchCloseoutBoard(),
      fetchHandovers(false),
      fetchReviews(),
      fetchWorkbenchTodos(activeWorkbench.value),
    ])
    board.value = boardData
    handovers.value = handoverData.items
    reviews.value = reviewData.items
    todos.value = todoData.items
    todoCounts[activeWorkbench.value] = todoData.total
    await refreshBothTodoCounts()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '销项看板读取失败'
  }
}

async function refreshBothTodoCounts() {
  for (const wb of workbenches) {
    const data = await fetchWorkbenchTodos(wb.key)
    todoCounts[wb.key] = data.total
  }
}

async function switchWorkbench(key: (typeof workbenches)[number]['key']) {
  activeWorkbench.value = key
  const data = await fetchWorkbenchTodos(key)
  todos.value = data.items
  todoCounts[key] = data.total
}

function openReviewModal(item: BoardItem) {
  reviewModal.item = item
  reviewModal.version = item.issued_versions[item.issued_versions.length - 1] ?? ''
  reviewModal.applicant = item.owner
  reviewModal.remark = ''
  reviewModal.show = true
}

async function submitReview() {
  if (!reviewModal.item?.pack_id) return
  submitting.value = true
  errorMessage.value = ''
  try {
    const review = await applyCloseoutReview(
      reviewModal.item.pack_id,
      reviewModal.applicant,
      reviewModal.version,
      reviewModal.remark,
    )
    reviewModal.show = false
    message.value = `销项复核回执 ${review.review_code} 已签发，材料版本 ${review.material_version}，下一步：${review.next_step}`
    await reloadAll()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '复核申请失败'
  } finally {
    submitting.value = false
  }
}

function openHandoverModal(item: BoardItem) {
  handoverModal.item = item
  handoverModal.applicant = item.owner
  handoverModal.nextShift = ''
  handoverModal.reason = ''
  handoverModal.show = true
}

async function submitHandover() {
  if (!handoverModal.item?.pack_id) return
  submitting.value = true
  errorMessage.value = ''
  try {
    const handover = await requestShiftHandover(
      handoverModal.item.pack_id,
      handoverModal.applicant,
      handoverModal.nextShift,
      handoverModal.reason,
    )
    handoverModal.show = false
    message.value = `结转请求 ${handover.handover_code} 已在报告签发前登记，在途版本 ${handover.pending_versions.join('、')} 交 ${handover.next_shift} 接续`
    await reloadAll()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '结转申请失败'
  } finally {
    submitting.value = false
  }
}

async function openReceipt(reviewCode: string) {
  errorMessage.value = ''
  try {
    const brief = reviews.value.find((r) => r.review_code === reviewCode)
    if (!brief) throw new Error('回执不存在')
    receiptModal.review = await fetchReview(brief.id)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '回执回查失败'
  }
}

async function issueFromTodo(todo: WorkbenchTodo) {
  const code = todo.available_review_codes[0]
  const review = reviews.value.find((r) => r.review_code === code)
  if (!review) {
    errorMessage.value = '找不到可用的销项复核回执'
    return
  }
  submitting.value = true
  errorMessage.value = ''
  try {
    const result = await issueCorrectionWithReceipt(todo.pack_id, review.id, todo.owner || '接班专员')
    message.value =
      `已凭 ${code} 签发 ${todo.material_version} 版补正：${result.next_step}` +
      (result.handover ? `；结转 ${result.handover.handover_code} 已接续` : '') +
      (result.rectify_prog ? `；结论已交回督办整改（${result.rectify_prog['登记编号']}）` : '')
    await reloadAll()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '补正签发失败'
  } finally {
    submitting.value = false
  }
}

onMounted(reloadAll)
</script>
