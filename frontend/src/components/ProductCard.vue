<script setup>
import { computed } from 'vue'
import { formatPrice } from '../lib/ui'
import AppIcon from './AppIcon.vue'

const props = defineProps({
  product: { type: Object, required: true },
  compact: { type: Boolean, default: false },
})

const emit = defineEmits(['open'])

const discount = computed(() => {
  const price = Number(props.product?.price || 0)
  const original = Number(props.product?.original_price || 0)
  if (!original || original <= price) return 0
  return Math.round((1 - price / original) * 100)
})
</script>

<template>
  <article
    class="pcard"
    :class="{ 'pcard--compact': compact }"
    role="button"
    tabindex="0"
    :aria-label="`查看 ${product.name}`"
    @click="emit('open', product)"
    @keydown.enter.prevent="emit('open', product)"
    @keydown.space.prevent="emit('open', product)"
  >
    <div class="pcard__visual">
      <img :src="product.image || '/products/shirt.jpg'" :alt="product.name" loading="lazy" />
      <span v-if="product.tag" class="pcard__tag">{{ product.tag }}</span>
      <span v-if="product.is_new" class="pcard__new">NEW</span>
      <span v-if="!compact" class="pcard__open">
        <AppIcon name="arrow-up-right" :size="15" />
      </span>
    </div>
    <div class="pcard__body">
      <div class="pcard__meta">
        <span>{{ product.category }}</span>
        <span v-if="product.rating" class="pcard__rating"><AppIcon name="star" :size="11" /> {{ product.rating }}</span>
      </div>
      <h3>{{ product.name }}</h3>
      <p v-if="!compact" class="pcard__subtitle">{{ product.subtitle }}</p>
      <div class="pcard__price-row">
        <strong>{{ formatPrice(product.price) }}</strong>
        <s v-if="product.original_price && product.original_price > product.price">
          {{ formatPrice(product.original_price) }}
        </s>
        <em v-if="discount">-{{ discount }}%</em>
      </div>
      <div v-if="!compact" class="pcard__foot">
        <span>{{ product.colors?.join(' / ') }}</span>
        <span>{{ product.sizes?.join(' · ') }}</span>
      </div>
    </div>
  </article>
</template>

<style scoped>
.pcard {
  position: relative;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  min-width: 0;
  border: 1px solid var(--line);
  border-radius: 18px;
  background: var(--paper);
  box-shadow: var(--shadow-sm);
  cursor: pointer;
  transition: transform 0.3s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.3s ease, border-color 0.3s ease;
}
.pcard:hover {
  transform: translateY(-4px);
  border-color: rgba(35, 28, 20, 0.2);
  box-shadow: 0 20px 40px rgba(52, 37, 23, 0.12);
}
.pcard__visual {
  position: relative;
  overflow: hidden;
  aspect-ratio: 4 / 4.8;
  background: var(--paper-deep);
}
.pcard__visual img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 0.65s cubic-bezier(0.22, 1, 0.36, 1);
}
.pcard:hover .pcard__visual img {
  transform: scale(1.045);
}
.pcard__visual::after {
  content: "";
  position: absolute;
  inset: auto 0 0;
  height: 34%;
  background: linear-gradient(180deg, transparent, rgba(20, 15, 10, 0.22));
  pointer-events: none;
}
.pcard__tag {
  position: absolute;
  left: 12px;
  top: 12px;
  z-index: 1;
  padding: 5px 9px;
  border-radius: 999px;
  background: rgba(255, 252, 247, 0.9);
  color: var(--ink-soft);
  font-size: 9.5px;
  letter-spacing: 0.08em;
  backdrop-filter: blur(8px);
}
.pcard__new {
  position: absolute;
  right: 12px;
  top: 12px;
  z-index: 1;
  padding: 4px 7px;
  border-radius: 5px;
  background: var(--clay);
  color: #fff8ee;
  font-size: 8px;
  font-weight: 700;
  letter-spacing: 0.14em;
}
.pcard__open {
  position: absolute;
  right: 12px;
  bottom: 12px;
  z-index: 1;
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: rgba(255, 252, 247, 0.9);
  color: var(--ink);
  opacity: 0;
  transform: translateY(6px);
  transition: opacity 0.25s ease, transform 0.25s ease;
}
.pcard:hover .pcard__open {
  opacity: 1;
  transform: translateY(0);
}
.pcard__body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 5px;
  padding: 14px 15px 15px;
}
.pcard__meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  color: var(--muted);
  font-size: 9.5px;
  letter-spacing: 0.11em;
  text-transform: uppercase;
}
.pcard__rating {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: var(--amber);
  letter-spacing: 0;
  text-transform: none;
}
.pcard h3 {
  font-family: var(--font-display);
  font-size: 19px;
  font-weight: 600;
  line-height: 1.35;
  letter-spacing: -0.01em;
  color: var(--ink);
}
.pcard__subtitle {
  color: var(--muted);
  font-size: 11px;
  line-height: 1.5;
}
.pcard__price-row {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 2px;
}
.pcard__price-row strong {
  color: var(--clay-dark);
  font-family: var(--font-display);
  font-size: 18px;
  font-weight: 600;
}
.pcard__price-row s {
  color: var(--muted);
  font-size: 10.5px;
}
.pcard__price-row em {
  padding: 2px 6px;
  border-radius: 5px;
  background: var(--clay-soft);
  color: var(--clay-dark);
  font-size: 9.5px;
  font-style: normal;
  font-weight: 600;
}
.pcard__foot {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  margin-top: auto;
  padding-top: 11px;
  border-top: 1px solid var(--line);
  color: var(--muted);
  font-size: 9.5px;
  white-space: nowrap;
  overflow: hidden;
}
.pcard__foot span {
  overflow: hidden;
  text-overflow: ellipsis;
}

/* Compact variant for chat product cards and dashboard strips. */
.pcard--compact {
  flex-direction: row;
  align-items: stretch;
  border-radius: 14px;
  box-shadow: none;
}
.pcard--compact:hover {
  transform: translateY(-2px);
  box-shadow: var(--shadow-sm);
}
.pcard--compact .pcard__visual {
  flex: none;
  width: 92px;
  aspect-ratio: auto;
  min-height: 122px;
}
.pcard--compact .pcard__visual::after {
  display: none;
}
.pcard--compact .pcard__tag {
  left: 7px;
  top: 7px;
  padding: 3px 6px;
  font-size: 8px;
}
.pcard--compact .pcard__body {
  gap: 3px;
  padding: 10px 11px;
}
.pcard--compact .pcard__meta {
  font-size: 8px;
}
.pcard--compact h3 {
  font-size: 14px;
}
.pcard--compact .pcard__price-row strong {
  font-size: 15px;
}
@media (max-width: 640px) {
  .pcard__body {
    padding: 12px 12px 13px;
  }
  .pcard h3 {
    font-size: 17px;
  }
  .pcard__foot {
    display: none;
  }
}
</style>
