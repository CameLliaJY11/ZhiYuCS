<script setup>
import { computed } from 'vue'

const props = defineProps({
  score: { type: [Number, String], default: 0 },
  size: { type: [Number, String], default: 108 },
  stroke: { type: [Number, String], default: 8 },
  tone: { type: String, default: 'auto' },
})

const numeric = computed(() => Math.max(0, Math.min(100, Number(props.score) || 0)))
const radius = computed(() => 50 - Number(props.stroke) / 2)
const circumference = computed(() => 2 * Math.PI * radius.value)
const dash = computed(() => (circumference.value * numeric.value) / 100)
const offset = computed(() => circumference.value - dash.value)
const color = computed(() => {
  if (props.tone && props.tone !== 'auto') return `var(--${props.tone})`
  if (numeric.value >= 88) return 'var(--sage)'
  if (numeric.value >= 76) return 'var(--amber)'
  return 'var(--clay)'
})
const display = computed(() => {
  const value = Number(props.score)
  if (!Number.isFinite(value)) return '—'
  return value.toFixed(1).replace(/\.0$/, '')
})
</script>

<template>
  <div
    class="score-ring"
    :style="{ width: `${size}px`, height: `${size}px`, '--ring-size': `${size}px` }"
    role="img"
    :aria-label="`评分 ${display} 分`"
  >
    <svg viewBox="0 0 100 100" :width="size" :height="size">
      <circle cx="50" cy="50" :r="radius" fill="none" stroke="var(--ring-track)" :stroke-width="stroke" />
      <circle
        cx="50"
        cy="50"
        :r="radius"
        fill="none"
        :stroke="color"
        :stroke-width="stroke"
        stroke-linecap="round"
        :stroke-dasharray="circumference"
        :stroke-dashoffset="offset"
        :transform="`rotate(-90 50 50)`"
        :style="{ transition: 'stroke-dashoffset .7s ease' }"
      />
    </svg>
    <div class="score-ring__value">
      <span class="score-ring__score">
        <span class="score-ring__number">{{ display }}</span>
        <span class="score-ring__unit">分</span>
      </span>
    </div>
  </div>
</template>

<style scoped>
.score-ring {
  position: relative;
  flex: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.score-ring svg {
  display: block;
  overflow: visible;
}
.score-ring__value {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0;
}
.score-ring__score {
  display: inline-flex;
  align-items: baseline;
  justify-content: center;
  gap: 2px;
  white-space: nowrap;
}
.score-ring__number {
  font-family: var(--font-display);
  font-size: clamp(18px, calc(var(--ring-size, 108px) * 0.23), 32px);
  line-height: 1;
  letter-spacing: -0.04em;
  font-weight: 600;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}
.score-ring__unit {
  font-size: clamp(9px, calc(var(--ring-size, 108px) * 0.075), 12px);
  color: var(--muted);
}
</style>
