<script setup>
import { computed, onMounted, ref } from 'vue'
import { get, post } from '../api'
import { authState } from '../lib/auth'
import { toast } from '../lib/toast'
import {
  QA_DIMENSIONS,
  QA_STATUS,
  QA_VERDICT,
  formatDateTime,
  initials,
  snippet,
} from '../lib/ui'
import AppIcon from '../components/AppIcon.vue'
import ScoreRing from '../components/ScoreRing.vue'

const reviewerLabel = computed(() => {
  const user = authState.user
  if (!user) return '质检主管'
  return user.title ? `${user.name} · ${user.title}` : user.name
})

const props = defineProps({
  routeQuery: { type: Object, default: () => ({}) },
  navigate: { type: Function, default: () => {} },
  status: { type: Object, default: null },
})
const emit = defineEmits(['refresh-status'])

const allSamples = ref([])
const counts = ref({ pending: 0, confirmed: 0, rejected: 0, total: 0, average_score: 0 })
const selectedId = ref(null)
const sample = ref(null)
const session = ref(null)
const loading = ref(true)
const detailLoading = ref(false)
const listError = ref('')
const detailError = ref('')
const statusFilter = ref('all')
const verdictFilter = ref('all')
const reviewNote = ref('')
const reviewing = ref(false)
const manualOpen = ref(false)
const manualSessions = ref([])
const manualSessionId = ref('')
const manualLoading = ref(false)
const manualScoring = ref(false)

const statusTabs = computed(() => [
  { key: 'all', label: '全部样本', count: counts.value.total },
  { key: 'pending', label: '待复核', count: counts.value.pending },
  { key: 'confirmed', label: '已复核', count: counts.value.confirmed },
  { key: 'rejected', label: '已退回', count: counts.value.rejected },
])

const verdictMeta = computed(() =>
  ['优秀', '通过', '待复核', '不合格'].map((verdict) => ({
    verdict,
    tone: QA_VERDICT[verdict]?.tone || 'muted',
    count: allSamples.value.filter((item) => item.verdict === verdict).length,
  })),
)

const verdictOptions = ['优秀', '通过', '待复核', '不合格']

const filteredSamples = computed(() =>
  allSamples.value.filter((item) => {
    const byStatus = statusFilter.value === 'all' || item.status === statusFilter.value
    const byVerdict = verdictFilter.value === 'all' || item.verdict === verdictFilter.value
    return byStatus && byVerdict
  }),
)

const dimensionRows = computed(() => {
  const rule = sample.value?.dimensions?.rule || {}
  const model = sample.value?.dimensions?.model || {}
  return QA_DIMENSIONS.map((dimension) => ({
    ...dimension,
    rule: Number(rule[dimension.key] ?? 0),
    model: Number(model[dimension.key] ?? 0),
  }))
})

const transcriptMessages = computed(() => {
  const messages = (session.value?.messages || []).filter((item) => item.content)
  return messages.slice(-9)
})

const currentStatus = computed(() => QA_STATUS[sample.value?.status] || QA_STATUS.pending)

function verdictInfo(verdict) {
  return QA_VERDICT[verdict] || { tone: 'muted' }
}

function statusInfo(status) {
  return QA_STATUS[status] || { label: status || '待复核', tone: 'muted' }
}

function methodLabel(method) {
  return method === 'deepseek' ? 'DeepSeek 复核' : '规则镜像'
}

function bandLabel(score) {
  if (score >= 95) return '优秀'
  if (score >= 88) return '通过'
  if (score >= 76) return '待复核'
  return '不合格'
}

function transcriptRole(role) {
  if (['buyer', 'user', 'customer'].includes(role)) return 'buyer'
  if (role === 'human') return 'human'
  if (['assistant', 'ai'].includes(role)) return 'ai'
  return 'system'
}

function transcriptName(role) {
  const mapped = transcriptRole(role)
  if (mapped === 'buyer') return '顾客'
  if (mapped === 'human') return '人工专员'
  if (mapped === 'ai') return 'AI 客服'
  return '系统'
}

function pickFirstVisible() {
  if (filteredSamples.value.some((item) => item.id === selectedId.value)) return
  const first = filteredSamples.value[0]
  if (first) {
    selectSample(first.id)
  } else {
    selectedId.value = null
    sample.value = null
    session.value = null
    reviewNote.value = ''
  }
}

async function loadCounts() {
  try {
    counts.value = await get('/qa/counts')
  } catch {
    // 计数服务异常时，样本列表仍可独立工作。
  }
}

async function selectSample(id) {
  selectedId.value = id
  detailError.value = ''
  detailLoading.value = true
  try {
    const data = await get(`/qa/samples/${id}`)
    sample.value = data.sample
    session.value = data.session
    reviewNote.value = data.sample.review_note || ''
  } catch (err) {
    sample.value = null
    session.value = null
    detailError.value = err.message || '质检样本加载失败'
  } finally {
    detailLoading.value = false
  }
}

async function refreshData(preferId = null) {
  loading.value = true
  listError.value = ''
  try {
    const [sampleData] = await Promise.all([get('/qa/samples'), loadCounts()])
    allSamples.value = sampleData.samples || []
    const target = preferId ?? selectedId.value
    const targetExists = target && allSamples.value.some((item) => item.id === target)
    if (targetExists) {
      await selectSample(target)
    } else if (filteredSamples.value[0]) {
      await selectSample(filteredSamples.value[0].id)
    } else {
      selectedId.value = null
      sample.value = null
      session.value = null
      reviewNote.value = ''
    }
    emit('refresh-status')
  } catch (err) {
    listError.value = err.message || '质检样本加载失败'
  } finally {
    loading.value = false
  }
}

function setStatusFilter(key) {
  statusFilter.value = key
  pickFirstVisible()
}

function setVerdictFilter(event) {
  verdictFilter.value = event.target.value
  pickFirstVisible()
}

async function review(status) {
  if (!sample.value || reviewing.value) return
  const id = sample.value.id
  reviewing.value = true
  try {
    const result = await post(`/qa/samples/${id}/review`, {
      status,
      note: reviewNote.value.trim(),
    })
    sample.value = result.sample
    if (sample.value?.status) {
      reviewNote.value = sample.value.review_note || ''
    }
    toast(result.summary || '质检复核已保存', 'success')
    if (statusFilter.value !== 'all' && statusFilter.value !== status) {
      statusFilter.value = status
    }
    await refreshData(id)
  } catch (err) {
    toast(err.message || '质检复核失败', 'error')
  } finally {
    reviewing.value = false
  }
}

async function openManual() {
  manualOpen.value = true
  if (manualSessions.value.length) return
  manualLoading.value = true
  try {
    const data = await get('/chat/sessions')
    manualSessions.value = data.sessions || []
    if (!manualSessionId.value && manualSessions.value[0]) {
      manualSessionId.value = manualSessions.value[0].session_id
    }
  } catch (err) {
    toast(err.message || '会话加载失败', 'error')
  } finally {
    manualLoading.value = false
  }
}

async function runManualScore() {
  if (!manualSessionId.value || manualScoring.value) return
  manualScoring.value = true
  try {
    const result = await post('/qa/score', { session_id: manualSessionId.value, use_llm: null })
    toast(`已生成样本 ${result.sample.sample_no}，总分 ${Number(result.sample.total_score).toFixed(1)}`, 'success')
    manualOpen.value = false
    await refreshData()
    const created = allSamples.value.find((item) => item.sample_no === result.sample.sample_no)
    if (created) {
      statusFilter.value = 'all'
      verdictFilter.value = 'all'
      await selectSample(created.id)
    }
  } catch (err) {
    toast(err.message || '质检抽样失败', 'error')
  } finally {
    manualScoring.value = false
  }
}

onMounted(() => {
  const initial = Number(props.routeQuery?.sample)
  if (Number.isFinite(initial) && initial > 0) selectedId.value = initial
  refreshData()
})
</script>

<template>
  <div class="qa-view">
    <header class="page-head">
      <div>
        <div class="eyebrow"><AppIcon name="shield-check" :size="12" /> QUALITY WATCH</div>
        <h1>智能质检</h1>
        <p>把「感觉还行」变成可复核的证据。规则先看底线，模型再看语气与解决力，最后由人做确认。</p>
      </div>
      <div class="page-head-side">
        <span class="operator-chip">
          <span class="operator-dot" />
          <AppIcon name="shield-check" :size="13" />
          {{ reviewerLabel }}
        </span>
        <div class="refresh-row">
          <button class="btn btn-outline btn-sm" type="button" :disabled="loading" @click="refreshData">
            <AppIcon name="refresh" :size="14" /> 刷新
          </button>
          <button class="btn btn-primary btn-sm" type="button" @click="openManual">
            <AppIcon name="plus" :size="14" /> 手动抽检
          </button>
        </div>
      </div>
    </header>

    <div class="qa-overview panel">
      <div class="qa-overview__ring">
        <ScoreRing :score="counts.average_score || 0" :size="150" :stroke="10" />
      </div>
      <div class="qa-overview__copy">
        <span class="section-kicker">AVERAGE SCORE</span>
        <h2>这一轮对话的平均分</h2>
        <p>样本均来自真实会话的自动抽检。规则引擎占 70%，模型判断占 30%；分值不是终点，问题与证据才是。</p>
        <div class="qa-status-chips">
          <button type="button" class="status-chip" :class="{ 'is-active': statusFilter === 'pending' }" @click="setStatusFilter('pending')">
            待复核 <b>{{ counts.pending ?? 0 }}</b>
          </button>
          <span class="status-chip"><AppIcon name="check" :size="11" /> 已复核 <b>{{ counts.confirmed ?? 0 }}</b></span>
          <span class="status-chip"><AppIcon name="alert" :size="11" /> 已退回 <b>{{ counts.rejected ?? 0 }}</b></span>
        </div>
      </div>
      <div class="qa-overview__verdicts">
        <span class="section-kicker">DISTRIBUTION</span>
        <div v-for="item in verdictMeta" :key="item.verdict" class="verdict-row">
          <span class="verdict-dot" :class="`is-${item.tone}`" />
          <span>{{ item.verdict }}</span>
          <b>{{ item.count }}</b>
        </div>
        <div class="verdict-legend">
          <span>≥95 优秀</span>
          <span>≥88 通过</span>
          <span>≥76 待复核</span>
        </div>
      </div>
    </div>

    <div class="qa-toolbar">
      <div class="segmented" role="tablist" aria-label="复核状态">
        <button
          v-for="tab in statusTabs"
          :key="tab.key"
          type="button"
          class="segmented__item"
          :class="{ 'is-active': statusFilter === tab.key }"
          role="tab"
          :aria-selected="statusFilter === tab.key"
          @click="setStatusFilter(tab.key)"
        >
          {{ tab.label }}
          <span>{{ tab.count }}</span>
        </button>
      </div>
      <label class="verdict-select">
        <span>质检结论</span>
        <select :value="verdictFilter" @change="setVerdictFilter">
          <option value="all">全部结论</option>
          <option v-for="verdict in verdictOptions" :key="verdict" :value="verdict">{{ verdict }}</option>
        </select>
        <AppIcon name="chevron-down" :size="13" />
      </label>
    </div>

    <div v-if="listError" class="state-box panel">
      <strong>{{ listError }}</strong>
      <button class="btn btn-primary btn-sm" type="button" @click="refreshData">重新加载</button>
    </div>

    <div v-else class="qa-board">
      <section class="panel qa-list-panel">
        <div class="list-head">
          <div>
            <span class="section-kicker">SAMPLES</span>
            <h2 class="section-title">对话样本</h2>
          </div>
          <span class="list-total">{{ filteredSamples.length }} / {{ allSamples.length }}</span>
        </div>
        <div v-if="loading && !allSamples.length" class="sample-list">
          <span v-for="item in 4" :key="item" class="skeleton sample-skeleton" />
        </div>
        <div v-else-if="filteredSamples.length" class="sample-list">
          <button
            v-for="item in filteredSamples"
            :key="item.id"
            type="button"
            class="sample-item"
            :class="{ 'is-active': selectedId === item.id }"
            @click="selectSample(item.id)"
          >
            <span class="sample-score" :class="`is-${verdictInfo(item.verdict).tone}`">
              {{ Number(item.total_score || 0).toFixed(1) }}
            </span>
            <span class="sample-item__main">
              <span class="sample-item__top">
                <strong>{{ snippet(item.summary || '等待质检结论', 34) }}</strong>
                <span class="badge" :class="`badge--${verdictInfo(item.verdict).tone}`">{{ item.verdict }}</span>
              </span>
              <span class="sample-item__meta">
                <em>{{ item.customer_name || '顾客' }}</em>
                <em>{{ item.sample_no }}</em>
                <em v-if="item.ticket_no">{{ item.ticket_no }}</em>
              </span>
              <span class="sample-item__foot">
                <span class="badge" :class="`badge--${statusInfo(item.status).tone}`">{{ statusInfo(item.status).label }}</span>
                <time>{{ formatDateTime(item.created_at) }}</time>
              </span>
            </span>
          </button>
        </div>
        <div v-else class="state-box">
          <span class="state-icon"><AppIcon name="shield-check" :size="22" /></span>
          <strong>这一组还没有样本</strong>
          <span>调整筛选条件，或手动抽检一段对话。</span>
          <button class="btn btn-outline btn-sm" type="button" @click="setStatusFilter('all')">查看全部样本</button>
        </div>
        <div class="list-foot">
          <AppIcon name="info" :size="13" />
          <span>会话满 4 条消息或触发转人工后，系统会自动抽样。</span>
        </div>
      </section>

      <section class="panel qa-detail-panel">
        <div v-if="detailError" class="state-box">
          <strong>{{ detailError }}</strong>
          <button class="btn btn-primary btn-sm" type="button" @click="selectSample(selectedId)">重新加载</button>
        </div>
        <div v-else-if="detailLoading && !sample" class="detail-loading">
          <span class="skeleton detail-title-skeleton" />
          <span class="skeleton detail-score-skeleton" />
          <span class="skeleton detail-block-skeleton" />
        </div>
        <template v-else-if="sample">
          <div class="detail-head">
            <div class="detail-title-wrap">
              <div class="detail-kicker">
                <span class="sample-no">{{ sample.sample_no }}</span>
                <span class="badge" :class="`badge--${verdictInfo(sample.verdict).tone}`">{{ sample.verdict }}</span>
                <span class="badge" :class="`badge--${currentStatus.tone}`">{{ currentStatus.label }}</span>
              </div>
              <h2>{{ snippet(sample.summary || '本次对话的质检结论', 54) }}</h2>
              <div class="detail-meta">
                <span><AppIcon name="user" :size="12" /> {{ sample.customer_name || '顾客' }}</span>
                <span><AppIcon name="clock" :size="12" /> {{ formatDateTime(sample.created_at) }}</span>
                <span v-if="sample.ticket_no"><AppIcon name="tag" :size="12" /> {{ sample.ticket_no }}</span>
                <span>{{ methodLabel(sample.dimensions?.method) }}</span>
              </div>
            </div>
            <div class="detail-head__score">
              <span class="hero-score" :class="`is-${verdictInfo(sample.verdict).tone}`">
                {{ Number(sample.total_score || 0).toFixed(1) }}
              </span>
              <span class="hero-score-unit">/ 100</span>
            </div>
          </div>

          <div class="score-cards">
            <article class="score-card">
              <div class="score-card__top">
                <span>规则引擎</span>
                <em>权重 70%</em>
              </div>
              <div class="score-card__value">{{ Number(sample.rule_score || 0).toFixed(1) }}</div>
              <div class="score-bar">
                <span :style="{ width: `${Math.max(0, Math.min(100, Number(sample.rule_score) || 0))}%` }" />
              </div>
              <p>依据政策、流程与回复要素逐项检查。</p>
            </article>
            <article class="score-card">
              <div class="score-card__top">
                <span>模型复核</span>
                <em>权重 30%</em>
              </div>
              <div class="score-card__value">{{ Number(sample.model_score || 0).toFixed(1) }}</div>
              <div class="score-bar score-bar--model">
                <span :style="{ width: `${Math.max(0, Math.min(100, Number(sample.model_score) || 0))}%` }" />
              </div>
              <p>理解语气、共情与解决力，补充规则看不到的部分。</p>
            </article>
            <article class="score-card score-card--band">
              <div class="score-card__top">
                <span>结论区间</span>
                <em>{{ sample.verdict }}</em>
              </div>
              <div class="band-list">
                <span :class="{ 'is-on': sample.verdict === '优秀' }">≥ 95 优秀</span>
                <span :class="{ 'is-on': sample.verdict === '通过' }">≥ 88 通过</span>
                <span :class="{ 'is-on': sample.verdict === '待复核' }">≥ 76 待复核</span>
                <span :class="{ 'is-on': sample.verdict === '不合格' }">&lt; 76 不合格</span>
              </div>
            </article>
          </div>

          <div class="detail-section">
            <div class="section-row">
              <div>
                <span class="section-kicker">DIMENSIONS</span>
                <h3>五个维度</h3>
              </div>
              <span class="section-hint">规则评分 / 模型评分</span>
            </div>
            <div class="dimension-list">
              <div v-for="dimension in dimensionRows" :key="dimension.key" class="dimension-row">
                <div class="dimension-label">
                  <strong>{{ dimension.label }}</strong>
                  <span>{{ dimension.hint }}</span>
                </div>
                <div class="dimension-bars">
                  <span class="dimension-number">{{ dimension.rule.toFixed(0) }}<em>/{{ dimension.model.toFixed(0) }}</em></span>
                  <div class="dual-bar">
                    <span class="dual-bar__rule" :style="{ width: `${dimension.rule}%` }" />
                    <span class="dual-bar__model" :style="{ width: `${dimension.model}%` }" />
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div v-if="sample.issues?.length" class="detail-section">
            <div class="section-row">
              <div>
                <span class="section-kicker">FINDINGS</span>
                <h3>需要留意的地方</h3>
              </div>
              <span class="section-hint">{{ sample.issues.length }} 项</span>
            </div>
            <ul class="issue-list">
              <li v-for="issue in sample.issues" :key="issue">
                <span class="issue-mark"><AppIcon name="alert" :size="13" /></span>
                <span>{{ issue }}</span>
              </li>
            </ul>
          </div>
          <div v-else class="pass-note">
            <span class="pass-icon"><AppIcon name="check" :size="15" /></span>
            <div>
              <strong>规则与模型都没有发现明显缺项</strong>
              <p>这是一个可以拿来复用的好回复。</p>
            </div>
          </div>

          <div v-if="sample.dimensions?.intent" class="intent-note">
            <span class="section-kicker">INTENT</span>
            <strong>{{ sample.dimensions.intent }}</strong>
            <span>本次评分按该意图对应的规则分支执行。</span>
          </div>

          <div class="detail-section transcript-section">
            <div class="section-row">
              <div>
                <span class="section-kicker">TRANSCRIPT</span>
                <h3>会话原文</h3>
              </div>
              <button class="btn btn-ghost btn-sm" type="button" @click="props.navigate('chat', { session: sample.session_id })">
                查看完整会话 <AppIcon name="arrow-up-right" :size="13" />
              </button>
            </div>
            <div v-if="transcriptMessages.length" class="transcript">
              <div
                v-for="(message, index) in transcriptMessages"
                :key="index"
                class="transcript-line"
                :class="`is-${transcriptRole(message.role)}`"
              >
                <span class="transcript-name">{{ transcriptName(message.role) }}</span>
                <p>{{ message.content }}</p>
              </div>
            </div>
            <div v-else class="state-box">
              <strong>会话内容暂不可用</strong>
              <span>样本详情仍然保留，原始会话可能已重置。</span>
            </div>
          </div>

          <div class="review-area">
            <div class="section-row">
              <div>
                <span class="section-kicker">HUMAN REVIEW</span>
                <h3>人工复核</h3>
              </div>
              <span class="review-status">
                <i :class="`is-${currentStatus.tone}`" /> {{ currentStatus.label }}
              </span>
            </div>
            <textarea
              v-model="reviewNote"
              class="review-input"
              rows="3"
              maxlength="500"
              placeholder="写下复核意见，例如：转人工说明完整，可作为优秀范本；或指出需要返工的地方。"
            />
            <div class="review-actions">
              <button
                class="btn btn-outline btn-sm"
                type="button"
                :disabled="reviewing || sample.status === 'rejected'"
                @click="review('rejected')"
              >
                <AppIcon name="x" :size="14" /> 退回整改
              </button>
              <button
                v-if="sample.status !== 'pending'"
                class="btn btn-ghost btn-sm"
                type="button"
                :disabled="reviewing"
                @click="review('pending')"
              >
                恢复待复核
              </button>
              <button
                class="btn btn-primary btn-sm"
                type="button"
                :disabled="reviewing || sample.status === 'confirmed'"
                @click="review('confirmed')"
              >
                <AppIcon name="check" :size="14" /> {{ reviewing ? '保存中' : '确认通过' }}
              </button>
            </div>
            <div v-if="sample.reviewed_by" class="review-meta">
              上一次复核：{{ sample.reviewed_by }} · {{ formatDateTime(sample.reviewed_at) }}
            </div>
          </div>
        </template>
        <div v-else class="detail-empty">
          <span class="empty-orbit"><AppIcon name="shield-check" :size="27" /></span>
          <span class="section-kicker">QUALITY, WITH EVIDENCE</span>
          <h2>选一个样本，看见判断依据</h2>
          <p>分数之下，是规则、模型与原文。复核的动作，是把这一点诚实留给下一位同事。</p>
        </div>
      </section>
    </div>

    <div v-if="manualOpen" class="dialog-backdrop" @click.self="manualOpen = false">
      <div class="dialog-panel panel" role="dialog" aria-modal="true" aria-label="手动抽检">
        <div class="dialog-head">
          <div>
            <span class="section-kicker">SAMPLE A CONVERSATION</span>
            <h2>把一段对话交给质检</h2>
          </div>
          <button class="icon-btn" type="button" aria-label="关闭" @click="manualOpen = false">
            <AppIcon name="x" :size="17" />
          </button>
        </div>
        <p class="dialog-copy">选择一段会话，立即生成一份新的质检样本。若当前未配置模型密钥，将使用规则镜像进行模型复核。</p>
        <label class="manual-label">
          <span>选择会话</span>
          <select v-model="manualSessionId" class="manual-select" :disabled="manualLoading">
            <option v-if="manualLoading" value="">会话加载中…</option>
            <option v-for="item in manualSessions" :key="item.session_id" :value="item.session_id">
              {{ item.customer_name || '顾客' }} · {{ item.title || '新会话' }}
            </option>
          </select>
        </label>
        <div v-if="!manualSessions.length && !manualLoading" class="state-box">
          <strong>还没有可抽检的会话</strong>
          <span>先去服务台聊几句话。</span>
        </div>
        <div class="dialog-actions">
          <button class="btn btn-outline btn-sm" type="button" @click="manualOpen = false">取消</button>
          <button class="btn btn-primary btn-sm" type="button" :disabled="!manualSessionId || manualScoring" @click="runManualScore">
            <AppIcon name="shield-check" :size="14" /> {{ manualScoring ? '评分中' : '开始质检' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.qa-view {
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
.refresh-row {
  display: flex;
  align-items: center;
  gap: 7px;
}
.qa-overview {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) 165px;
  align-items: center;
  gap: 25px;
  padding: 20px 23px;
  border-radius: 19px;
}
.qa-overview__copy h2 {
  margin-top: 6px;
  font-family: var(--font-display);
  font-size: clamp(22px, 2.2vw, 28px);
  font-weight: 500;
  letter-spacing: -0.02em;
}
.qa-overview__copy p {
  max-width: 490px;
  margin-top: 7px;
  color: var(--muted);
  font-size: 10px;
  line-height: 1.75;
}
.qa-status-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 12px;
}
.status-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 8px;
  border: 1px solid var(--line);
  border-radius: 7px;
  background: rgba(255, 253, 249, 0.6);
  color: var(--muted);
  font-size: 8.5px;
  transition: all 0.18s ease;
}
.status-chip b {
  color: var(--ink);
  font-weight: 500;
  font-variant-numeric: tabular-nums;
}
.status-chip.is-active {
  border-color: rgba(138, 154, 123, 0.4);
  background: var(--sage-soft);
  color: var(--sage-dark);
}
.qa-overview__verdicts {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-left: 19px;
  border-left: 1px solid var(--line);
}
.verdict-row {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--ink-soft);
  font-size: 9.5px;
}
.verdict-row b {
  margin-left: auto;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
}
.verdict-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
}
.verdict-dot.is-sage { background: var(--sage); }
.verdict-dot.is-warning { background: var(--amber); }
.verdict-dot.is-danger { background: var(--danger); }
.verdict-dot.is-muted { background: #b9ac9c; }
.verdict-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 3px 8px;
  margin-top: 2px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
  color: #ae9e8a;
  font-size: 7.5px;
}
.qa-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 14px 0 11px;
}
.segmented {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 3px;
  padding: 3px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: rgba(255, 252, 248, 0.6);
}
.segmented__item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: var(--muted);
  font-size: 9.5px;
  transition: all 0.18s ease;
}
.segmented__item span {
  color: #aa9985;
  font-size: 8px;
}
.segmented__item:hover {
  color: var(--ink);
}
.segmented__item.is-active {
  background: var(--paper);
  color: var(--ink);
  box-shadow: 0 2px 8px rgba(89, 64, 42, 0.06);
}
.verdict-select {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--muted);
  font-size: 9px;
}
.verdict-select select {
  appearance: none;
  padding: 6px 25px 6px 9px;
  border: 1px solid var(--line);
  border-radius: 8px;
  outline: none;
  background: rgba(255, 252, 248, 0.8);
  color: var(--ink-soft);
  font-size: 9.5px;
  cursor: pointer;
}
.verdict-select .app-icon {
  position: absolute;
  right: 8px;
  pointer-events: none;
  color: var(--muted);
}
.qa-board {
  display: grid;
  grid-template-columns: minmax(280px, 330px) minmax(0, 1fr);
  align-items: start;
  gap: 14px;
}
.qa-list-panel {
  position: sticky;
  top: 10px;
  display: flex;
  flex-direction: column;
  height: min(720px, calc(100vh - 175px));
  min-height: 480px;
  padding: 16px 12px 11px;
  overflow: hidden;
  border-radius: 19px;
}
.list-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 8px;
  padding: 1px 6px 10px;
}
.list-head .section-title {
  margin-top: 4px;
  font-size: 20px;
}
.list-total {
  color: var(--muted);
  font-size: 8.5px;
  font-variant-numeric: tabular-nums;
}
.sample-list {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 4px;
  overflow: auto;
  padding: 0 1px 4px;
}
.sample-item {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  width: 100%;
  padding: 10px 8px;
  border: 1px solid transparent;
  border-radius: 11px;
  background: transparent;
  color: var(--ink);
  text-align: left;
  transition: all 0.18s ease;
}
.sample-item:hover {
  background: rgba(250, 245, 237, 0.9);
}
.sample-item.is-active {
  border-color: rgba(180, 95, 67, 0.22);
  background: #fbf5ec;
  box-shadow: inset 2px 0 0 var(--clay);
}
.sample-score {
  display: grid;
  place-items: center;
  flex: none;
  width: 39px;
  height: 39px;
  border-radius: 10px;
  font-family: var(--font-display);
  font-size: 15px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.sample-score.is-sage { background: var(--sage-soft); color: var(--sage-dark); }
.sample-score.is-warning { background: var(--amber-soft); color: #7e5724; }
.sample-score.is-danger { background: var(--danger-soft); color: #8d352b; }
.sample-score.is-muted { background: #ede5da; color: var(--ink-soft); }
.sample-item__main {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}
.sample-item__top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 6px;
}
.sample-item__top strong {
  display: -webkit-box;
  overflow: hidden;
  font-size: 10px;
  font-weight: 500;
  line-height: 1.5;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.sample-item__top .badge {
  flex: none;
  margin-top: 1px;
}
.sample-item__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 7px;
  color: var(--muted);
  font-size: 8px;
}
.sample-item__meta em {
  font-style: normal;
}
.sample-item__meta em:first-child {
  color: var(--ink-soft);
}
.sample-item__meta em:last-child {
  font-variant-numeric: tabular-nums;
}
.sample-item__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.sample-item__foot time {
  color: #b3a391;
  font-size: 7.5px;
}
.list-foot {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin-top: 8px;
  padding: 9px 6px 0;
  border-top: 1px solid var(--line);
  color: #ad9d8b;
  font-size: 8px;
  line-height: 1.55;
}
.list-foot .app-icon {
  flex: none;
  margin-top: 1px;
}
.qa-detail-panel {
  min-width: 0;
  padding: 19px 21px;
  border-radius: 19px;
}
.detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 15px;
}
.detail-kicker {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.sample-no {
  color: var(--muted);
  font-size: 8.5px;
  letter-spacing: 0.05em;
  font-variant-numeric: tabular-nums;
}
.detail-title-wrap h2 {
  margin-top: 7px;
  font-family: var(--font-display);
  font-size: clamp(19px, 2.1vw, 25px);
  font-weight: 500;
  line-height: 1.3;
  letter-spacing: -0.02em;
}
.detail-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 11px;
  margin-top: 8px;
  color: var(--muted);
  font-size: 9px;
}
.detail-meta span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.detail-head__score {
  display: flex;
  flex: none;
  align-items: baseline;
  gap: 2px;
}
.hero-score {
  font-family: var(--font-display);
  font-size: clamp(38px, 4.3vw, 54px);
  font-weight: 500;
  line-height: 0.9;
  letter-spacing: -0.05em;
  font-variant-numeric: tabular-nums;
}
.hero-score.is-sage { color: var(--sage-dark); }
.hero-score.is-warning { color: #a5752e; }
.hero-score.is-danger { color: #a94235; }
.hero-score.is-muted { color: var(--ink-soft); }
.hero-score-unit {
  color: var(--muted);
  font-size: 8.5px;
}
.score-cards {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 9px;
  margin-top: 17px;
}
.score-card {
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: rgba(255, 253, 249, 0.64);
}
.score-card__top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 7px;
  color: var(--ink-soft);
  font-size: 9px;
}
.score-card__top em {
  color: #aa9986;
  font-size: 7.5px;
  font-style: normal;
}
.score-card__value {
  margin-top: 9px;
  font-family: var(--font-display);
  font-size: 27px;
  font-weight: 500;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}
.score-bar {
  height: 4px;
  margin-top: 9px;
  overflow: hidden;
  border-radius: 3px;
  background: #eee3d4;
}
.score-bar span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--sage);
}
.score-bar--model span { background: #8c9b7b; }
.score-card p {
  margin-top: 7px;
  color: var(--muted);
  font-size: 7.5px;
  line-height: 1.5;
}
.band-list {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px;
  margin-top: 10px;
}
.band-list span {
  padding: 4px 5px;
  border-radius: 5px;
  background: #f4ecdf;
  color: #a49380;
  font-size: 7.5px;
  text-align: center;
}
.band-list span.is-on {
  background: var(--ink);
  color: #fdf7ec;
}
.detail-section {
  margin-top: 20px;
  padding-top: 17px;
  border-top: 1px solid var(--line);
}
.section-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}
.section-row h3 {
  margin-top: 5px;
  font-family: var(--font-display);
  font-size: 18px;
  font-weight: 500;
}
.section-hint {
  padding-top: 2px;
  color: #aa9986;
  font-size: 8px;
  white-space: nowrap;
}
.dimension-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.dimension-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(150px, 0.85fr);
  align-items: center;
  gap: 15px;
}
.dimension-label strong {
  display: block;
  font-size: 9.5px;
  font-weight: 500;
}
.dimension-label span {
  display: block;
  margin-top: 2px;
  color: var(--muted);
  font-size: 8px;
}
.dimension-bars {
  display: flex;
  align-items: center;
  gap: 9px;
}
.dimension-number {
  flex: none;
  width: 47px;
  color: var(--ink-soft);
  font-family: var(--font-display);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  text-align: right;
}
.dimension-number em {
  color: #a79682;
  font-family: var(--font-body);
  font-size: 8px;
  font-style: normal;
}
.dual-bar {
  flex: 1;
  height: 6px;
  overflow: hidden;
  border-radius: 5px;
  background: #eee3d4;
}
.dual-bar__rule,
.dual-bar__model {
  display: block;
  height: 2px;
  border-radius: 2px;
}
.dual-bar__rule { margin-top: 1px; background: var(--ink-soft); }
.dual-bar__model { margin-top: 1px; background: var(--sage); }
.issue-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.issue-list li {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 9px 10px;
  border-radius: 9px;
  background: #fbf2e6;
  color: var(--ink-soft);
  font-size: 9.5px;
  line-height: 1.55;
}
.issue-mark {
  display: grid;
  place-items: center;
  flex: none;
  width: 20px;
  height: 20px;
  margin-top: -1px;
  border-radius: 50%;
  background: var(--amber-soft);
  color: #9a6a27;
}
.pass-note {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  margin-top: 18px;
  padding: 11px 12px;
  border: 1px solid rgba(138, 154, 123, 0.2);
  border-radius: 11px;
  background: #f5f7f0;
}
.pass-icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 25px;
  height: 25px;
  border-radius: 50%;
  background: var(--sage-soft);
  color: var(--sage-dark);
}
.pass-note strong {
  display: block;
  font-size: 9.5px;
  font-weight: 500;
}
.pass-note p {
  margin-top: 3px;
  color: var(--muted);
  font-size: 8.5px;
}
.intent-note {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 5px 9px;
  margin-top: 15px;
  padding: 9px 10px;
  border-radius: 9px;
  background: #f4ecdf;
  color: var(--muted);
  font-size: 8.5px;
}
.intent-note strong {
  color: var(--ink-soft);
  font-family: var(--font-display);
  font-size: 12px;
  font-weight: 500;
}
.tape-section {
  padding-bottom: 2px;
}
.transcript {
  display: flex;
  flex-direction: column;
  gap: 9px;
  padding: 13px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: rgba(250, 246, 239, 0.6);
}
.transcript-line {
  display: grid;
  grid-template-columns: 53px minmax(0, 1fr);
  gap: 8px;
  align-items: baseline;
}
.transcript-name {
  color: #a3907a;
  font-size: 8px;
  text-align: right;
}
.transcript-line p {
  color: var(--ink-soft);
  font-size: 9px;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
}
.transcript-line.is-ai p {
  color: #65725d;
}
.transcript-line.is-human p {
  color: #8f6b45;
}
.review-area {
  margin-top: 20px;
  padding: 15px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: #fbf7f0;
}
.review-status {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--muted);
  font-size: 8px;
}
.review-status i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #b9ac9c;
}
.review-status i.is-warning { background: var(--amber); }
.review-status i.is-sage { background: var(--sage); }
.review-status i.is-danger { background: var(--danger); }
.review-input {
  width: 100%;
  padding: 9px 10px;
  border: 1px solid var(--line);
  border-radius: 9px;
  outline: none;
  background: #fffdf9;
  color: var(--ink);
  font-size: 9.5px;
  line-height: 1.65;
  resize: vertical;
}
.review-input::placeholder { color: #b5a593; }
.review-input:focus {
  border-color: rgba(180, 95, 67, 0.4);
  box-shadow: 0 0 0 3px rgba(180, 95, 67, 0.06);
}
.review-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 6px;
  margin-top: 10px;
}
.review-meta {
  margin-top: 9px;
  color: #aa9986;
  font-size: 8px;
}
.detail-loading {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.detail-title-skeleton { height: 31px; width: 55%; }
.detail-score-skeleton { height: 70px; width: 42%; }
.detail-block-skeleton { height: 200px; border-radius: 12px; }
.detail-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: 470px;
  text-align: center;
}
.empty-orbit {
  display: grid;
  place-items: center;
  width: 60px;
  height: 60px;
  margin-bottom: 15px;
  border-radius: 50%;
  background: var(--sage-soft);
  color: var(--sage-dark);
}
.detail-empty h2 {
  margin-top: 7px;
  font-family: var(--font-display);
  font-size: 24px;
  font-weight: 500;
}
.detail-empty p {
  max-width: 330px;
  margin-top: 9px;
  color: var(--muted);
  font-size: 10px;
  line-height: 1.75;
}
.sample-skeleton {
  display: block;
  height: 84px;
  border-radius: 11px;
}
.manual-label {
  display: block;
  margin-top: 13px;
  color: var(--muted);
  font-size: 9px;
}
.manual-select {
  display: block;
  width: 100%;
  margin-top: 7px;
  padding: 9px 10px;
  border: 1px solid var(--line);
  border-radius: 9px;
  outline: none;
  background: #fffdf9;
  color: var(--ink);
  font-size: 10px;
}
.manual-select:focus { border-color: rgba(180, 95, 67, 0.4); }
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
.dialog-actions {
  display: flex;
  justify-content: flex-end;
  gap: 7px;
  margin-top: 15px;
}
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
@keyframes dialog-in {
  from { opacity: 0; transform: translateY(7px) scale(0.985); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}
@media (max-width: 1120px) {
  .qa-overview {
    grid-template-columns: auto minmax(0, 1fr);
    gap: 18px;
  }
  .qa-overview__verdicts {
    grid-column: 1 / -1;
    flex-direction: row;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px 16px;
    padding: 12px 0 0;
    border-top: 1px solid var(--line);
    border-left: 0;
  }
  .verdict-legend {
    flex-basis: 100%;
    margin-top: 0;
    padding-top: 7px;
  }
  .qa-board {
    grid-template-columns: minmax(250px, 285px) minmax(0, 1fr);
  }
}
@media (max-width: 940px) {
  .qa-board {
    grid-template-columns: minmax(0, 1fr);
  }
  .qa-list-panel {
    position: static;
    height: auto;
    max-height: 370px;
    min-height: 0;
  }
  .sample-list {
    max-height: 250px;
  }
  .qa-overview {
    grid-template-columns: auto minmax(0, 1fr);
  }
  .score-cards {
    grid-template-columns: 1fr 1fr;
  }
  .score-card--band {
    grid-column: 1 / -1;
  }
  .band-list {
    grid-template-columns: repeat(4, 1fr);
  }
}
@media (max-width: 640px) {
  .qa-overview {
    grid-template-columns: minmax(0, 1fr);
    justify-items: center;
    text-align: center;
    padding: 16px;
  }
  .qa-overview__copy p {
    margin-left: auto;
    margin-right: auto;
  }
  .qa-status-chips {
    justify-content: center;
  }
  .qa-overview__verdicts {
    justify-content: center;
    text-align: left;
  }
  .qa-toolbar {
    align-items: flex-start;
    flex-direction: column;
  }
  .qa-detail-panel {
    padding: 15px;
  }
  .detail-head {
    flex-direction: column;
    gap: 10px;
  }
  .detail-head__score {
    order: -1;
  }
  .score-cards {
    grid-template-columns: 1fr;
  }
  .score-card--band {
    grid-column: auto;
  }
  .band-list {
    grid-template-columns: 1fr 1fr;
  }
  .dimension-row {
    grid-template-columns: 1fr;
    gap: 5px;
  }
  .dimension-number {
    text-align: left;
  }
  .page-head-side {
    align-items: flex-start;
  }
  .refresh-row {
    flex-wrap: wrap;
  }
}
</style>
