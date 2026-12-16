<script setup lang="ts">
// « Chercher une photo libre » sous un champ image (cours, couverture d'article).
import { ref } from 'vue'
import AiButton from './AiButton.vue'
import AiPhotoDialog from './AiPhotoDialog.vue'
import { useAiStore } from '../../stores/aiAssistant'

defineProps<{ query?: string }>()
const emit = defineEmits<{ (e: 'apply', value: { url: string; credit: string }): void }>()

const ai = useAiStore()
const open = ref(false)
// Le crédit du photographe reste affiché sous le champ (la photo est libre de droits).
const credit = ref('')

const apply = (value: { url: string; credit: string }) => {
  credit.value = value.credit
  emit('apply', value)
}
</script>

<template>
  <div v-if="ai.photosAvailable" class="ai-photo-field">
    <AiButton action="cover_photo" label="Chercher une photo libre" icon="bi-images" @click="open = true" />
    <small v-if="credit" class="ai-photo-field-credit"><i class="bi bi-camera" aria-hidden="true"></i> {{ credit }}</small>
    <AiPhotoDialog :open="open" :query="query" @close="open = false" @apply="apply" />
  </div>
</template>

<style scoped>
.ai-photo-field { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; margin-top: 10px; }
.ai-photo-field-credit { color: #6b7280; font-size: 0.78rem; }
</style>
