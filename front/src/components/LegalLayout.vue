<template>
  <div class="pub-page">
    <PageHero eyebrow="Informations légales" :title="title" compact narrow>
      <template #lead>Dernière mise à jour : {{ ORGANISATION.legalUpdatedAt }}</template>
    </PageHero>
    <section class="pub-section">
      <article class="pub-wrap pub-wrap--narrow pub-prose">
        <slot />
      </article>
    </section>
  </div>
</template>

<script setup lang="ts">
import { ORGANISATION } from '../config';
import PageHero from './layout/PageHero.vue';

defineProps<{ title: string }>();
</script>

<style scoped>
.pub-prose > :deep(:first-child) {
  margin-top: 0;
}
</style>
