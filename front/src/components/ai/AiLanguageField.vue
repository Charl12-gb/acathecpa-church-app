<script setup lang="ts">
// Langue du texte demandé à Claude (français par défaut).
import type { AiLanguage } from '../../services/api/ai'

defineProps<{ modelValue: AiLanguage; id: string; disabled?: boolean }>()
const emit = defineEmits<{ (e: 'update:modelValue', value: AiLanguage): void }>()
</script>

<template>
  <div class="ai-field">
    <label :for="id">Langue du texte</label>
    <select
      :id="id"
      :value="modelValue"
      :disabled="disabled"
      @change="emit('update:modelValue', ($event.target as HTMLSelectElement).value as AiLanguage)"
    >
      <option value="fr">Français</option>
      <option value="en">Anglais</option>
    </select>
  </div>
</template>
