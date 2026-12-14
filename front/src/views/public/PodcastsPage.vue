<template>
  <div class="pub-page">
    <PageHero
      eyebrow="Audio et vidéo"
      lead="Écoutez nos podcasts éducatifs, discussions et enseignements théologiques."
    >
      <template #title>
        Nos <span class="hero-accent">podcasts<svg aria-hidden="true" viewBox="0 0 400 24" preserveAspectRatio="none"><path d="M4 16 C 100 4, 300 4, 396 14" /></svg></span>
      </template>

      <div class="pub-search hero-search" role="search">
        <label for="podcasts-search" class="visually-hidden">Rechercher un podcast</label>
        <i class="bi bi-search" aria-hidden="true"></i>
        <input
          id="podcasts-search"
          v-model="filters.search"
          type="text"
          class="pub-input"
          placeholder="Rechercher un podcast…"
          autocomplete="off"
        />
        <button
          v-if="filters.search"
          type="button"
          class="search-clear"
          aria-label="Effacer la recherche"
          @click="filters.search = ''"
        >
          <i class="bi bi-x-lg" aria-hidden="true"></i>
        </button>
      </div>
    </PageHero>

    <section class="pub-section list-section">
      <div class="pub-wrap">
        <!-- ═════ Filtres ═════ -->
        <div class="list-toolbar">
          <div class="pub-chips pub-chips--scroll" role="group" aria-label="Filtrer par format">
            <button
              v-for="option in FORMAT_FILTERS"
              :key="option.value"
              type="button"
              class="pub-chip"
              :class="{ active: filters.format === option.value }"
              :aria-pressed="filters.format === option.value"
              @click="filters.format = option.value"
            >
              <i v-if="option.icon" class="bi" :class="option.icon" aria-hidden="true"></i>
              {{ option.label }}
            </button>
          </div>

          <div class="list-bar">
            <p v-if="!loading && !error" class="list-count" aria-live="polite">
              <strong>{{ filteredPodcasts.length }}</strong>
              podcast{{ filteredPodcasts.length !== 1 ? 's' : '' }}
            </p>
            <div class="sort-toggle" role="group" aria-label="Trier les podcasts">
              <button
                type="button"
                :class="{ active: filters.sort === 'recent' }"
                :aria-pressed="filters.sort === 'recent'"
                @click="filters.sort = 'recent'"
              >
                Plus récents
              </button>
              <button
                type="button"
                :class="{ active: filters.sort === 'popular' }"
                :aria-pressed="filters.sort === 'popular'"
                @click="filters.sort = 'popular'"
              >
                Plus populaires
              </button>
            </div>
          </div>
        </div>

        <!-- ═════ Chargement ═════ -->
        <div v-if="loading" class="pod-grid" role="status">
          <span class="visually-hidden">Chargement des podcasts…</span>
          <div v-for="n in 4" :key="n" class="pub-card pod-card skel-card" aria-hidden="true">
            <div class="skel pod-media"></div>
            <div class="pod-body">
              <div class="skel skel-line skel-line--short"></div>
              <div class="skel skel-line skel-line--title"></div>
              <div class="skel skel-line"></div>
              <div class="skel skel-line skel-line--mid"></div>
            </div>
          </div>
        </div>

        <!-- ═════ Erreur ═════ -->
        <div v-else-if="error" class="list-state" role="alert">
          <i class="bi bi-wifi-off" aria-hidden="true"></i>
          <p class="list-state-title pub-display">{{ error }}</p>
          <button type="button" class="pub-btn pub-btn--teal" @click="loadPodcasts">
            <i class="bi bi-arrow-clockwise" aria-hidden="true"></i> Réessayer
          </button>
        </div>

        <!-- ═════ Podcasts ═════ -->
        <ul v-else-if="filteredPodcasts.length" class="pod-grid" role="list">
          <li
            v-for="(podcast, i) in filteredPodcasts"
            :key="podcast.id"
            v-reveal
            class="pod-cell"
            :style="{ transitionDelay: `${(i % 2) * 100}ms` }"
          >
            <RouterLink :to="`/podcasts/${podcast.id}`" class="pub-card pub-lift pod-card">
              <div class="pub-card-media pod-media">
                <div class="media-fallback" :class="`media-fallback--${podcast.id % 3}`" aria-hidden="true">
                  <span class="wave">
                    <span v-for="n in 14" :key="n" :style="{ height: `${WAVE[(n + podcast.id) % WAVE.length]}%` }"></span>
                  </span>
                </div>
                <img :src="coverOf(podcast)" :alt="podcast.title" loading="lazy" @error="onImageError" />
                <span class="pod-play" aria-hidden="true">
                  <i class="bi" :class="podcast.format === 'video' ? 'bi-play-fill' : 'bi-headphones'"></i>
                </span>
                <span v-if="podcast.format" class="pub-badge pub-badge--dark media-format">
                  <i :class="podcast.format === 'video' ? 'bi bi-camera-video-fill' : 'bi bi-soundwave'" aria-hidden="true"></i>
                  {{ formatLabel(podcast.format) }}
                </span>
              </div>

              <div class="pod-body">
                <div v-if="isPremium(podcast) || visibleTags(podcast).length" class="pod-top">
                  <span v-for="tag in visibleTags(podcast).slice(0, 2)" :key="tag" class="pub-badge pod-tag">{{ tag }}</span>
                  <span
                    v-if="isPremium(podcast)"
                    class="pub-badge pod-premium"
                    :title="`Contenu premium · ${podcast.price} XOF`"
                  >
                    <i class="bi bi-star-fill" aria-hidden="true"></i>
                    Premium<template v-if="podcast.price"> · {{ Number(podcast.price).toLocaleString('fr-FR') }} XOF</template>
                  </span>
                </div>
                <h2 class="pod-title pub-display">{{ podcast.title }}</h2>
                <p class="pod-meta">
                  <time :datetime="podcast.created_at">
                    {{ new Date(podcast.created_at).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' }) }}
                  </time>
                  <template v-if="podcast.author"> · {{ podcast.author.name }}</template>
                </p>
                <p v-if="podcast.description" class="pod-desc">{{ podcast.description }}</p>
                <div class="pod-spacer"></div>
                <div class="pod-foot">
                  <span class="pod-cta">
                    <i class="bi bi-play-circle-fill" aria-hidden="true"></i>
                    {{ podcast.format === 'video' ? 'Regarder maintenant' : 'Écouter maintenant' }}
                  </span>
                  <span class="pod-eq" aria-hidden="true"><span></span><span></span><span></span><span></span></span>
                </div>
              </div>
            </RouterLink>
          </li>
        </ul>

        <!-- ═════ Aucun résultat ═════ -->
        <div v-else class="list-state">
          <i class="bi bi-mic-mute" aria-hidden="true"></i>
          <template v-if="podcasts.length">
            <p class="list-state-title pub-display">Aucun podcast trouvé</p>
            <p>Essayez de modifier vos critères de recherche.</p>
            <button type="button" class="pub-btn pub-btn--ink" @click="resetFilters">
              <i class="bi bi-arrow-counterclockwise" aria-hidden="true"></i> Réinitialiser les filtres
            </button>
          </template>
          <template v-else>
            <p class="list-state-title pub-display">Aucun podcast pour le moment</p>
            <p>Revenez bientôt : de nouveaux épisodes arrivent régulièrement.</p>
          </template>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useContentStore } from '../../stores/content'
import type { Content } from '../../stores/content'
import PageHero from '../../components/layout/PageHero.vue'
import { vReveal } from '../../directives/reveal'
import { imageOrPlaceholder, fallbackImage, formatLabel } from '../../services/ui/media'
import { resolveMediaUrl } from '../../services/api/upload'

const contentStore = useContentStore()
const onImageError = fallbackImage('podcast')

// Filtres de format (pastilles) et hauteurs de l'onde décorative des vignettes.
const FORMAT_FILTERS = [
  { value: '', label: 'Tous', icon: '' },
  { value: 'audio', label: 'Audio', icon: 'bi-soundwave' },
  { value: 'video', label: 'Vidéo', icon: 'bi-camera-video' },
]
const WAVE = [38, 64, 92, 56, 78, 30, 70, 100, 48, 84, 60, 34, 74, 52]

// media_url est le fichier audio/vidéo, jamais une image : couverture locale par défaut.
const coverOf = (item: Content) => {
  const raw = item as unknown as Record<string, string | null | undefined>
  return imageOrPlaceholder(resolveMediaUrl(raw.image_url || raw.cover_url || raw.thumbnail_url), 'podcast')
}

// « Premium » est déjà signalé par le badge : pas de doublon dans les mots-clés.
const visibleTags = (item: Content) =>
  (item.tags || []).filter(tag => tag && tag.trim().toLowerCase() !== 'premium')

const podcasts = ref<Content[]>([])
const loading = ref(false)
const error = ref('')

// L'API DRF renvoie `is_premium` (snake_case) tandis que le type front utilise `isPremium`
const isPremium = (item: Content): boolean =>
  Boolean(item.isPremium || (item as unknown as Record<string, unknown>).is_premium)

const filters = ref({
  search: '',
  format: '',
  sort: 'recent'
})

const loadPodcasts = async () => {
  loading.value = true
  error.value = ''
  try {
    const data = await contentStore.getContents('podcast')
    podcasts.value = data
  } catch (err: any) {
    error.value = typeof err === 'string' ? err : 'Les podcasts n’ont pas pu être chargés.'
  } finally {
    loading.value = false
  }
}

const filteredPodcasts = computed(() => {
  let filtered = [...podcasts.value]
  if (filters.value.search) {
    const search = filters.value.search.toLowerCase()
    filtered = filtered.filter(p =>
      p.title.toLowerCase().includes(search) ||
      (p.description || '').toLowerCase().includes(search)
    )
  }
  if (filters.value.format) {
    filtered = filtered.filter(p => p.format === filters.value.format)
  }
  if (filters.value.sort === 'popular') {
    filtered.sort((a, b) => b.id - a.id)
  } else {
    filtered.sort((a, b) =>
      new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
    )
  }
  return filtered
})

const resetFilters = () => {
  filters.value = { search: '', format: '', sort: 'recent' }
}

onMounted(() => { loadPodcasts() })
</script>

<style scoped lang="scss">
@use '../../styles/brand' as *;

/* ═════ En-tête : mot souligné (comme l'accueil) et recherche ═════ */
.hero-accent {
  position: relative;
  display: inline-block;
  color: $gold;
  svg {
    position: absolute;
    left: 0;
    bottom: -10px;
    width: 100%;
    height: 14px;
    overflow: visible;
  }
  path {
    fill: none;
    stroke: $gold;
    stroke-width: 5;
    stroke-linecap: round;
    stroke-dasharray: 420;
    animation: hero-draw 1.2s 0.6s ease-out both;
  }
}
@keyframes hero-draw {
  from {
    stroke-dashoffset: 420;
  }
  to {
    stroke-dashoffset: 0;
  }
}
.hero-search {
  .pub-input {
    padding-right: 20px;
    box-shadow: 0 18px 40px -24px rgba($deep, 0.9);
    // Place pour le bouton « Effacer » dès qu'un texte est saisi.
    &:not(:placeholder-shown) {
      padding-right: 56px;
    }
  }
}
.search-clear {
  position: absolute;
  top: 50%;
  right: 8px;
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: $muted;
  cursor: pointer;
  transform: translateY(-50%);
  transition: background 0.2s, color 0.2s;
  &:hover {
    background: $sand;
    color: $ink;
  }
  &:focus-visible {
    outline: 3px solid $gold;
    outline-offset: 2px;
  }
}

/* ═════ Barre de filtres ═════ */
.list-section {
  padding-top: 48px;
}
.list-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 16px 24px;
  padding-bottom: 28px;
  margin-bottom: 36px;
  border-bottom: 1px solid $line;
  .pub-chips {
    flex: 1 1 320px;
    min-width: 0;
  }
  .pub-chip {
    display: inline-flex;
    align-items: center;
    gap: 8px;
  }
}
.list-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px 20px;
  margin-left: auto;
}
.list-count {
  margin: 0;
  font-size: 15px;
  color: $muted;
  strong {
    font-family: $display;
    font-size: 20px;
    font-weight: 800;
    color: $ink;
  }
}
.sort-toggle {
  display: inline-flex;
  gap: 4px;
  padding: 4px;
  border: 1px solid $field;
  border-radius: 999px;
  background: #fff;
  button {
    min-height: 40px;
    padding: 8px 16px;
    border: 0;
    border-radius: 999px;
    background: transparent;
    color: $muted;
    font: inherit;
    font-size: 14px;
    font-weight: 600;
    white-space: nowrap;
    cursor: pointer;
    transition: background 0.25s, color 0.25s;
    &:hover {
      color: $ink;
    }
    &.active {
      background: $ink;
      color: $cream;
    }
    &:focus-visible {
      outline: 3px solid $teal;
      outline-offset: 2px;
    }
  }
}

/* ═════ Grille : cartes horizontales, deux colonnes sur grand écran ═════ */
.pod-grid {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 24px;
}
.pod-cell {
  display: flex;
  min-width: 0;
  > .pod-card {
    flex: 1;
    min-width: 0;
  }
}
a.pod-card,
.pod-card {
  display: flex;
  flex-direction: row;
}
.pod-media {
  flex: 0 0 42%;
  aspect-ratio: auto;
  min-height: 260px;
  img {
    position: relative;
  }
  // Image par défaut (grise) masquée : le fond aux couleurs de la charte prend le relais.
  img[src$='placeholder-podcast.svg'] {
    opacity: 0;
  }
  // Voile sombre en bas pour faire ressortir le bouton de lecture.
  &::after {
    content: '';
    position: absolute;
    inset: 0;
    background: linear-gradient(to top, rgba($night, 0.55), rgba($night, 0) 55%);
    pointer-events: none;
  }
}
.media-fallback {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0 22px;
  background: radial-gradient(circle at 85% 12%, rgba($gold, 0.3), rgba($gold, 0) 50%), $night;
  color: $gold;
}
.media-fallback--1 {
  background: radial-gradient(circle at 15% 88%, rgba($gold, 0.32), rgba($gold, 0) 52%), $teal;
  color: $cream;
}
.media-fallback--2 {
  background: radial-gradient(circle at 82% 15%, rgba($teal-light, 0.45), rgba($teal-light, 0) 52%), $night-3;
  color: $teal-light;
}
// Onde décorative (barres de hauteurs variées).
.wave {
  display: flex;
  align-items: center;
  gap: 5px;
  width: 100%;
  max-width: 220px;
  height: 46%;
  opacity: 0.85;
  span {
    flex: 1;
    min-height: 10%;
    border-radius: 3px;
    background: currentColor;
    transform-origin: center;
    transition: transform 0.5s $ease;
    &:nth-child(3n) {
      opacity: 0.45;
    }
  }
}
.pod-card:hover .wave span {
  animation: wave 1s ease-in-out infinite;
  &:nth-child(2n) {
    animation-delay: 0.2s;
  }
  &:nth-child(3n) {
    animation-delay: 0.4s;
  }
}
@keyframes wave {
  50% {
    transform: scaleY(0.55);
  }
}
.pod-play {
  position: absolute;
  left: 18px;
  bottom: 18px;
  z-index: 1;
  display: grid;
  place-items: center;
  width: 56px;
  height: 56px;
  border-radius: 50%;
  background: $gold;
  color: $ink;
  font-size: 26px;
  box-shadow: 0 14px 28px -12px rgba($deep, 0.8);
  transition: transform 0.35s $ease;
  .bi-play-fill {
    margin-left: 3px;
  }
}
.pod-card:hover .pod-play {
  transform: scale(1.1);
}
.media-format {
  position: absolute;
  top: 14px;
  left: 14px;
  z-index: 1;
  backdrop-filter: blur(6px);
}

/* ═════ Carte ═════ */
.pod-body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  padding: 24px;
}
.pod-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 14px;
}
.pod-tag {
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.pod-premium {
  background: $gold;
  color: $ink;
  font-weight: 700;
  i {
    color: $brick;
  }
}
.pod-title {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  line-height: 1.25;
  color: $ink;
  overflow-wrap: anywhere;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.pod-meta {
  margin: 8px 0 0;
  font-size: 14px;
  color: $muted;
}
.pod-desc {
  margin: 10px 0 0;
  font-size: 15px;
  line-height: 1.6;
  color: $muted;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.pod-spacer {
  flex: 1;
  min-height: 18px;
}
.pod-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-top: 16px;
  border-top: 1px solid $line;
}
.pod-cta {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 15px;
  font-weight: 700;
  color: $teal-ink;
  i {
    font-size: 22px;
    color: $teal;
    transition: transform 0.25s ease;
  }
}
.pod-card:hover .pod-cta i {
  transform: scale(1.12);
}
// Petit égaliseur : immobile, il s'anime au survol de la carte.
.pod-eq {
  display: flex;
  align-items: flex-end;
  gap: 3px;
  height: 18px;
  span {
    width: 4px;
    height: 100%;
    border-radius: 2px;
    background: $gold;
    transform-origin: bottom;
    transform: scaleY(0.4);
    &:nth-child(2) {
      transform: scaleY(0.9);
    }
    &:nth-child(3) {
      transform: scaleY(0.6);
      background: $teal;
    }
    &:nth-child(4) {
      transform: scaleY(0.75);
      background: $teal;
    }
  }
}
.pod-card:hover .pod-eq span {
  animation: eq 0.9s ease-in-out infinite;
  &:nth-child(2) {
    animation-delay: 0.15s;
  }
  &:nth-child(3) {
    animation-delay: 0.3s;
  }
  &:nth-child(4) {
    animation-delay: 0.45s;
  }
}
@keyframes eq {
  0%,
  100% {
    transform: scaleY(0.3);
  }
  50% {
    transform: scaleY(1);
  }
}

/* ═════ Chargement ═════ */
.skel-card {
  overflow: hidden;
  .pod-media::after {
    content: none;
  }
}
.skel {
  border-radius: 10px;
  background: $sand;
  animation: skel-pulse 1.4s ease-in-out infinite;
}
.skel.pod-media {
  border-radius: 0;
}
.skel-card .pod-body {
  gap: 12px;
}
.skel-line {
  height: 14px;
}
.skel-line--short {
  width: 35%;
}
.skel-line--title {
  height: 22px;
  width: 85%;
}
.skel-line--mid {
  width: 60%;
}
@keyframes skel-pulse {
  50% {
    opacity: 0.5;
  }
}

/* ═════ Erreur et liste vide ═════ */
.list-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 64px 24px;
  border: 1px dashed $field;
  border-radius: 24px;
  background: #fff;
  text-align: center;
  color: $muted;
  > i {
    display: grid;
    place-items: center;
    width: 72px;
    height: 72px;
    margin-bottom: 12px;
    border-radius: 50%;
    background: $teal-soft;
    color: $teal-ink;
    font-size: 30px;
  }
  p {
    margin: 0;
  }
  .pub-btn {
    margin-top: 20px;
  }
}
.list-state-title {
  font-size: 22px;
  font-weight: 700;
  color: $ink;
}

/* ═════ Écrans moyens et petits ═════ */
@media (max-width: 1099.98px) {
  .pod-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (max-width: 639.98px) {
  .list-toolbar {
    flex-direction: column;
    align-items: stretch;
    .pub-chips {
      flex-basis: auto;
    }
  }
  .list-bar {
    margin-left: 0;
  }
  .sort-toggle {
    flex: 1 1 100%;
    button {
      flex: 1;
    }
  }
  a.pod-card,
  .pod-card {
    flex-direction: column;
  }
  .pod-media {
    flex: none;
    aspect-ratio: 16 / 9;
    min-height: 0;
  }
  .pod-body {
    padding: 20px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .hero-accent path,
  .skel,
  .pod-card:hover .wave span,
  .pod-card:hover .pod-eq span {
    animation: none;
  }
  .pod-play,
  .pod-cta i,
  .wave span {
    transition: none;
  }
}
</style>
