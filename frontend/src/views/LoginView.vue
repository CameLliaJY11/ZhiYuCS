<script setup>
import { ref } from 'vue'
import { login } from '../lib/auth'
import { toast } from '../lib/toast'
import AppIcon from '../components/AppIcon.vue'

const emit = defineEmits(['authenticated'])

const DEMO_TENANTS = [
  {
    id: 'zhiyu',
    name: '杭州旗舰店',
    city: '杭州',
    plan: '旗舰店',
    mark: '杭',
    accounts: [
      {
        role: '管理员',
        name: '闻笙',
        email: 'admin@zhiyu.demo',
        password: 'Admin@123456',
        icon: 'shield-check',
        tone: 'clay',
      },
      {
        role: '运营',
        name: '顾念',
        email: 'ops@zhiyu.demo',
        password: 'Ops@123456',
        icon: 'headset',
        tone: 'sage',
      },
    ],
  },
  {
    id: 'xinan',
    name: '成都体验店',
    city: '成都',
    plan: '体验店',
    mark: '成',
    accounts: [
      {
        role: '管理员',
        name: '林屿',
        email: 'admin@xinan.demo',
        password: 'Admin@123456',
        icon: 'shield-check',
        tone: 'clay',
      },
      {
        role: '运营',
        name: '程澄',
        email: 'ops@xinan.demo',
        password: 'Ops@123456',
        icon: 'headset',
        tone: 'sage',
      },
    ],
  },
]

const email = ref('')
const password = ref('')
const showPassword = ref(false)
const submitting = ref(false)
const error = ref('')
const activeSeat = ref('')

function clearError() {
  if (error.value) error.value = ''
}

async function authorize(credentials, seat = '') {
  if (submitting.value) return
  const target = credentials || { email: email.value.trim(), password: password.value }
  if (!target.email || !target.password) {
    error.value = '请输入工作邮箱和密码'
    return
  }
  submitting.value = true
  error.value = ''
  activeSeat.value = seat
  try {
    const session = await login(target.email, target.password)
    toast(`欢迎回来，${session.user?.name || '伙伴'}`)
    emit('authenticated')
  } catch (err) {
    error.value = err?.message || '登录失败，请稍后重试'
  } finally {
    submitting.value = false
    activeSeat.value = ''
  }
}

async function quickEnter(account) {
  email.value = account.email
  password.value = account.password
  await authorize({ email: account.email, password: account.password }, account.email)
}
</script>

<template>
  <div class="login-page">
    <section class="login-stage" aria-label="织语品牌介绍">
      <div class="login-stage__image" aria-hidden="true" />
      <div class="login-stage__content">
        <div class="login-brand">
          <span class="login-brand__mark">织</span>
          <div class="login-brand__word">
            <strong>织语</strong>
            <small>ZHIYU · CLIENT SERVICE</small>
          </div>
        </div>

        <div class="login-copy">
          <span class="login-kicker">THE WARDROBE EDIT · STAFF CONSOLE</span>
          <h1>让每一次对话，<br /><em>都合身。</em></h1>
          <p>从一件大衣的尺码，到一次售后问题的稳稳接住。六类智能服务协同，让每个门店都能被认真听见。</p>

          <ul class="login-pillars">
            <li>
              <span class="pillar-icon"><AppIcon name="building" :size="16" /></span>
              <div>
                <strong>门店级数据隔离</strong>
                <small>每店独立业务数据库</small>
              </div>
            </li>
            <li>
              <span class="pillar-icon"><AppIcon name="shield-check" :size="16" /></span>
              <div>
                <strong>分级角色授权</strong>
                <small>管理员 / 运营清晰分工</small>
              </div>
            </li>
            <li>
              <span class="pillar-icon"><AppIcon name="history" :size="16" /></span>
              <div>
                <strong>全链路操作留痕</strong>
                <small>登录、接单与变更可追溯</small>
              </div>
            </li>
          </ul>
        </div>

        <p class="login-stage__foot">织语 ZHIYU · 服装智能电商客服平台</p>
      </div>
    </section>

    <section class="login-panel" aria-label="登录">
      <div class="login-panel__inner">
        <div class="login-panel__head">
          <span class="eyebrow"><AppIcon name="lock" :size="12" /> STAFF ACCESS</span>
          <h2>登录工作台</h2>
          <p>使用门店账号进入客服、工单、质检与品牌知识工作区。</p>
        </div>

        <form class="login-form" novalidate @submit.prevent="authorize()">
          <div class="login-field">
            <label for="login-email">工作邮箱</label>
            <div class="login-input-wrap">
              <span class="login-field-icon"><AppIcon name="mail" :size="15" /></span>
              <input
                id="login-email"
                v-model="email"
                class="login-input"
                type="email"
                name="email"
                placeholder="name@store.demo"
                autocomplete="username"
                autofocus
                :disabled="submitting"
                @input="clearError"
              />
            </div>
          </div>

          <div class="login-field">
            <label for="login-password">登录密码</label>
            <div class="login-input-wrap has-toggle">
              <span class="login-field-icon"><AppIcon name="key" :size="15" /></span>
              <input
                id="login-password"
                v-model="password"
                class="login-input"
                :type="showPassword ? 'text' : 'password'"
                name="password"
                placeholder="请输入登录密码"
                autocomplete="current-password"
                :disabled="submitting"
                @input="clearError"
              />
              <button
                class="login-password-toggle"
                type="button"
                :aria-label="showPassword ? '隐藏密码' : '显示密码'"
                :title="showPassword ? '隐藏密码' : '显示密码'"
                @click="showPassword = !showPassword"
              >
                <AppIcon :name="showPassword ? 'eye-off' : 'eye'" :size="16" />
              </button>
            </div>
          </div>

          <p v-if="error" class="login-error" role="alert">
            <AppIcon name="alert" :size="14" />
            <span>{{ error }}</span>
          </p>

          <button
            class="btn btn-primary btn-lg login-submit"
            type="submit"
            :disabled="submitting"
            :aria-busy="submitting"
          >
            <AppIcon :name="submitting && !activeSeat ? 'refresh' : 'log-in'" :size="16" :class="{ spin: submitting && !activeSeat }" />
            {{ submitting && !activeSeat ? '正在验证…' : '进入工作台' }}
          </button>
        </form>

        <div class="login-divider"><span>演示通道</span></div>

        <section class="demo-panel" aria-label="演示账号">
          <div class="demo-head">
            <div>
              <strong>一键体验</strong>
              <small>两间门店 · 两种角色</small>
            </div>
            <span class="demo-badge">JWT 会话</span>
          </div>

          <div class="demo-grid">
            <div v-for="tenant in DEMO_TENANTS" :key="tenant.id" class="demo-tenant">
              <div class="demo-tenant__head">
                <span class="demo-tenant__mark">{{ tenant.mark }}</span>
                <div>
                  <strong>{{ tenant.name }}</strong>
                  <small>{{ tenant.city }} · {{ tenant.plan }}</small>
                </div>
              </div>
              <button
                v-for="account in tenant.accounts"
                :key="account.email"
                class="demo-seat"
                :class="{ active: activeSeat === account.email }"
                type="button"
                :disabled="submitting"
                :aria-label="`以${account.role}${account.name}身份进入${tenant.name}`"
                @click="quickEnter(account)"
              >
                <span class="seat-icon" :class="`seat-icon--${account.tone}`">
                  <AppIcon :name="account.icon" :size="14" />
                </span>
                <span class="seat-copy">
                  <strong>{{ account.role }} · {{ account.name }}</strong>
                  <small>{{ account.email }}</small>
                </span>
                <AppIcon
                  :name="activeSeat === account.email ? 'refresh' : 'arrow-right'"
                  :size="13"
                  :class="{ spin: activeSeat === account.email }"
                />
              </button>
            </div>
          </div>

          <p class="demo-hint">演示密码：管理员 Admin@123456 · 运营 Ops@123456</p>
        </section>

        <p class="login-footnote">
          <AppIcon name="lock" :size="12" />
          仅限授权成员使用，会话由 JWT 签名保护
        </p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.login-page {
  display: grid;
  grid-template-columns: minmax(460px, 1.08fr) minmax(410px, 0.92fr);
  min-height: 100dvh;
  background: var(--paper);
}

.login-stage {
  position: sticky;
  top: 0;
  height: 100dvh;
  overflow: hidden;
  padding: 40px 48px 30px;
  color: #f3e9dc;
  background-color: #231c16;
}

.login-stage__image {
  position: absolute;
  inset: 0;
  background:
    linear-gradient(180deg, rgba(17, 12, 8, 0.56) 0%, rgba(17, 12, 8, 0.16) 36%, rgba(17, 12, 8, 0.74) 72%, rgba(17, 12, 8, 0.95) 100%),
    radial-gradient(circle at 82% 4%, rgba(180, 95, 67, 0.24), transparent 40%),
    url("/products/coat.jpg") center 32% / cover no-repeat;
  transform: scale(1.01);
}

.login-stage__content {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  width: 100%;
  max-width: 650px;
  min-height: calc(100dvh - 70px);
}

.login-brand {
  display: flex;
  align-items: center;
  gap: 12px;
}

.login-brand__mark {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border: 1px solid rgba(247, 233, 214, 0.2);
  border-radius: 15px;
  background: rgba(246, 235, 220, 0.09);
  color: #f8eddc;
  font-family: var(--font-display);
  font-size: 23px;
  font-weight: 600;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08);
}

.login-brand__word {
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.login-brand__word strong {
  font-family: var(--font-display);
  font-size: 26px;
  font-weight: 600;
  line-height: 1.1;
  letter-spacing: 0.06em;
  color: #f6efdf;
}

.login-brand__word small {
  font-size: 8.5px;
  letter-spacing: 0.17em;
  color: rgba(233, 223, 210, 0.52);
  white-space: nowrap;
}

.login-copy {
  margin-top: auto;
  padding-top: 64px;
  max-width: 580px;
}

.login-kicker {
  display: inline-flex;
  color: #e3b095;
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.2em;
}

.login-copy h1 {
  margin: 17px 0 19px;
  font-family: var(--font-display);
  font-size: clamp(42px, 4.3vw, 58px);
  font-weight: 500;
  line-height: 1.22;
  letter-spacing: -0.045em;
  color: #fbf3e6;
}

.login-copy h1 em {
  font-style: normal;
  color: #e9b99f;
}

.login-copy p {
  max-width: 445px;
  color: rgba(247, 235, 219, 0.7);
  font-size: 13px;
  line-height: 1.9;
}

.login-pillars {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 18px;
  margin-top: 40px;
  padding-top: 22px;
  border-top: 1px solid rgba(247, 233, 214, 0.16);
}

.login-pillars li {
  display: flex;
  align-items: flex-start;
  gap: 9px;
}

.pillar-icon {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  flex: none;
  border: 1px solid rgba(247, 233, 214, 0.14);
  border-radius: 10px;
  background: rgba(246, 235, 220, 0.08);
  color: #e3b095;
}

.login-pillars strong,
.login-pillars small {
  display: block;
}

.login-pillars strong {
  color: rgba(251, 242, 230, 0.9);
  font-size: 10.5px;
  font-weight: 500;
  line-height: 1.5;
}

.login-pillars small {
  margin-top: 2px;
  color: rgba(247, 235, 219, 0.4);
  font-size: 9px;
  line-height: 1.5;
}

.login-stage__foot {
  margin-top: 30px;
  color: rgba(247, 235, 219, 0.36);
  font-size: 9px;
  letter-spacing: 0.12em;
}

.login-panel {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 48px 48px;
  background:
    radial-gradient(circle at 100% 0%, rgba(180, 95, 67, 0.07), transparent 36%),
    radial-gradient(circle at 0% 100%, rgba(116, 128, 106, 0.07), transparent 34%),
    var(--paper);
}

.login-panel__inner {
  width: 100%;
  max-width: 438px;
}

.login-panel__head h2 {
  margin: 9px 0 8px;
  font-family: var(--font-display);
  font-size: 36px;
  font-weight: 500;
  line-height: 1.15;
  letter-spacing: -0.035em;
}

.login-panel__head p {
  max-width: 370px;
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.8;
}

.login-form {
  display: flex;
  flex-direction: column;
  gap: 15px;
  margin-top: 27px;
}

.login-field {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.login-field label {
  color: var(--ink-soft);
  font-size: 11px;
  letter-spacing: 0.02em;
}

.login-input-wrap {
  position: relative;
}

.login-field-icon {
  position: absolute;
  top: 50%;
  left: 14px;
  display: grid;
  place-items: center;
  color: var(--muted);
  pointer-events: none;
  transform: translateY(-50%);
}

.login-input {
  width: 100%;
  height: 47px;
  padding: 0 14px 0 40px;
  border: 1px solid var(--line);
  border-radius: 13px;
  background: rgba(255, 253, 249, 0.86);
  color: var(--ink);
  font-size: 13px;
  transition: border-color 0.2s ease, box-shadow 0.2s ease, background 0.2s ease;
}

.login-input-wrap.has-toggle .login-input {
  padding-right: 48px;
}

.login-input::placeholder {
  color: #b0a294;
}

.login-input:focus {
  outline: none;
  border-color: rgba(180, 95, 67, 0.55);
  background: #fffdf9;
  box-shadow: 0 0 0 4px rgba(180, 95, 67, 0.09);
}

.login-input:disabled {
  opacity: 0.65;
  cursor: wait;
}

.login-password-toggle {
  position: absolute;
  top: 50%;
  right: 7px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 33px;
  height: 33px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: var(--muted);
  transform: translateY(-50%);
  transition: background 0.2s ease, color 0.2s ease;
}

.login-password-toggle:hover {
  background: rgba(30, 25, 20, 0.06);
  color: var(--ink);
}

.login-error {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 12px;
  background: var(--danger-soft);
  color: #8d352b;
  font-size: 11.5px;
  line-height: 1.6;
}

.login-error .app-icon {
  margin-top: 2px;
}

.login-submit {
  width: 100%;
  min-height: 48px;
  margin-top: 4px;
}

.login-divider {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 23px 0 15px;
  color: var(--muted);
  font-size: 9.5px;
  letter-spacing: 0.14em;
}

.login-divider::before,
.login-divider::after {
  content: "";
  flex: 1;
  height: 1px;
  background: var(--line);
}

.demo-panel {
  padding: 15px;
  border: 1px solid var(--line);
  border-radius: 18px;
  background: rgba(255, 252, 247, 0.68);
  box-shadow: var(--shadow-sm);
}

.demo-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 11px;
}

.demo-head strong,
.demo-head small {
  display: block;
}

.demo-head strong {
  color: var(--ink-2);
  font-size: 11.5px;
  font-weight: 600;
}

.demo-head small {
  margin-top: 1px;
  color: var(--muted);
  font-size: 9.5px;
}

.demo-badge {
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--sage-soft);
  color: var(--sage-dark);
  font-size: 8.5px;
  letter-spacing: 0.06em;
  white-space: nowrap;
}

.demo-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.demo-tenant {
  min-width: 0;
  padding: 10px;
  border: 1px solid var(--line);
  border-radius: 13px;
  background: rgba(255, 253, 249, 0.62);
}

.demo-tenant__head {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-bottom: 8px;
}

.demo-tenant__mark {
  display: grid;
  place-items: center;
  width: 25px;
  height: 25px;
  flex: none;
  border-radius: 9px;
  background: var(--ink);
  color: #f8eddf;
  font-family: var(--font-display);
  font-size: 13px;
}

.demo-tenant__head strong {
  display: block;
  color: var(--ink-2);
  font-size: 10.5px;
  font-weight: 600;
  line-height: 1.4;
}

.demo-tenant__head small {
  display: block;
  color: var(--muted);
  font-size: 8.5px;
  line-height: 1.4;
}

.demo-seat {
  display: flex;
  align-items: center;
  gap: 7px;
  width: 100%;
  padding: 7px 8px;
  border: 1px solid transparent;
  border-radius: 10px;
  background: rgba(246, 238, 226, 0.62);
  color: var(--ink-soft);
  text-align: left;
  transition: border-color 0.2s ease, background 0.2s ease, transform 0.2s ease;
}

.demo-seat + .demo-seat {
  margin-top: 5px;
}

.demo-seat:hover:not(:disabled) {
  border-color: rgba(180, 95, 67, 0.28);
  background: #fffaf3;
  transform: translateX(2px);
}

.demo-seat.active {
  border-color: rgba(180, 95, 67, 0.36);
  background: var(--clay-soft);
}

.demo-seat:disabled {
  opacity: 0.6;
  cursor: wait;
}

.seat-icon {
  display: grid;
  place-items: center;
  width: 25px;
  height: 25px;
  flex: none;
  border-radius: 8px;
}

.seat-icon--clay {
  background: var(--clay-soft);
  color: var(--clay-dark);
}

.seat-icon--sage {
  background: var(--sage-soft);
  color: var(--sage-dark);
}

.seat-copy {
  display: block;
  min-width: 0;
  flex: 1;
}

.seat-copy strong,
.seat-copy small {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.seat-copy strong {
  color: var(--ink-2);
  font-size: 10px;
  font-weight: 600;
  line-height: 1.5;
}

.seat-copy small {
  color: var(--muted);
  font-size: 8px;
  line-height: 1.45;
}

.demo-seat > .app-icon {
  color: var(--muted);
}

.demo-hint {
  margin-top: 10px;
  color: var(--muted);
  font-size: 9px;
  line-height: 1.6;
}

.login-footnote {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 18px;
  color: var(--muted);
  font-size: 9.5px;
  line-height: 1.6;
}

.spin {
  animation: login-spin 0.9s linear infinite;
}

@keyframes login-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 1180px) {
  .login-stage {
    padding: 34px 38px 28px;
  }
  .login-panel {
    padding: 40px 34px;
  }
  .login-pillars {
    gap: 12px;
  }
}

@media (max-width: 980px) {
  .login-page {
    grid-template-columns: minmax(0, 1fr);
  }
  .login-stage {
    position: relative;
    height: auto;
    min-height: 330px;
    padding: 26px 28px 30px;
  }
  .login-stage__content {
    min-height: 0;
    gap: 30px;
  }
  .login-copy {
    margin-top: 0;
    padding-top: 8px;
  }
  .login-copy h1 {
    font-size: clamp(35px, 6vw, 44px);
    margin: 12px 0 12px;
  }
  .login-copy p {
    font-size: 12px;
    line-height: 1.75;
  }
  .login-pillars {
    display: none;
  }
  .login-stage__foot {
    display: none;
  }
  .login-panel {
    align-items: flex-start;
    padding: 32px 24px 42px;
  }
  .login-panel__inner {
    max-width: 540px;
  }
}

@media (max-width: 640px) {
  .login-stage {
    min-height: 268px;
    padding: 22px 20px 24px;
  }
  .login-stage__content {
    gap: 24px;
  }
  .login-brand__mark {
    width: 38px;
    height: 38px;
    border-radius: 12px;
    font-size: 20px;
  }
  .login-brand__word strong {
    font-size: 22px;
  }
  .login-copy h1 {
    font-size: 31px;
    line-height: 1.25;
  }
  .login-copy p {
    font-size: 11.5px;
  }
  .login-panel {
    padding: 26px 16px 34px;
  }
  .login-panel__head h2 {
    font-size: 31px;
  }
  .login-form {
    margin-top: 22px;
  }
  .demo-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
