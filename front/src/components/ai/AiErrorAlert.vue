<script setup lang="ts">
// Erreur d'une demande à Claude, avec le lien d'achat quand le solde ne suffit pas.
import type { AiErrorInfo } from '../../services/api/ai'
import AiBuyLink from './AiBuyLink.vue'

defineProps<{ error: AiErrorInfo | null }>()
</script>

<template>
  <div v-if="error" class="ai-alert" role="alert">
    <i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i>
    <span>
      {{ error.message }}
      <template v-if="error.code === 'INSUFFICIENT_CREDITS'"> <AiBuyLink /></template>
    </span>
  </div>
</template>
