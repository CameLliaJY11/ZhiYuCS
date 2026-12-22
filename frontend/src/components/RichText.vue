<script setup>
import { computed } from 'vue'

const props = defineProps({
  text: { type: String, default: '' },
})

const blocks = computed(() => {
  return String(props.text || '')
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      if (line.startsWith('•')) {
        const body = line.replace(/^[•·]\s*/, '')
        const match = body.match(/^([^：:]{1,14})[：:]\s*(.*)$/)
        return {
          type: 'bullet',
          label: match ? match[1] : '',
          body: match ? match[2] : body,
        }
      }
      return { type: 'paragraph', body: line }
    })
})
</script>

<template>
  <div class="rich-text">
    <template v-for="(block, index) in blocks" :key="index">
      <div v-if="block.type === 'bullet'" class="rich-bullet">
        <span class="rich-dot" />
        <p>
          <strong v-if="block.label">{{ block.label }}：</strong>{{ block.body }}
        </p>
      </div>
      <p v-else class="rich-paragraph">{{ block.body }}</p>
    </template>
  </div>
</template>

<style scoped>
.rich-text {
  min-width: 0;
}
.rich-text p {
  margin: 0;
  line-height: 1.78;
  font-size: 14px;
  overflow-wrap: anywhere;
}
.rich-text .rich-paragraph + .rich-paragraph {
  margin-top: 0.55em;
}
.rich-bullet {
  display: flex;
  gap: 9px;
  align-items: flex-start;
  margin-top: 7px;
}
.rich-dot {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: var(--clay);
  margin-top: 0.8em;
  flex: none;
}
.rich-bullet strong {
  font-weight: 600;
  color: var(--ink);
}
</style>
