export const VIEW_META = {
  chat: { label: '智能服务台', short: '服务台', icon: 'message-square' },
  dashboard: { label: '服务看板', short: '看板', icon: 'layout-dashboard' },
  tickets: { label: '人工工单', short: '工单', icon: 'inbox' },
  qa: { label: '智能质检', short: '质检', icon: 'shield-check' },
  knowledge: { label: '知识中枢', short: '知识', icon: 'book-open' },
  catalog: { label: '商品陈列', short: '衣橱', icon: 'shopping-bag' },
  team: { label: '团队与权限', short: '团队', icon: 'users', adminOnly: true },
}

export const NAV_GROUPS = [
  { id: 'service', label: '服务台', en: 'SERVICE', items: ['chat', 'dashboard'] },
  { id: 'operations', label: '运营协同', en: 'OPERATIONS', items: ['tickets', 'qa'] },
  { id: 'brand', label: '品牌资产', en: 'BRAND', items: ['knowledge', 'catalog'] },
  { id: 'admin', label: '组织管理', en: 'ADMIN', items: ['team'], adminOnly: true },
]

export const ROLE_META = {
  admin: {
    label: '管理员',
    tone: 'clay',
    icon: 'shield-check',
    description: '管理团队成员与权限，可使用全部服务工作台并重置演示数据。',
  },
  operator: {
    label: '运营',
    tone: 'sage',
    icon: 'headset',
    description: '负责买家服务、人工协同、质检复核、知识维护与商品顾问。',
  },
}

export const AGENT_BY_INTENT = {
  product: { label: '商品顾问', icon: 'shopping-bag', tone: 'clay' },
  order: { label: '订单物流', icon: 'truck', tone: 'sage' },
  aftersales: { label: '售后专员', icon: 'rotate-ccw', tone: 'amber' },
  human: { label: '人工协同', icon: 'headset', tone: 'ink' },
  faq: { label: '知识服务', icon: 'book-open', tone: 'blue' },
  general: { label: '通用服务', icon: 'sparkles', tone: 'sand' },
}

export const TICKET_STATUS = {
  pending: { label: '待接入', tone: 'danger', icon: 'clock' },
  processing: { label: '处理中', tone: 'sage', icon: 'headset' },
  closed: { label: '已结单', tone: 'muted', icon: 'check' },
}

export const QA_STATUS = {
  pending: { label: '待复核', tone: 'warning' },
  confirmed: { label: '已复核', tone: 'sage' },
  rejected: { label: '已退回', tone: 'danger' },
}

export const QA_VERDICT = {
  优秀: { tone: 'sage' },
  通过: { tone: 'sage' },
  待复核: { tone: 'warning' },
  不合格: { tone: 'danger' },
}

export const QA_DIMENSIONS = [
  { key: 'accuracy', label: '准确性', hint: '事实、政策与知识依据' },
  { key: 'compliance', label: '合规性', hint: '不越界承诺，不泄露隐私' },
  { key: 'completeness', label: '完整性', hint: '关键信息与下一步是否齐全' },
  { key: 'empathy', label: '共情力', hint: '语气与情绪回应' },
  { key: 'resolution', label: '解决力', hint: '是否推动问题闭环' },
]

export const TOOL_LABELS = {
  search_products: '检索商品',
  get_product: '读取商品',
  check_stock: '核验库存',
  size_recommendation: '尺码建议',
  recommend_outfit: '搭配方案',
  lookup_coupon: '优惠券',
  get_orders: '订单查询',
  get_order: '订单详情',
  get_tracking: '物流轨迹',
  check_return_policy: '退货政策',
  create_return: '登记退货',
  retrieve_knowledge: '知识检索',
  create_ticket: '转人工工单',
  get_ticket: '读取工单',
  append_ticket_message: '同步工单',
}

export function agentInfo(intent, agent = '') {
  const info = AGENT_BY_INTENT[intent] || AGENT_BY_INTENT.general
  if (agent && agent.includes('人工')) return { ...info, label: '人工客服' }
  return info
}

export function roleInfo(role) {
  return ROLE_META[role] || { label: '成员', tone: 'muted', icon: 'user', description: '' }
}

export function initials(name, fallback = '织') {
  const text = String(name || '').trim()
  if (!text) return fallback
  return text.slice(0, 1)
}

export function formatPrice(value) {
  const number = Number(value || 0)
  return `¥${Number.isInteger(number) ? number : number.toFixed(2)}`
}

export function formatDateTime(value, { year = false, seconds = false } = {}) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  const y = date.getFullYear()
  const m = date.getMonth() + 1
  const d = date.getDate()
  const hh = String(date.getHours()).padStart(2, '0')
  const mm = String(date.getMinutes()).padStart(2, '0')
  const ss = String(date.getSeconds()).padStart(2, '0')
  return `${year ? `${y}年` : ''}${m}月${d}日 ${hh}:${mm}${seconds ? `:${ss}` : ''}`
}

export function formatShortDate(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return `${date.getMonth() + 1}月${date.getDate()}日`
}

export function formatClock(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return `${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
}

export function formatRelative(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  const diff = Date.now() - date.getTime()
  const minutes = Math.floor(diff / 60000)
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} 小时前`
  const days = Math.floor(hours / 24)
  if (days < 7) return `${days} 天前`
  return formatShortDate(value)
}

export function snippet(text, length = 72) {
  const value = String(text || '').replace(/\s+/g, ' ').trim()
  return value.length > length ? `${value.slice(0, length)}…` : value
}

export function todayText() {
  const now = new Date()
  const weekdays = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']
  return `${now.getFullYear()}年${now.getMonth() + 1}月${now.getDate()}日 · ${weekdays[now.getDay()]}`
}

export function greeting() {
  const hour = new Date().getHours()
  if (hour < 6) return '夜深了'
  if (hour < 11) return '早上好'
  if (hour < 14) return '中午好'
  if (hour < 18) return '下午好'
  return '晚上好'
}

export function average(values) {
  const numbers = values.map(Number).filter((value) => Number.isFinite(value))
  if (!numbers.length) return 0
  return numbers.reduce((sum, value) => sum + value, 0) / numbers.length
}

export function percent(part, total) {
  if (!total) return 0
  return Math.round((Number(part) / Number(total)) * 100)
}

export function parseHashQuery() {
  const query = String(window.location.hash || '').split('?')[1] || ''
  return Object.fromEntries(new URLSearchParams(query).entries())
}

export function normalizeSession(session) {
  return session?.session || session || null
}
