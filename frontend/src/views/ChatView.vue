<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import { get, post } from '../api'
import { authState } from '../lib/auth'
import { toast } from '../lib/toast'
import {
  QA_VERDICT,
  TICKET_STATUS,
  TOOL_LABELS,
  agentInfo,
  formatClock,
  formatPrice,
  formatRelative,
  initials,
  snippet,
} from '../lib/ui'
import AppIcon from '../components/AppIcon.vue'
import RichText from '../components/RichText.vue'
import ProductCard from '../components/ProductCard.vue'
import ProductModal from '../components/ProductModal.vue'

const props = defineProps({
  routeQuery: { type: Object, default: () => ({}) },
  navigate: { type: Function, default: () => {} },
  status: { type: Object, default: null },
})
const emit = defineEmits(['refresh-status'])

const customers = ref([])
const products = ref([])
const sessions = ref([])
const messages = ref([])
const session = ref(null)
const ticket = ref(null)
const selectedCustomerId = ref('')
const selectedSessionId = ref('')
const sessionFilter = ref('all')
const sessionsOpen = ref(false)
const bootLoading = ref(true)
const bootError = ref('')
const loadingSessions = ref(false)
const loadingSession = ref(false)
const sending = ref(false)
const input = ref('')
const inputEl = ref(null)
const scrollEl = ref(null)
const staffDraft = ref('')
const staffSending = ref(false)
const modalOpen = ref(false)
const activeProduct = ref(null)

const suggestions = [
  '我 165cm、52kg，通勤衬衫怎么选？',
  '帮我查一下最近一笔订单到哪了',
  '大衣袖口有抽丝，想换一件同码',
  '我想了解一下 7 天无理由退换规则',
]

const filterTabs = computed(() => [
  { id: 'all', label: '全部', count: sessions.value.length },
  { id: 'ai', label: 'AI', count: sessions.value.filter((s) => s.status === 'ai').length },
  { id: 'human', label: '人工', count: sessions.value.filter((s) => s.status === 'human').length },
])
const filteredSessions = computed(() => {
  if (sessionFilter.value === 'all') return sessions.value
  return sessions.value.filter((item) => item.status === sessionFilter.value)
})
const customerMap = computed(() => new Map(customers.value.map((item) => [item.id, item])))
const productMap = computed(() => new Map(products.value.map((item) => [item.id, item])))
const selectedCustomer = computed(() => customerMap.value.get(selectedCustomerId.value) || null)
const sessionInfo = computed(
  () =>
    session.value || {
      session_id: selectedSessionId.value || '',
      title: '新对话',
      status: 'ai',
      customer_id: selectedCustomerId.value,
      message_count: messages.value.length,
    },
)
const openTicket = computed(() =>
  ticket.value && ticket.value.status !== 'closed' ? ticket.value : null,
)
const ticketStatusInfo = computed(
  () => TICKET_STATUS[ticket.value?.status] || { label: '工单', tone: 'muted', icon: 'inbox' },
)
const sessionStatusInfo = computed(() =>
  sessionInfo.value.status === 'human'
    ? { label: '人工处理中', tone: 'warning' }
    : { label: 'AI 服务中', tone: 'sage' },
)
const showWelcome = computed(
  () => !bootLoading.value && !loadingSession.value && !messages.value.length,
)
const latestAssistant = computed(
  () => [...messages.value].reverse().find((item) => item.role !== 'buyer') || null,
)
const latestMeta = computed(() => latestAssistant.value?.meta || {})
const traceItems = computed(() => {
  const meta = latestMeta.value
  if (Array.isArray(meta.tool_trace) && meta.tool_trace.length) {
    return meta.tool_trace.map((item) => ({
      name: item.name,
      label: TOOL_LABELS[item.name] || item.name,
      summary: item.summary || '',
      ok: item.ok !== false,
      duration_ms: item.duration_ms || 0,
    }))
  }
  if (Array.isArray(meta.tools) && meta.tools.length) {
    return meta.tools.map((name) => ({
      name,
      label: TOOL_LABELS[name] || name,
      summary: '',
      ok: true,
      duration_ms: 0,
    }))
  }
  return []
})
const citations = computed(() => latestMeta.value.citations || [])
const composerPlaceholder = computed(() =>
  selectedCustomer.value
    ? `以 ${selectedCustomer.value.name} 的身份提问，例如「这件有我的码吗？」`
    : '选择一位顾客后开始对话',
)
const profileSizes = computed(() => selectedCustomer.value?.sizes || {})

function avatarColorFor(customerId) {
  return customerMap.value.get(customerId)?.avatar_color || '#B48A6A'
}

function isBuyer(message) {
  return message.role === 'buyer'
}

function agentFor(message) {
  const meta = message.meta || {}
  if (meta.type === 'human' || meta.human) {
    const operator = String(meta.operator || meta.agent || '')
      .replace(/^人工客服\s*/, '')
      .trim()
    return {
      label: operator ? `人工客服 · ${operator}` : '人工客服',
      icon: 'headset',
      tone: 'ink',
    }
  }
  if (meta.type === 'handoff' || meta.handoff) {
    return { label: '人工协同', icon: 'headset', tone: 'ink' }
  }
  return agentInfo(meta.intent, meta.agent)
}

function messageTools(message) {
  const meta = message.meta || {}
  if (Array.isArray(meta.tool_trace) && meta.tool_trace.length) {
    return meta.tool_trace.map((item) => ({
      name: item.name,
      label: TOOL_LABELS[item.name] || item.name,
      summary: item.summary || '',
      ok: item.ok !== false,
    }))
  }
  if (Array.isArray(meta.tools)) {
    return meta.tools.map((name) => ({
      name,
      label: TOOL_LABELS[name] || name,
      summary: '',
      ok: true,
    }))
  }
  return []
}

function messageProducts(message) {
  const meta = message.meta || {}
  if (Array.isArray(meta.product_cards) && meta.product_cards.length) return meta.product_cards
  if (Array.isArray(meta.products)) {
    return meta.products.map((id) => productMap.value.get(id)).filter(Boolean)
  }
  return []
}

function messageOrders(message) {
  const meta = message.meta || {}
  if (Array.isArray(meta.orders)) return meta.orders
  return meta.order ? [meta.order] : []
}

function messageCitations(message) {
  return message.meta?.citations || []
}

function qaBadge(message) {
  const meta = message.meta || {}
  if (!meta.qa) return null
  return {
    ...meta.qa,
    tone: QA_VERDICT[meta.qa.verdict]?.tone || 'muted',
  }
}

function handoffNo(message) {
  const meta = message.meta || {}
  return meta.ticket_no || meta.ticket?.ticket_no || ''
}

function eligibilityLabel(eligibility) {
  if (eligibility.eligible) return '符合办理条件'
  if (eligibility.review_required) return '需人工复核'
  return '暂不符合条件'
}

function eligibilityTone(eligibility) {
  if (eligibility.eligible) return 'sage'
  if (eligibility.review_required) return 'warning'
  return 'danger'
}

function orderItemLine(item) {
  return `${item.color || ''}/${item.size || ''}码${item.quantity > 1 ? ` ×${item.quantity}` : ''}`
}

async function scrollToBottom(instant = false) {
  await nextTick()
  const el = scrollEl.value
  if (!el) return
  el.scrollTo({ top: el.scrollHeight, behavior: instant ? 'auto' : 'smooth' })
}

function resizeInput() {
  const el = inputEl.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 144)}px`
}

async function focusComposer() {
  await nextTick()
  if (window.innerWidth > 760) inputEl.value?.focus()
}

async function loadSession(sessionId) {
  loadingSession.value = true
  try {
    const data = await get(`/chat/sessions/${encodeURIComponent(sessionId)}`)
    session.value = data.session
    messages.value = data.messages || []
    ticket.value = data.ticket || null
    selectedSessionId.value = data.session.session_id
    selectedCustomerId.value = data.session.customer_id
    staffDraft.value = ''
    sessionsOpen.value = false
    await scrollToBottom(true)
  } catch (error) {
    toast(error.message || '会话加载失败', 'error')
  } finally {
    loadingSession.value = false
  }
}

async function loadSessions(autoOpen = false) {
  if (!selectedCustomerId.value) {
    sessions.value = []
    return
  }
  loadingSessions.value = true
  try {
    const data = await get(`/chat/sessions?customer_id=${encodeURIComponent(selectedCustomerId.value)}`)
    sessions.value = data.sessions || []
  } catch (error) {
    toast(error.message || '会话列表加载失败', 'error')
  } finally {
    loadingSessions.value = false
  }
  if (autoOpen && !selectedSessionId.value && sessions.value.length) {
    await loadSession(sessions.value[0].session_id)
  }
}

function startNewConversation() {
  if (sending.value) {
    toast('上一条消息还在处理中，请稍候')
    return
  }
  selectedSessionId.value = ''
  session.value = null
  messages.value = []
  ticket.value = null
  staffDraft.value = ''
  sessionsOpen.value = false
  focusComposer()
}

async function changeCustomer() {
  if (sending.value) {
    toast('上一条消息还在处理中，请稍候')
    return
  }
  selectedSessionId.value = ''
  session.value = null
  messages.value = []
  ticket.value = null
  staffDraft.value = ''
  await loadSessions(true)
  if (!selectedSessionId.value) focusComposer()
}

function openSession(item) {
  if (sending.value) {
    toast('上一条消息还在处理中，请稍候')
    return
  }
  loadSession(item.session_id)
}

function openProduct(product) {
  activeProduct.value = product
  modalOpen.value = true
}

function askProduct(product) {
  modalOpen.value = false
  const name = product?.name || '这件商品'
  sendText(`我想进一步了解${name}，适合我吗？`)
}

function openCitation(citation) {
  props.navigate('knowledge', { doc: citation.doc_id })
}

function openTicketView() {
  if (ticket.value?.id) props.navigate('tickets', { ticket: ticket.value.id })
}

async function sendText(raw, { restoreOnError = false } = {}) {
  const text = String(raw || '').trim()
  if (!text) return false
  if (sending.value) {
    toast('上一条消息还在处理中，请稍候')
    return false
  }
  if (!selectedCustomerId.value) {
    toast('请先选择一位顾客', 'error')
    return false
  }
  const localId = `local-${Date.now()}`
  messages.value.push({
    id: localId,
    role: 'buyer',
    content: text,
    meta: {},
    created_at: new Date().toISOString(),
    pending: true,
  })
  sending.value = true
  sessionsOpen.value = false
  await scrollToBottom()
  try {
    const payload = { customer_id: selectedCustomerId.value, message: text, channel: 'web' }
    if (selectedSessionId.value) payload.session_id = selectedSessionId.value
    const result = await post('/chat/send', payload)
    const sessionId = result.session?.session_id || selectedSessionId.value
    if (!sessionId) throw new Error('服务未返回会话编号')
    selectedSessionId.value = sessionId
    await loadSession(sessionId)
    await loadSessions(false)
    emit('refresh-status')
    if (result.handoff) {
      const no = result.ticket?.ticket_no || ticket.value?.ticket_no
      toast(no ? `已转交人工专员，工单 ${no}` : '已为您转接人工专员')
    }
    return true
  } catch (error) {
    messages.value = messages.value.filter((item) => item.id !== localId)
    if (restoreOnError) {
      input.value = text
      await nextTick()
      resizeInput()
    }
    toast(error.message || '消息发送失败，请稍后重试', 'error')
    return false
  } finally {
    sending.value = false
    await scrollToBottom()
    if (!restoreOnError) focusComposer()
  }
}

async function sendCurrent() {
  const text = input.value.trim()
  if (!text || sending.value) return
  input.value = ''
  await nextTick()
  resizeInput()
  const ok = await sendText(text, { restoreOnError: true })
  if (ok) focusComposer()
}

function onKeydown(event) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    sendCurrent()
  }
}

function useSuggestion(text) {
  sendText(text)
}

async function sendStaffReply() {
  const text = staffDraft.value.trim()
  if (!text || staffSending.value || !selectedSessionId.value) return
  staffSending.value = true
  try {
    await post(`/chat/sessions/${encodeURIComponent(selectedSessionId.value)}/reply`, {
      content: text,
    })
    staffDraft.value = ''
    await loadSession(selectedSessionId.value)
    await loadSessions(false)
    emit('refresh-status')
    toast('人工回复已发送，会话仍由你继续跟进')
  } catch (error) {
    toast(error.message || '人工回复发送失败', 'error')
  } finally {
    staffSending.value = false
  }
}

async function useRouteAsk(text) {
  const ok = await sendText(text)
  if (ok) {
    const hash = selectedSessionId.value
      ? `#/chat?session=${encodeURIComponent(selectedSessionId.value)}`
      : '#/chat'
    window.history.replaceState(null, '', hash)
  }
}

async function init() {
  bootLoading.value = true
  bootError.value = ''
  try {
    const [customerData, productData] = await Promise.all([get('/customers'), get('/products')])
    customers.value = customerData.customers || []
    products.value = productData.products || []
    const query = props.routeQuery || {}
    const hasAsk = Boolean(query.ask)

    if (query.session) {
      await loadSession(query.session)
      await loadSessions(false)
      if (hasAsk) await useRouteAsk(query.ask)
    } else {
      selectedCustomerId.value =
        customers.value.find((item) => item.id === query.customer)?.id ||
        customers.value[0]?.id ||
        ''
      await loadSessions(false)
      if (hasAsk) {
        startNewConversation()
        await nextTick()
        await useRouteAsk(query.ask)
      } else if (sessions.value.length) {
        await loadSession(sessions.value[0].session_id)
      }
    }
  } catch (error) {
    bootError.value = error.message || '初始化失败，请确认后端服务已启动。'
  } finally {
    bootLoading.value = false
    await nextTick()
    scrollToBottom(true)
  }
}

async function retryInit() {
  await init()
}

onMounted(init)
</script>

<template>
  <div class="chat-view">
    <header class="chat-head">
      <div class="chat-head__copy">
        <div class="eyebrow"><AppIcon name="sparkles" :size="12" /> AI CLIENT SERVICE</div>
        <h1>智能服务台</h1>
        <p>从选款、问单到售后，让一位顾客的每一次到访，都沿着同一条服务脉络被理解。</p>
      </div>
      <div class="chat-head__tools">
        <div class="customer-pick">
          <span>当前顾客</span>
          <div class="select-shell">
            <span
              class="mini-avatar"
              :style="{ background: selectedCustomer?.avatar_color || '#B48A6A' }"
            >
              {{ initials(selectedCustomer?.name) }}
            </span>
            <select
              v-model="selectedCustomerId"
              aria-label="选择顾客"
              :disabled="bootLoading || sending"
              @change="changeCustomer"
            >
              <option v-for="customer in customers" :key="customer.id" :value="customer.id">
                {{ customer.name }} · {{ customer.member_level }} · {{ customer.city }}
              </option>
            </select>
            <AppIcon name="chevron-down" :size="14" />
          </div>
        </div>
        <button class="btn btn-outline" type="button" :disabled="sending" @click="startNewConversation">
          <AppIcon name="plus" :size="15" />
          新对话
        </button>
      </div>
    </header>

    <div v-if="bootError" class="state-box panel">
      <span class="state-icon"><AppIcon name="alert" :size="22" /></span>
      <strong>{{ bootError }}</strong>
      <span>请先启动 FastAPI 后端，再点击重试。</span>
      <button class="btn btn-primary btn-sm" type="button" @click="retryInit">重新连接</button>
    </div>

    <div v-else class="chat-layout">
      <Transition name="fade">
        <div v-if="sessionsOpen" class="session-scrim" @click="sessionsOpen = false" />
      </Transition>

      <aside class="session-col panel-solid" :class="{ 'is-open': sessionsOpen }">
        <div class="col-head">
          <div>
            <span class="section-kicker">CONVERSATIONS</span>
            <h2>会话队列</h2>
          </div>
          <button
            class="icon-btn session-close"
            type="button"
            aria-label="关闭会话列表"
            @click="sessionsOpen = false"
          >
            <AppIcon name="x" :size="17" />
          </button>
        </div>
        <div class="session-tabs">
          <button
            v-for="tab in filterTabs"
            :key="tab.id"
            class="chip"
            :class="{ active: sessionFilter === tab.id }"
            type="button"
            @click="sessionFilter = tab.id"
          >
            {{ tab.label }} <span>{{ tab.count }}</span>
          </button>
        </div>
        <div class="session-list">
          <template v-if="loadingSessions">
            <div v-for="item in 3" :key="item" class="session-skeleton">
              <span class="skeleton" />
              <div>
                <span class="skeleton" />
                <span class="skeleton" />
              </div>
            </div>
          </template>
          <button
            v-for="item in filteredSessions"
            v-else
            :key="item.session_id"
            class="session-item"
            :class="{ active: item.session_id === selectedSessionId }"
            type="button"
            @click="openSession(item)"
          >
            <span
              class="session-avatar"
              :style="{ background: avatarColorFor(item.customer_id) }"
            >
              {{ initials(item.customer_name) }}
            </span>
            <span class="session-copy">
              <span class="session-top">
                <strong>{{ item.customer_name }}</strong>
                <time>{{ formatRelative(item.last_active_at) }}</time>
              </span>
              <span class="session-title">{{ item.title }}</span>
              <span class="session-preview">{{ item.last_message || '还没有消息' }}</span>
              <span class="session-tags">
                <em class="session-state" :class="item.status === 'human' ? 'is-human' : 'is-ai'">
                  {{ item.status === 'human' ? '人工处理中' : 'AI 服务中' }}
                </em>
                <code>{{ item.session_id }}</code>
              </span>
            </span>
          </button>
          <div v-if="!loadingSessions && !filteredSessions.length" class="session-empty">
            <AppIcon name="message-circle" :size="24" />
            <strong>还没有对话</strong>
            <span>让 {{ selectedCustomer?.name || '顾客' }} 问第一句话吧。</span>
          </div>
        </div>
        <div class="session-foot">
          <span class="section-kicker">ACTIVE PROFILE</span>
          <strong>{{ selectedCustomer?.name || '—' }}</strong>
          <span>{{ selectedCustomer?.member_level }} · 常穿 {{ profileSizes.usual_top || '—' }} 码</span>
        </div>
      </aside>

      <section class="chat-stage panel-solid">
        <div v-if="loadingSession" class="stage-progress" />
        <header class="stage-head">
          <button
            class="icon-btn stage-sessions-toggle"
            type="button"
            aria-label="打开会话列表"
            @click="sessionsOpen = true"
          >
            <AppIcon name="message-square" :size="17" />
          </button>
          <span
            class="stage-avatar"
            :style="{ background: selectedCustomer?.avatar_color || '#B48A6A' }"
          >
            {{ initials(selectedCustomer?.name) }}
          </span>
          <div class="stage-title">
            <div class="stage-title__line">
              <strong>{{ selectedCustomer?.name || '顾客' }}</strong>
              <span>{{ selectedCustomer?.member_level }} · {{ selectedCustomer?.city }}</span>
            </div>
            <p>
              {{ sessionInfo.title || '新对话' }}
              <code v-if="sessionInfo.session_id">{{ sessionInfo.session_id }}</code>
            </p>
          </div>
          <div class="stage-status">
            <span class="badge" :class="`badge--${sessionStatusInfo.tone}`">
              <i class="status-pip" />
              {{ sessionStatusInfo.label }}
            </span>
            <button
              v-if="openTicket"
              class="badge badge--warning ticket-chip"
              type="button"
              @click="openTicketView"
            >
              <AppIcon name="inbox" :size="12" />
              {{ openTicket.ticket_no }}
            </button>
          </div>
        </header>

        <div ref="scrollEl" class="chat-scroll">
          <template v-if="bootLoading">
            <div class="chat-boot">
              <div class="boot-row">
                <span class="skeleton boot-avatar" />
                <span class="skeleton boot-bubble" />
              </div>
              <div class="boot-row boot-row--right">
                <span class="skeleton boot-bubble boot-bubble--short" />
                <span class="skeleton boot-avatar" />
              </div>
              <div class="boot-row">
                <span class="skeleton boot-avatar" />
                <span class="skeleton boot-bubble" />
              </div>
            </div>
          </template>

          <section v-else-if="showWelcome" class="chat-welcome">
            <div class="welcome-copy">
              <span class="eyebrow"><AppIcon name="sparkles" :size="12" /> PERSONAL STYLING</span>
              <h2>让每一次对话，<br /><em>都合身。</em></h2>
              <p>
                我是织语造型顾问。已经从{{ selectedCustomer?.name || '顾客' }}的档案里读到了
                <strong>{{ profileSizes.height || '—' }}cm / {{ profileSizes.weight || '—' }}kg</strong>、
                常穿 <strong>{{ profileSizes.usual_top || '—' }} 码</strong>。
                从选款到售后，直接开口就好。
              </p>
              <div class="suggestion-list">
                <button
                  v-for="(item, index) in suggestions"
                  :key="item"
                  type="button"
                  @click="useSuggestion(item)"
                >
                  <span>{{ String(index + 1).padStart(2, '0') }}</span>
                  {{ item }}
                  <AppIcon name="arrow-up-right" :size="14" />
                </button>
              </div>
            </div>
            <div class="welcome-art">
              <figure class="welcome-art__main">
                <img src="/products/coat.jpg" alt="焦糖驼双面呢大衣" />
              </figure>
              <figure class="welcome-art__side">
                <img src="/products/dress.jpg" alt="绯红缎面礼服裙" />
              </figure>
              <span class="welcome-stamp">24 / 7<br />PERSONAL<br />SERVICE</span>
            </div>
          </section>

          <template v-else>
            <div v-if="selectedSessionId" class="chat-stamp">
              <span>{{ sessionInfo.title }}</span>
              <i />
              <span>共 {{ messages.length }} 条消息</span>
            </div>
            <div
              v-for="message in messages"
              :key="message.id"
              class="msg-row"
              :class="{ 'msg-row--buyer': isBuyer(message) }"
            >
              <span
                v-if="isBuyer(message)"
                class="msg-avatar msg-avatar--buyer"
                :style="{ background: avatarColorFor(selectedCustomerId) }"
              >
                {{ initials(selectedCustomer?.name) }}
              </span>
              <span
                v-else
                class="msg-avatar"
                :class="`msg-avatar--${agentFor(message).tone}`"
              >
                <AppIcon :name="agentFor(message).icon" :size="15" />
              </span>
              <div class="msg-stack">
                <div class="msg-head">
                  <strong v-if="!isBuyer(message)">{{ agentFor(message).label }}</strong>
                  <span class="msg-time">{{ formatClock(message.created_at) }}</span>
                  <strong v-if="isBuyer(message)">顾客</strong>
                </div>
                <div
                  class="msg-bubble"
                  :class="{
                    'is-human': message.meta?.type === 'human' || message.meta?.human,
                    'is-pending': message.pending,
                  }"
                >
                  <RichText :text="message.content" />
                  <span v-if="message.pending" class="msg-sending">
                    <AppIcon name="clock" :size="11" /> 发送中
                  </span>
                </div>

                <div v-if="message.meta?.type === 'handoff' || message.meta?.handoff" class="msg-flags">
                  <span class="badge badge--ink">
                    <AppIcon name="headset" :size="12" />
                    {{ handoffNo(message) ? `已转人工 · ${handoffNo(message)}` : '已转人工' }}
                  </span>
                </div>

                <div v-if="messageTools(message).length" class="msg-tools">
                  <span
                    v-for="tool in messageTools(message)"
                    :key="`${tool.name}-${tool.summary}`"
                    class="tool-chip"
                    :title="tool.summary"
                  >
                    <AppIcon :name="tool.ok ? 'check' : 'alert'" :size="11" />
                    {{ tool.label }}
                  </span>
                </div>

                <div v-if="messageProducts(message).length" class="msg-products">
                  <ProductCard
                    v-for="product in messageProducts(message)"
                    :key="product.id"
                    :product="product"
                    compact
                    @open="openProduct"
                  />
                </div>

                <div v-if="messageOrders(message).length" class="msg-orders">
                  <article
                    v-for="order in messageOrders(message)"
                    :key="order.order_number"
                    class="order-card"
                  >
                    <header>
                      <div>
                        <span>ORDER</span>
                        <strong>{{ order.order_number }}</strong>
                      </div>
                      <span class="badge badge--sage">{{ order.status }}</span>
                    </header>
                    <div
                      v-for="item in order.items || []"
                      :key="`${order.order_number}-${item.product_id || item.name}-${item.size}`"
                      class="order-item"
                    >
                      <img v-if="item.image" :src="item.image" :alt="item.name" />
                      <div>
                        <strong>{{ item.name }}</strong>
                        <span>{{ orderItemLine(item) }}</span>
                      </div>
                      <em>{{ formatPrice(item.price) }}</em>
                    </div>
                    <footer>
                      <span>实付</span>
                      <strong>{{ formatPrice(order.paid_amount) }}</strong>
                    </footer>
                  </article>
                </div>

                <div v-if="message.meta?.tracking?.tracking_no" class="tracking-card">
                  <div class="tracking-head">
                    <span class="tracking-icon"><AppIcon name="truck" :size="15" /></span>
                    <div>
                      <strong>{{ message.meta.tracking.carrier || '快递' }}</strong>
                      <span>{{ message.meta.tracking.tracking_no }}</span>
                    </div>
                    <em>{{ message.meta.tracking.status }}</em>
                  </div>
                  <ol v-if="message.meta.tracking.nodes?.length" class="tracking-nodes">
                    <li
                      v-for="(node, index) in message.meta.tracking.nodes.slice(0, 3)"
                      :key="`${node.time}-${index}`"
                    >
                      <i :class="{ active: index === 0 }" />
                      <span>{{ node.time }}</span>
                      <p>{{ node.text }}</p>
                    </li>
                  </ol>
                </div>

                <div
                  v-if="message.meta?.eligibility?.state"
                  class="policy-card"
                  :class="`policy-card--${eligibilityTone(message.meta.eligibility)}`"
                >
                  <div class="policy-head">
                    <AppIcon name="shield-check" :size="16" />
                    <strong>{{ eligibilityLabel(message.meta.eligibility) }}</strong>
                    <span v-if="message.meta.eligibility.days !== null && message.meta.eligibility.days !== undefined">
                      签收 {{ message.meta.eligibility.days }} 天
                    </span>
                  </div>
                  <p>{{ message.meta.eligibility.summary || message.meta.eligibility.message || message.meta.eligibility.error }}</p>
                  <small v-if="message.meta.eligibility.policy_note">
                    {{ message.meta.eligibility.policy_note }}
                  </small>
                </div>

                <div v-if="message.meta?.return_case?.return_no" class="case-card">
                  <span>售后单</span>
                  <strong>{{ message.meta.return_case.return_no }}</strong>
                  <em>{{ message.meta.return_case.status }}</em>
                </div>

                <div v-if="messageCitations(message).length" class="msg-citations">
                  <button
                    v-for="citation in messageCitations(message)"
                    :key="citation.doc_id"
                    type="button"
                    @click="openCitation(citation)"
                  >
                    <AppIcon name="book-open" :size="12" />
                    {{ citation.title }}
                  </button>
                </div>

                <div v-if="qaBadge(message)" class="msg-qa">
                  <span class="badge" :class="`badge--${qaBadge(message).tone}`">
                    <AppIcon name="shield-check" :size="11" />
                    质检 {{ qaBadge(message).total_score }} · {{ qaBadge(message).verdict }}
                  </span>
                </div>
              </div>
            </div>

            <div v-if="sending" class="msg-row">
              <span class="msg-avatar msg-avatar--sparkles"><AppIcon name="sparkles" :size="15" /></span>
              <div class="msg-stack">
                <div class="msg-head">
                  <strong>织语顾问</strong>
                  <span class="msg-time">正在核对</span>
                </div>
                <div class="msg-bubble typing-bubble">
                  <i /><i /><i />
                </div>
              </div>
            </div>
          </template>
        </div>

        <footer class="composer">
          <form class="composer-box" @submit.prevent="sendCurrent">
            <textarea
              ref="inputEl"
              v-model="input"
              rows="1"
              :placeholder="composerPlaceholder"
              :disabled="sending || !selectedCustomerId"
              aria-label="顾客消息"
              @input="resizeInput"
              @keydown="onKeydown"
            />
            <button
              class="composer-send"
              type="submit"
              :disabled="!input.trim() || sending || !selectedCustomerId"
              aria-label="发送消息"
            >
              <AppIcon name="send" :size="16" />
              <span>发送</span>
            </button>
          </form>
          <div class="composer-hint">
            <span>
              <AppIcon name="user" :size="11" />
              顾客视角 · {{ selectedCustomer?.name || '未选择' }}
            </span>
            <span>Enter 发送 · Shift + Enter 换行</span>
          </div>
        </footer>
      </section>

      <aside class="chat-insight panel-solid">
        <div class="insight-scroll">
          <section class="insight-section">
            <div class="insight-title">
              <span class="section-kicker">CUSTOMER FILE</span>
              <h2>顾客档案</h2>
            </div>
            <div v-if="selectedCustomer" class="profile-card">
              <div class="profile-top">
                <span
                  class="profile-avatar"
                  :style="{ background: selectedCustomer.avatar_color || '#B48A6A' }"
                >
                  {{ initials(selectedCustomer.name) }}
                </span>
                <div>
                  <strong>{{ selectedCustomer.name }}</strong>
                  <span>{{ selectedCustomer.member_level }} · {{ selectedCustomer.city }}</span>
                </div>
                <span class="profile-orders">{{ selectedCustomer.order_count }} 单</span>
              </div>
              <div class="profile-stats">
                <div>
                  <span>身高</span>
                  <strong>{{ profileSizes.height || '—' }}<small>cm</small></strong>
                </div>
                <div>
                  <span>体重</span>
                  <strong>{{ profileSizes.weight || '—' }}<small>kg</small></strong>
                </div>
                <div>
                  <span>常穿</span>
                  <strong>{{ profileSizes.usual_top || '—' }}<small>码</small></strong>
                </div>
              </div>
              <div class="profile-prefs">
                <span>偏好</span>
                <div>
                  <em v-for="pref in selectedCustomer.preferences" :key="pref">{{ pref }}</em>
                </div>
              </div>
              <div class="profile-note">
                <AppIcon name="info" :size="13" />
                版型偏好：{{ profileSizes.fit || '常规' }}；下装常穿 {{ profileSizes.usual_bottom || '—' }} 码
              </div>
            </div>
            <div v-else class="insight-empty">选择顾客后查看档案</div>
          </section>

          <section class="insight-section">
            <div class="insight-title">
              <span class="section-kicker">SERVICE TRACE</span>
              <h2>本轮服务轨迹</h2>
            </div>
            <div v-if="traceItems.length" class="trace-list">
              <div v-for="(item, index) in traceItems" :key="`${item.name}-${index}`" class="trace-item">
                <span class="trace-index">{{ String(index + 1).padStart(2, '0') }}</span>
                <div>
                  <strong>{{ item.label }}</strong>
                  <p>{{ snippet(item.summary || '已完成调用', 54) }}</p>
                </div>
                <em v-if="item.duration_ms">{{ item.duration_ms }}ms</em>
              </div>
            </div>
            <div v-else class="insight-empty">
              <AppIcon name="layers" :size="20" />
              <span>发起一次咨询后，这里会显示 Agent 的工具轨迹。</span>
            </div>
          </section>

          <section v-if="citations.length" class="insight-section">
            <div class="insight-title">
              <span class="section-kicker">KNOWLEDGE</span>
              <h2>知识依据</h2>
            </div>
            <div class="cite-list">
              <button
                v-for="citation in citations"
                :key="citation.doc_id"
                type="button"
                @click="openCitation(citation)"
              >
                <span><AppIcon name="book-open" :size="13" /></span>
                <div>
                  <strong>{{ citation.title }}</strong>
                  <p>{{ snippet(citation.snippet || '', 58) }}</p>
                </div>
                <AppIcon name="arrow-up-right" :size="13" />
              </button>
            </div>
          </section>

          <section class="insight-section">
            <div class="insight-title">
              <span class="section-kicker">HUMAN COLLABORATION</span>
              <h2>人工协同</h2>
            </div>
            <template v-if="openTicket">
              <div class="ticket-mini">
                <div class="ticket-mini__head">
                  <span class="badge" :class="`badge--${ticketStatusInfo.tone}`">
                    <AppIcon :name="ticketStatusInfo.icon" :size="11" />
                    {{ ticketStatusInfo.label }}
                  </span>
                  <code>{{ openTicket.ticket_no }}</code>
                </div>
                <strong>{{ openTicket.subject }}</strong>
                <p>{{ snippet(openTicket.reason || '', 66) }}</p>
                <div class="ticket-mini__meta">
                  <span>{{ openTicket.priority }}优先级</span>
                  <span>{{ openTicket.messages?.length || 0 }} 条工单记录</span>
                  <span>{{ openTicket.assignee || '待接入' }}</span>
                </div>
              </div>
              <form class="staff-form" @submit.prevent="sendStaffReply">
                <label for="staff-reply">以 {{ authState.user?.name || '人工专员' }} 的身份接力</label>
                <textarea
                  id="staff-reply"
                  v-model="staffDraft"
                  rows="2"
                  placeholder="补充处理方案，发送后会同步到会话与工单…"
                  :disabled="staffSending"
                />
                <div class="staff-actions">
                  <button class="btn btn-ghost btn-sm" type="button" @click="openTicketView">
                    打开工单台
                  </button>
                  <button
                    class="btn btn-primary btn-sm"
                    type="submit"
                    :disabled="!staffDraft.trim() || staffSending"
                  >
                    {{ staffSending ? '发送中…' : openTicket.status === 'pending' ? '接入并回复' : '发送人工回复' }}
                  </button>
                </div>
              </form>
            </template>
            <template v-else-if="ticket && ticket.status === 'closed'">
              <div class="ticket-closed">
                <AppIcon name="check" :size="16" />
                <div>
                  <strong>工单 {{ ticket.ticket_no }} 已结单</strong>
                  <span>会话已交还 AI 继续接待。</span>
                </div>
                <button class="btn btn-ghost btn-sm" type="button" @click="openTicketView">查看</button>
              </div>
            </template>
            <div v-else class="insight-empty insight-empty--soft">
              <AppIcon name="headset" :size="19" />
              <span>需要更细腻的处理？在对话中回复「转人工」，工单与上下文会一并交给人工作业。</span>
            </div>
          </section>
        </div>
      </aside>
    </div>

    <ProductModal
      :open="modalOpen"
      :product="activeProduct"
      @close="modalOpen = false"
      @ask="askProduct"
    />
  </div>
</template>

<style scoped>
.chat-view {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}
.chat-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 22px;
  flex: none;
  margin-bottom: 17px;
}
.chat-head h1 {
  margin: 7px 0 6px;
  font-family: var(--font-display);
  font-size: clamp(30px, 3vw, 41px);
  font-weight: 500;
  line-height: 1.08;
  letter-spacing: -0.035em;
}
.chat-head p {
  max-width: 650px;
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.7;
}
.chat-head__tools {
  display: flex;
  align-items: flex-end;
  gap: 9px;
  flex: none;
}
.customer-pick {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.customer-pick > span {
  color: var(--muted);
  font-size: 9.5px;
  letter-spacing: 0.08em;
}
.select-shell {
  display: flex;
  align-items: center;
  gap: 7px;
  height: 42px;
  padding: 0 11px 0 8px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: rgba(255, 252, 247, 0.75);
  box-shadow: var(--shadow-sm);
}
.select-shell select {
  max-width: 216px;
  border: 0;
  outline: none;
  appearance: none;
  background: transparent;
  font-size: 11.5px;
  cursor: pointer;
  color: var(--ink-2);
}
.mini-avatar {
  display: grid;
  place-items: center;
  width: 27px;
  height: 27px;
  border-radius: 50%;
  color: #fff9ef;
  font-family: var(--font-display);
  font-size: 12px;
}
.state-box {
  flex: 1;
  min-height: 0;
}
.chat-layout {
  position: relative;
  display: grid;
  flex: 1;
  grid-template-columns: 246px minmax(0, 1fr) 286px;
  gap: 13px;
  min-height: 0;
}
.chat-layout > .panel-solid {
  min-height: 0;
  overflow: hidden;
}
.session-col {
  display: flex;
  flex-direction: column;
  background: rgba(251, 248, 242, 0.8);
}
.col-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  padding: 18px 16px 10px;
}
.col-head h2,
.insight-title h2 {
  margin-top: 3px;
  font-family: var(--font-display);
  font-size: 21px;
  font-weight: 600;
  line-height: 1.2;
}
.session-close {
  display: none;
}
.session-tabs {
  display: flex;
  gap: 5px;
  padding: 0 14px 11px;
}
.session-tabs .chip {
  min-height: 26px;
  padding: 0 9px;
  font-size: 10px;
}
.session-tabs .chip span {
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.session-tabs .chip.active span {
  color: rgba(251, 241, 227, 0.6);
}
.session-list {
  flex: 1;
  min-height: 0;
  padding: 2px 9px 10px;
  overflow-y: auto;
}
.session-item {
  display: flex;
  gap: 9px;
  width: 100%;
  margin-bottom: 4px;
  padding: 11px 9px;
  border: 1px solid transparent;
  border-radius: 14px;
  background: transparent;
  text-align: left;
  transition: background 0.2s ease, border-color 0.2s ease;
}
.session-item:hover {
  background: rgba(240, 231, 218, 0.55);
}
.session-item.active {
  background: #f3e8da;
  border-color: rgba(180, 95, 67, 0.18);
}
.session-avatar {
  display: grid;
  place-items: center;
  flex: none;
  width: 35px;
  height: 35px;
  border-radius: 50%;
  color: #fff9ef;
  font-family: var(--font-display);
  font-size: 14px;
}
.session-copy {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}
.session-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 5px;
}
.session-top strong {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--ink);
}
.session-top time {
  flex: none;
  color: var(--muted);
  font-size: 8.5px;
}
.session-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ink-soft);
  font-size: 10.5px;
}
.session-preview {
  display: -webkit-box;
  overflow: hidden;
  color: var(--muted);
  font-size: 9.5px;
  line-height: 1.5;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.session-tags {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 2px;
}
.session-state {
  padding: 2px 6px;
  border-radius: 5px;
  font-size: 8.5px;
  font-style: normal;
}
.session-state.is-ai {
  background: var(--sage-soft);
  color: var(--sage-dark);
}
.session-state.is-human {
  background: var(--amber-soft);
  color: #7e5724;
}
.session-tags code {
  overflow: hidden;
  text-overflow: ellipsis;
  color: #ad9d8a;
  font-size: 8px;
  font-family: "SFMono-Regular", Consolas, monospace;
  white-space: nowrap;
}
.session-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 7px;
  padding: 36px 14px;
  color: var(--muted);
  text-align: center;
  font-size: 11px;
}
.session-empty strong {
  color: var(--ink-soft);
  font-weight: 500;
}
.session-skeleton {
  display: flex;
  gap: 9px;
  padding: 12px 9px;
}
.session-skeleton > span {
  width: 35px;
  height: 35px;
  border-radius: 50%;
  flex: none;
}
.session-skeleton div {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 6px;
}
.session-skeleton div span {
  height: 10px;
}
.session-skeleton div span:last-child {
  width: 65%;
}
.session-foot {
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin: 0 11px 11px;
  padding: 12px 11px;
  border-radius: 12px;
  background: #f1e7d9;
  font-size: 10px;
  color: var(--muted);
}
.session-foot strong {
  color: var(--ink);
  font-family: var(--font-display);
  font-size: 16px;
  font-weight: 600;
}
.session-scrim {
  display: none;
}
.chat-stage {
  position: relative;
  display: flex;
  flex-direction: column;
  min-width: 0;
  background:
    radial-gradient(circle at 85% 5%, rgba(180, 95, 67, 0.05), transparent 28%),
    var(--paper);
}
.stage-progress {
  position: absolute;
  top: 0;
  left: 0;
  z-index: 4;
  width: 100%;
  height: 2px;
  background: linear-gradient(90deg, transparent, var(--clay), transparent);
  background-size: 200% 100%;
  animation: stage-progress 1.1s linear infinite;
}
@keyframes stage-progress {
  from { background-position: 200% 0; }
  to { background-position: -200% 0; }
}
.stage-head {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: none;
  padding: 13px 18px;
  border-bottom: 1px solid var(--line);
  background: rgba(255, 252, 247, 0.62);
}
.stage-sessions-toggle {
  display: none;
}
.stage-avatar {
  display: grid;
  place-items: center;
  flex: none;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  color: #fff9ef;
  font-family: var(--font-display);
  font-size: 15px;
}
.stage-title {
  flex: 1;
  min-width: 0;
}
.stage-title__line {
  display: flex;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}
.stage-title__line strong {
  font-family: var(--font-display);
  font-size: 17px;
  font-weight: 600;
}
.stage-title__line span {
  color: var(--muted);
  font-size: 9.5px;
  white-space: nowrap;
}
.stage-title p {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-top: 2px;
  overflow: hidden;
  color: var(--muted);
  font-size: 10px;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.stage-title code {
  color: #b1a08c;
  font-size: 8.5px;
}
.stage-status {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: none;
}
.status-pip {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentColor;
}
.ticket-chip {
  border: 0;
  cursor: pointer;
}
.chat-scroll {
  flex: 1;
  min-height: 0;
  padding: 18px 20px 6px;
  overflow-y: auto;
  scroll-behavior: smooth;
}
.chat-boot {
  display: flex;
  flex-direction: column;
  gap: 22px;
  padding: 16px 4px;
}
.boot-row {
  display: flex;
  align-items: flex-start;
  gap: 9px;
}
.boot-row--right {
  justify-content: flex-end;
}
.boot-avatar {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  flex: none;
}
.boot-bubble {
  width: min(54%, 350px);
  height: 92px;
  border-radius: 5px 18px 18px 18px;
}
.boot-bubble--short {
  height: 58px;
  border-radius: 18px 5px 18px 18px;
}
.chat-welcome {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(180px, 0.85fr);
  align-items: center;
  gap: 12px;
  min-height: 100%;
  padding: 4px 6px 8px;
}
.welcome-copy h2 {
  margin: 13px 0 13px;
  font-family: var(--font-display);
  font-size: clamp(32px, 4.2vw, 55px);
  font-weight: 500;
  line-height: 1.15;
  letter-spacing: -0.045em;
  color: var(--ink);
}
.welcome-copy h2 em {
  color: var(--clay);
  font-style: normal;
}
.welcome-copy > p {
  max-width: 455px;
  color: var(--ink-soft);
  font-size: 12.5px;
  line-height: 1.85;
}
.welcome-copy > p strong {
  color: var(--ink);
  font-weight: 600;
}
.suggestion-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
  max-width: 470px;
  margin-top: 22px;
}
.suggestion-list button {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 10px 13px;
  border: 1px solid var(--line);
  border-radius: 11px;
  background: rgba(255, 253, 249, 0.58);
  color: var(--ink-soft);
  font-size: 11px;
  text-align: left;
  transition: background 0.2s ease, border-color 0.2s ease, transform 0.2s ease;
}
.suggestion-list button:hover {
  border-color: rgba(180, 95, 67, 0.3);
  background: #fffdf9;
  transform: translateX(3px);
}
.suggestion-list button > span {
  color: var(--clay);
  font-family: var(--font-display);
  font-size: 11px;
  flex: none;
}
.suggestion-list button .app-icon {
  margin-left: auto;
  color: var(--muted);
  flex: none;
}
.welcome-art {
  position: relative;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  gap: 9px;
  min-height: 330px;
  padding: 10px 10px 18px;
}
.welcome-art figure {
  overflow: hidden;
  margin: 0;
  background: var(--paper-deep);
  box-shadow: 0 18px 32px rgba(46, 32, 20, 0.15);
}
.welcome-art__main {
  width: 53%;
  height: 310px;
  border-radius: 90px 90px 12px 12px;
}
.welcome-art__side {
  width: 38%;
  height: 214px;
  border-radius: 12px 12px 70px 70px;
}
.welcome-art img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.welcome-stamp {
  position: absolute;
  right: 2px;
  bottom: 37px;
  color: rgba(30, 26, 22, 0.48);
  font-family: var(--font-display);
  font-size: 8px;
  line-height: 1.5;
  letter-spacing: 0.16em;
  text-align: right;
}
.chat-stamp {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 9px;
  margin: 4px 0 18px;
  color: #a49381;
  font-size: 9px;
  letter-spacing: 0.03em;
}
.chat-stamp i {
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: #c4b5a3;
}
.msg-row {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  margin-bottom: 17px;
  animation: fadeUp 0.35s ease both;
}
.msg-row--buyer {
  flex-direction: row-reverse;
}
.msg-avatar {
  display: grid;
  place-items: center;
  flex: none;
  width: 31px;
  height: 31px;
  margin-top: 2px;
  border-radius: 50%;
  color: #fff9ef;
  font-family: var(--font-display);
  font-size: 12px;
}
.msg-avatar--buyer {
  color: #fff9ef;
  font-size: 13px;
}
.msg-avatar--clay { background: #c58a6e; }
.msg-avatar--sage { background: #7f9075; }
.msg-avatar--amber { background: #bd925c; }
.msg-avatar--ink { background: #4d4338; }
.msg-avatar--blue { background: #7c8f9c; }
.msg-avatar--sand { background: #b9a58a; }
.msg-avatar--sparkles { background: var(--clay); }
.msg-stack {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  max-width: min(78%, 640px);
  min-width: 0;
}
.msg-row--buyer .msg-stack {
  align-items: flex-end;
}
.msg-head {
  display: flex;
  align-items: center;
  gap: 7px;
  color: var(--ink-soft);
}
.msg-row--buyer .msg-head {
  flex-direction: row-reverse;
}
.msg-head strong {
  font-size: 10.5px;
  font-weight: 600;
}
.msg-time {
  color: #ac9b88;
  font-size: 9px;
}
.msg-bubble {
  max-width: 100%;
  padding: 10px 14px;
  border: 1px solid rgba(35, 28, 20, 0.08);
  border-radius: 4px 16px 16px 16px;
  background: #fffdf9;
  box-shadow: 0 3px 10px rgba(52, 37, 23, 0.035);
  color: var(--ink);
}
.msg-bubble :deep(.rich-text p) {
  font-size: 13px;
  line-height: 1.72;
}
.msg-bubble :deep(.rich-bullet) {
  margin-top: 5px;
}
.msg-bubble :deep(.rich-bullet strong) {
  color: inherit;
}
.msg-row--buyer .msg-bubble {
  border: 0;
  border-radius: 16px 4px 16px 16px;
  background: var(--ink);
  color: #fcf4e8;
  box-shadow: 0 8px 18px rgba(30, 25, 20, 0.13);
}
.msg-bubble.is-human {
  border-color: rgba(116, 128, 106, 0.3);
  background: #f6f5ed;
}
.msg-bubble.is-pending {
  opacity: 0.75;
}
.msg-sending {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-top: 4px;
  color: rgba(252, 244, 232, 0.58);
  font-size: 9px;
}
.msg-flags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.msg-tools {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.tool-chip {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 3px 7px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: rgba(255, 252, 247, 0.7);
  color: var(--muted);
  font-size: 8.5px;
  cursor: default;
}
.msg-products {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(195px, 1fr));
  gap: 7px;
  width: min(100%, 505px);
}
.msg-products :deep(.pcard--compact) {
  background: #fffdf9;
}
.msg-orders {
  display: flex;
  flex-direction: column;
  gap: 7px;
  width: min(100%, 430px);
}
.order-card {
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: #fffdf9;
}
.order-card header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  padding-bottom: 9px;
  border-bottom: 1px solid var(--line);
}
.order-card header div {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.order-card header div span {
  color: var(--muted);
  font-size: 8px;
  letter-spacing: 0.12em;
}
.order-card header strong {
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.order-item {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 0 0;
}
.order-item img {
  width: 39px;
  height: 46px;
  border-radius: 7px;
  object-fit: cover;
}
.order-item div {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.order-item div strong {
  font-size: 11px;
  font-weight: 500;
}
.order-item div span {
  color: var(--muted);
  font-size: 9px;
}
.order-item em {
  color: var(--ink-soft);
  font-size: 10px;
  font-style: normal;
}
.order-card footer {
  display: flex;
  align-items: baseline;
  justify-content: flex-end;
  gap: 6px;
  margin-top: 9px;
  padding-top: 8px;
  border-top: 1px solid var(--line);
  color: var(--muted);
  font-size: 9px;
}
.order-card footer strong {
  color: var(--clay-dark);
  font-family: var(--font-display);
  font-size: 16px;
}
.tracking-card {
  width: min(100%, 430px);
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: #faf5ec;
}
.tracking-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.tracking-icon {
  display: grid;
  place-items: center;
  width: 27px;
  height: 27px;
  border-radius: 8px;
  background: var(--sage-soft);
  color: var(--sage-dark);
}
.tracking-head div {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 1px;
}
.tracking-head strong {
  font-size: 11px;
}
.tracking-head div span {
  color: var(--muted);
  font-size: 9px;
}
.tracking-head em {
  color: var(--sage-dark);
  font-size: 9px;
  font-style: normal;
}
.tracking-nodes {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 11px;
  padding-top: 10px;
  border-top: 1px dashed var(--line-strong);
}
.tracking-nodes li {
  display: grid;
  grid-template-columns: 9px 76px 1fr;
  align-items: baseline;
  gap: 4px;
  font-size: 9px;
}
.tracking-nodes i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #c7b8a5;
}
.tracking-nodes i.active {
  background: var(--clay);
  box-shadow: 0 0 0 3px rgba(180, 95, 67, 0.12);
}
.tracking-nodes span {
  color: var(--muted);
}
.tracking-nodes p {
  color: var(--ink-soft);
  line-height: 1.5;
}
.policy-card {
  width: min(100%, 430px);
  padding: 12px;
  border: 1px solid rgba(116, 128, 106, 0.25);
  border-radius: 14px;
  background: #f5f7ef;
}
.policy-card--warning {
  border-color: rgba(178, 130, 69, 0.28);
  background: #fbf4e7;
}
.policy-card--danger {
  border-color: rgba(181, 76, 62, 0.22);
  background: #fbf1ed;
}
.policy-head {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--sage-dark);
}
.policy-card--warning .policy-head { color: #7e5724; }
.policy-card--danger .policy-head { color: #8d352b; }
.policy-head strong {
  font-size: 11px;
}
.policy-head span {
  margin-left: auto;
  color: var(--muted);
  font-size: 9px;
}
.policy-card p {
  margin-top: 7px;
  color: var(--ink-soft);
  font-size: 10px;
  line-height: 1.6;
}
.policy-card small {
  display: block;
  margin-top: 5px;
  color: var(--muted);
  font-size: 9px;
  line-height: 1.6;
}
.case-card {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: #fffdf9;
  font-size: 9px;
  color: var(--muted);
}
.case-card strong {
  color: var(--ink-soft);
  font-size: 10px;
}
.case-card em {
  margin-left: auto;
  color: var(--amber);
  font-style: normal;
}
.msg-citations {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.msg-citations button {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  border: 1px solid var(--line);
  border-radius: 7px;
  background: transparent;
  color: var(--ink-soft);
  font-size: 9px;
  transition: background 0.2s ease;
}
.msg-citations button:hover {
  background: #f2e8db;
}
.msg-qa {
  display: flex;
}
.typing-bubble {
  display: flex;
  align-items: center;
  gap: 4px;
  min-width: 52px;
  min-height: 36px;
}
.typing-bubble i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--muted);
  animation: bounceDot 1.2s infinite ease-in-out;
}
.typing-bubble i:nth-child(2) { animation-delay: 0.15s; }
.typing-bubble i:nth-child(3) { animation-delay: 0.3s; }
.composer {
  flex: none;
  padding: 10px 17px 13px;
  border-top: 1px solid var(--line);
  background: rgba(251, 248, 242, 0.85);
}
.composer-box {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  padding: 6px 6px 6px 14px;
  border: 1px solid var(--line-strong);
  border-radius: 17px;
  background: #fffdf9;
  box-shadow: 0 7px 20px rgba(52, 37, 23, 0.05);
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}
.composer-box:focus-within {
  border-color: rgba(180, 95, 67, 0.45);
  box-shadow: 0 0 0 4px rgba(180, 95, 67, 0.07), 0 7px 20px rgba(52, 37, 23, 0.05);
}
.composer-box textarea {
  flex: 1;
  min-height: 33px;
  max-height: 144px;
  padding: 7px 0;
  border: 0;
  outline: none;
  resize: none;
  background: transparent;
  color: var(--ink);
  font-size: 12.5px;
  line-height: 1.55;
}
.composer-box textarea::placeholder {
  color: #b0a294;
}
.composer-send {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 35px;
  padding: 0 13px;
  border: 0;
  border-radius: 11px;
  background: var(--ink);
  color: #fcf3e5;
  font-size: 11px;
  transition: background 0.2s ease, opacity 0.2s ease;
}
.composer-send:hover:not(:disabled) {
  background: var(--clay-dark);
}
.composer-send:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}
.composer-hint {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 7px 3px 0;
  color: #aa9c8b;
  font-size: 8.5px;
}
.composer-hint span:first-child {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.chat-insight {
  display: flex;
  flex-direction: column;
  background: rgba(251, 248, 242, 0.9);
}
.insight-scroll {
  flex: 1;
  min-height: 0;
  padding: 17px 15px 20px;
  overflow-y: auto;
}
.insight-section + .insight-section {
  margin-top: 18px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
}
.insight-title h2 {
  font-size: 18px;
}
.profile-card {
  margin-top: 10px;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: rgba(255, 253, 249, 0.62);
}
.profile-top {
  display: flex;
  align-items: center;
  gap: 8px;
}
.profile-avatar {
  display: grid;
  place-items: center;
  width: 37px;
  height: 37px;
  border-radius: 50%;
  color: #fff8ef;
  font-family: var(--font-display);
  font-size: 15px;
  flex: none;
}
.profile-top div {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.profile-top strong {
  font-family: var(--font-display);
  font-size: 16px;
  font-weight: 600;
}
.profile-top div span {
  color: var(--muted);
  font-size: 9px;
}
.profile-orders {
  color: var(--clay);
  font-size: 9px;
  white-space: nowrap;
}
.profile-stats {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 6px;
  margin-top: 12px;
}
.profile-stats div {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px;
  border-radius: 9px;
  background: #f4ecdf;
}
.profile-stats span {
  color: var(--muted);
  font-size: 8.5px;
}
.profile-stats strong {
  font-family: var(--font-display);
  font-size: 16px;
  font-weight: 600;
  line-height: 1.2;
}
.profile-stats small {
  margin-left: 2px;
  color: var(--muted);
  font-family: var(--font-body);
  font-size: 8px;
  font-weight: 400;
}
.profile-prefs {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-top: 11px;
  font-size: 9px;
}
.profile-prefs > span {
  flex: none;
  padding-top: 3px;
  color: var(--muted);
}
.profile-prefs div {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.profile-prefs em {
  padding: 2px 6px;
  border-radius: 5px;
  background: #f1e8dc;
  color: var(--ink-soft);
  font-style: normal;
}
.profile-note {
  display: flex;
  align-items: flex-start;
  gap: 5px;
  margin-top: 10px;
  color: var(--muted);
  font-size: 8.5px;
  line-height: 1.5;
}
.profile-note .app-icon {
  margin-top: 2px;
}
.trace-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 10px;
}
.trace-item {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  padding: 8px;
  border-radius: 10px;
  background: rgba(255, 253, 249, 0.58);
  border: 1px solid var(--line);
}
.trace-index {
  color: var(--clay);
  font-family: var(--font-display);
  font-size: 10px;
  flex: none;
}
.trace-item div {
  flex: 1;
  min-width: 0;
}
.trace-item strong {
  display: block;
  color: var(--ink-soft);
  font-size: 9.5px;
  font-weight: 600;
}
.trace-item p {
  margin-top: 2px;
  color: var(--muted);
  font-size: 8.5px;
  line-height: 1.5;
}
.trace-item em {
  color: #b5a592;
  font-size: 8px;
  font-style: normal;
  white-space: nowrap;
}
.cite-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 10px;
}
.cite-list button {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  width: 100%;
  padding: 8px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: transparent;
  text-align: left;
  color: var(--ink-soft);
}
.cite-list button:hover {
  background: #fffdf9;
}
.cite-list button > span {
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  border-radius: 7px;
  background: var(--blue-soft);
  color: #41606f;
  flex: none;
}
.cite-list button div {
  flex: 1;
  min-width: 0;
}
.cite-list strong {
  display: block;
  font-size: 9.5px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.cite-list p {
  margin-top: 2px;
  color: var(--muted);
  font-size: 8.5px;
  line-height: 1.5;
}
.cite-list .app-icon:last-child {
  margin-top: 3px;
  color: var(--muted);
}
.insight-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 7px;
  margin-top: 10px;
  padding: 19px 12px;
  border-radius: 12px;
  background: rgba(244, 236, 223, 0.6);
  color: var(--muted);
  font-size: 9.5px;
  line-height: 1.7;
  text-align: center;
}
.insight-empty--soft {
  align-items: flex-start;
  text-align: left;
  padding: 13px;
}
.insight-empty--soft .app-icon {
  color: var(--clay);
}
.ticket-mini {
  margin-top: 10px;
  padding: 11px;
  border: 1px solid rgba(178, 130, 69, 0.25);
  border-radius: 12px;
  background: #fcf6ea;
}
.ticket-mini__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.ticket-mini__head code {
  color: var(--muted);
  font-size: 8.5px;
}
.ticket-mini strong {
  display: block;
  margin-top: 8px;
  font-size: 10.5px;
  line-height: 1.5;
}
.ticket-mini p {
  margin-top: 4px;
  color: var(--ink-soft);
  font-size: 9px;
  line-height: 1.6;
}
.ticket-mini__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 9px;
  margin-top: 8px;
  color: var(--muted);
  font-size: 8px;
}
.staff-form {
  margin-top: 9px;
}
.staff-form label {
  display: block;
  margin-bottom: 5px;
  color: var(--muted);
  font-size: 9px;
}
.staff-form textarea {
  width: 100%;
  min-height: 67px;
  padding: 9px;
  border: 1px solid var(--line);
  border-radius: 10px;
  outline: none;
  resize: vertical;
  background: #fffdf9;
  font-size: 10.5px;
  line-height: 1.6;
}
.staff-form textarea:focus {
  border-color: rgba(180, 95, 67, 0.45);
}
.staff-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 6px;
}
.staff-actions .btn {
  padding-left: 9px;
  padding-right: 9px;
}
.ticket-closed {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 10px;
  padding: 11px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #f8f3ea;
}
.ticket-closed > .app-icon {
  color: var(--sage);
}
.ticket-closed div {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 2px;
  font-size: 9.5px;
}
.ticket-closed strong {
  font-size: 10px;
  font-weight: 600;
}
.ticket-closed span {
  color: var(--muted);
  font-size: 8.5px;
}
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
@media (max-width: 1240px) {
  .chat-layout {
    grid-template-columns: 232px minmax(0, 1fr);
  }
  .chat-insight {
    display: none;
  }
}
@media (max-width: 1024px) {
  .chat-head p {
    display: none;
  }
  .chat-head {
    align-items: center;
    margin-bottom: 12px;
  }
  .chat-head h1 {
    font-size: 30px;
    margin-bottom: 0;
  }
}
@media (max-width: 840px) {
  .chat-layout {
    grid-template-columns: minmax(0, 1fr);
  }
  .session-col {
    position: absolute;
    top: 0;
    bottom: 0;
    left: 0;
    z-index: 40;
    width: min(286px, 84%);
    box-shadow: 24px 16px 60px rgba(22, 16, 10, 0.25);
    transform: translateX(-108%);
    transition: transform 0.28s cubic-bezier(0.22, 1, 0.36, 1);
  }
  .session-col.is-open {
    transform: translateX(0);
  }
  .session-close {
    display: inline-flex;
  }
  .session-scrim {
    display: block;
    position: absolute;
    inset: 0;
    z-index: 35;
    background: rgba(20, 15, 10, 0.36);
    backdrop-filter: blur(2px);
  }
  .stage-sessions-toggle {
    display: inline-flex;
  }
  .chat-welcome {
    grid-template-columns: minmax(0, 1fr);
  }
  .welcome-art {
    display: none;
  }
  .welcome-copy h2 {
    font-size: clamp(31px, 8.2vw, 43px);
  }
  .msg-stack {
    max-width: 86%;
  }
  .chat-head__tools {
    flex-wrap: wrap;
    justify-content: flex-end;
  }
}
@media (max-width: 640px) {
  .chat-head {
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
    margin-bottom: 10px;
  }
  .chat-head__tools {
    width: 100%;
  }
  .customer-pick {
    flex: 1;
    min-width: 0;
  }
  .select-shell select {
    max-width: 100%;
    min-width: 0;
    text-overflow: ellipsis;
  }
  .select-shell {
    min-width: 0;
  }
  .chat-layout {
    gap: 0;
  }
  .chat-stage {
    border-radius: 17px;
  }
  .stage-head {
    padding: 10px 12px;
  }
  .stage-title__line span,
  .stage-status .badge:first-child {
    display: none;
  }
  .stage-title p code {
    display: none;
  }
  .chat-scroll {
    padding: 14px 12px 4px;
  }
  .msg-stack {
    max-width: 91%;
  }
  .msg-products {
    grid-template-columns: 1fr;
  }
  .welcome-copy > p {
    font-size: 12px;
  }
  .suggestion-list {
    margin-top: 16px;
  }
  .suggestion-list button {
    font-size: 10.5px;
    padding: 9px 10px;
  }
  .composer {
    padding: 8px 10px 9px;
  }
  .composer-send span {
    display: none;
  }
  .composer-send {
    width: 34px;
    padding: 0;
    justify-content: center;
  }
  .composer-hint span:last-child {
    display: none;
  }
  .stage-title__line strong {
    font-size: 15px;
  }
}
</style>
