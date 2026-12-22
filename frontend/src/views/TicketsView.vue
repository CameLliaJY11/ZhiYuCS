<script setup>
import { computed, onMounted, ref } from 'vue'
import { get, post, qs } from '../api'
import { authState } from '../lib/auth'
import { toast } from '../lib/toast'
import {
  TICKET_STATUS,
  formatDateTime,
  initials,
  snippet,
} from '../lib/ui'
import AppIcon from '../components/AppIcon.vue'

const operatorLabel = computed(() => {
  const user = authState.user
  if (!user) return '人工专员'
  return user.title ? `${user.name} · ${user.title}` : user.name
})

const props = defineProps({
  routeQuery: { type: Object, default: () => ({}) },
  navigate: { type: Function, default: () => {} },
  status: { type: Object, default: null },
})
const emit = defineEmits(['refresh-status'])

const counts = ref({ pending: 0, processing: 0, closed: 0, open: 0, total: 0 })
const tickets = ref([])
const filter = ref('open')
const activeId = ref(null)
const detail = ref(null)
const loading = ref(true)
const detailLoading = ref(false)
const listError = ref('')
const detailError = ref('')
const replyText = ref('')
const sending = ref(false)
const acting = ref(false)
const closeOpen = ref(false)
const closeNote = ref('')
const ticketList = ref(null)

const filters = computed(() => [
  { key: 'open', label: '未结', count: counts.value.open },
  { key: 'pending', label: '待接入', count: counts.value.pending },
  { key: 'processing', label: '处理中', count: counts.value.processing },
  { key: 'closed', label: '已结单', count: counts.value.closed },
  { key: 'all', label: '全部', count: counts.value.total },
])

const quickReplies = [
  '您好，我已经看到您的问题了，正在为您核对，请稍等片刻。',
  '非常抱歉给您带来困扰，我们会优先为您处理，并同步处理进度。',
  '已经为您登记，后续会通过短信和站内消息通知您结果。',
]

const senderNames = {
  buyer: '顾客',
  ai: 'AI 助手',
  human: '人工专员',
  system: '系统',
}

function statusInfo(status) {
  return TICKET_STATUS[status] || { label: status || '未知', tone: 'muted', icon: 'inbox' }
}

function senderName(sender) {
  return senderNames[sender] || '成员'
}

function senderTone(sender) {
  if (sender === 'buyer') return 'buyer'
  if (sender === 'human') return 'human'
  if (sender === 'system') return 'system'
  return 'ai'
}

function senderInitial(sender) {
  if (sender === 'buyer') return initials(detail.value?.customer?.name || '客')
  if (sender === 'human') return '顾'
  if (sender === 'system') return '系'
  return 'AI'
}

function priorityClass(priority) {
  if (priority === '紧急') return 'is-urgent'
  if (priority === '高') return 'is-high'
  return ''
}

async function loadCounts() {
  try {
    counts.value = await get('/tickets/counts')
  } catch {
    // 计数失败不阻断工单列表，页面仍可继续使用。
  }
}

async function selectTicket(id) {
  activeId.value = id
  detailError.value = ''
  detailLoading.value = true
  try {
    const data = await get(`/tickets/${id}`)
    detail.value = data.ticket
  } catch (err) {
    detail.value = null
    detailError.value = err.message || '工单详情加载失败'
  } finally {
    detailLoading.value = false
  }
}

async function loadTickets(preferId = null) {
  loading.value = true
  listError.value = ''
  try {
    const statusQuery = filter.value === 'all' ? '' : filter.value
    const [data] = await Promise.all([
      get(`/tickets${qs({ status: statusQuery })}`),
      loadCounts(),
    ])
    tickets.value = data.tickets || []
    const targetId = preferId || activeId.value
    if (targetId) {
      await selectTicket(targetId)
    } else if (tickets.value[0]) {
      await selectTicket(tickets.value[0].id)
    } else {
      activeId.value = null
      detail.value = null
    }
    emit('refresh-status')
  } catch (err) {
    listError.value = err.message || '工单列表加载失败'
  } finally {
    loading.value = false
  }
}

async function setFilter(key) {
  if (filter.value === key) return
  filter.value = key
  activeId.value = null
  await loadTickets()
}

async function acceptTicket() {
  if (!detail.value || acting.value) return
  acting.value = true
  try {
    const result = await post(`/tickets/${detail.value.id}/accept`)
    detail.value = result.ticket
    toast('已接入会话，AI 已将上下文完整交接。', 'success')
    if (filter.value === 'pending') filter.value = 'open'
    await loadTickets(detail.value.id)
  } catch (err) {
    toast(err.message || '接入工单失败', 'error')
  } finally {
    acting.value = false
  }
}

async function sendReply() {
  const content = replyText.value.trim()
  if (!content || !detail.value || sending.value) return
  sending.value = true
  try {
    await post(`/tickets/${detail.value.id}/reply`, { content })
    replyText.value = ''
    if (filter.value === 'pending') filter.value = 'open'
    await loadTickets(detail.value.id)
    toast('回复已发送，顾客将在会话中看到。', 'success')
  } catch (err) {
    toast(err.message || '发送回复失败', 'error')
  } finally {
    sending.value = false
  }
}

async function closeTicket() {
  if (!detail.value || acting.value) return
  acting.value = true
  try {
    const result = await post(`/tickets/${detail.value.id}/close`, {
      note: closeNote.value.trim(),
    })
    closeOpen.value = false
    closeNote.value = ''
    toast(result.summary || '工单已结单', 'success')
    if (filter.value !== 'all') filter.value = 'closed'
    await loadTickets(detail.value.id)
  } catch (err) {
    toast(err.message || '关闭工单失败', 'error')
  } finally {
    acting.value = false
  }
}

function useQuickReply(text) {
  replyText.value = text
}

function scrollMessagesToBottom() {
  requestAnimationFrame(() => {
    if (ticketList.value) ticketList.value.scrollTop = ticketList.value.scrollHeight
  })
}

function openCloseDialog() {
  closeNote.value = ''
  closeOpen.value = true
}

onMounted(() => {
  const initial = Number(props.routeQuery?.ticket)
  if (Number.isFinite(initial) && initial > 0) activeId.value = initial
  loadTickets()
})
</script>

<template>
  <div class="tickets-view">
    <header class="page-head">
      <div>
        <div class="eyebrow"><AppIcon name="inbox" :size="12" /> HUMAN HANDOFF</div>
        <h1>人工接力</h1>
        <p>AI 先把来龙去脉整理好，人再带着判断进来。每一次接手，都不需要顾客重新讲一遍。</p>
      </div>
      <div class="page-head-side">
        <span class="operator-chip">
          <span class="operator-dot" />
          <AppIcon name="headset" :size="13" />
          {{ operatorLabel }}
        </span>
        <button class="btn btn-outline btn-sm" type="button" :disabled="loading" @click="loadTickets()">
          <AppIcon name="refresh" :size="14" /> 刷新工单
        </button>
      </div>
    </header>

    <div class="filter-row" role="tablist" aria-label="工单状态">
      <button
        v-for="item in filters"
        :key="item.key"
        class="filter-tab"
        :class="{ 'is-active': filter === item.key }"
        type="button"
        role="tab"
        :aria-selected="filter === item.key"
        @click="setFilter(item.key)"
      >
        {{ item.label }}
        <span class="filter-count">{{ item.count }}</span>
      </button>
    </div>

    <div class="tickets-board">
      <section class="panel ticket-list-panel">
        <div class="list-panel-head">
          <span class="section-kicker">QUEUE</span>
          <span class="list-number">{{ tickets.length }} 张</span>
        </div>
        <div v-if="listError" class="state-box">
          <strong>{{ listError }}</strong>
          <button class="btn btn-primary btn-sm" type="button" @click="loadTickets()">重试</button>
        </div>
        <template v-else>
          <div v-if="loading && !tickets.length" class="ticket-list-skeleton">
            <span v-for="item in 4" :key="item" class="skeleton ticket-row-skeleton" />
          </div>
          <div v-else-if="tickets.length" class="ticket-items">
            <button
              v-for="ticket in tickets"
              :key="ticket.id"
              class="ticket-item"
              :class="{ 'is-active': activeId === ticket.id }"
              type="button"
              @click="selectTicket(ticket.id)"
            >
              <span class="ticket-item__top">
                <strong>{{ ticket.subject }}</strong>
                <span class="badge" :class="`badge--${statusInfo(ticket.status).tone}`">
                  {{ statusInfo(ticket.status).label }}
                </span>
              </span>
              <span class="ticket-item__meta">
                <em>{{ ticket.ticket_no }}</em>
                <em>{{ ticket.customer_name || '顾客' }}</em>
              </span>
              <span class="ticket-item__foot">
                <span class="ticket-reason">{{ snippet(ticket.reason || '等待人工接入', 38) }}</span>
                <time>{{ formatDateTime(ticket.created_at) }}</time>
              </span>
            </button>
          </div>
          <div v-else class="state-box">
            <span class="state-icon"><AppIcon name="inbox" :size="22" /></span>
            <strong>这一栏暂时空了</strong>
            <span>换一个状态看看，或者回到服务台继续与顾客对话。</span>
            <button class="btn btn-outline btn-sm" type="button" @click="props.navigate('chat')">返回服务台</button>
          </div>
        </template>
      </section>

      <section class="panel ticket-detail-panel">
        <div v-if="detailError" class="state-box">
          <strong>{{ detailError }}</strong>
          <button class="btn btn-primary btn-sm" type="button" @click="selectTicket(activeId)">重新加载</button>
        </div>
        <div v-else-if="detailLoading && !detail" class="detail-loading">
          <span class="skeleton detail-title-skeleton" />
          <span class="skeleton detail-sub-skeleton" />
          <span class="skeleton detail-block-skeleton" />
        </div>
        <template v-else-if="detail">
          <div class="detail-head">
            <div class="detail-title-wrap">
              <div class="detail-kicker">
                <span class="ticket-no">{{ detail.ticket_no }}</span>
                <span class="badge" :class="`badge--${statusInfo(detail.status).tone}`">
                  {{ statusInfo(detail.status).label }}
                </span>
                <span v-if="detail.priority && detail.priority !== '普通'" class="priority-tag" :class="priorityClass(detail.priority)">
                  {{ detail.priority }}优先级
                </span>
              </div>
              <h2>{{ detail.subject }}</h2>
              <div class="detail-meta">
                <span><AppIcon name="user" :size="12" /> {{ detail.customer?.name || detail.customer_name || '顾客' }}</span>
                <span v-if="detail.customer?.member_level">{{ detail.customer.member_level }}</span>
                <span v-if="detail.customer?.city">{{ detail.customer.city }}</span>
                <span v-if="detail.order_number"><AppIcon name="tag" :size="12" /> {{ detail.order_number }}</span>
                <span><AppIcon name="clock" :size="12" /> {{ formatDateTime(detail.created_at) }}</span>
              </div>
            </div>
            <div class="detail-actions">
              <button
                v-if="detail.status === 'pending'"
                class="btn btn-primary btn-sm"
                type="button"
                :disabled="acting"
                @click="acceptTicket"
              >
                <AppIcon name="headset" :size="14" /> 接入会话
              </button>
              <span v-else-if="detail.status === 'processing'" class="accepted-chip">
                <AppIcon name="check" :size="13" /> {{ detail.assignee || authState.user?.name || '人工专员' }}
              </span>
              <button
                v-if="detail.status !== 'closed'"
                class="btn btn-outline btn-sm"
                type="button"
                :disabled="acting"
                @click="openCloseDialog"
              >
                <AppIcon name="check" :size="14" /> 结单
              </button>
            </div>
          </div>

          <div class="context-strip">
            <div class="context-cell">
              <span class="context-label">来源</span>
              <strong>{{ detail.source || 'AI 转人工' }}</strong>
            </div>
            <div class="context-cell">
              <span class="context-label">原因</span>
              <strong class="context-reason">{{ snippet(detail.reason || '顾客请求人工协助', 70) }}</strong>
            </div>
            <div class="context-cell">
              <span class="context-label">消息</span>
              <strong>{{ detail.message_count ?? detail.messages?.length ?? 0 }} 条</strong>
            </div>
            <div class="context-cell">
              <span class="context-label">会话</span>
              <button class="context-link" type="button" @click="props.navigate('chat', { session: detail.session_id })">
                查看原会话 <AppIcon name="arrow-up-right" :size="12" />
              </button>
            </div>
          </div>

          <div ref="ticketList" class="ticket-messages">
            <div v-if="!detail.messages?.length" class="state-box">
              <strong>没有消息记录</strong>
              <span>工单创建时没有同步到对话上下文。</span>
            </div>
            <template v-else>
              <div
                v-for="message in detail.messages"
                :key="message.id"
                class="ticket-message"
                :class="`is-${senderTone(message.sender)}`"
              >
                <template v-if="message.sender === 'system'">
                  <div class="system-message">
                    <span class="system-line" />
                    <span>{{ message.content }}</span>
                    <span class="system-line" />
                  </div>
                </template>
                <template v-else>
                  <div class="message-avatar" :class="`is-${senderTone(message.sender)}`">
                    {{ senderInitial(message.sender) }}
                  </div>
                  <div class="message-body">
                    <div class="message-meta">
                      <strong>{{ senderName(message.sender) }}</strong>
                      <time>{{ formatDateTime(message.created_at) }}</time>
                    </div>
                    <div class="message-bubble">{{ message.content }}</div>
                  </div>
                </template>
              </div>
            </template>
          </div>

          <div class="reply-area" :class="{ 'is-disabled': detail.status === 'closed' }">
            <div v-if="detail.status === 'closed'" class="closed-notice">
              <AppIcon name="check" :size="15" />
              <span>工单已结单，会话已交还 AI。若顾客需要再次协助，AI 会重新为他建单。</span>
            </div>
            <template v-else>
              <div class="quick-replies">
                <button v-for="text in quickReplies" :key="text" type="button" class="quick-reply" @click="useQuickReply(text)">
                  {{ snippet(text, 20) }}
                </button>
              </div>
              <div class="reply-input-row">
                <textarea
                  v-model="replyText"
                  class="reply-input"
                  rows="3"
                  maxlength="1200"
                  placeholder="写下一句真正解决问题的回复…（Enter 发送，Shift + Enter 换行）"
                  @keydown.enter.exact.prevent="sendReply"
                />
                <button class="btn btn-primary send-btn" type="button" :disabled="!replyText.trim() || sending" @click="sendReply">
                  <AppIcon name="send" :size="15" />
                  {{ sending ? '发送中' : '发送回复' }}
                </button>
              </div>
              <span class="reply-hint">回复会同时写入工单与顾客会话，AI 上下文自动保留。</span>
            </template>
          </div>
        </template>
        <div v-else class="detail-empty">
          <span class="empty-orbit">
            <AppIcon name="headset" :size="27" />
          </span>
          <span class="section-kicker">READY WHEN YOU ARE</span>
          <h2>挑选一张工单，接住一段对话</h2>
          <p>当 AI 无法独立处理时，它会带上对话、商品与订单信息，在这里等你。</p>
          <button class="btn btn-outline btn-sm" type="button" @click="props.navigate('chat')">
            去服务台发起对话 <AppIcon name="arrow-right" :size="14" />
          </button>
        </div>
      </section>
    </div>

    <div v-if="closeOpen" class="dialog-backdrop" @click.self="closeOpen = false">
      <div class="dialog-panel panel" role="dialog" aria-modal="true" aria-label="关闭工单">
        <div class="dialog-head">
          <div>
            <span class="section-kicker">CLOSE HANDOFF</span>
            <h2>结单并交还 AI</h2>
          </div>
          <button class="icon-btn" type="button" aria-label="关闭" @click="closeOpen = false">
            <AppIcon name="x" :size="17" />
          </button>
        </div>
        <p class="dialog-copy">结单后会生成一条系统记录，会话交还给 AI 继续服务。给后面的同事留一句交接说明吧。</p>
        <textarea v-model="closeNote" class="dialog-input" rows="4" maxlength="500" placeholder="例如：已为顾客补发邮费券，顾客确认接受。" />
        <div class="dialog-actions">
          <button class="btn btn-outline btn-sm" type="button" @click="closeOpen = false">再等等</button>
          <button class="btn btn-primary btn-sm" type="button" :disabled="acting" @click="closeTicket">
            <AppIcon name="check" :size="14" /> {{ acting ? '处理中' : '确认结单' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tickets-view {
  padding-bottom: 10px;
}
.operator-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 9px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: rgba(255, 252, 247, 0.68);
  color: var(--ink-soft);
  font-size: 9px;
}
.operator-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--sage);
}
.filter-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  margin-bottom: 12px;
}
.filter-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: transparent;
  color: var(--muted);
  font-size: 10px;
  transition: all 0.18s ease;
}
.filter-tab:hover {
  background: rgba(255, 252, 247, 0.6);
  color: var(--ink);
}
.filter-tab.is-active {
  border-color: var(--line);
  background: var(--paper);
  color: var(--ink);
  box-shadow: 0 2px 10px rgba(89, 64, 42, 0.04);
}
.filter-count {
  padding: 1px 5px;
  border-radius: 5px;
  background: #eee3d4;
  color: var(--ink-soft);
  font-size: 8px;
  font-variant-numeric: tabular-nums;
}
.tickets-board {
  display: grid;
  grid-template-columns: minmax(260px, 310px) minmax(0, 1fr);
  gap: 14px;
  align-items: stretch;
}
.ticket-list-panel,
.ticket-detail-panel {
  height: min(700px, calc(100vh - 150px));
  min-height: 500px;
  overflow: hidden;
  border-radius: 19px;
}
.ticket-list-panel {
  display: flex;
  flex-direction: column;
  padding: 16px 12px 12px;
}
.list-panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 6px 10px;
}
.list-number {
  color: var(--muted);
  font-size: 8.5px;
}
.ticket-items {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 5px;
  overflow: auto;
  padding: 0 2px 4px;
}
.ticket-item {
  display: flex;
  flex-direction: column;
  gap: 5px;
  width: 100%;
  padding: 12px 11px;
  border: 1px solid transparent;
  border-radius: 12px;
  background: transparent;
  color: var(--ink);
  text-align: left;
  transition: all 0.18s ease;
}
.ticket-item:hover {
  background: rgba(250, 245, 237, 0.9);
}
.ticket-item.is-active {
  border-color: rgba(180, 95, 67, 0.22);
  background: #fbf5ec;
  box-shadow: inset 2px 0 0 var(--clay);
}
.ticket-item__top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 7px;
}
.ticket-item__top strong {
  display: -webkit-box;
  overflow: hidden;
  font-size: 11px;
  font-weight: 500;
  line-height: 1.55;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.ticket-item__top .badge {
  flex: none;
  margin-top: 1px;
}
.ticket-item__meta {
  display: flex;
  align-items: center;
  gap: 7px;
  color: var(--muted);
  font-size: 8.5px;
}
.ticket-item__meta em {
  font-style: normal;
}
.ticket-item__meta em:first-child {
  color: #9b7b61;
  font-variant-numeric: tabular-nums;
}
.ticket-item__foot {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 8px;
}
.ticket-reason {
  overflow: hidden;
  color: var(--muted);
  font-size: 9px;
  line-height: 1.45;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ticket-item__foot time {
  flex: none;
  color: #b6a693;
  font-size: 8px;
  white-space: nowrap;
}
.ticket-list-skeleton {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 3px;
}
.ticket-row-skeleton {
  display: block;
  height: 76px;
  border-radius: 12px;
}
.ticket-detail-panel {
  display: flex;
  flex-direction: column;
  padding: 0;
  overflow: hidden;
}
.detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  padding: 18px 20px 13px;
}
.detail-title-wrap {
  min-width: 0;
}
.detail-kicker {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.ticket-no {
  color: var(--muted);
  font-size: 8.5px;
  letter-spacing: 0.05em;
  font-variant-numeric: tabular-nums;
}
.detail-title-wrap h2 {
  margin-top: 7px;
  font-family: var(--font-display);
  font-size: clamp(20px, 2.1vw, 27px);
  font-weight: 500;
  line-height: 1.25;
  letter-spacing: -0.02em;
}
.detail-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px 12px;
  margin-top: 8px;
  color: var(--muted);
  font-size: 9px;
}
.detail-meta span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.priority-tag {
  padding: 2px 5px;
  border-radius: 4px;
  background: #f3e8d8;
  color: #80613d;
  font-size: 8px;
}
.priority-tag.is-urgent {
  background: var(--danger-soft);
  color: #8d352b;
}
.priority-tag.is-high {
  background: var(--amber-soft);
  color: #7e5724;
}
.detail-actions {
  display: flex;
  flex: none;
  align-items: center;
  gap: 7px;
  padding-top: 3px;
}
.accepted-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 8px;
  border-radius: 7px;
  background: var(--sage-soft);
  color: var(--sage-dark);
  font-size: 8.5px;
  white-space: nowrap;
}
.context-strip {
  display: grid;
  grid-template-columns: 0.6fr 1.5fr 0.5fr 0.8fr;
  gap: 0;
  margin: 0 20px;
  border-top: 1px solid var(--line);
  border-bottom: 1px solid var(--line);
  padding: 10px 0;
}
.context-cell {
  min-width: 0;
  padding: 0 11px;
  border-right: 1px solid var(--line);
}
.context-cell:first-child { padding-left: 0; }
.context-cell:last-child { border-right: 0; }
.context-label {
  display: block;
  color: #ab9a86;
  font-size: 8px;
  letter-spacing: 0.08em;
}
.context-cell strong {
  display: block;
  overflow: hidden;
  margin-top: 4px;
  font-size: 9.5px;
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.context-reason {
  color: var(--ink-soft);
}
.context-link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-top: 3px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--clay-dark);
  font-size: 9px;
}
.ticket-messages {
  flex: 1;
  overflow: auto;
  padding: 17px 21px 14px;
  background:
    radial-gradient(circle at 84% 12%, rgba(208, 181, 150, 0.11), transparent 27%),
    linear-gradient(180deg, rgba(250, 246, 239, 0.38), rgba(255, 253, 249, 0.12));
}
.ticket-message {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-bottom: 15px;
}
.ticket-message.is-buyer {
  justify-content: flex-end;
  flex-direction: row-reverse;
}
.ticket-message.is-system {
  justify-content: center;
}
.message-avatar {
  display: grid;
  place-items: center;
  flex: none;
  width: 27px;
  height: 27px;
  border-radius: 50%;
  font-family: var(--font-display);
  font-size: 11px;
}
.message-avatar.is-ai { background: #e8e0d2; color: #7c6b58; }
.message-avatar.is-human { background: var(--ink); color: #fdf8ef; }
.message-avatar.is-buyer { background: #a98e74; color: #fff9f0; }
.message-body {
  max-width: 78%;
}
.message-meta {
  display: flex;
  align-items: baseline;
  gap: 7px;
  margin-bottom: 5px;
}
.ticket-message.is-buyer .message-meta {
  justify-content: flex-end;
}
.message-meta strong {
  color: var(--ink-soft);
  font-size: 8.5px;
  font-weight: 500;
}
.message-meta time {
  color: #b3a391;
  font-size: 7.5px;
}
.message-bubble {
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: 4px 14px 14px 14px;
  background: #fffdf9;
  color: var(--ink);
  font-size: 10.5px;
  line-height: 1.75;
  white-space: pre-wrap;
  word-break: break-word;
  box-shadow: 0 3px 10px rgba(88, 61, 38, 0.025);
}
.ticket-message.is-buyer .message-bubble {
  border-color: #e9dbc9;
  border-radius: 14px 4px 14px 14px;
  background: #f3eadc;
}
.ticket-message.is-human .message-bubble {
  border-color: #d9d7c5;
  background: #f5f7f0;
}
.ticket-message.is-system {
  margin: 16px 0;
}
.system-message {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  color: #b09c86;
  font-size: 8px;
  letter-spacing: 0.02em;
  text-align: center;
}
.system-line {
  flex: 1;
  height: 1px;
  background: var(--line);
}
.reply-area {
  flex: none;
  padding: 11px 20px 14px;
  border-top: 1px solid var(--line);
  background: rgba(255, 253, 248, 0.8);
}
.quick-replies {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-bottom: 8px;
}
.quick-reply {
  padding: 4px 7px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: transparent;
  color: var(--muted);
  font-size: 8px;
  transition: all 0.18s ease;
}
.quick-reply:hover {
  border-color: rgba(180, 95, 67, 0.25);
  background: #fbf5ec;
  color: var(--clay-dark);
}
.reply-input-row {
  display: flex;
  align-items: stretch;
  gap: 8px;
}
.reply-input {
  flex: 1;
  min-height: 60px;
  max-height: 100px;
  padding: 9px 11px;
  border: 1px solid var(--line);
  border-radius: 10px;
  outline: none;
  background: #fffdf9;
  color: var(--ink);
  font-size: 10px;
  line-height: 1.6;
  resize: vertical;
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}
.reply-input::placeholder,
.dialog-input::placeholder {
  color: #b5a593;
}
.reply-input:focus,
.dialog-input:focus {
  border-color: rgba(180, 95, 67, 0.45);
  box-shadow: 0 0 0 3px rgba(180, 95, 67, 0.07);
}
.send-btn {
  flex: none;
  align-self: flex-end;
  height: 38px;
  padding: 0 15px;
}
.reply-hint {
  display: block;
  margin-top: 5px;
  color: #b4a390;
  font-size: 7.5px;
}
.closed-notice {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  color: var(--muted);
  font-size: 9px;
  line-height: 1.6;
}
.closed-notice .app-icon {
  flex: none;
  margin-top: 2px;
  color: var(--sage);
}
.detail-empty {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 40px;
  text-align: center;
}
.empty-orbit {
  display: grid;
  place-items: center;
  width: 60px;
  height: 60px;
  margin-bottom: 15px;
  border-radius: 50%;
  background: #f2e8db;
  color: #a27d5c;
}
.detail-empty h2 {
  margin-top: 7px;
  font-family: var(--font-display);
  font-size: 24px;
  font-weight: 500;
}
.detail-empty p {
  max-width: 310px;
  margin: 9px 0 15px;
  color: var(--muted);
  font-size: 10px;
  line-height: 1.75;
}
.detail-loading {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 23px;
}
.detail-title-skeleton { height: 30px; width: 60%; }
.detail-sub-skeleton { height: 12px; width: 40%; }
.detail-block-skeleton { height: 260px; border-radius: 12px; }
.icon-btn {
  display: grid;
  place-items: center;
  flex: none;
  width: 29px;
  height: 29px;
  border: 0;
  border-radius: 8px;
  background: #f4ecdf;
  color: var(--ink-soft);
}
.icon-btn:hover { background: #ecdfcf; }
.dialog-backdrop {
  position: fixed;
  inset: 0;
  z-index: 30;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgba(53, 39, 27, 0.28);
  backdrop-filter: blur(5px);
}
.dialog-panel {
  width: min(440px, 100%);
  padding: 22px;
  border-radius: 19px;
  background: #fffdf9;
  box-shadow: 0 22px 60px rgba(54, 35, 17, 0.19);
  animation: dialog-in 0.22s ease;
}
.dialog-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.dialog-head h2 {
  margin-top: 6px;
  font-family: var(--font-display);
  font-size: 23px;
  font-weight: 500;
}
.dialog-copy {
  margin-top: 9px;
  color: var(--muted);
  font-size: 10px;
  line-height: 1.75;
}
.dialog-input {
  width: 100%;
  margin-top: 12px;
  padding: 10px;
  border: 1px solid var(--line);
  border-radius: 10px;
  outline: none;
  background: #fffdf9;
  color: var(--ink);
  font-size: 10px;
  line-height: 1.6;
  resize: vertical;
}
.dialog-actions {
  display: flex;
  justify-content: flex-end;
  gap: 7px;
  margin-top: 14px;
}
@keyframes dialog-in {
  from { opacity: 0; transform: translateY(7px) scale(0.985); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}
@media (max-width: 980px) {
  .tickets-board {
    grid-template-columns: minmax(0, 1fr);
  }
  .ticket-list-panel {
    height: auto;
    max-height: 380px;
    min-height: 0;
  }
  .ticket-items {
    max-height: 250px;
  }
  .ticket-detail-panel {
    height: min(700px, calc(100vh - 120px));
    min-height: 560px;
  }
}
@media (max-width: 760px) {
  .detail-head {
    flex-direction: column;
    padding: 15px 16px 12px;
  }
  .detail-actions {
    padding-top: 0;
  }
  .context-strip {
    grid-template-columns: 1fr 1fr;
    gap: 9px 0;
    margin: 0 16px;
  }
  .context-cell:nth-child(2) {
    border-right: 0;
  }
  .context-cell:first-child,
  .context-cell:nth-child(3) {
    padding-left: 0;
  }
  .ticket-messages {
    padding: 14px 13px 11px;
  }
  .reply-area {
    padding: 10px 13px 12px;
  }
  .reply-input-row {
    flex-direction: column;
  }
  .send-btn {
    align-self: flex-end;
  }
  .message-body {
    max-width: 85%;
  }
}
</style>
