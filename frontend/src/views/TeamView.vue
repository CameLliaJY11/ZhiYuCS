<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { get, patch, post } from '../api'
import { authState } from '../lib/auth'
import { formatDateTime, formatRelative, initials, roleInfo } from '../lib/ui'
import { toast } from '../lib/toast'
import AppIcon from '../components/AppIcon.vue'

const ROLE_OPTIONS = [
  { value: 'admin', ...roleInfo('admin'), summary: '成员、权限与全部工作台' },
  { value: 'operator', ...roleInfo('operator'), summary: '服务、工单、质检与内容运营' },
]

const EVENT_VISUALS = {
  login_success: { icon: 'log-in', tone: 'sage' },
  login_failed: { icon: 'alert', tone: 'clay' },
  logout: { icon: 'log-out', tone: 'muted' },
  member_created: { icon: 'user-plus', tone: 'sage' },
  member_updated: { icon: 'sliders', tone: 'amber' },
  demo_reset: { icon: 'refresh', tone: 'blue' },
}

const EMAIL_RE = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/

const loading = ref(true)
const refreshing = ref(false)
const error = ref('')
const overview = ref(null)

const tenant = computed(() => overview.value?.tenant || null)
const users = computed(() => overview.value?.users || [])
const events = computed(() => overview.value?.events || [])
const counts = computed(
  () => overview.value?.counts || { total: 0, active: 0, admins: 0, operators: 0 },
)
const userId = computed(() => authState.user?.id)
const activeAdminCount = computed(
  () => users.value.filter((member) => member.role === 'admin' && member.is_active).length,
)
const stats = computed(() => [
  { label: '成员总数', value: counts.value.total, hint: '当前门店账号', icon: 'users' },
  { label: '启用中', value: counts.value.active, hint: '可登录成员', icon: 'user-check' },
  { label: '管理员', value: counts.value.admins, hint: '可管理团队与权限', icon: 'shield-check' },
  { label: '运营', value: counts.value.operators, hint: '服务与内容运营', icon: 'headset' },
])

const modal = reactive({ open: false, mode: 'create', member: null })
const form = reactive({ name: '', email: '', role: 'operator', is_active: true, password: '' })
const saving = ref(false)
const formError = ref('')
const showPassword = ref(false)
const nameInput = ref(null)
const created = ref(null)

const editingSelf = computed(
  () => modal.mode === 'edit' && modal.member?.id === userId.value,
)
const modalKicker = computed(() => {
  if (created.value) return 'MEMBER CREATED · 已创建'
  return modal.mode === 'create' ? 'NEW MEMBER · 新成员' : 'MEMBER PROFILE · 成员档案'
})
const modalTitle = computed(() => {
  if (created.value) return '成员已创建'
  return modal.mode === 'create' ? '邀请团队成员' : '编辑成员'
})
const submitLabel = computed(() => (modal.mode === 'create' ? '创建成员' : '保存修改'))

function eventVisual(code) {
  return EVENT_VISUALS[code] || { icon: 'history', tone: 'muted' }
}

async function load({ live = false } = {}) {
  if (!authState.user) return
  if (live) refreshing.value = true
  else loading.value = true
  error.value = ''
  try {
    overview.value = await get('/admin/team')
  } catch (problem) {
    const message = problem?.message || '读取团队信息失败，请稍后重试'
    if (live) toast(message, 'error')
    else error.value = message
  } finally {
    loading.value = false
    refreshing.value = false
  }
}

function canToggle(member) {
  if (member.id === userId.value) return false
  if (member.is_active && member.role === 'admin' && activeAdminCount.value <= 1) return false
  return true
}

function toggleTitle(member) {
  if (!canToggle(member)) return '每个门店至少保留一位启用中的管理员'
  return member.is_active ? '停用后该成员会立即退出登录' : '允许该成员重新登录'
}

function lockBody() {
  document.body.classList.add('modal-open')
}

function unlockBody() {
  document.body.classList.remove('modal-open')
}

function focusName() {
  nextTick(() => nameInput.value?.focus())
}

function openCreate() {
  modal.mode = 'create'
  modal.member = null
  Object.assign(form, {
    name: '',
    email: '',
    role: 'operator',
    is_active: true,
    password: '',
  })
  created.value = null
  formError.value = ''
  showPassword.value = false
  modal.open = true
  lockBody()
  focusName()
}

function openEdit(member) {
  modal.mode = 'edit'
  modal.member = member
  Object.assign(form, {
    name: member.name,
    email: member.email,
    role: member.role,
    is_active: Boolean(member.is_active),
    password: '',
  })
  created.value = null
  formError.value = ''
  showPassword.value = false
  modal.open = true
  lockBody()
  focusName()
}

function closeModal() {
  if (saving.value) return
  modal.open = false
  created.value = null
  formError.value = ''
  unlockBody()
}

function handleEscape(event) {
  if (event.key === 'Escape' && modal.open) closeModal()
}

function pickFrom(set) {
  const buffer = new Uint32Array(1)
  if (window.crypto?.getRandomValues) window.crypto.getRandomValues(buffer)
  else buffer[0] = Math.floor(Math.random() * 2 ** 32)
  return set[buffer[0] % set.length]
}

function generatePassword() {
  const letters = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
  const digits = '23456789'
  const parts = ['Zy']
  for (let index = 0; index < 6; index += 1) parts.push(pickFrom(letters))
  for (let index = 0; index < 2; index += 1) parts.push(pickFrom(digits))
  parts.push('!')
  form.password = parts.join('')
  showPassword.value = true
  formError.value = ''
  toast('已生成随机密码，保存前请先复制')
}

function passwordProblem(value) {
  const text = String(value || '')
  if (text.length < 8) return '密码至少需要 8 位'
  if (!/\p{L}/u.test(text) || !/\d/.test(text)) return '密码需同时包含字母和数字'
  if (new TextEncoder().encode(text).length > 72) return '密码过长（最多 72 字节）'
  return ''
}

function validateForm() {
  const name = form.name.trim()
  if (name.length < 2 || name.length > 20) return '成员姓名需为 2-20 个字符'
  if (modal.mode === 'create') {
    if (!EMAIL_RE.test(form.email.trim())) return '请输入有效的邮箱地址'
    const problem = passwordProblem(form.password)
    if (problem) return problem
  } else if (form.password) {
    const problem = passwordProblem(form.password)
    if (problem) return problem
  }
  return ''
}

function buildEditPayload() {
  const payload = {}
  const name = form.name.trim()
  if (name !== modal.member.name) payload.name = name
  if (!editingSelf.value) {
    if (form.role !== modal.member.role) payload.role = form.role
    if (Boolean(form.is_active) !== Boolean(modal.member.is_active)) {
      payload.is_active = Boolean(form.is_active)
    }
  }
  if (form.password) payload.password = form.password
  return payload
}

async function submitForm() {
  formError.value = ''
  const problem = validateForm()
  if (problem) {
    formError.value = problem
    return
  }

  if (modal.mode === 'create') {
    const name = form.name.trim()
    const email = form.email.trim().toLowerCase()
    const role = form.role
    const password = form.password
    saving.value = true
    try {
      await post('/admin/team', { name, email, role, password })
      created.value = { name, email, role, password }
      toast('成员已创建，请转交登录信息')
      await load({ live: true })
    } catch (error) {
      formError.value = error?.message || '创建成员失败，请稍后重试'
    } finally {
      saving.value = false
    }
    return
  }

  const payload = buildEditPayload()
  if (!Object.keys(payload).length) {
    formError.value = '没有需要保存的修改'
    return
  }

  const target = modal.member
  const notes = []
  if (payload.password) notes.push('密码已重置')
  if (payload.role && payload.role !== target.role) notes.push('角色已调整')
  if (typeof payload.is_active === 'boolean' && payload.is_active !== Boolean(target.is_active)) {
    notes.push(payload.is_active ? '账号已启用' : '账号已停用')
  }
  saving.value = true
  try {
    await patch(`/admin/team/${target.id}`, payload)
    closeModal()
    toast(
      notes.length
        ? `成员信息已更新，${notes.join('，')}。该成员需要重新登录`
        : '成员信息已更新',
    )
    await load({ live: true })
  } catch (error) {
    formError.value = error?.message || '保存失败，请稍后重试'
  } finally {
    saving.value = false
  }
}

async function toggleActive(member) {
  if (!canToggle(member)) return
  const nextActive = !member.is_active
  if (!nextActive) {
    const confirmed = window.confirm(
      `停用「${member.name}」后，该成员会立即退出登录。确定停用吗？`,
    )
    if (!confirmed) return
  }
  try {
    await patch(`/admin/team/${member.id}`, { is_active: nextActive })
    toast(
      nextActive
        ? `已启用 ${member.name}，对方现在可以重新登录`
        : `已停用 ${member.name}，该成员的当前登录已失效`,
    )
    await load({ live: true })
  } catch (error) {
    toast(error?.message || '操作失败，请稍后重试', 'error')
  }
}

async function copyText(text, label) {
  try {
    if (!navigator.clipboard?.writeText) throw new Error('clipboard unavailable')
    await navigator.clipboard.writeText(text)
    toast(`${label}已复制`)
    return
  } catch {
    const area = document.createElement('textarea')
    area.value = text
    area.setAttribute('readonly', '')
    area.style.position = 'fixed'
    area.style.opacity = '0'
    document.body.appendChild(area)
    area.select()
    const copied = document.execCommand?.('copy')
    area.remove()
    toast(copied ? `${label}已复制` : '复制失败，请手动选择复制', copied ? 'success' : 'error')
  }
}

onMounted(() => {
  window.addEventListener('keydown', handleEscape)
  load()
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleEscape)
  unlockBody()
})
</script>

<template>
  <div class="team-view">
    <div class="page-head">
      <div>
        <div class="eyebrow">
          <AppIcon name="users" :size="13" />
          TEAM &amp; ACCESS
        </div>
        <h1>团队与权限</h1>
        <p>
          每个门店都有自己的成员与数据边界。邀请伙伴、分配管理员或运营角色；所有账号活动都会留痕，变更即时生效。
        </p>
      </div>
      <div class="page-head-side team-actions">
        <button
          class="btn btn-outline"
          type="button"
          :disabled="loading || refreshing"
          @click="load({ live: true })"
        >
          <AppIcon name="refresh" :size="15" :class="{ spin: refreshing }" />
          {{ refreshing ? '同步中…' : '刷新' }}
        </button>
        <button class="btn btn-primary" type="button" @click="openCreate">
          <AppIcon name="user-plus" :size="15" />
          邀请成员
        </button>
      </div>
    </div>

    <div v-if="loading && !overview" class="panel-solid team-loading">
      <div class="state-box">
        <span class="state-icon"><AppIcon name="refresh" :size="22" class="spin" /></span>
        <strong>正在读取团队与审计记录…</strong>
      </div>
    </div>

    <div v-else-if="error && !overview" class="panel-solid team-loading">
      <div class="state-box">
        <span class="state-icon"><AppIcon name="alert" :size="22" /></span>
        <strong>{{ error }}</strong>
        <button class="btn btn-sm btn-outline" type="button" @click="load()">重新加载</button>
      </div>
    </div>

    <template v-else>
      <section class="team-hero">
        <div class="team-hero__main">
          <span class="tenant-seal">织</span>
          <div>
            <div class="team-hero__eyebrow">
              TENANT WORKSPACE
              <template v-if="tenant?.id"> · {{ tenant.id }}</template>
            </div>
            <h2>{{ tenant?.name || '织语门店' }}</h2>
            <p>
              {{ tenant?.city || '—' }} · {{ tenant?.plan || '品牌门店' }}门店
              <span class="hero-separator">/</span>
              账号与业务数据仅限本店成员访问
            </p>
          </div>
        </div>

        <div class="team-stats">
          <div v-for="stat in stats" :key="stat.label" class="team-stat">
            <span class="team-stat__icon"><AppIcon :name="stat.icon" :size="16" /></span>
            <div>
              <strong>{{ stat.value }}</strong>
              <span class="team-stat__label">{{ stat.label }}</span>
              <small>{{ stat.hint }}</small>
            </div>
          </div>
        </div>
      </section>

      <div class="team-grid">
        <section class="panel-solid member-panel">
          <div class="panel-head">
            <div>
              <div class="section-kicker">MEMBERS</div>
              <h3 class="section-title">门店成员</h3>
              <p>共 {{ counts.total }} 位成员，其中 {{ counts.active }} 位启用中。</p>
            </div>
            <span class="badge badge--outline">
              <AppIcon name="lock" :size="11" />
              管理员可见
            </span>
          </div>

          <div v-if="!users.length" class="state-box member-empty">
            <span class="state-icon"><AppIcon name="users" :size="22" /></span>
            <strong>还没有门店成员</strong>
          </div>

          <div v-else class="member-list">
            <article
              v-for="member in users"
              :key="member.id"
              class="member-row"
              :class="{
                'member-row--self': member.id === userId,
                'member-row--inactive': !member.is_active,
              }"
            >
              <span class="member-avatar" :class="`member-avatar--${member.role}`">
                {{ initials(member.name) }}
              </span>
              <div class="member-main">
                <div class="member-name-row">
                  <strong>{{ member.name }}</strong>
                  <span v-if="member.id === userId" class="badge badge--outline">当前账号</span>
                  <span v-if="!member.is_active" class="badge badge--muted">已停用</span>
                </div>
                <div class="member-contact">
                  <AppIcon name="mail" :size="11" />
                  <span>{{ member.email }}</span>
                </div>
                <div class="member-meta-row">
                  <span class="badge" :class="`badge--${roleInfo(member.role).tone}`">
                    <AppIcon :name="roleInfo(member.role).icon" :size="11" />
                    {{ member.role_label || roleInfo(member.role).label }}
                  </span>
                  <span
                    class="member-last"
                    :title="
                      member.last_login_at
                        ? formatDateTime(member.last_login_at, { year: true, seconds: true })
                        : '尚未登录'
                    "
                  >
                    <AppIcon name="clock" :size="11" />
                    {{
                      member.last_login_at
                        ? `最近登录 ${formatRelative(member.last_login_at)}`
                        : '尚未登录'
                    }}
                  </span>
                </div>
              </div>
              <div class="member-actions">
                <button class="btn btn-sm btn-ghost" type="button" @click="openEdit(member)">
                  <AppIcon name="sliders" :size="13" />
                  编辑
                </button>
                <button
                  v-if="member.id !== userId"
                  class="btn btn-sm member-stop"
                  :class="{ 'member-stop--enable': !member.is_active }"
                  type="button"
                  :disabled="!canToggle(member)"
                  :title="toggleTitle(member)"
                  @click="toggleActive(member)"
                >
                  <AppIcon :name="member.is_active ? 'user-x' : 'user-check'" :size="13" />
                  {{ member.is_active ? '停用' : '启用' }}
                </button>
              </div>
            </article>
          </div>

          <div class="role-legend">
            <div>
              <span class="badge badge--clay">管理员</span>
              <span>成员管理、权限分配、演示数据与全部工作台</span>
            </div>
            <div>
              <span class="badge badge--sage">运营</span>
              <span>买家服务、人工工单、智能质检、知识与商品</span>
            </div>
          </div>
        </section>

        <section class="panel-solid audit-panel">
          <div class="panel-head">
            <div>
              <div class="section-kicker">AUDIT TRAIL</div>
              <h3 class="section-title">账号活动</h3>
              <p>当前门店最近 {{ events.length }} 条访问与变更记录。</p>
            </div>
            <span class="audit-limited">最近 20 条</span>
          </div>

          <div v-if="!events.length" class="state-box audit-empty">
            <span class="state-icon"><AppIcon name="history" :size="22" /></span>
            <strong>暂无账号活动</strong>
          </div>

          <ol v-else class="audit-list">
            <li v-for="event in events" :key="event.id" class="audit-item">
              <span
                class="audit-icon"
                :class="`audit-icon--${eventVisual(event.event).tone}`"
              >
                <AppIcon :name="eventVisual(event.event).icon" :size="13" />
              </span>
              <div class="audit-copy">
                <div class="audit-head">
                  <strong>{{ event.event_label || event.event }}</strong>
                  <time :datetime="event.created_at">{{ formatDateTime(event.created_at) }}</time>
                </div>
                <p>{{ event.detail || '—' }}</p>
                <div class="audit-meta">
                  <span>{{ event.actor_name || event.email || '系统' }}</span>
                  <span v-if="event.actor_name && event.email">{{ event.email }}</span>
                  <span v-if="event.ip">{{ event.ip }}</span>
                </div>
              </div>
            </li>
          </ol>
        </section>
      </div>

      <div class="isolation-note">
        <span class="isolation-icon"><AppIcon name="shield-check" :size="22" /></span>
        <div>
          <strong>JWT 租户边界已生效</strong>
          <p>
            每次请求都会校验签名并解析门店标识，业务数据读写被限制在当前门店的独立数据库中。后台会忽略请求体里的操作人身份，人工回复与质检记录以登录账号为准。
          </p>
        </div>
        <span class="badge badge--ink isolation-tag">HS256 · 多租户</span>
      </div>
    </template>

    <Teleport to="body">
      <div v-if="modal.open" class="team-modal-layer" @click.self="closeModal">
        <div
          class="team-modal"
          role="dialog"
          aria-modal="true"
          aria-labelledby="team-modal-title"
        >
          <header class="team-modal__head">
            <div>
              <div class="modal-kicker">{{ modalKicker }}</div>
              <h3 id="team-modal-title">{{ modalTitle }}</h3>
              <p v-if="!created">
                当前门店：{{ tenant?.name || '织语门店' }} · 操作即时生效
              </p>
            </div>
            <button
              class="icon-btn"
              type="button"
              aria-label="关闭窗口"
              :disabled="saving"
              @click="closeModal"
            >
              <AppIcon name="x" :size="16" />
            </button>
          </header>

          <template v-if="created">
            <div class="team-modal__body created-body">
              <div class="created-card">
                <span class="created-mark"><AppIcon name="check" :size="24" /></span>
                <h4>{{ created.name }} 已加入 {{ tenant?.name || '当前门店' }}</h4>
                <p>
                  请将以下登录信息转交成员。初始密码只在此处完整显示一次，关闭窗口后无法再次查看。
                </p>

                <div class="credential-list">
                  <div class="credential-row">
                    <span class="credential-label">登录邮箱</span>
                    <code class="credential-value">{{ created.email }}</code>
                    <button
                      class="btn btn-sm btn-ghost"
                      type="button"
                      @click="copyText(created.email, '登录邮箱')"
                    >
                      <AppIcon name="copy" :size="13" />
                      复制
                    </button>
                  </div>
                  <div class="credential-row">
                    <span class="credential-label">初始密码</span>
                    <code class="credential-value credential-value--password">
                      {{ created.password }}
                    </code>
                    <button
                      class="btn btn-sm btn-ghost"
                      type="button"
                      @click="copyText(created.password, '初始密码')"
                    >
                      <AppIcon name="copy" :size="13" />
                      复制
                    </button>
                  </div>
                  <div class="credential-row">
                    <span class="credential-label">角色</span>
                    <span class="badge" :class="`badge--${roleInfo(created.role).tone}`">
                      <AppIcon :name="roleInfo(created.role).icon" :size="11" />
                      {{ roleInfo(created.role).label }}
                    </span>
                  </div>
                </div>

                <p class="modal-hint">
                  <AppIcon name="info" :size="14" />
                  成员现在即可登录本店。管理员之后可以在成员列表中重置密码或调整角色。
                </p>
              </div>
            </div>
            <footer class="team-modal__foot">
              <span class="modal-foot-note">
                <AppIcon name="check" :size="13" />
                成员已即时生效
              </span>
              <button class="btn btn-primary" type="button" @click="closeModal">完成</button>
            </footer>
          </template>

          <form v-else class="team-modal__form" @submit.prevent="submitForm">
            <div class="team-modal__body">
              <div class="form-grid">
                <div class="field">
                  <label for="member-name">姓名</label>
                  <input
                    id="member-name"
                    ref="nameInput"
                    v-model="form.name"
                    class="input"
                    type="text"
                    maxlength="20"
                    autocomplete="off"
                    placeholder="例如：顾念"
                    :disabled="saving"
                  />
                </div>
                <div class="field">
                  <label for="member-email">工作邮箱</label>
                  <input
                    id="member-email"
                    v-model="form.email"
                    class="input"
                    type="email"
                    autocomplete="off"
                    placeholder="name@zhiyu.demo"
                    :disabled="saving || modal.mode === 'edit'"
                  />
                  <span v-if="modal.mode === 'edit'" class="field-note">
                    登录邮箱创建后不可修改
                  </span>
                </div>
              </div>

              <div class="field">
                <span class="field-title">角色与权限</span>
                <div class="role-options">
                  <label
                    v-for="option in ROLE_OPTIONS"
                    :key="option.value"
                    class="role-option"
                    :class="{
                      selected: form.role === option.value,
                      disabled: editingSelf || saving,
                    }"
                  >
                    <input
                      v-model="form.role"
                      type="radio"
                      name="member-role"
                      :value="option.value"
                      :disabled="saving || editingSelf"
                    />
                    <span class="role-option__icon" :class="`role-option__icon--${option.tone}`">
                      <AppIcon :name="option.icon" :size="17" />
                    </span>
                    <span class="role-option__copy">
                      <strong>{{ option.label }}</strong>
                      <small>{{ option.summary }}</small>
                    </span>
                  </label>
                </div>
                <span class="role-option-hint">{{ roleInfo(form.role).description }}</span>
              </div>

              <div class="field">
                <div class="field-label-row">
                  <label for="member-password">
                    {{ modal.mode === 'create' ? '初始密码' : '重置密码' }}
                  </label>
                  <button
                    class="text-action"
                    type="button"
                    :disabled="saving || editingSelf"
                    @click="generatePassword"
                  >
                    <AppIcon name="key" :size="12" />
                    随机生成
                  </button>
                </div>
                <div class="password-wrap">
                  <input
                    id="member-password"
                    v-model="form.password"
                    class="input"
                    :type="showPassword ? 'text' : 'password'"
                    autocomplete="new-password"
                    :placeholder="
                      modal.mode === 'create'
                        ? '至少 8 位，包含字母与数字'
                        : '留空则不修改'
                    "
                    :disabled="saving || editingSelf"
                  />
                  <button
                    class="password-eye"
                    type="button"
                    :aria-label="showPassword ? '隐藏密码' : '显示密码'"
                    :disabled="saving || editingSelf"
                    @click="showPassword = !showPassword"
                  >
                    <AppIcon :name="showPassword ? 'eye-off' : 'eye'" :size="15" />
                  </button>
                </div>
                <span class="field-note">密码需至少 8 位，并同时包含字母与数字。</span>
              </div>

              <label
                v-if="modal.mode === 'edit'"
                class="status-toggle"
                :class="{ disabled: editingSelf || saving }"
              >
                <input
                  v-model="form.is_active"
                  type="checkbox"
                  :disabled="saving || editingSelf"
                />
                <span class="switch-track"><span class="switch-thumb" /></span>
                <span class="status-copy">
                  <strong>启用账号</strong>
                  <small>停用后该成员无法登录，现有会话立即失效。</small>
                </span>
              </label>

              <p v-if="editingSelf" class="modal-hint">
                <AppIcon name="lock" :size="14" />
                当前登录账号不能修改自己的角色、状态或密码，避免误锁定权限。请让另一位管理员协助调整。
              </p>
              <p v-else-if="modal.mode === 'edit'" class="modal-hint">
                <AppIcon name="info" :size="14" />
                修改角色、停用账号或重置密码后，该成员的当前登录会立即失效，需要重新登录。
              </p>
              <p v-if="formError" class="form-error" role="alert">
                <AppIcon name="alert" :size="14" />
                <span>{{ formError }}</span>
              </p>
            </div>

            <footer class="team-modal__foot">
              <span class="modal-foot-note">
                操作仅作用于 {{ tenant?.short_name || tenant?.name || '当前门店' }}
              </span>
              <div class="btn-row">
                <button
                  class="btn btn-outline"
                  type="button"
                  :disabled="saving"
                  @click="closeModal"
                >
                  取消
                </button>
                <button class="btn btn-primary" type="submit" :disabled="saving">
                  <AppIcon
                    :name="saving ? 'refresh' : modal.mode === 'create' ? 'user-plus' : 'check'"
                    :size="15"
                    :class="{ spin: saving }"
                  />
                  {{ saving ? '正在保存…' : submitLabel }}
                </button>
              </div>
            </footer>
          </form>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.team-view {
  animation: fadeUp 0.35s ease both;
}

.team-actions {
  flex-direction: row;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.team-loading {
  padding: 28px;
}

.team-loading .state-box {
  min-height: 300px;
}

/* Tenant hero --------------------------------------------------------------- */
.team-hero {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) minmax(310px, 0.7fr);
  align-items: center;
  gap: 26px;
  margin-bottom: 18px;
  padding: 26px 28px;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 24px;
  background:
    radial-gradient(circle at 96% 0%, rgba(180, 95, 67, 0.18), transparent 34%),
    linear-gradient(135deg, #fffdf9 0%, #f6eee3 62%, #efe4d5 100%);
  box-shadow: var(--shadow-sm);
}

.team-hero::before {
  content: "";
  position: absolute;
  top: -95px;
  right: -55px;
  width: 250px;
  height: 250px;
  border: 1px solid rgba(180, 95, 67, 0.18);
  border-radius: 50%;
  pointer-events: none;
}

.team-hero::after {
  content: "";
  position: absolute;
  left: 30px;
  bottom: -72px;
  width: 160px;
  height: 160px;
  border: 1px dashed rgba(180, 95, 67, 0.14);
  border-radius: 50%;
  pointer-events: none;
}

.team-hero__main {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: flex-start;
  gap: 18px;
  min-width: 0;
}

.tenant-seal {
  display: grid;
  place-items: center;
  width: 62px;
  height: 62px;
  flex: none;
  border-radius: 20px;
  background: var(--ink);
  color: #f8ecda;
  font-family: var(--font-display);
  font-size: 31px;
  line-height: 1;
  box-shadow: 0 14px 28px rgba(30, 24, 18, 0.2);
}

.team-hero__eyebrow {
  color: var(--clay);
  font-size: 9.5px;
  font-weight: 600;
  letter-spacing: 0.17em;
  text-transform: uppercase;
}

.team-hero h2 {
  margin: 8px 0;
  font-family: var(--font-display);
  font-size: clamp(24px, 2.5vw, 34px);
  font-weight: 500;
  line-height: 1.2;
  letter-spacing: -0.02em;
  color: var(--ink);
}

.team-hero p {
  color: var(--ink-soft);
  font-size: 11.5px;
  line-height: 1.7;
}

.hero-separator {
  margin: 0 5px;
  color: var(--clay);
}

.team-stats {
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.team-stat {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  min-width: 0;
  padding: 13px 14px;
  border: 1px solid rgba(255, 255, 255, 0.68);
  border-radius: 16px;
  background: rgba(255, 252, 247, 0.64);
  box-shadow: 0 8px 20px rgba(88, 64, 38, 0.045);
  backdrop-filter: blur(7px);
}

.team-stat__icon {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  flex: none;
  border-radius: 10px;
  background: rgba(180, 95, 67, 0.1);
  color: var(--clay);
}

.team-stat strong {
  display: block;
  font-family: var(--font-display);
  font-size: 23px;
  font-weight: 600;
  line-height: 1;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}

.team-stat__label {
  display: block;
  margin-top: 5px;
  color: var(--ink-soft);
  font-size: 11px;
  font-weight: 500;
}

.team-stat small {
  display: block;
  margin-top: 2px;
  color: var(--muted);
  font-size: 9.5px;
  line-height: 1.4;
}

/* Main grid ---------------------------------------------------------------- */
.team-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(300px, 0.9fr);
  align-items: start;
  gap: 18px;
}

.member-panel,
.audit-panel {
  padding: 22px;
  min-width: 0;
}

.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 16px;
}

.panel-head h3 {
  margin-top: 4px;
}

.panel-head p {
  margin-top: 5px;
  color: var(--muted);
  font-size: 11.5px;
  line-height: 1.6;
}

.panel-head .badge,
.audit-limited {
  flex: none;
}

.audit-limited {
  padding: 4px 8px;
  border: 1px solid var(--line);
  border-radius: 999px;
  color: var(--muted);
  font-size: 9.5px;
  letter-spacing: 0.03em;
  white-space: nowrap;
}

/* Members ------------------------------------------------------------------ */
.member-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.member-row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px;
  padding: 13px 14px;
  border: 1px solid transparent;
  border-radius: 15px;
  background: rgba(116, 128, 106, 0.045);
  transition: background 0.2s ease, border-color 0.2s ease, transform 0.2s ease;
}

.member-row:hover {
  border-color: var(--line);
  background: #fffdf9;
  transform: translateY(-1px);
}

.member-row--self {
  border-color: rgba(180, 95, 67, 0.18);
  background: rgba(180, 95, 67, 0.045);
  box-shadow: inset 3px 0 0 rgba(180, 95, 67, 0.7);
}

.member-row--inactive .member-avatar,
.member-row--inactive .member-main {
  opacity: 0.58;
}

.member-avatar {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  flex: none;
  border-radius: 14px;
  font-family: var(--font-display);
  font-size: 18px;
  line-height: 1;
}

.member-avatar--admin {
  background: var(--clay-soft);
  color: var(--clay-dark);
}

.member-avatar--operator {
  background: var(--sage-soft);
  color: var(--sage-dark);
}

.member-main {
  min-width: 0;
}

.member-name-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.member-name-row strong {
  color: var(--ink);
  font-size: 13.5px;
  font-weight: 600;
  letter-spacing: 0.01em;
}

.member-contact {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
  margin-top: 4px;
  color: var(--muted);
  font-size: 10.5px;
}

.member-contact span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.member-meta-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 7px 10px;
  margin-top: 7px;
}

.member-last {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--muted);
  font-size: 9.5px;
}

.member-actions {
  display: flex;
  align-items: center;
  gap: 4px;
}

.member-actions .btn {
  min-height: 30px;
  padding: 0 9px;
  font-size: 10.5px;
}

.member-stop {
  color: #8d352b;
}

.member-stop:hover {
  background: rgba(181, 76, 62, 0.08);
  color: #7d2d24;
}

.member-stop--enable {
  color: var(--sage-dark);
}

.member-stop--enable:hover {
  background: var(--sage-soft);
  color: var(--sage-dark);
}

.member-stop:disabled {
  color: #b6a696;
  background: transparent;
}

.member-empty,
.audit-empty {
  min-height: 180px;
}

.role-legend {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin-top: 17px;
  padding-top: 14px;
  border-top: 1px dashed var(--line);
}

.role-legend > div {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  color: var(--muted);
  font-size: 10.5px;
  line-height: 1.6;
}

/* Audit timeline ----------------------------------------------------------- */
.audit-list {
  display: flex;
  flex-direction: column;
  gap: 0;
  max-height: 600px;
  margin: 0;
  padding: 0 4px 0 0;
  overflow-y: auto;
  list-style: none;
}

.audit-item {
  position: relative;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 10px;
  padding-bottom: 15px;
}

.audit-item::before {
  content: "";
  position: absolute;
  top: 29px;
  bottom: -2px;
  left: 13px;
  width: 1px;
  background: var(--line);
}

.audit-item:last-child {
  padding-bottom: 0;
}

.audit-item:last-child::before {
  display: none;
}

.audit-icon {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: #efe5d8;
  color: var(--ink-soft);
  flex: none;
}

.audit-icon--sage {
  background: var(--sage-soft);
  color: var(--sage-dark);
}

.audit-icon--clay {
  background: var(--clay-soft);
  color: var(--clay-dark);
}

.audit-icon--amber {
  background: var(--amber-soft);
  color: #7e5724;
}

.audit-icon--blue {
  background: var(--blue-soft);
  color: #41606f;
}

.audit-icon--muted {
  background: #eee5d9;
  color: var(--muted);
}

.audit-copy {
  min-width: 0;
}

.audit-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.audit-head strong {
  color: var(--ink);
  font-size: 11px;
  font-weight: 600;
}

.audit-head time {
  flex: none;
  color: var(--muted);
  font-size: 9px;
  font-variant-numeric: tabular-nums;
}

.audit-copy p {
  margin-top: 3px;
  color: var(--ink-soft);
  font-size: 10.5px;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.audit-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 3px 8px;
  margin-top: 5px;
  color: var(--muted);
  font-size: 9px;
  line-height: 1.4;
}

/* Isolation banner --------------------------------------------------------- */
.isolation-note {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-top: 18px;
  padding: 17px 20px;
  border: 1px solid rgba(116, 128, 106, 0.24);
  border-radius: 18px;
  background:
    radial-gradient(circle at 100% 0%, rgba(116, 128, 106, 0.16), transparent 40%),
    #f7f4ec;
}

.isolation-icon {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  flex: none;
  border-radius: 15px;
  background: rgba(116, 128, 106, 0.13);
  color: var(--sage-dark);
}

.isolation-note > div {
  flex: 1;
  min-width: 0;
}

.isolation-note strong {
  display: block;
  color: var(--ink);
  font-size: 12px;
  font-weight: 600;
}

.isolation-note p {
  margin-top: 3px;
  color: var(--ink-soft);
  font-size: 10.5px;
  line-height: 1.65;
}

.isolation-tag {
  flex: none;
  font-variant-numeric: tabular-nums;
}

/* Modal -------------------------------------------------------------------- */
.team-modal-layer {
  position: fixed;
  inset: 0;
  z-index: 200;
  display: grid;
  place-items: center;
  padding: 24px;
  background: rgba(18, 13, 9, 0.56);
  backdrop-filter: blur(4px);
}

.team-modal {
  display: flex;
  flex-direction: column;
  width: min(580px, 100%);
  max-height: calc(100dvh - 40px);
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.5);
  border-radius: 24px;
  background: var(--paper);
  box-shadow: 0 28px 70px rgba(13, 9, 6, 0.32);
  animation: teamModalIn 0.22s ease both;
}

@keyframes teamModalIn {
  from {
    opacity: 0;
    transform: translateY(14px) scale(0.985);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

.team-modal__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 24px 26px 16px;
  flex: none;
}

.modal-kicker {
  color: var(--clay);
  font-size: 9px;
  font-weight: 600;
  letter-spacing: 0.17em;
  text-transform: uppercase;
}

.team-modal__head h3 {
  margin: 6px 0 4px;
  font-family: var(--font-display);
  font-size: 27px;
  font-weight: 500;
  line-height: 1.2;
  letter-spacing: -0.02em;
  color: var(--ink);
}

.team-modal__head p {
  color: var(--muted);
  font-size: 10.5px;
  line-height: 1.6;
}

.team-modal__head .icon-btn {
  flex: none;
  margin-top: 2px;
}

.team-modal__form {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
}

.team-modal__body {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 0 26px 18px;
  overflow-y: auto;
}

.team-modal .input {
  background: #fffdf9;
}

.team-modal .input:disabled {
  opacity: 0.62;
  cursor: not-allowed;
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.field-title {
  color: var(--muted);
  font-size: 11px;
  letter-spacing: 0.02em;
}

.field-label-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.field-note {
  color: var(--muted);
  font-size: 9.5px;
  line-height: 1.5;
}

.text-action {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 4px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--clay-dark);
  font-size: 10px;
  font-weight: 500;
}

.text-action:hover {
  background: rgba(180, 95, 67, 0.08);
}

.text-action:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.role-options {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.role-option {
  position: relative;
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: rgba(255, 253, 249, 0.55);
  cursor: pointer;
  transition: background 0.2s ease, border-color 0.2s ease, box-shadow 0.2s ease;
}

.role-option input {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
}

.role-option:hover {
  border-color: var(--line-strong);
  background: #fffdf9;
}

.role-option:focus-within {
  border-color: rgba(180, 95, 67, 0.55);
  box-shadow: 0 0 0 3px rgba(180, 95, 67, 0.1);
}

.role-option.selected {
  border-color: rgba(180, 95, 67, 0.5);
  background: #fffdf9;
  box-shadow: 0 0 0 3px rgba(180, 95, 67, 0.08);
}

.role-option.disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.role-option__icon {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  flex: none;
  border-radius: 11px;
}

.role-option__icon--clay {
  background: var(--clay-soft);
  color: var(--clay-dark);
}

.role-option__icon--sage {
  background: var(--sage-soft);
  color: var(--sage-dark);
}

.role-option__copy {
  min-width: 0;
}

.role-option__copy strong {
  display: block;
  color: var(--ink);
  font-size: 12px;
  font-weight: 600;
}

.role-option__copy small {
  display: block;
  margin-top: 2px;
  color: var(--muted);
  font-size: 9.5px;
  line-height: 1.5;
}

.role-option-hint {
  color: var(--ink-soft);
  font-size: 10px;
  line-height: 1.55;
}

.password-wrap {
  position: relative;
}

.password-wrap .input {
  padding-right: 42px;
}

.password-eye {
  position: absolute;
  top: 50%;
  right: 10px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: var(--muted);
  transform: translateY(-50%);
}

.password-eye:hover {
  background: rgba(30, 25, 20, 0.05);
  color: var(--ink-soft);
}

.password-eye:disabled {
  opacity: 0.45;
}

.status-toggle {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 12px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: rgba(255, 253, 249, 0.5);
  cursor: pointer;
}

.status-toggle input {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
}

.switch-track {
  position: relative;
  width: 34px;
  height: 20px;
  flex: none;
  border-radius: 999px;
  background: #d9cec0;
  transition: background 0.2s ease;
}

.switch-thumb {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: #fffdf9;
  box-shadow: 0 1px 3px rgba(20, 14, 9, 0.22);
  transition: transform 0.2s ease;
}

.status-toggle input:checked + .switch-track {
  background: var(--sage);
}

.status-toggle input:checked + .switch-track .switch-thumb {
  transform: translateX(14px);
}

.status-toggle input:focus-visible + .switch-track {
  box-shadow: 0 0 0 3px rgba(116, 128, 106, 0.2);
}

.status-toggle.disabled {
  opacity: 0.56;
  cursor: not-allowed;
}

.status-copy {
  min-width: 0;
}

.status-copy strong {
  display: block;
  color: var(--ink);
  font-size: 11.5px;
  font-weight: 600;
}

.status-copy small {
  display: block;
  margin-top: 2px;
  color: var(--muted);
  font-size: 9.5px;
  line-height: 1.5;
}

.modal-hint {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin: 0;
  padding: 9px 11px;
  border-radius: 11px;
  background: #f4ede3;
  color: var(--muted);
  font-size: 10px;
  line-height: 1.6;
}

.modal-hint :deep(.app-icon) {
  margin-top: 2px;
}

.form-error {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin: 0;
  padding: 9px 11px;
  border-radius: 11px;
  background: var(--danger-soft);
  color: #8d352b;
  font-size: 10.5px;
  line-height: 1.55;
}

.form-error :deep(.app-icon) {
  margin-top: 1px;
}

.team-modal__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 16px 26px 22px;
  border-top: 1px solid var(--line);
  background: rgba(250, 245, 238, 0.7);
  flex: none;
}

.modal-foot-note {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--muted);
  font-size: 9.5px;
}

/* Created credentials ------------------------------------------------------ */
.created-body {
  padding-bottom: 20px;
}

.created-card {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
}

.created-mark {
  display: grid;
  place-items: center;
  width: 54px;
  height: 54px;
  margin-bottom: 12px;
  border-radius: 18px;
  background: var(--sage-soft);
  color: var(--sage-dark);
}

.created-card h4 {
  color: var(--ink);
  font-family: var(--font-display);
  font-size: 20px;
  font-weight: 500;
  line-height: 1.35;
  letter-spacing: -0.01em;
}

.created-card > p {
  margin-top: 6px;
  color: var(--muted);
  font-size: 10.5px;
  line-height: 1.7;
}

.credential-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 100%;
  margin: 16px 0 12px;
}

.credential-row {
  display: grid;
  grid-template-columns: 68px minmax(0, 1fr) auto;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fffdf9;
}

.credential-label {
  color: var(--muted);
  font-size: 10px;
}

.credential-value {
  min-width: 0;
  overflow: hidden;
  color: var(--ink);
  font-family: "SFMono-Regular", Consolas, "Liberation Mono", monospace;
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.credential-value--password {
  color: var(--clay-dark);
  font-weight: 600;
  letter-spacing: 0.02em;
}

.created-card .modal-hint {
  width: 100%;
}

/* Responsive --------------------------------------------------------------- */
@media (max-width: 1180px) {
  .team-grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .team-hero {
    grid-template-columns: minmax(0, 1fr);
    gap: 20px;
  }
  .team-stats {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
  .audit-list {
    max-height: 420px;
  }
}

@media (max-width: 760px) {
  .member-row {
    grid-template-columns: auto minmax(0, 1fr);
    align-items: start;
  }
  .member-actions {
    grid-column: 2;
    margin-top: 2px;
  }
  .isolation-note {
    align-items: flex-start;
    flex-wrap: wrap;
  }
  .isolation-tag {
    margin-left: 58px;
  }
}

@media (max-width: 640px) {
  .team-actions {
    width: 100%;
  }
  .team-actions .btn {
    flex: 1;
  }
  .team-hero {
    padding: 20px;
  }
  .team-hero__main {
    flex-direction: column;
    gap: 14px;
  }
  .team-stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .member-panel,
  .audit-panel {
    padding: 18px;
  }
  .panel-head {
    flex-direction: column;
    gap: 8px;
  }
  .form-grid,
  .role-options {
    grid-template-columns: minmax(0, 1fr);
  }
  .team-modal-layer {
    padding: 12px;
  }
  .team-modal {
    max-height: calc(100dvh - 24px);
    border-radius: 20px;
  }
  .team-modal__head {
    padding: 20px 18px 14px;
  }
  .team-modal__body {
    padding: 0 18px 16px;
  }
  .team-modal__foot {
    align-items: stretch;
    flex-direction: column;
    padding: 14px 18px 18px;
  }
  .team-modal__foot .btn-row {
    width: 100%;
  }
  .team-modal__foot .btn-row .btn {
    flex: 1;
  }
  .team-modal__foot > .btn {
    width: 100%;
  }
  .credential-row {
    grid-template-columns: minmax(0, 1fr) auto;
  }
  .credential-label {
    grid-column: 1 / -1;
  }
}
</style>
