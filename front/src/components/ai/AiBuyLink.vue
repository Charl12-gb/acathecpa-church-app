<script setup lang="ts">
// « Acheter des crédits » : la page des crédits s'ouvre dans un nouvel onglet,
// pour ne pas perdre le travail en cours dans l'éditeur.
import { RouterLink } from 'vue-router'

withDefaults(defineProps<{ label?: string }>(), { label: 'Acheter des crédits' })
</script>

<template>
  <RouterLink
    to="/ai-credits"
    target="_blank"
    rel="noopener"
    class="ai-buy-link"
    title="S’ouvre dans un nouvel onglet : votre travail reste ici."
  >{{ label }}<i class="bi bi-box-arrow-up-right" aria-hidden="true"></i></RouterLink>
</template>

<style scoped>
.ai-buy-link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-weight: 700;
  white-space: nowrap;
  color: #6d28d9;
}
.ai-buy-link i { font-size: 0.75em; }
</style>
