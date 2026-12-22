<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import { get } from '../api'
import { toast } from '../lib/toast'
import AppIcon from '../components/AppIcon.vue'
import ProductCard from '../components/ProductCard.vue'
import ProductModal from '../components/ProductModal.vue'

const props = defineProps({
  routeQuery: { type: Object, default: () => ({}) },
  navigate: { type: Function, default: () => {} },
  status: { type: Object, default: null },
})
const emit = defineEmits(['refresh-status'])

const CATEGORY_ORDER = ['上装', '针织', '裤装', '连衣裙', '外套', '配饰', '鞋履']
const sortOptions = [
  { value: 'recommend', label: '本季推荐' },
  { value: 'price-asc', label: '价格从低到高' },
  { value: 'price-desc', label: '价格从高到低' },
  { value: 'rating', label: '评分优先' },
]

const products = ref([])
const loading = ref(true)
const refreshing = ref(false)
const error = ref('')
const query = ref('')
const activeCategory = ref('全部')
const sortBy = ref('recommend')
const modalOpen = ref(false)
const selectedProduct = ref(null)
const catalogRef = ref(null)
let pendingCategory = ''

const categoryCounts = computed(() => {
  const counts = { 全部: products.value.length }
  for (const item of products.value) {
    counts[item.category] = (counts[item.category] || 0) + 1
  }
  return counts
})

const categoryOptions = computed(() => {
  const known = CATEGORY_ORDER.filter((category) => categoryCounts.value[category])
  const extra = [...new Set(products.value.map((item) => item.category).filter(Boolean))]
    .filter((category) => !known.includes(category))
    .sort((a, b) => String(a).localeCompare(String(b)))
  return ['全部', ...known, ...extra]
})

const totalStock = computed(() =>
  products.value.reduce((sum, item) => sum + Number(item.stock_total || 0), 0),
)
const inStockCount = computed(() => products.value.filter((item) => Number(item.stock_total || 0) > 0).length)
const categoryCount = computed(() => new Set(products.value.map((item) => item.category).filter(Boolean)).size)

const sourceLabel = computed(() => {
  if (!query.value.trim() && activeCategory.value === '全部') return '本季衣橱'
  if (query.value.trim()) return `“${query.value.trim()}”`
  return activeCategory.value
})

const filteredProducts = computed(() => {
  const tokens = query.value
    .toLowerCase()
    .trim()
    .split(/\s+/)
    .filter(Boolean)
  let list = products.value.map((item, index) => ({ item, index }))

  if (activeCategory.value !== '全部') {
    list = list.filter(({ item }) => item.category === activeCategory.value)
  }
  if (tokens.length) {
    list = list.filter(({ item }) => {
      const haystack = [
        item.name,
        item.subtitle,
        item.category,
        item.tag,
        item.fabric,
        item.description,
        ...(item.colors || []),
        ...(item.sizes || []),
        ...(item.selling_points || []),
      ]
        .join(' ')
        .toLowerCase()
      return tokens.every((token) => haystack.includes(token))
    })
  }

  const sorted = [...list]
  if (sortBy.value === 'price-asc') {
    sorted.sort((a, b) => Number(a.item.price || 0) - Number(b.item.price || 0))
  } else if (sortBy.value === 'price-desc') {
    sorted.sort((a, b) => Number(b.item.price || 0) - Number(a.item.price || 0))
  } else if (sortBy.value === 'rating') {
    sorted.sort((a, b) => {
      const ratingDiff = Number(b.item.rating || 0) - Number(a.item.rating || 0)
      return ratingDiff || Number(b.item.reviews || 0) - Number(a.item.reviews || 0)
    })
  } else {
    sorted.sort((a, b) => a.index - b.index)
  }
  return sorted.map(({ item }) => item)
})

async function loadCatalog(showToast = false) {
  loading.value = true
  error.value = ''
  try {
    const data = await get('/products')
    products.value = data.products || []
    if (pendingCategory) {
      activeCategory.value = categoryOptions.value.includes(pendingCategory) ? pendingCategory : '全部'
      pendingCategory = ''
    }
    if (!categoryOptions.value.includes(activeCategory.value)) activeCategory.value = '全部'
    emit('refresh-status')
    if (showToast) toast('商品档案已更新', 'success')
  } catch (err) {
    error.value = err.message || '商品加载失败'
  } finally {
    loading.value = false
    refreshing.value = false
  }
}

async function refreshCatalog() {
  if (refreshing.value) return
  refreshing.value = true
  await loadCatalog(true)
}

function resetFilters() {
  query.value = ''
  activeCategory.value = '全部'
  sortBy.value = 'recommend'
}

function scrollToGrid() {
  catalogRef.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function openProduct(product) {
  selectedProduct.value = product
  modalOpen.value = true
}

function closeModal() {
  modalOpen.value = false
}

function askAdvisor(product = null) {
  const prompt = product
    ? `我想了解「${product.name}」的尺码和搭配，可以帮我看看吗？`
    : '帮我按通勤和周末的场景各挑一套搭配，并告诉我尺码建议。'
  modalOpen.value = false
  props.navigate('chat', { ask: prompt })
}

onMounted(async () => {
  if (props.routeQuery?.q) query.value = String(props.routeQuery.q)
  if (props.routeQuery?.category) pendingCategory = String(props.routeQuery.category)
  await loadCatalog()
  await nextTick()
})
</script>

<template>
  <div class="catalog-view">
    <header class="page-head">
      <div>
        <div class="eyebrow"><AppIcon name="shopping-bag" :size="12" /> THE WARDROBE EDIT</div>
        <h1>商品陈列</h1>
        <p>每一件单品，都有它的面料、版型与适合的人。让顾问从库存、尺码到搭配，一件件讲清楚。</p>
      </div>
      <div class="page-head-side">
        <button class="btn btn-outline btn-sm" type="button" :disabled="loading || refreshing" @click="refreshCatalog">
          <AppIcon name="refresh" :size="14" /> {{ refreshing ? '刷新中…' : '刷新商品' }}
        </button>
      </div>
    </header>

    <section class="catalog-hero panel">
      <div class="catalog-hero__copy">
        <span class="section-kicker">SELECTED FOR THIS SEASON</span>
        <h2>衣服会说话，<br />但要有人替它讲清楚。</h2>
        <p>从一件大衣的克重，到一条裤子的松量。这里有可被询问的衣橱档案，也有随时在线的造型顾问。</p>
        <div class="catalog-hero__stats">
          <div>
            <strong>{{ loading ? '—' : products.length }}</strong>
            <span>件精选单品</span>
          </div>
          <div>
            <strong>{{ loading ? '—' : categoryCount }}</strong>
            <span>个品类</span>
          </div>
          <div>
            <strong>{{ loading ? '—' : totalStock }}</strong>
            <span>件实时库存</span>
          </div>
        </div>
        <div class="catalog-hero__actions">
          <button class="btn btn-primary" type="button" @click="askAdvisor()">
            <AppIcon name="sparkles" :size="15" /> 让造型顾问挑一套
          </button>
          <button class="btn btn-ghost" type="button" @click="scrollToGrid">
            看看全部单品 <AppIcon name="arrow-right" :size="14" />
          </button>
        </div>
      </div>
      <div class="catalog-hero__visual" aria-hidden="true">
        <img class="catalog-hero__main" src="/products/coat.jpg" alt="" />
        <div class="catalog-hero__side">
          <img class="catalog-hero__side-img" src="/products/dress.jpg" alt="" />
          <div class="catalog-hero__note">
            <span>EDITOR'S NOTE</span>
            <p>一件好大衣的暖，<br />应该能被问到面料里。</p>
          </div>
        </div>
      </div>
    </section>

    <section ref="catalogRef" class="catalog-toolbar panel">
      <div class="catalog-toolbar__top">
        <div class="catalog-search">
          <span class="catalog-search__icon"><AppIcon name="search" :size="17" /></span>
          <input
            v-model="query"
            type="search"
            placeholder="搜索单品、面料或颜色，例如：真丝、通勤、焦糖"
            aria-label="搜索商品"
          />
          <button
            v-if="query"
            class="catalog-search__clear"
            type="button"
            aria-label="清空搜索"
            @click="query = ''"
          >
            <AppIcon name="x" :size="14" />
          </button>
        </div>
        <label class="catalog-sort">
          <span>排序</span>
          <span class="catalog-sort__select">
            <select v-model="sortBy" aria-label="商品排序">
              <option v-for="option in sortOptions" :key="option.value" :value="option.value">
                {{ option.label }}
              </option>
            </select>
            <AppIcon name="chevron-down" :size="14" />
          </span>
        </label>
      </div>
      <div class="catalog-tabs" role="tablist" aria-label="商品品类">
        <button
          v-for="category in categoryOptions"
          :key="category"
          type="button"
          class="cat-tab"
          :class="{ 'is-active': activeCategory === category }"
          role="tab"
          :aria-selected="activeCategory === category"
          @click="activeCategory = category"
        >
          {{ category }}
          <small>{{ categoryCounts[category] || 0 }}</small>
        </button>
      </div>
    </section>

    <div class="catalog-section-head">
      <div>
        <span class="section-kicker">WARDROBE ARCHIVE</span>
        <h2>{{ sourceLabel }}</h2>
        <p>
          {{ loading ? '正在翻阅衣橱档案…' : `当前 ${filteredProducts.length} 件 · ${inStockCount} 件有现货 · 库存与对话共用同一份数据` }}
        </p>
      </div>
      <span class="catalog-count">{{ loading ? '—' : `${filteredProducts.length} / ${products.length}` }}</span>
    </div>

    <div v-if="error" class="state-box panel">
      <strong>{{ error }}</strong>
      <button class="btn btn-primary btn-sm" type="button" @click="loadCatalog()">重新加载</button>
    </div>

    <template v-else>
      <div v-if="loading" class="catalog-grid">
        <span v-for="item in 5" :key="item" class="skeleton catalog-skeleton" />
      </div>
      <div v-else-if="filteredProducts.length" class="catalog-grid">
        <ProductCard
          v-for="product in filteredProducts"
          :key="product.id"
          :product="product"
          @open="openProduct"
        />
      </div>
      <div v-else class="state-box panel catalog-empty">
        <span class="state-icon"><AppIcon name="search" :size="22" /></span>
        <strong>衣橱里暂时没有匹配的单品</strong>
        <span>换一个颜色、面料或品类试试，也可以清空筛选重新看看。</span>
        <button class="btn btn-outline btn-sm" type="button" @click="resetFilters">清空筛选</button>
      </div>

      <section class="catalog-cta panel">
        <span class="catalog-cta__icon"><AppIcon name="sparkles" :size="19" /></span>
        <div class="catalog-cta__copy">
          <span class="section-kicker">STYLING DESK</span>
          <h3>选不好，不需要硬选。</h3>
          <p>把场合、身高、肤色和偏好告诉顾问。它会结合库存与尺码，给你一套具体的答案，而不是一句“都好看”。</p>
        </div>
        <button class="btn btn-primary" type="button" @click="askAdvisor()">
          和造型顾问聊聊 <AppIcon name="arrow-right" :size="14" />
        </button>
      </section>
    </template>

    <ProductModal
      :open="modalOpen"
      :product="selectedProduct"
      ask-label="问顾问：尺码与搭配"
      @close="closeModal"
      @ask="askAdvisor"
    />
  </div>
</template>

<style scoped>
.catalog-view {
  padding-bottom: 10px;
}
.catalog-hero {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(300px, 0.82fr);
  gap: 0;
  min-height: 334px;
  overflow: hidden;
  border-radius: 20px;
  background:
    radial-gradient(circle at 11% 22%, rgba(180, 95, 67, 0.14), transparent 26%),
    linear-gradient(115deg, #fbf6ed 0%, #f4ebde 58%, #efe5d6 100%);
}
.catalog-hero__copy {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: center;
  padding: 27px 31px;
}
.catalog-hero__copy h2 {
  margin: 9px 0 0;
  font-family: var(--font-display);
  font-size: clamp(29px, 3.3vw, 44px);
  font-weight: 500;
  line-height: 1.18;
  letter-spacing: -0.035em;
}
.catalog-hero__copy > p {
  max-width: 420px;
  margin-top: 11px;
  color: var(--muted);
  font-size: 10.5px;
  line-height: 1.75;
}
.catalog-hero__stats {
  display: flex;
  gap: 26px;
  margin-top: 19px;
  padding-top: 15px;
  border-top: 1px solid rgba(110, 88, 65, 0.17);
}
.catalog-hero__stats div {
  display: flex;
  align-items: baseline;
  gap: 4px;
}
.catalog-hero__stats strong {
  font-family: var(--font-display);
  font-size: 25px;
  font-weight: 500;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}
.catalog-hero__stats span {
  color: var(--muted);
  font-size: 8.5px;
}
.catalog-hero__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 20px;
}
.catalog-hero__visual {
  display: grid;
  grid-template-columns: minmax(0, 1.12fr) minmax(0, 0.88fr);
  gap: 8px;
  min-height: 334px;
  padding: 12px 12px 12px 0;
}
.catalog-hero__main,
.catalog-hero__side-img {
  display: block;
  width: 100%;
  height: 100%;
  min-height: 0;
  border-radius: 15px;
  object-fit: cover;
}
.catalog-hero__side {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-height: 0;
}
.catalog-hero__side-img {
  flex: 1;
  min-height: 0;
}
.catalog-hero__note {
  flex: none;
  padding: 12px 13px;
  border-radius: 14px;
  background: #302a22;
  color: #f3e9d9;
}
.catalog-hero__note span {
  color: #c7ad8e;
  font-size: 7px;
  letter-spacing: 0.16em;
}
.catalog-hero__note p {
  margin-top: 6px;
  font-family: var(--font-display);
  font-size: 13px;
  line-height: 1.5;
}
.catalog-toolbar {
  display: flex;
  flex-direction: column;
  gap: 11px;
  margin-top: 14px;
  padding: 12px 15px 10px;
  border-radius: 17px;
}
.catalog-toolbar__top {
  display: flex;
  align-items: center;
  gap: 12px;
}
.catalog-search {
  position: relative;
  display: flex;
  align-items: center;
  flex: 1;
  min-width: 0;
  height: 38px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: #fffdf9;
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}
.catalog-search:focus-within {
  border-color: rgba(180, 95, 67, 0.4);
  box-shadow: 0 0 0 3px rgba(180, 95, 67, 0.055);
}
.catalog-search__icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 35px;
  color: #a38d77;
}
.catalog-search input {
  flex: 1;
  min-width: 0;
  height: 100%;
  border: 0;
  outline: none;
  background: transparent;
  color: var(--ink);
  font-size: 11px;
}
.catalog-search input::placeholder {
  color: #b3a18d;
  font-size: 10px;
}
.catalog-search input::-webkit-search-cancel-button {
  display: none;
}
.catalog-search__clear {
  display: grid;
  place-items: center;
  flex: none;
  width: 28px;
  height: 28px;
  margin-right: 5px;
  border: 0;
  border-radius: 7px;
  background: #f3eadd;
  color: var(--muted);
}
.catalog-sort {
  display: flex;
  align-items: center;
  gap: 7px;
  flex: none;
  color: var(--muted);
  font-size: 9px;
  white-space: nowrap;
}
.catalog-sort__select {
  position: relative;
  display: inline-flex;
  align-items: center;
}
.catalog-sort select {
  height: 34px;
  padding: 0 26px 0 10px;
  border: 1px solid var(--line);
  border-radius: 9px;
  outline: none;
  appearance: none;
  background: #fffdf9;
  color: var(--ink-soft);
  font-size: 9.5px;
  cursor: pointer;
}
.catalog-sort__select .app-icon {
  position: absolute;
  right: 8px;
  color: #a38d77;
  pointer-events: none;
}
.catalog-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  padding-top: 9px;
  border-top: 1px solid var(--line);
}
.cat-tab {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 9px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: transparent;
  color: var(--muted);
  font-size: 9px;
  transition: all 0.18s ease;
}
.cat-tab small {
  display: grid;
  place-items: center;
  min-width: 15px;
  height: 15px;
  padding: 0 4px;
  border-radius: 999px;
  background: #f1e7d9;
  color: #ab9074;
  font-size: 7.5px;
  font-variant-numeric: tabular-nums;
}
.cat-tab:hover {
  color: var(--ink);
  background: #fbf5ec;
}
.cat-tab.is-active {
  border-color: rgba(180, 95, 67, 0.22);
  background: #fbf2e7;
  color: var(--ink);
}
.cat-tab.is-active small {
  background: var(--clay);
  color: #fff8ee;
}
.catalog-section-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  margin: 22px 4px 12px;
}
.catalog-section-head h2 {
  margin-top: 5px;
  font-family: var(--font-display);
  font-size: clamp(24px, 2.6vw, 32px);
  font-weight: 500;
  line-height: 1.15;
  letter-spacing: -0.03em;
}
.catalog-section-head p {
  margin-top: 4px;
  color: var(--muted);
  font-size: 9px;
}
.catalog-count {
  flex: none;
  padding: 5px 9px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: #fbf6ee;
  color: var(--ink-soft);
  font-family: var(--font-display);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}
.catalog-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}
.catalog-skeleton {
  display: block;
  height: 372px;
  border-radius: 18px;
}
.catalog-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 38px 20px;
  text-align: center;
}
.catalog-empty strong {
  margin-top: 5px;
  font-family: var(--font-display);
  font-size: 20px;
  font-weight: 500;
}
.catalog-empty span:last-of-type {
  margin-bottom: 8px;
  color: var(--muted);
  font-size: 10px;
}
.catalog-cta {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-top: 17px;
  padding: 17px 20px;
  border-radius: 17px;
  background:
    radial-gradient(circle at 94% 50%, rgba(180, 95, 67, 0.1), transparent 25%),
    linear-gradient(102deg, #faf5ec, #f5ede1);
}
.catalog-cta__icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 42px;
  height: 42px;
  border-radius: 50%;
  background: #f0dfca;
  color: var(--clay-dark);
}
.catalog-cta__copy {
  flex: 1;
  min-width: 0;
}
.catalog-cta__copy h3 {
  margin-top: 4px;
  font-family: var(--font-display);
  font-size: 18px;
  font-weight: 500;
}
.catalog-cta__copy p {
  margin-top: 4px;
  color: var(--muted);
  font-size: 9px;
  line-height: 1.65;
}
.catalog-cta .btn {
  flex: none;
}
@media (max-width: 1160px) {
  .catalog-hero {
    grid-template-columns: minmax(0, 1fr) minmax(270px, 0.75fr);
  }
  .catalog-hero__copy {
    padding: 25px 25px;
  }
  .catalog-hero__stats {
    gap: 18px;
  }
}
@media (max-width: 980px) {
  .catalog-hero {
    grid-template-columns: minmax(0, 1fr);
  }
  .catalog-hero__copy {
    padding-bottom: 17px;
  }
  .catalog-hero__visual {
    min-height: 245px;
    padding: 0 14px 14px;
    gap: 9px;
  }
  .catalog-hero__main {
    min-height: 245px;
  }
  .catalog-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 640px) {
  .catalog-hero__copy {
    padding: 20px 18px 13px;
  }
  .catalog-hero__stats {
    gap: 14px;
    margin-top: 15px;
    padding-top: 12px;
  }
  .catalog-hero__stats strong {
    font-size: 21px;
  }
  .catalog-hero__visual {
    min-height: 210px;
    padding: 0 10px 10px;
  }
  .catalog-hero__main {
    min-height: 210px;
  }
  .catalog-hero__note {
    display: none;
  }
  .catalog-toolbar__top {
    align-items: stretch;
    flex-direction: column;
    gap: 8px;
  }
  .catalog-sort {
    justify-content: space-between;
  }
  .catalog-sort__select {
    flex: 1;
  }
  .catalog-sort select {
    width: 100%;
  }
  .catalog-grid {
    grid-template-columns: minmax(0, 1fr);
    gap: 12px;
  }
  .catalog-skeleton {
    height: 340px;
  }
  .catalog-section-head {
    align-items: flex-start;
  }
  .catalog-cta {
    align-items: flex-start;
    flex-wrap: wrap;
  }
  .catalog-cta__copy {
    flex-basis: calc(100% - 58px);
  }
  .catalog-cta .btn {
    width: 100%;
    justify-content: center;
  }
}
</style>
