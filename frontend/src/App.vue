<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { get, post, qs } from './api'
import {
  NAV_GROUPS,
  VIEW_META,
  formatShortDate,
  initials,
  parseHashQuery,
  roleInfo,
} from './lib/ui'
import { authState, hasPermission, hydrateAuth, logout } from './lib/auth'
import { dismissToast, toast, toastState } from './lib/toast'
import AppIcon from './components/AppIcon.vue'
import LoginView from './views/LoginView.vue'
import ChatView from './views/ChatView.vue'
import DashboardView from './views/DashboardView.vue'
import TicketsView from './views/TicketsView.vue'
import QAView from './views/QAView.vue'
import KnowledgeView from './views/KnowledgeView.vue'
import CatalogView from './views/CatalogView.vue'
import TeamView from './views/TeamView.vue'

const VIEW_COMPONENTS = {
  chat: ChatView,
  dashboard: DashboardView,
  tickets: TicketsView,
  qa: QAView,
  knowledge: KnowledgeView,
  catalog: CatalogView,
  team: TeamView,
}

const ALL_NAV_IDS = Object.keys(VIEW_META)

const activeView = ref('dashboard')
const routeQuery = ref({})
const sidebarOpen = ref(false)
const status = ref(null)
const loadingStatus = ref(false)
const connectionError = ref(false)
const resetting = ref(false)
const loggingOut = ref(false)
const dataVersion = ref(0)

const canManageTeam = computed(() => hasPermission('team:manage'))
const canResetDemo = computed(() => hasPermission('demo:reset'))
const currentRole = computed(() => roleInfo(authState.user?.role))
const userInitials = computed(() => initials(authState.user?.name))

const navGroups = computed(() =>
  NAV_GROUPS.map((group) => ({
    ...group,
    items: group.items
      .filter((id) => VIEW_META[id])
      .filter((id) => !VIEW_META[id].adminOnly || canManageTeam.value)
      .map((id) => ({
        id,
        ...VIEW_META[id],
        index: String(ALL_NAV_IDS.indexOf(id) + 1).padStart(2, '0'),
      })),
  })).filter((group) => group.items.length),
)

const activeComponent = computed(() => VIEW_COMPONENTS[activeView.value] || DashboardView)
const viewKey = computed(
  () => `${activeView.value}|${JSON.stringify(routeQuery.value)}|${dataVersion.value}`,
)
const llmEnabled = computed(() => Boolean(status.value?.llm?.enabled))
const serviceLabel = computed(() => {
  if (connectionError.value) return '服务暂不可达'
  if (loadingStatus.value && !status.value) return '正在连接服务'
  return llmEnabled.value ? 'AI 服务在线' : '本地规则引擎在线'
})
const serviceSub = computed(() => {
  if (connectionError.value) return '请确认后端服务已启动'
  return llmEnabled.value ? `LLM 已启用 · ${status.value?.llm?.model || 'deepseek'}` : '离线模式 · 可接入 DeepSeek'
})

function resetToDashboard() {
  activeView.value = 'dashboard'
  routeQuery.value = {}
  sidebarOpen.value = false
  if (window.location.hash !== '#/dashboard') {
    window.history.replaceState(null, '', '#/dashboard')
  }
  document.title = `${VIEW_META.dashboard.label} · 织语`
}

function readRoute() {
  const raw = String(window.location.hash || '').replace(/^#\/?/, '')
  const requested = raw.split('?')[0]
  const allowed = Boolean(
    VIEW_META[requested] && !(VIEW_META[requested].adminOnly && !canManageTeam.value),
  )
  if (!allowed) {
    resetToDashboard()
    return
  }
  activeView.value = requested
  routeQuery.value = parseHashQuery()
  document.title = `${VIEW_META[activeView.value].label} · 织语`
}

function navigate(view, query = {}) {
  const allowed = Boolean(
    VIEW_META[view] && !(VIEW_META[view].adminOnly && !canManageTeam.value),
  )
  const viewId = allowed ? view : 'dashboard'
  sidebarOpen.value = false
  const hash = `#/${viewId}${allowed ? qs(query) : ''}`
  if (window.location.hash === hash) readRoute()
  else window.location.hash = hash
}

function badgeFor(view) {
  const counts = status.value?.counts
  if (!counts) return 0
  if (view === 'tickets') return counts.tickets?.open || 0
  if (view === 'qa') return counts.qa?.pending || 0
  return 0
}

async function loadStatus() {
  if (!authState.user) return
  loadingStatus.value = true
  try {
    status.value = await get('/system/status')
    connectionError.value = false
  } catch (error) {
    if (!authState.user || error?.status === 401) return
    connectionError.value = true
  } finally {
    loadingStatus.value = false
  }
}

async function handleAuthenticated() {
  const name = authState.user?.name
  if (!name) return
  sidebarOpen.value = false
  status.value = null
  connectionError.value = false
  activeView.value = 'dashboard'
  routeQuery.value = {}
  if (window.location.hash !== '#/dashboard') {
    window.history.replaceState(null, '', '#/dashboard')
  }
  readRoute()
  await loadStatus()
}

async function handleLogout() {
  if (loggingOut.value) return
  loggingOut.value = true
  try {
    await logout()
    sidebarOpen.value = false
    status.value = null
    connectionError.value = false
    resetting.value = false
    toast('已安全退出登录')
  } finally {
    loggingOut.value = false
  }
}

async function resetDemo() {
  if (!canResetDemo.value || resetting.value) return
  if (!window.confirm('将清空当前门店演示产生的会话、工单与质检记录，并恢复初始演示数据。确定继续吗？')) return
  resetting.value = true
  try {
    await post('/demo/reset', {})
    toast('当前门店演示数据已重置为初始状态')
    dataVersion.value += 1
    await loadStatus()
    navigate('dashboard')
  } catch (error) {
    toast(error.message || '重置失败，请稍后重试', 'error')
  } finally {
    resetting.value = false
  }
}

onMounted(async () => {
  window.addEventListener('hashchange', readRoute)
  await hydrateAuth()
  if (!authState.user) {
    document.title = '登录 · 织语'
    return
  }
  readRoute()
  if (!window.location.hash) window.history.replaceState(null, '', '#/dashboard')
  await loadStatus()
})

onBeforeUnmount(() => window.removeEventListener('hashchange', readRoute))
</script>

<template>
  <div v-if="!authState.ready" class="auth-splash" aria-busy="true">
    <span class="auth-splash__mark">织</span>
    <strong>织语</strong>
    <span class="auth-splash__line">正在验证门店会话…</span>
  </div>

  <LoginView v-else-if="!authState.user" @authenticated="handleAuthenticated" />

  <div v-else class="app-shell">
    <aside class="sidebar" :class="{ open: sidebarOpen }">
      <button class="brand" type="button" aria-label="回到服务看板" @click="navigate('dashboard')">
        <span class="brand-mark"><span class="brand-glyph">织</span></span>
        <span class="brand-word">
          <strong>织语</strong>
          <small>ZHIYU · CLIENT SERVICE</small>
        </span>
      </button>

      <div class="tenant-card" :title="authState.tenant?.name || '织语门店'">
        <span class="tenant-mark"><AppIcon name="building" :size="17" /></span>
        <div class="tenant-copy">
          <small>当前门店 · {{ authState.tenant?.plan || '品牌门店' }}</small>
          <strong>{{ authState.tenant?.name || '织语门店' }}</strong>
        </div>
        <span class="tenant-sync" title="当前门店数据独立存储" />
      </div>

      <div v-for="group in navGroups" :key="group.id" class="nav-group">
        <div class="sidebar-label">{{ group.label }} · {{ group.en }}</div>
        <nav class="nav" :aria-label="group.label">
          <button
            v-for="item in group.items"
            :key="item.id"
            class="nav-item"
            :class="{ active: activeView === item.id }"
            type="button"
            @click="navigate(item.id)"
          >
            <span class="nav-icon"><AppIcon :name="item.icon" :size="18" /></span>
            <span class="nav-label">{{ item.label }}</span>
            <span v-if="badgeFor(item.id)" class="nav-badge">{{ badgeFor(item.id) }}</span>
            <span v-else class="nav-index">{{ item.index }}</span>
          </button>
        </nav>
      </div>

      <div class="sidebar-spacer" />

      <div class="sidebar-signature">
        <span>SERVICE NOTE · {{ formatShortDate(new Date()) }}</span>
        <p>让每一次对话，<br />都合身。</p>
      </div>

      <div class="sidebar-user">
        <span class="user-avatar">{{ userInitials }}</span>
        <div class="user-copy">
          <strong>{{ authState.user?.name }}</strong>
          <div class="user-meta">
            <span class="user-role" :class="`user-role--${currentRole.tone}`">
              <AppIcon :name="currentRole.icon" :size="11" />
              {{ currentRole.label }}
            </span>
            <span v-if="authState.user?.title" class="user-title">{{ authState.user.title }}</span>
          </div>
        </div>
        <button
          class="user-logout"
          type="button"
          :disabled="loggingOut"
          :aria-label="loggingOut ? '正在退出' : '退出登录'"
          title="退出登录"
          @click="handleLogout"
        >
          <AppIcon :name="loggingOut ? 'refresh' : 'log-out'" :size="15" />
        </button>
      </div>

      <div class="sidebar-foot">
        <div class="service-state">
          <span class="status-dot" :class="{ offline: connectionError }" />
          <div>
            {{ serviceLabel }}
            <small>{{ serviceSub }}</small>
          </div>
        </div>
        <div class="sidebar-actions">
          <button
            v-if="canResetDemo"
            class="side-btn"
            type="button"
            :disabled="resetting"
            @click="resetDemo"
          >
            <AppIcon name="refresh" :size="13" />
            {{ resetting ? '正在重置…' : '重置本店演示数据' }}
          </button>
          <span class="version">v{{ status?.version || '1.0.0' }}</span>
        </div>
      </div>
    </aside>

    <Transition name="fade">
      <div v-if="sidebarOpen" class="sidebar-backdrop" @click="sidebarOpen = false" />
    </Transition>

    <header class="mobile-topbar">
      <button class="mobile-menu" type="button" aria-label="打开导航" @click="sidebarOpen = true">
        <AppIcon name="menu" :size="19" />
      </button>
      <button class="mobile-brand" type="button" @click="navigate('dashboard')">
        <span class="mobile-mark">织</span>
        <span class="mobile-brand-copy">
          <strong>织语</strong>
          <small>{{ authState.tenant?.short_name || '客户端' }}</small>
        </span>
      </button>
      <span class="mobile-status">
        <i :class="{ offline: connectionError }" />
        {{ connectionError ? '离线' : '在线' }}
      </span>
      <button
        class="mobile-account"
        type="button"
        aria-label="账户与导航"
        @click="sidebarOpen = true"
      >
        {{ userInitials }}
      </button>
    </header>

    <main class="main" :class="{ 'main--chat': activeView === 'chat' }">
      <component
        :is="activeComponent"
        :key="viewKey"
        :route-query="routeQuery"
        :navigate="navigate"
        :status="status"
        @refresh-status="loadStatus"
      />
    </main>
  </div>

  <Transition name="toast">
    <div
      v-if="toastState.visible"
      class="toast"
      :class="{ 'toast--error': toastState.type === 'error' }"
      role="status"
      aria-live="polite"
    >
      <span class="toast-icon">
        <AppIcon :name="toastState.type === 'error' ? 'alert' : 'check'" :size="14" />
      </span>
      <span class="toast-copy">{{ toastState.message }}</span>
      <button class="toast-close" type="button" aria-label="关闭提示" @click="dismissToast">
        <AppIcon name="x" :size="14" />
      </button>
    </div>
  </Transition>
</template>

<style scoped>
.brand-glyph {
  font-family: var(--font-display);
  font-size: 22px;
  font-weight: 600;
  line-height: 1;
  color: #f8eddc;
}
.nav-badge {
  display: inline-grid;
  place-items: center;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 999px;
  background: var(--clay);
  color: #fff8ed;
  font-size: 9px;
  font-variant-numeric: tabular-nums;
}
.toast-copy {
  flex: 1;
  min-width: 0;
}
.toast-close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: rgba(245, 234, 217, 0.6);
  flex: none;
}
.toast-close:hover {
  background: rgba(255, 255, 255, 0.08);
  color: #fff;
}
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
.auth-splash {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  min-height: 100dvh;
  color: #e9dfd2;
  background:
    radial-gradient(circle at 20% 0%, rgba(180, 95, 67, 0.22), transparent 34%),
    radial-gradient(circle at 100% 100%, rgba(116, 128, 106, 0.14), transparent 36%),
    var(--sidebar);
}
.auth-splash__mark {
  display: grid;
  place-items: center;
  width: 58px;
  height: 58px;
  border: 1px solid rgba(247, 233, 214, 0.2);
  border-radius: 18px;
  background: rgba(246, 235, 220, 0.08);
  font-family: var(--font-display);
  font-size: 31px;
  color: #f8eddc;
}
.auth-splash strong {
  font-family: var(--font-display);
  font-size: 28px;
  font-weight: 600;
  letter-spacing: 0.08em;
}
.auth-splash__line {
  color: rgba(233, 223, 210, 0.48);
  font-size: 11px;
  letter-spacing: 0.08em;
  animation: pulseDot 1.8s ease-in-out infinite;
}
</style>
