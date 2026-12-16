<template>
  <div class="admin-not-found" role="alert">
    <div class="icon"><i class="bi bi-search"></i></div>
    <h2 class="h4">{{ title }}</h2>
    <p class="text-muted">{{ text }}</p>
    <RouterLink :to="backTo" class="btn btn-main">
      <i class="bi bi-arrow-left me-2"></i>{{ backLabel }}
    </RouterLink>
  </div>
</template>

<script setup lang="ts">
// Écran affiché à la place d'un formulaire ou d'une fiche quand l'élément
// demandé n'existe pas (adresse erronée, élément supprimé).
import { RouterLink, type RouteLocationRaw } from 'vue-router'

withDefaults(defineProps<{ title: string; text?: string; backTo: RouteLocationRaw; backLabel: string }>(), {
  text: 'Il a peut-être été supprimé, ou l’adresse est incomplète.',
})
</script>

<style scoped lang="scss">
@use './admin-buttons';

.admin-not-found {
  max-width: 520px;
  margin: 3rem auto;
  padding: 2rem 1.5rem;
  text-align: center;
  background: #fff;
  border: 1px solid #e7edf5;
  border-radius: 14px;
}
.icon {
  width: 64px;
  height: 64px;
  margin: 0 auto 1rem;
  border-radius: 50%;
  background: rgba(36, 83, 167, 0.08);
  color: #2453a7;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 1.6rem;
}
</style>
