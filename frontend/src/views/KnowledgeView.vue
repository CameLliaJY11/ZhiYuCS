<script setup>
import { computed, onMounted, ref } from 'vue'
import { get, qs } from '../api'
import { toast } from '../lib/toast'
import { formatDateTime, snippet } from '../lib/ui'
import AppIcon from '../components/AppIcon.vue'

const props = defineProps({
  routeQuery: { type: Object, default: () => ({}) },
  navigate: { type: Function, default: () => {} },
  status: { type: Object, default: null },
})
const emit = defineEmits(['refresh-status'])

const docs = ref([])
const selectedId = ref('')
const doc = ref(null)
const activeScope = ref('全部')
const loading = ref(true)
const docLoading = ref(false)
const error = ref('')
const docError = ref('')

const queryInput = ref('')
const searchQuery = ref('')
const searchActive = ref(false)
const searching = ref(false)
const searchError = ref('')
const citations = ref([])
const searchSummary = ref('')

const suggestions = [
  '7 天无理由',
  '尺码怎么选',
  '真丝洗护',
  '优惠券可以叠加吗',
  '色差',
  '发票',
]

const scopeOptions = computed(() => {
  const scopes = new Set(docs.value.map((item) => item.scope).filter(Boolean))
  return ['全部', ...scopes]
})

const filteredDocs = computed(() => {
  if (activeScope.value === '全部') return docs.value
  return docs.value.filter((item) => item.scope === activeScope.value)
})

const categoryCount = computed(() => new Set(docs.value.map((item) => item.category).filter(Boolean)).size)
const productDocCount = computed(() => docs.value.filter((item) => item.product_id).length)

const docLines = computed(() => {
  if (!doc.value) return []
  const raw = doc.value.content || ''
  const lines = raw.split('\n')
  if (lines[0]?.trim() === doc.value.title?.trim()) lines.shift()
  return lines.map((line) => line.trim()).filter(Boolean)
})

function selectFirstVisible() {
  if (filteredDocs.value.some((item) => item.id === selectedId.value)) return
  if (filteredDocs.value[0]) {
    selectDoc(filteredDocs.value[0].id)
  } else {
    selectedId.value = ''
    doc.value = null
  }
}

async function loadDocs() {
  loading.value = true
  error.value = ''
  try {
    const data = await get('/knowledge')
    docs.value = data.documents || []
    if (selectedId.value && docs.value.some((item) => item.id === selectedId.value)) {
      await selectDoc(selectedId.value)
    } else if (filteredDocs.value.some((item) => item.id === selectedId.value)) {
      await selectDoc(selectedId.value)
    } else if (filteredDocs.value[0]) {
      await selectDoc(filteredDocs.value[0].id)
    } else {
      selectedId.value = ''
      doc.value = null
    }
    emit('refresh-status')
  } catch (err) {
    error.value = err.message || '知识库加载失败'
  } finally {
    loading.value = false
  }
}

async function selectDoc(id) {
  selectedId.value = id
  docError.value = ''
  docLoading.value = true
  try {
    const data = await get(`/knowledge/${id}`)
    doc.value = data.document
  } catch (err) {
    doc.value = null
    docError.value = err.message || '知识文档加载失败'
  } finally {
    docLoading.value = false
  }
}

function setScope(scope) {
  if (activeScope.value === scope) return
  activeScope.value = scope
  selectFirstVisible()
}

async function runSearch(query = queryInput.value) {
  const text = String(query || '').trim()
  if (!text) {
    toast('先写下你想查的问题', 'info')
    return
  }
  queryInput.value = text
  searchQuery.value = text
  searchActive.value = true
  searching.value = true
  searchError.value = ''
  citations.value = []
  searchSummary.value = ''
  try {
    const data = await get(`/knowledge/search${qs({ q: text, top_k: 5 })}`)
    citations.value = data.citations || []
    searchSummary.value = data.summary || ''
    if (citations.value[0]?.doc_id) {
      await selectDoc(citations.value[0].doc_id)
    } else {
      doc.value = null
    }
  } catch (err) {
    searchError.value = err.message || '检索失败'
  } finally {
    searching.value = false
  }
}

function clearSearch() {
  searchActive.value = false
  searchQuery.value = ''
  searchError.value = ''
  citations.value = []
  searchSummary.value = ''
  if (selectedId.value && docs.value.some((item) => item.id === selectedId.value)) {
    if (filteredDocs.value.some((item) => item.id === selectedId.value)) {
      selectDoc(selectedId.value)
    } else {
      selectFirstVisible()
    }
  }
}

async function copyDocId() {
  if (!doc.value) return
  try {
    await navigator.clipboard.writeText(doc.value.id)
    toast('文档编号已复制', 'success')
  } catch {
    toast('复制失败，请手动选择文档编号', 'error')
  }
}

onMounted(() => {
  const initial = props.routeQuery?.doc
  if (initial) selectedId.value = String(initial)
  loadDocs()
})
</script>

<template>
  <div class="knowledge-view">
    <header class="page-head">
      <div>
        <div class="eyebrow"><AppIcon name="book-open" :size="12" /> KNOWLEDGE GROUNDING</div>
        <h1>知识中枢</h1>
        <p>先查依据，再给答案。商品、尺码、售后与洗护知识都在这里，回答是否靠谱，可以沿着出处往回找。</p>
      </div>
      <div class="page-head-side">
        <button class="btn btn-outline btn-sm" type="button" :disabled="loading" @click="loadDocs">
          <AppIcon name="refresh" :size="14" /> 刷新知识
        </button>
      </div>
    </header>

    <div v-if="error" class="state-box panel">
      <strong>{{ error }}</strong>
      <button class="btn btn-primary btn-sm" type="button" @click="loadDocs">重新加载</button>
    </div>

    <template v-else>
      <section class="knowledge-search panel">
        <div class="knowledge-search__intro">
          <span class="section-kicker">RETRIEVAL, NOT RECITATION</span>
          <h2>让每一句回答，<br />都有出处。</h2>
          <p>知识库不是摆设。它会和商品、订单与售后规则一起，被 AI 在回答前真实检索。</p>
          <div class="knowledge-stats">
            <div class="knowledge-stat">
              <strong>{{ docs.length }}</strong>
              <span>篇文档</span>
            </div>
            <div class="knowledge-stat">
              <strong>{{ categoryCount }}</strong>
              <span>个主题</span>
            </div>
            <div class="knowledge-stat">
              <strong>{{ productDocCount }}</strong>
              <span>条商品关联</span>
            </div>
          </div>
        </div>
        <div class="knowledge-search__form-wrap">
          <form class="knowledge-search-form" @submit.prevent="runSearch()">
            <span class="search-icon"><AppIcon name="search" :size="18" /></span>
            <input
              v-model="queryInput"
              class="knowledge-search-input"
              type="search"
              placeholder="例如：签收后多久可以退？"
              aria-label="检索知识"
            />
            <button class="btn btn-primary search-submit" type="submit" :disabled="searching">
              {{ searching ? '检索中' : '检索知识' }}
              <AppIcon name="arrow-right" :size="14" />
            </button>
          </form>
          <div class="search-suggestions">
            <span class="suggestion-label">试试</span>
            <button
              v-for="item in suggestions"
              :key="item"
              type="button"
              class="suggestion-chip"
              @click="runSearch(item)"
            >
              {{ item }}
            </button>
          </div>
          <div v-if="searchActive" class="search-current">
            <AppIcon name="quote" :size="13" />
            <span>最近检索：{{ searchQuery }}</span>
            <button type="button" class="search-clear" @click="clearSearch">退出检索</button>
          </div>
        </div>
      </section>

      <div class="knowledge-board">
        <section class="panel knowledge-list-panel">
          <div class="list-head">
            <div>
              <span class="section-kicker">{{ searchActive ? 'CITATIONS' : 'LIBRARY' }}</span>
              <h2 class="section-title">{{ searchActive ? '检索结果' : '知识目录' }}</h2>
            </div>
            <span class="list-total">{{ searchActive ? citations.length : filteredDocs.length }} 篇</span>
          </div>

          <template v-if="searchActive">
            <div v-if="searching" class="doc-list">
              <span v-for="item in 3" :key="item" class="skeleton doc-skeleton" />
            </div>
            <div v-else-if="searchError" class="state-box">
              <strong>{{ searchError }}</strong>
              <button class="btn btn-primary btn-sm" type="button" @click="runSearch(searchQuery)">重新检索</button>
            </div>
            <template v-else-if="citations.length">
              <div class="search-summary">
                <AppIcon name="sparkles" :size="13" />
                <span>{{ searchSummary || `命中 ${citations.length} 条相关依据` }}</span>
              </div>
              <div class="doc-list">
                <button
                  v-for="(item, index) in citations"
                  :key="item.doc_id"
                  type="button"
                  class="doc-item"
                  :class="{ 'is-active': selectedId === item.doc_id }"
                  @click="selectDoc(item.doc_id)"
                >
                  <span class="doc-index">{{ String(index + 1).padStart(2, '0') }}</span>
                  <span class="doc-item__main">
                    <span class="doc-item__top">
                      <strong>{{ item.title }}</strong>
                      <span class="score-pill">{{ Number(item.score || 0).toFixed(1) }}</span>
                    </span>
                    <span class="doc-item__meta">{{ item.doc_id }} · {{ item.category || '通用' }}</span>
                    <span class="doc-snippet">{{ snippet(item.snippet || '', 70) }}</span>
                  </span>
                </button>
              </div>
            </template>
            <div v-else class="state-box">
              <span class="state-icon"><AppIcon name="search" :size="22" /></span>
              <strong>知识库里暂时没有直接依据</strong>
              <span>可以换一种问法，或先查看全部知识文档。</span>
              <button class="btn btn-outline btn-sm" type="button" @click="clearSearch">查看全部知识</button>
            </div>
          </template>

          <template v-else>
            <div class="scope-tabs" role="tablist" aria-label="知识范围">
              <button
                v-for="scope in scopeOptions"
                :key="scope"
                type="button"
                class="scope-tab"
                :class="{ 'is-active': activeScope === scope }"
                role="tab"
                :aria-selected="activeScope === scope"
                @click="setScope(scope)"
              >
                {{ scope }}
              </button>
            </div>
            <div v-if="loading && !docs.length" class="doc-list">
              <span v-for="item in 4" :key="item" class="skeleton doc-skeleton" />
            </div>
            <div v-else-if="filteredDocs.length" class="doc-list">
              <button
                v-for="item in filteredDocs"
                :key="item.id"
                type="button"
                class="doc-item"
                :class="{ 'is-active': selectedId === item.id }"
                @click="selectDoc(item.id)"
              >
                <span class="doc-item__main">
                  <span class="doc-item__top">
                    <strong>{{ item.title }}</strong>
                    <span class="doc-type">{{ item.category || '通用' }}</span>
                  </span>
                  <span class="doc-item__meta">{{ item.id }} · {{ item.scope }}</span>
                  <span class="doc-snippet">{{ snippet(item.content || '', 64) }}</span>
                </span>
              </button>
            </div>
            <div v-else class="state-box">
              <strong>这个范围还没有文档</strong>
              <span>切换到其他知识范围看看。</span>
            </div>
            <div class="list-foot">
              <AppIcon name="info" :size="13" />
              <span>知识片段会被送入 RAG 检索，回答时附上引用编号。</span>
            </div>
          </template>
        </section>

        <section class="panel knowledge-doc-panel">
          <div v-if="docError" class="state-box">
            <strong>{{ docError }}</strong>
            <button class="btn btn-primary btn-sm" type="button" @click="selectDoc(selectedId)">重新加载</button>
          </div>
          <div v-else-if="docLoading && !doc" class="doc-loading">
            <span class="skeleton doc-title-skeleton" />
            <span class="skeleton doc-sub-skeleton" />
            <span class="skeleton doc-body-skeleton" />
            <span class="skeleton doc-body-skeleton doc-body-skeleton--short" />
          </div>
          <template v-else-if="doc">
            <div class="doc-head">
              <div class="doc-kicker">
                <span class="doc-id">{{ doc.id }}</span>
                <span class="badge badge--blue">{{ doc.scope }}</span>
                <span class="badge badge--muted">{{ doc.category || '通用' }}</span>
              </div>
              <div class="doc-title-row">
                <h2>{{ doc.title }}</h2>
                <button class="icon-btn" type="button" aria-label="复制文档编号" title="复制文档编号" @click="copyDocId">
                  <AppIcon name="copy" :size="15" />
                </button>
              </div>
              <div class="doc-meta">
                <span v-if="doc.product_id"><AppIcon name="tag" :size="12" /> {{ doc.product_id }}</span>
                <span><AppIcon name="clock" :size="12" /> 更新于 {{ formatDateTime(doc.updated_at) }}</span>
              </div>
              <div v-if="doc.tags?.length" class="doc-tags">
                <span v-for="tag in doc.tags" :key="tag"># {{ tag }}</span>
              </div>
            </div>
            <div class="doc-paper">
              <div class="paper-mark">
                <span class="section-kicker">SOURCE DOCUMENT</span>
                <span>检索命中时，这段内容会作为回答依据。</span>
              </div>
              <p v-for="(line, index) in docLines" :key="index" class="doc-line">{{ line }}</p>
            </div>
            <div class="doc-foot">
              <div class="doc-foot__copy">
                <AppIcon name="layers" :size="14" />
                <span>由知识中枢统一维护 · 可用于商品顾问、售后与通用服务</span>
              </div>
              <button class="btn btn-ghost btn-sm" type="button" @click="runSearch(doc.title)">
                检索相关 <AppIcon name="arrow-up-right" :size="13" />
              </button>
            </div>
          </template>
          <div v-else class="doc-empty">
            <span class="empty-orbit"><AppIcon name="book-open" :size="27" /></span>
            <span class="section-kicker">KNOWLEDGE, WITH PROVENANCE</span>
            <h2>翻开一页，看见回答的依据</h2>
            <p>从左侧选择文档，或者在搜索框里问一个真实会出现在客服对话里的问题。</p>
          </div>
        </section>
      </div>
    </template>
  </div>
</template>

<style scoped>
.knowledge-view {
  padding-bottom: 10px;
}
.knowledge-search {
  display: grid;
  grid-template-columns: minmax(220px, 0.8fr) minmax(0, 1.2fr);
  gap: 30px;
  align-items: center;
  padding: 22px 24px;
  border-radius: 19px;
  background:
    radial-gradient(circle at 89% 22%, rgba(194, 153, 120, 0.17), transparent 27%),
    linear-gradient(118deg, rgba(255, 253, 249, 0.92), rgba(247, 239, 228, 0.72));
}
.knowledge-search__intro h2 {
  margin-top: 7px;
  font-family: var(--font-display);
  font-size: clamp(25px, 2.7vw, 34px);
  font-weight: 500;
  line-height: 1.25;
  letter-spacing: -0.03em;
}
.knowledge-search__intro p {
  max-width: 340px;
  margin-top: 9px;
  color: var(--muted);
  font-size: 10px;
  line-height: 1.75;
}
.knowledge-stats {
  display: flex;
  gap: 20px;
  margin-top: 15px;
}
.knowledge-stat {
  display: flex;
  align-items: baseline;
  gap: 4px;
}
.knowledge-stat strong {
  font-family: var(--font-display);
  font-size: 22px;
  font-weight: 500;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}
.knowledge-stat span {
  color: var(--muted);
  font-size: 8.5px;
}
.knowledge-search__form-wrap {
  min-width: 0;
}
.knowledge-search-form {
  position: relative;
  display: flex;
  align-items: center;
  padding: 5px;
  border: 1px solid rgba(191, 169, 146, 0.5);
  border-radius: 15px;
  background: #fffdf9;
  box-shadow: 0 10px 28px rgba(83, 58, 35, 0.055);
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}
.knowledge-search-form:focus-within {
  border-color: rgba(180, 95, 67, 0.45);
  box-shadow: 0 10px 30px rgba(83, 58, 35, 0.09), 0 0 0 3px rgba(180, 95, 67, 0.055);
}
.search-icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 37px;
  color: #a38d77;
}
.knowledge-search-input {
  flex: 1;
  min-width: 0;
  height: 39px;
  padding: 0 4px;
  border: 0;
  outline: none;
  background: transparent;
  color: var(--ink);
  font-size: 12px;
}
.knowledge-search-input::placeholder {
  color: #b3a18d;
  font-size: 11px;
}
.knowledge-search-input::-webkit-search-cancel-button {
  display: none;
}
.search-submit {
  flex: none;
  height: 36px;
  padding: 0 12px;
  gap: 6px;
}
.search-suggestions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
  margin-top: 10px;
}
.suggestion-label {
  margin-right: 2px;
  color: #aa9783;
  font-size: 8px;
  letter-spacing: 0.06em;
}
.suggestion-chip {
  padding: 4px 7px;
  border: 1px solid rgba(191, 169, 146, 0.42);
  border-radius: 6px;
  background: rgba(255, 252, 247, 0.38);
  color: var(--muted);
  font-size: 8.5px;
  transition: all 0.18s ease;
}
.suggestion-chip:hover {
  border-color: rgba(180, 95, 67, 0.35);
  background: #fbf4ea;
  color: var(--clay-dark);
}
.search-current {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 9px;
  color: var(--muted);
  font-size: 8.5px;
}
.search-current .app-icon { color: #a88c70; }
.search-clear {
  margin-left: 4px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--clay-dark);
  font-size: 8.5px;
  text-decoration: underline;
  text-underline-offset: 3px;
}
.knowledge-board {
  display: grid;
  grid-template-columns: minmax(270px, 325px) minmax(0, 1fr);
  align-items: start;
  gap: 14px;
  margin-top: 14px;
}
.knowledge-list-panel {
  position: sticky;
  top: 10px;
  display: flex;
  flex-direction: column;
  height: min(730px, calc(100vh - 170px));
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
}
.scope-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  padding: 0 4px 10px;
}
.scope-tab {
  padding: 5px 8px;
  border: 1px solid transparent;
  border-radius: 7px;
  background: transparent;
  color: var(--muted);
  font-size: 8.5px;
  transition: all 0.18s ease;
}
.scope-tab:hover { color: var(--ink); background: rgba(250, 245, 237, 0.9); }
.scope-tab.is-active {
  border-color: var(--line);
  background: #fbf5ec;
  color: var(--ink);
}
.doc-list {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 4px;
  overflow: auto;
  padding: 0 1px 4px;
}
.doc-item {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  width: 100%;
  padding: 9px 8px;
  border: 1px solid transparent;
  border-radius: 11px;
  background: transparent;
  color: var(--ink);
  text-align: left;
  transition: all 0.18s ease;
}
.doc-item:hover {
  background: rgba(250, 245, 237, 0.9);
}
.doc-item.is-active {
  border-color: rgba(180, 95, 67, 0.22);
  background: #fbf5ec;
  box-shadow: inset 2px 0 0 var(--clay);
}
.doc-index {
  flex: none;
  width: 21px;
  padding-top: 1px;
  color: #b29f8a;
  font-family: var(--font-display);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.doc-item__main {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}
.doc-item__top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 6px;
}
.doc-item__top strong {
  display: -webkit-box;
  overflow: hidden;
  font-size: 10px;
  font-weight: 500;
  line-height: 1.5;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.doc-type {
  flex: none;
  padding: 2px 5px;
  border-radius: 4px;
  background: #f0e6d9;
  color: #927a60;
  font-size: 7px;
  white-space: nowrap;
}
.doc-item__meta {
  overflow: hidden;
  color: var(--muted);
  font-size: 7.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.doc-snippet {
  display: -webkit-box;
  overflow: hidden;
  color: #9f8e7b;
  font-size: 8px;
  line-height: 1.55;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.score-pill {
  flex: none;
  padding: 2px 5px;
  border-radius: 4px;
  background: var(--sage-soft);
  color: var(--sage-dark);
  font-size: 7.5px;
  font-variant-numeric: tabular-nums;
}
.search-summary {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin: 0 4px 8px;
  padding: 8px 9px;
  border-radius: 8px;
  background: #f7f0e5;
  color: var(--muted);
  font-size: 8.5px;
  line-height: 1.55;
}
.search-summary .app-icon {
  flex: none;
  margin-top: 1px;
  color: var(--clay);
}
.doc-skeleton {
  display: block;
  height: 68px;
  border-radius: 11px;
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
.knowledge-doc-panel {
  min-width: 0;
  padding: 21px 23px;
  border-radius: 19px;
}
.doc-head {
  padding-bottom: 15px;
  border-bottom: 1px solid var(--line);
}
.doc-kicker {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.doc-id {
  color: var(--muted);
  font-size: 8.5px;
  letter-spacing: 0.04em;
  font-variant-numeric: tabular-nums;
}
.doc-title-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-top: 9px;
}
.doc-title-row h2 {
  font-family: var(--font-display);
  font-size: clamp(23px, 2.7vw, 33px);
  font-weight: 500;
  line-height: 1.22;
  letter-spacing: -0.025em;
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
.doc-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px 13px;
  margin-top: 9px;
  color: var(--muted);
  font-size: 8.5px;
}
.doc-meta span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.doc-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 11px;
}
.doc-tags span {
  padding: 3px 6px;
  border-radius: 5px;
  background: #f5ecdf;
  color: #927a60;
  font-size: 8px;
}
.doc-paper {
  margin-top: 16px;
  padding: 19px 21px;
  border: 1px solid #eadfce;
  border-radius: 13px;
  background:
    linear-gradient(90deg, rgba(164, 136, 106, 0.04) 1px, transparent 1px) 0 0 / 22px 22px,
    #fcf8f1;
}
.paper-mark {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 11px;
  border-bottom: 1px dashed #e4d7c5;
  color: #ab9985;
  font-size: 7.5px;
}
.doc-line {
  margin-top: 10px;
  color: var(--ink-soft);
  font-size: 11px;
  line-height: 1.95;
  white-space: pre-wrap;
  word-break: break-word;
}
.doc-line:first-of-type {
  margin-top: 13px;
}
.doc-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 16px;
  padding-top: 13px;
  border-top: 1px solid var(--line);
}
.doc-foot__copy {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  color: var(--muted);
  font-size: 8.5px;
  line-height: 1.55;
}
.doc-foot__copy .app-icon {
  flex: none;
  margin-top: 1px;
  color: #a88c70;
}
.doc-loading {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.doc-title-skeleton { height: 38px; width: 55%; }
.doc-sub-skeleton { height: 12px; width: 38%; }
.doc-body-skeleton { height: 18px; width: 100%; margin-top: 10px; }
.doc-body-skeleton--short { width: 70%; margin-top: 0; }
.doc-empty {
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
  background: var(--blue-soft);
  color: #4d6872;
}
.doc-empty h2 {
  margin-top: 7px;
  font-family: var(--font-display);
  font-size: 24px;
  font-weight: 500;
}
.doc-empty p {
  max-width: 330px;
  margin-top: 9px;
  color: var(--muted);
  font-size: 10px;
  line-height: 1.75;
}
@media (max-width: 1060px) {
  .knowledge-board {
    grid-template-columns: minmax(250px, 285px) minmax(0, 1fr);
  }
  .knowledge-search {
    grid-template-columns: minmax(0, 1fr);
    gap: 17px;
  }
  .knowledge-search__intro p {
    max-width: 520px;
  }
}
@media (max-width: 900px) {
  .knowledge-board {
    grid-template-columns: minmax(0, 1fr);
  }
  .knowledge-list-panel {
    position: static;
    height: auto;
    max-height: 385px;
    min-height: 0;
  }
  .doc-list {
    max-height: 250px;
  }
}
@media (max-width: 640px) {
  .knowledge-search {
    padding: 17px;
  }
  .knowledge-stats {
    gap: 14px;
  }
  .knowledge-search-form {
    flex-wrap: wrap;
  }
  .knowledge-search-input {
    width: calc(100% - 42px);
  }
  .search-submit {
    width: 100%;
    justify-content: center;
    margin-top: 4px;
  }
  .doc-paper {
    padding: 15px;
  }
  .knowledge-doc-panel {
    padding: 16px;
  }
  .doc-foot {
    align-items: flex-start;
    flex-direction: column;
  }
  .doc-title-row h2 {
    font-size: 24px;
  }
}
</style>
