<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { get } from '../api'
import { formatPrice } from '../lib/ui'
import AppIcon from './AppIcon.vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  product: { type: Object, default: null },
  askLabel: { type: String, default: '问问造型顾问' },
})
const emit = defineEmits(['close', 'ask'])

const detail = ref(null)
const loading = ref(false)
const error = ref('')
const closeButton = ref(null)

const product = computed(() => detail.value?.product || props.product || {})
const stockRows = computed(() => detail.value?.stock_breakdown || [])

const sizeOrder = computed(() => {
  const order = ['XXS', 'XS', 'S', 'M', 'L', 'XL', 'XXL', '均码']
  const unique = [...new Set(stockRows.value.map((row) => row.size))]
  return unique.sort((a, b) => {
    const ia = order.indexOf(a)
    const ib = order.indexOf(b)
    if (ia === -1 && ib === -1) return String(a).localeCompare(String(b))
    if (ia === -1) return 1
    if (ib === -1) return -1
    return ia - ib
  })
})
const colorRows = computed(() => {
  const unique = [...new Set(stockRows.value.map((row) => row.color))]
  return unique.map((color) => ({
    color,
    cells: sizeOrder.value.map((size) => {
      const item = stockRows.value.find((row) => row.color === color && row.size === size)
      return { size, quantity: item?.quantity ?? 0 }
    }),
  }))
})
const allStock = computed(() => stockRows.value.reduce((sum, row) => sum + Number(row.quantity || 0), 0))
const discount = computed(() => {
  const price = Number(product.value.price || 0)
  const original = Number(product.value.original_price || 0)
  if (!original || original <= price) return 0
  return Math.round((1 - price / original) * 100)
})

watch(
  () => props.open,
  async (open) => {
    if (open) {
      if (typeof document !== 'undefined') document.body.classList.add('modal-open')
      error.value = ''
      detail.value = null
      await nextTick()
      closeButton.value?.focus?.()
      if (props.product?.id) await loadDetail()
    } else if (typeof document !== 'undefined') {
      document.body.classList.remove('modal-open')
    }
  },
)

async function loadDetail() {
  if (!props.product?.id) return
  loading.value = true
  error.value = ''
  try {
    detail.value = await get(`/products/${encodeURIComponent(props.product.id)}`)
  } catch (err) {
    error.value = err.message || '商品详情加载失败'
  } finally {
    loading.value = false
  }
}

function onKeydown(event) {
  if (event.key === 'Escape' && props.open) emit('close')
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  document.body.classList.remove('modal-open')
})
</script>

<template>
  <Teleport to="body">
    <Transition name="modal">
      <div v-if="open" class="modal-layer" role="presentation" @click.self="emit('close')">
        <section class="product-modal" role="dialog" aria-modal="true" aria-label="商品详情">
          <button ref="closeButton" class="modal-close icon-btn" type="button" aria-label="关闭商品详情" @click="emit('close')">
            <AppIcon name="x" :size="20" />
          </button>

          <div class="product-modal__visual">
            <img :src="product.image || '/products/shirt.jpg'" :alt="product.name" />
            <span v-if="product.tag" class="image-tag">{{ product.tag }}</span>
            <div class="visual-caption">
              <span>{{ product.id }}</span>
              <span>ZHIYU SELECT</span>
            </div>
          </div>

          <div class="product-modal__body">
            <div class="eyebrow">{{ product.category || '本季衣橱' }} · 品牌档案</div>
            <h2>{{ product.name || '加载中…' }}</h2>
            <p class="product-subtitle">{{ product.subtitle }}</p>

            <div class="product-price-row">
              <span class="product-price">{{ formatPrice(product.price) }}</span>
              <span v-if="product.original_price" class="product-original">{{ formatPrice(product.original_price) }}</span>
              <span v-if="discount" class="discount-pill">-{{ discount }}%</span>
              <span class="product-rating">
                <AppIcon name="star" :size="13" /> {{ product.rating || '—' }}
                <em>· {{ product.reviews || 0 }} 条评价</em>
              </span>
            </div>

            <p class="product-desc">{{ product.description }}</p>

            <div v-if="product.selling_points?.length" class="selling-list">
              <span v-for="point in product.selling_points" :key="point">
                <AppIcon name="check" :size="13" /> {{ point }}
              </span>
            </div>

            <div class="product-facts">
              <div>
                <span>面料</span>
                <strong>{{ product.fabric || '—' }}</strong>
              </div>
              <div>
                <span>可选颜色</span>
                <strong>{{ product.colors?.join(' / ') || '—' }}</strong>
              </div>
              <div>
                <span>尺码区间</span>
                <strong>{{ product.sizes?.join(' / ') || '—' }}</strong>
              </div>
            </div>

            <div class="stock-panel">
              <div class="stock-head">
                <div>
                  <span class="stock-title">实时库存</span>
                  <span class="stock-sub">按颜色 / 码数</span>
                </div>
                <span class="stock-total">共 {{ allStock }} 件</span>
              </div>
              <div v-if="loading" class="stock-skeleton">
                <span /><span /><span /><span />
              </div>
              <div v-else-if="error" class="inline-error">
                {{ error }}
                <button type="button" @click="loadDetail">重试</button>
              </div>
              <div v-else class="stock-table">
                <div class="stock-row stock-row--head">
                  <span />
                  <span v-for="size in sizeOrder" :key="size">{{ size }}</span>
                </div>
                <div v-for="row in colorRows" :key="row.color" class="stock-row">
                  <span class="stock-color">{{ row.color }}</span>
                  <span
                    v-for="cell in row.cells"
                    :key="cell.size"
                    :class="{ 'is-empty': !cell.quantity, 'is-low': cell.quantity > 0 && cell.quantity < 10 }"
                  >
                    {{ cell.quantity || '—' }}
                  </span>
                </div>
              </div>
            </div>

            <div class="product-modal__actions">
              <button class="btn btn-primary" type="button" @click="emit('ask', product)">
                <AppIcon name="message-square" :size="16" />
                {{ askLabel }}
              </button>
              <button class="btn btn-ghost" type="button" @click="emit('close')">继续浏览</button>
            </div>
          </div>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.modal-layer {
  position: fixed;
  inset: 0;
  z-index: 80;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: rgba(22, 18, 14, 0.66);
  backdrop-filter: blur(7px);
}
.product-modal {
  position: relative;
  display: grid;
  grid-template-columns: minmax(260px, 0.88fr) minmax(0, 1.12fr);
  width: min(980px, 100%);
  max-height: min(760px, calc(100dvh - 48px));
  overflow: hidden;
  border-radius: 24px;
  background: var(--paper);
  box-shadow: 0 32px 90px rgba(12, 9, 6, 0.32);
}
.modal-close {
  position: absolute;
  top: 14px;
  right: 14px;
  z-index: 3;
  background: rgba(255, 252, 247, 0.88);
  color: var(--ink);
  backdrop-filter: blur(8px);
}
.product-modal__visual {
  position: relative;
  min-height: 520px;
  background: var(--paper-deep);
}
.product-modal__visual img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.image-tag {
  position: absolute;
  top: 18px;
  left: 18px;
  padding: 7px 11px;
  border-radius: 999px;
  background: rgba(255, 252, 247, 0.92);
  font-size: 11px;
  letter-spacing: 0.08em;
  color: var(--ink);
}
.visual-caption {
  position: absolute;
  left: 18px;
  right: 18px;
  bottom: 18px;
  display: flex;
  justify-content: space-between;
  color: #f8f1e6;
  font-size: 10px;
  letter-spacing: 0.16em;
  text-shadow: 0 1px 10px rgba(0, 0, 0, 0.5);
}
.product-modal__body {
  overflow-y: auto;
  padding: 38px 34px 28px;
}
.product-modal h2 {
  margin: 10px 0 4px;
  font-family: var(--font-display);
  font-size: clamp(28px, 2.4vw, 38px);
  line-height: 1.15;
  font-weight: 600;
  letter-spacing: -0.02em;
}
.product-subtitle {
  margin: 0;
  color: var(--muted);
  font-size: 13px;
}
.product-price-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 9px;
  margin-top: 22px;
}
.product-price {
  font-family: var(--font-display);
  font-size: 27px;
  font-weight: 600;
  color: var(--clay-dark);
}
.product-original {
  color: var(--muted);
  text-decoration: line-through;
  font-size: 13px;
}
.discount-pill {
  padding: 3px 7px;
  border-radius: 5px;
  background: var(--clay-soft);
  color: var(--clay-dark);
  font-size: 11px;
  font-weight: 600;
}
.product-rating {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-left: auto;
  color: var(--amber);
  font-size: 12px;
}
.product-rating em {
  color: var(--muted);
  font-style: normal;
}
.product-desc {
  margin: 20px 0 0;
  color: var(--ink-soft);
  font-size: 13.5px;
  line-height: 1.85;
}
.selling-list {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 16px;
}
.selling-list span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 9px;
  border: 1px solid var(--line);
  border-radius: 999px;
  font-size: 11.5px;
  color: var(--ink-soft);
  background: #fffdf9;
}
.product-facts {
  display: grid;
  gap: 10px;
  margin-top: 20px;
  padding: 16px 0;
  border-top: 1px solid var(--line);
  border-bottom: 1px solid var(--line);
}
.product-facts > div {
  display: grid;
  grid-template-columns: 72px 1fr;
  gap: 12px;
  font-size: 12px;
}
.product-facts span {
  color: var(--muted);
}
.product-facts strong {
  font-weight: 500;
  color: var(--ink-soft);
}
.stock-panel {
  margin-top: 18px;
  padding: 16px;
  border-radius: 14px;
  background: #f7f0e6;
  border: 1px solid rgba(29, 25, 20, 0.06);
}
.stock-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}
.stock-title {
  font-family: var(--font-display);
  font-size: 15px;
  font-weight: 600;
}
.stock-sub {
  margin-left: 8px;
  color: var(--muted);
  font-size: 11px;
}
.stock-total {
  font-size: 11px;
  color: var(--ink-soft);
}
.stock-table {
  display: grid;
  gap: 7px;
}
.stock-row {
  display: grid;
  grid-template-columns: 62px repeat(4, minmax(0, 1fr));
  gap: 6px;
  align-items: center;
  font-size: 12px;
  text-align: center;
}
.stock-row > span {
  padding: 6px 2px;
  border-radius: 7px;
  background: rgba(255, 253, 249, 0.75);
  font-variant-numeric: tabular-nums;
}
.stock-row--head > span {
  background: transparent;
  color: var(--muted);
  font-size: 10px;
  letter-spacing: 0.05em;
  padding: 0;
}
.stock-row .stock-color {
  text-align: left;
  padding-left: 2px;
  background: transparent;
  color: var(--ink-soft);
  font-size: 11px;
  white-space: nowrap;
}
.stock-row .is-empty {
  color: var(--muted);
  background: transparent;
}
.stock-row .is-low {
  color: var(--amber);
}
.stock-skeleton {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
}
.stock-skeleton span {
  height: 32px;
  border-radius: 7px;
  background: linear-gradient(90deg, #eee4d7 25%, #f9f4ec 37%, #eee4d7 63%);
  background-size: 400% 100%;
  animation: shimmer 1.4s infinite;
}
.inline-error {
  font-size: 12px;
  color: var(--danger);
}
.inline-error button {
  margin-left: 8px;
  border: 0;
  background: transparent;
  text-decoration: underline;
  cursor: pointer;
  color: inherit;
}
.product-modal__actions {
  display: flex;
  gap: 10px;
  margin-top: 22px;
}
.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.25s ease;
}
.modal-enter-active .product-modal,
.modal-leave-active .product-modal {
  transition: transform 0.3s cubic-bezier(0.22, 1, 0.36, 1);
}
.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}
.modal-enter-from .product-modal,
.modal-leave-to .product-modal {
  transform: translateY(16px) scale(0.985);
}
@media (max-width: 820px) {
  .modal-layer {
    padding: 12px;
  }
  .product-modal {
    grid-template-columns: 1fr;
    overflow-y: auto;
    max-height: calc(100dvh - 24px);
  }
  .product-modal__visual {
    min-height: 300px;
    max-height: 42dvh;
  }
  .product-modal__body {
    overflow: visible;
    padding: 26px 20px 24px;
  }
  .stock-row {
    grid-template-columns: 54px repeat(4, minmax(0, 1fr));
  }
  .product-rating {
    margin-left: 0;
    width: 100%;
  }
}
</style>
