<script setup lang="ts">
// Bandeau sombre en haut des pages publiques (même charte que l'accueil).
// Emplacements : « crumbs » (fil d'Ariane), « title » (titre enrichi),
// « lead » (texte enrichi) et le contenu par défaut (recherche, boutons…).
// « narrow » aligne le bandeau sur une colonne de lecture (820 px).
withDefaults(
  defineProps<{
    eyebrow?: string
    title?: string
    lead?: string
    center?: boolean
    compact?: boolean
    narrow?: boolean
  }>(),
  { eyebrow: '', title: '', lead: '', center: false, compact: false, narrow: false },
)
</script>

<template>
  <section class="pub-hero" :class="{ 'pub-hero--center': center, 'pub-hero--compact': compact }">
    <div class="pub-wrap" :class="{ 'pub-wrap--narrow': narrow }">
      <nav v-if="$slots.crumbs" class="pub-crumbs pub-rise" aria-label="Fil d'Ariane">
        <slot name="crumbs" />
      </nav>
      <div v-if="eyebrow" class="pub-eyebrow pub-rise"><span class="pub-eyebrow-dot"></span>{{ eyebrow }}</div>
      <h1 class="pub-title pub-rise" style="animation-delay: 0.08s">
        <slot name="title">{{ title }}</slot>
      </h1>
      <p v-if="lead || $slots.lead" class="pub-lead pub-rise" style="animation-delay: 0.16s">
        <slot name="lead">{{ lead }}</slot>
      </p>
      <div v-if="$slots.default" class="pub-hero-extra pub-rise" style="animation-delay: 0.24s">
        <slot />
      </div>
    </div>
  </section>
</template>
