<script setup>
import { computed, onMounted, ref } from 'vue'
import { get } from '../api'
import {
  QA_STATUS,
  QA_VERDICT,
  TICKET_STATUS,
  formatClock,
  formatRelative,
  formatShortDate,
  formatPrice,
  initials,
  percent,
  snippet,
  todayText,
} from '../lib/ui'
import AppIcon from '../components/AppIcon.vue'
import ScoreRing from '../components/ScoreRing.vue'

const props = defineProps({
  routeQuery: { type: Object, default: () => ({}) },
  navigate: { type: Function, default: () => {} },
  status: { type: Object, default: null },
})
const emit = defineEmits(['refresh-status'])

const summary = ref(null)
const products = ref([])
const loading = ref(true)
const error = ref('')
const lastUpdated = ref(null)

const capabilities = [
  { label: '商品顾问', icon: 'shopping-bag', tone: 'clay', desc: '选款、面料、尺码与搭配建议' },
  { label: '订单物流', icon: 'truck', tone: 'sage', desc: '订单查询、物流轨迹与签收核对' },
  { label: '售后专员', icon: 'rotate-ccw', tone: 'amber', desc: '退换资格、政策与售后单闭环' },
  { label: '人工协同', icon: 'headset', tone: 'ink', desc: '工单转接、上下文同步与接力' },
  { label: '知识服务', icon: 'book-open', tone: 'blue', desc: '可追溯的知识检索与依据引用' },
  { label: '通用服务', icon: 'sparkles', tone: 'sand', desc: '品牌、门店与日常问询承接' },
]

const kpis = computed(() => {
  const data = summary.value
  if (!data) return []
  return [
    {
      label: '在管会话',
      value: data.conversations?.total ?? 0,
      unit: '段',
      icon: 'message-square',
      tone: 'clay',
      note: `AI 接待 ${data.conversations?.ai ?? 0} · 人工 ${data.conversations?.human ?? 0}`,
    },
    {
      label: '未完工单',
      value: data.tickets?.open ?? 0,
      unit: '张',
      icon: 'inbox',
      tone: 'amber',
      note: `待接入 ${data.tickets?.pending ?? 0} · 处理中 ${data.tickets?.processing ?? 0}`,
    },
    {
      label: '质检均分',
      value: (data.qa?.average_score ?? 0).toFixed(1),
      unit: '分',
      icon: 'shield-check',
      tone: 'sage',
      note: `待复核 ${data.qa?.pending ?? 0} 条 · 共 ${data.qa?.total ?? 0} 个样本`,
    },
    {
      label: '服务资产',
      value: (data.products ?? 0) + (data.knowledge ?? 0),
      unit: '项',
      icon: 'layers',
      tone: 'blue',
      note: `在架商品 ${data.products ?? 0} · 知识文档 ${data.knowledge ?? 0}`,
    },
  ]
})

const aiShare = computed(() => {
  const conversations = summary.value?.conversations
  if (!conversations?.total) return 0
  return percent(conversations.ai, conversations.total)
})

function ticketStatus(ticket) {
  return TICKET_STATUS[ticket.status] || { label: ticket.status || '工单', tone: 'muted' }
}

function priorityTone(priority) {
  if (priority === '紧急') return 'danger'
  if (priority === '高') return 'warning'
  return 'muted'
}

function verdictTone(verdict) {
  return QA_VERDICT[verdict]?.tone || 'muted'
}

function reviewStatus(sample) {
  return QA_STATUS[sample.status] || { label: sample.status || '待复核', tone: 'muted' }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [dashboard, productData] = await Promise.all([
      get('/dashboard/summary'),
      get('/products?limit=3'),
    ])
    summary.value = dashboard
    products.value = productData.products || []
    lastUpdated.value = new Date()
    emit('refresh-status')
  } catch (err) {
    error.value = err.message || '看板数据加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="dashboard-view">
    <header class="page-head">
      <div>
        <div class="eyebrow"><AppIcon name="layout-dashboard" :size="12" /> SERVICE PULSE</div>
        <h1>服务看板</h1>
        <p>把每一个被问起的问题，都放进同一幅画面里：正在发生什么、谁在接力、哪里还需要一双人的眼睛。</p>
      </div>
      <div class="page-head-side">
        <span class="date-chip"><AppIcon name="calendar" :size="13" /> {{ todayText() }}</span>
        <div class="refresh-row">
          <span v-if="lastUpdated" class="updated-at">更新于 {{ formatClock(lastUpdated) }}</span>
          <button class="btn btn-outline btn-sm" type="button" :disabled="loading" @click="load">
            <AppIcon name="refresh" :size="14" />
            刷新
          </button>
        </div>
      </div>
    </header>

    <div v-if="error" class="state-box panel">
      <span class="state-icon"><AppIcon name="alert" :size="22" /></span>
      <strong>{{ error }}</strong>
      <span>看板数据暂时没有接上，点击重试。</span>
      <button class="btn btn-primary btn-sm" type="button" @click="load">重新加载</button>
    </div>

    <template v-else>
      <div v-if="loading" class="kpi-grid">
        <div v-for="item in 4" :key="item" class="kpi-card panel">
          <span class="skeleton kpi-skeleton-icon" />
          <span class="skeleton kpi-skeleton-line" />
          <span class="skeleton kpi-skeleton-value" />
          <span class="skeleton kpi-skeleton-line kpi-skeleton-line--short" />
        </div>
      </div>
      <div v-else-if="summary" class="kpi-grid">
        <article v-for="item in kpis" :key="item.label" class="kpi-card panel">
          <div class="kpi-top">
            <span class="kpi-icon" :class="`kpi-icon--${item.tone}`"><AppIcon :name="item.icon" :size="18" /></span>
            <span class="kpi-label">{{ item.label }}</span>
          </div>
          <div class="kpi-value">
            {{ item.value }}<small>{{ item.unit }}</small>
          </div>
          <p class="kpi-note">{{ item.note }}</p>
        </article>
      </div>

      <template v-if="summary">
        <div class="dashboard-grid">
          <section class="panel dash-panel sessions-panel">
            <div class="dash-panel__head">
              <div>
                <span class="section-kicker">LIVE CONVERSATIONS</span>
                <h2 class="section-title">最近会话</h2>
              </div>
              <button class="btn btn-ghost btn-sm" type="button" @click="props.navigate('chat')">
                打开服务台 <AppIcon name="arrow-right" :size="14" />
              </button>
            </div>
            <div v-if="summary.recent_sessions?.length" class="session-rows">
              <button
                v-for="item in summary.recent_sessions"
                :key="item.session_id"
                class="dash-session"
                type="button"
                @click="props.navigate('chat', { session: item.session_id })"
              >
                <span
                  class="dash-avatar"
                  :style="{ background: item.customer_id === 'C1002' ? '#C68E6A' : item.customer_id === 'C1003' ? '#B58B9A' : '#8A9A7B' }"
                >
                  {{ initials(item.customer_name) }}
                </span>
                <span class="dash-session__main">
                  <span class="dash-session__top">
                    <strong>{{ item.customer_name }}</strong>
                    <em :class="item.status === 'human' ? 'is-human' : 'is-ai'">
                      {{ item.status === 'human' ? '人工处理中' : 'AI 服务中' }}
                    </em>
                  </span>
                  <span class="dash-session__title">{{ item.title }}</span>
                  <span class="dash-session__preview">{{ item.last_message || '等待第一条消息' }}</span>
                </span>
                <time>{{ formatRelative(item.last_active_at) }}</time>
              </button>
            </div>
            <div v-else class="state-box">
              <strong>还没有会话</strong>
              <span>从服务台开始第一段对话。</span>
            </div>
          </section>

          <section class="panel dash-panel qa-panel">
            <div class="dash-panel__head">
              <div>
                <span class="section-kicker">QUALITY WATCH</span>
                <h2 class="section-title">质检脉搏</h2>
              </div>
              <button class="btn btn-ghost btn-sm" type="button" @click="props.navigate('qa')">
                进入质检 <AppIcon name="arrow-right" :size="14" />
              </button>
            </div>
            <div class="qa-summary">
              <ScoreRing :score="summary.qa?.average_score || 0" :size="112" :stroke="8" />
              <div class="qa-summary__copy">
                <span class="section-kicker">AVERAGE SCORE</span>
                <strong>本轮平均分</strong>
                <p>规则引擎 70% + 模型复核 30%，有问题的对话会被自动标记，等待人工确认。</p>
                <div class="qa-pills">
                  <span class="badge badge--warning">待复核 {{ summary.qa?.pending ?? 0 }}</span>
                  <span class="badge badge--sage">已复核 {{ summary.qa?.confirmed ?? 0 }}</span>
                </div>
              </div>
            </div>
            <div v-if="summary.recent_qa?.length" class="qa-rows">
              <button
                v-for="sample in summary.recent_qa.slice(0, 3)"
                :key="sample.id"
                type="button"
                class="qa-row"
                @click="props.navigate('qa', { sample: sample.id })"
              >
                <span class="qa-score" :class="`qa-score--${verdictTone(sample.verdict)}`">
                  {{ Number(sample.total_score || 0).toFixed(1) }}
                </span>
                <span class="qa-row__main">
                  <strong>{{ sample.customer_name }} · {{ sample.verdict }}</strong>
                  <em>{{ snippet(sample.summary, 48) }}</em>
                </span>
                <span class="badge" :class="`badge--${reviewStatus(sample).tone}`">
                  {{ reviewStatus(sample).label }}
                </span>
              </button>
            </div>
          </section>

          <section class="panel dash-panel tickets-panel">
            <div class="dash-panel__head">
              <div>
                <span class="section-kicker">HUMAN HANDOFF</span>
                <h2 class="section-title">人工工单</h2>
              </div>
              <button class="btn btn-ghost btn-sm" type="button" @click="props.navigate('tickets')">
                打开工单台 <AppIcon name="arrow-right" :size="14" />
              </button>
            </div>
            <div v-if="summary.recent_tickets?.length" class="ticket-rows">
              <button
                v-for="ticket in summary.recent_tickets"
                :key="ticket.id"
                class="dash-ticket"
                type="button"
                @click="props.navigate('tickets', { ticket: ticket.id })"
              >
                <span class="ticket-avatar">{{ initials(ticket.customer_name) }}</span>
                <span class="dash-ticket__main">
                  <span class="dash-ticket__top">
                    <strong>{{ ticket.subject }}</strong>
                    <span class="badge" :class="`badge--${ticketStatus(ticket).tone}`">
                      {{ ticketStatus(ticket).label }}
                    </span>
                  </span>
                  <span class="dash-ticket__meta">
                    {{ ticket.ticket_no }} · {{ ticket.customer_name }} · {{ ticket.assignee || '待接入' }}
                  </span>
                </span>
                <span class="priority" :class="`priority--${priorityTone(ticket.priority)}`">
                  {{ ticket.priority }}
                </span>
              </button>
            </div>
            <div v-else class="state-box">
              <strong>没有待处理工单</strong>
              <span>AI 正在独立承接当前会话。</span>
            </div>
            <div v-if="summary.recent_returns?.length" class="return-strip">
              <span class="section-kicker">AFTER-SALES</span>
              <div>
                <span v-for="item in summary.recent_returns.slice(0, 3)" :key="item.id" class="return-chip">
                  {{ item.return_no }} · {{ item.status }}
                </span>
              </div>
            </div>
          </section>

          <section class="panel dash-panel shop-panel">
            <div class="dash-panel__head">
              <div>
                <span class="section-kicker">THIS SEASON</span>
                <h2 class="section-title">本季衣橱</h2>
              </div>
              <button class="btn btn-ghost btn-sm" type="button" @click="props.navigate('catalog')">
                查看商品 <AppIcon name="arrow-right" :size="14" />
              </button>
            </div>
            <div class="shop-strip">
              <button
                v-for="product in products"
                :key="product.id"
                type="button"
                class="shop-item"
                @click="props.navigate('catalog')"
              >
                <span class="shop-item__image">
                  <img :src="product.image" :alt="product.name" />
                  <em v-if="product.tag">{{ product.tag }}</em>
                </span>
                <span class="shop-item__copy">
                  <strong>{{ product.name }}</strong>
                  <span>{{ product.category }}</span>
                  <b>{{ formatPrice(product.price) }}</b>
                </span>
              </button>
            </div>
            <div class="shop-note">
              <AppIcon name="sparkles" :size="15" />
              <p>每件商品都带着面料、尺码与库存档案，能直接进入对话被检索与推荐。</p>
            </div>
          </section>
        </div>

        <section class="capability-band panel">
          <div class="capability-intro">
            <span class="section-kicker">AGENT ENSEMBLE</span>
            <h2 class="section-title">一支懂衣服的服务团队</h2>
            <p>由 LangGraph 将六类角色织成一条可追溯的服务链路，按问题自动分工，也允许人类随时接手。</p>
            <span class="llm-state">
              <i :class="{ offline: !summary.llm?.enabled }" />
              {{ summary.llm?.enabled ? `在线模型 · ${summary.llm.model}` : '离线规则引擎 · 可配置 DeepSeek' }}
            </span>
          </div>
          <div class="capability-grid">
            <article v-for="item in capabilities" :key="item.label" class="capability-item">
              <span class="capability-icon" :class="`capability-icon--${item.tone}`">
                <AppIcon :name="item.icon" :size="17" />
              </span>
              <div>
                <strong>{{ item.label }}</strong>
                <p>{{ item.desc }}</p>
              </div>
            </article>
          </div>
        </section>
      </template>
    </template>
  </div>
</template>

<style scoped>
.dashboard-view {
  padding-bottom: 10px;
}
.date-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--muted);
  font-size: 10px;
  letter-spacing: 0.04em;
}
.refresh-row {
  display: flex;
  align-items: center;
  gap: 9px;
}
.updated-at {
  color: var(--muted);
  font-size: 9px;
}
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 14px;
}
.kpi-card {
  min-width: 0;
  padding: 16px 17px 14px;
  border-radius: 17px;
}
.kpi-top {
  display: flex;
  align-items: center;
  gap: 8px;
}
.kpi-icon {
  display: grid;
  place-items: center;
  width: 33px;
  height: 33px;
  border-radius: 10px;
}
.kpi-icon--clay { background: var(--clay-soft); color: var(--clay-dark); }
.kpi-icon--amber { background: var(--amber-soft); color: #8c642e; }
.kpi-icon--sage { background: var(--sage-soft); color: var(--sage-dark); }
.kpi-icon--blue { background: var(--blue-soft); color: #41606f; }
.kpi-label {
  color: var(--muted);
  font-size: 10px;
  letter-spacing: 0.05em;
}
.kpi-value {
  margin-top: 15px;
  font-family: var(--font-display);
  font-size: 38px;
  font-weight: 500;
  line-height: 1;
  letter-spacing: -0.04em;
  color: var(--ink);
}
.kpi-value small {
  margin-left: 4px;
  color: var(--muted);
  font-family: var(--font-body);
  font-size: 10px;
  letter-spacing: 0;
}
.kpi-note {
  margin-top: 9px;
  color: var(--muted);
  font-size: 9.5px;
  line-height: 1.5;
}
.kpi-skeleton-icon { display: block; width: 33px; height: 33px; border-radius: 10px; }
.kpi-skeleton-line { display: block; width: 42%; height: 10px; margin-top: 16px; }
.kpi-skeleton-value { display: block; width: 56%; height: 32px; margin-top: 12px; }
.kpi-skeleton-line--short { width: 66%; margin-top: 11px; }
.dashboard-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.27fr) minmax(290px, 0.73fr);
  gap: 14px;
}
.dash-panel {
  min-width: 0;
  padding: 19px;
  border-radius: 19px;
}
.dash-panel__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 11px;
  margin-bottom: 12px;
}
.dash-panel__head .btn {
  flex: none;
  margin-top: 2px;
}
.sessions-rows,
.session-rows {
  display: flex;
  flex-direction: column;
}
.dash-session {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 11px 5px;
  border: 0;
  border-bottom: 1px solid var(--line);
  background: transparent;
  text-align: left;
  color: var(--ink);
}
.dash-session:last-child { border-bottom: 0; }
.dash-session:hover { background: rgba(244, 236, 223, 0.5); }
.dash-avatar,
.ticket-avatar {
  display: grid;
  place-items: center;
  flex: none;
  width: 35px;
  height: 35px;
  border-radius: 50%;
  color: #fff9ee;
  font-family: var(--font-display);
  font-size: 14px;
}
.dash-session__main {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.dash-session__top {
  display: flex;
  align-items: center;
  gap: 6px;
}
.dash-session__top strong {
  font-size: 11.5px;
  font-weight: 600;
}
.dash-session__top em {
  padding: 2px 6px;
  border-radius: 5px;
  font-size: 8px;
  font-style: normal;
}
.dash-session__top em.is-ai { background: var(--sage-soft); color: var(--sage-dark); }
.dash-session__top em.is-human { background: var(--amber-soft); color: #7e5724; }
.dash-session__title {
  overflow: hidden;
  color: var(--ink-soft);
  font-size: 10.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.dash-session__preview {
  overflow: hidden;
  color: var(--muted);
  font-size: 9.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.dash-session > time {
  flex: none;
  align-self: flex-start;
  padding-top: 2px;
  color: #ad9d8b;
  font-size: 8.5px;
}
.qa-summary {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 3px 0 15px;
}
.qa-summary__copy {
  min-width: 0;
}
.qa-summary__copy > strong {
  display: block;
  margin-top: 3px;
  font-family: var(--font-display);
  font-size: 18px;
  font-weight: 600;
}
.qa-summary__copy p {
  margin-top: 5px;
  color: var(--muted);
  font-size: 9.5px;
  line-height: 1.55;
}
.qa-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 8px;
}
.qa-rows {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding-top: 11px;
  border-top: 1px solid var(--line);
}
.qa-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 8px 3px;
  border: 0;
  border-radius: 9px;
  background: transparent;
  text-align: left;
  color: var(--ink);
}
.qa-row:hover { background: rgba(244, 236, 223, 0.55); }
.qa-score {
  display: grid;
  place-items: center;
  flex: none;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  font-family: var(--font-display);
  font-size: 14px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.qa-score--sage { background: var(--sage-soft); color: var(--sage-dark); }
.qa-score--warning { background: var(--amber-soft); color: #7e5724; }
.qa-score--danger { background: var(--danger-soft); color: #8d352b; }
.qa-row__main {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.qa-row__main strong {
  font-size: 10.5px;
  font-weight: 600;
}
.qa-row__main em {
  overflow: hidden;
  color: var(--muted);
  font-size: 9px;
  font-style: normal;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ticket-rows {
  display: flex;
  flex-direction: column;
  gap: 0;
}
.dash-ticket {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  width: 100%;
  padding: 11px 4px;
  border: 0;
  border-bottom: 1px solid var(--line);
  background: transparent;
  text-align: left;
  color: var(--ink);
}
.dash-ticket:last-child { border-bottom: 0; }
.dash-ticket:hover { background: rgba(244, 236, 223, 0.5); }
.ticket-avatar {
  width: 31px;
  height: 31px;
  background: #a98f76;
  font-size: 12px;
}
.dash-ticket__main {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.dash-ticket__top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}
.dash-ticket__top strong {
  font-size: 11px;
  font-weight: 500;
  line-height: 1.5;
}
.dash-ticket__meta {
  color: var(--muted);
  font-size: 8.5px;
  font-variant-numeric: tabular-nums;
}
.priority {
  flex: none;
  padding: 2px 5px;
  border-radius: 4px;
  font-size: 8px;
  white-space: nowrap;
}
.priority--danger { background: var(--danger-soft); color: #8d352b; }
.priority--warning { background: var(--amber-soft); color: #7e5724; }
.priority--muted { background: #ede5da; color: var(--ink-soft); }
.return-strip {
  margin-top: 10px;
  padding-top: 11px;
  border-top: 1px dashed var(--line-strong);
}
.return-strip > div {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 7px;
}
.return-chip {
  padding: 4px 7px;
  border-radius: 6px;
  background: #f2e8da;
  color: var(--ink-soft);
  font-size: 8.5px;
  font-variant-numeric: tabular-nums;
}
.shop-strip {
  display: grid;
  grid-template-columns: 1fr;
  gap: 8px;
}
.shop-item {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  padding: 7px;
  border: 1px solid var(--line);
  border-radius: 13px;
  background: rgba(255, 253, 249, 0.6);
  text-align: left;
  color: var(--ink);
  transition: border-color 0.2s ease, transform 0.2s ease;
}
.shop-item:hover {
  border-color: rgba(180, 95, 67, 0.28);
  transform: translateX(2px);
}
.shop-item__image {
  position: relative;
  flex: none;
  width: 53px;
  height: 65px;
  overflow: hidden;
  border-radius: 9px;
  background: var(--paper-deep);
}
.shop-item__image img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.shop-item__image em {
  position: absolute;
  left: 4px;
  top: 4px;
  padding: 2px 4px;
  border-radius: 4px;
  background: rgba(255, 252, 247, 0.86);
  color: var(--ink-soft);
  font-size: 6.5px;
  font-style: normal;
  white-space: nowrap;
}
.shop-item__copy {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}
.shop-item__copy strong {
  overflow: hidden;
  font-family: var(--font-display);
  font-size: 14px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.shop-item__copy span {
  color: var(--muted);
  font-size: 8.5px;
}
.shop-item__copy b {
  margin-top: 2px;
  color: var(--clay-dark);
  font-family: var(--font-display);
  font-size: 13px;
  font-weight: 600;
}
.shop-note {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin-top: 11px;
  padding: 10px;
  border-radius: 11px;
  background: #f4ecdf;
  color: var(--muted);
  font-size: 9px;
  line-height: 1.55;
}
.shop-note .app-icon {
  color: var(--clay);
  flex: none;
  margin-top: 1px;
}
.qa-panel,
.shop-panel {
  align-self: start;
}
.capability-band {
  display: grid;
  grid-template-columns: minmax(220px, 0.7fr) minmax(0, 1.3fr);
  gap: 24px;
  margin-top: 14px;
  padding: 21px 22px;
  border-radius: 19px;
}
.capability-intro h2 {
  margin-top: 7px;
}
.capability-intro p {
  margin-top: 8px;
  color: var(--muted);
  font-size: 10.5px;
  line-height: 1.75;
}
.llm-state {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-top: 13px;
  padding: 5px 8px;
  border-radius: 6px;
  background: #f1e7d9;
  color: var(--ink-soft);
  font-size: 8.5px;
}
.llm-state i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--sage);
}
.llm-state i.offline { background: var(--amber); }
.capability-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px 14px;
}
.capability-item {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}
.capability-icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 32px;
  height: 32px;
  border-radius: 10px;
}
.capability-icon--clay { background: var(--clay-soft); color: var(--clay-dark); }
.capability-icon--sage { background: var(--sage-soft); color: var(--sage-dark); }
.capability-icon--amber { background: var(--amber-soft); color: #8c642e; }
.capability-icon--ink { background: #e9dfd3; color: var(--ink-soft); }
.capability-icon--blue { background: var(--blue-soft); color: #41606f; }
.capability-icon--sand { background: #f1e7d5; color: #90754c; }
.capability-item strong {
  display: block;
  font-size: 10.5px;
  font-weight: 600;
}
.capability-item p {
  margin-top: 3px;
  color: var(--muted);
  font-size: 9px;
  line-height: 1.55;
}
@media (max-width: 1240px) {
  .kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .dashboard-grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .qa-panel,
  .shop-panel {
    align-self: stretch;
  }
  .shop-strip {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .shop-item {
    flex-direction: column;
    align-items: stretch;
  }
  .shop-item__image {
    width: 100%;
    height: 140px;
  }
  .capability-band {
    grid-template-columns: minmax(0, 1fr);
    gap: 16px;
  }
  .capability-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
@media (max-width: 760px) {
  .kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 9px;
  }
  .kpi-card {
    padding: 12px 12px 11px;
  }
  .kpi-value {
    font-size: 30px;
    margin-top: 11px;
  }
  .kpi-note {
    font-size: 8.5px;
  }
  .shop-strip {
    grid-template-columns: 1fr;
  }
  .shop-item {
    flex-direction: row;
    align-items: center;
  }
  .shop-item__image {
    width: 53px;
    height: 65px;
  }
  .capability-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .qa-summary {
    gap: 12px;
  }
  .dash-panel {
    padding: 15px;
  }
}
@media (max-width: 520px) {
  .kpi-grid {
    grid-template-columns: 1fr;
  }
  .capability-grid {
    grid-template-columns: 1fr;
  }
  .qa-summary {
    align-items: flex-start;
    flex-direction: column;
  }
  .capability-band {
    padding: 17px;
  }
  .page-head-side {
    align-items: flex-start;
  }
}
</style>
