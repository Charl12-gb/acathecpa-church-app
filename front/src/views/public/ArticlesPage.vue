<template>
  <div class="pub-page">
    <PageHero
      eyebrow="Blog"
      lead="Découvrez nos dernières publications, analyses et ressources pédagogiques."
    >
      <template #title>
        Nos <span class="hero-accent">articles<svg aria-hidden="true" viewBox="0 0 400 24" preserveAspectRatio="none"><path d="M4 16 C 100 4, 300 4, 396 14" /></svg></span>
      </template>

      <div class="pub-search hero-search" role="search">
        <label for="articles-search" class="visually-hidden">Rechercher un article</label>
        <i class="bi bi-search" aria-hidden="true"></i>
        <input
          id="articles-search"
          v-model="filters.search"
          type="text"
          class="pub-input"
          placeholder="Rechercher un article…"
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
          <div v-if="tags.length" class="pub-chips pub-chips--scroll" role="group" aria-label="Filtrer par mot-clé">
            <button
              type="button"
              class="pub-chip"
              :class="{ active: !filters.tag }"
              :aria-pressed="!filters.tag"
              @click="filters.tag = ''"
            >
              Tous
            </button>
            <button
              v-for="tag in tags"
              :key="tag"
              type="button"
              class="pub-chip"
              :class="{ active: filters.tag === tag }"
              :aria-pressed="filters.tag === tag"
              @click="filters.tag = tag"
            >
              {{ tag }}
            </button>
          </div>

          <div class="list-bar">
            <p v-if="!loading && !error" class="list-count" aria-live="polite">
              <strong>{{ filteredArticles.length }}</strong>
              article{{ filteredArticles.length !== 1 ? 's' : '' }}
            </p>
            <div class="sort-toggle" role="group" aria-label="Trier les articles">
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
        <div v-if="loading" class="art-grid" role="status">
          <span class="visually-hidden">Chargement des articles…</span>
          <div v-for="n in 6" :key="n" class="pub-card skel-card" aria-hidden="true">
            <div class="skel skel-media"></div>
            <div class="skel-body">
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
          <button type="button" class="pub-btn pub-btn--teal" @click="loadArticles">
            <i class="bi bi-arrow-clockwise" aria-hidden="true"></i> Réessayer
          </button>
        </div>

        <!-- ═════ Articles ═════ -->
        <ul v-else-if="filteredArticles.length" class="art-grid" role="list">
          <li
            v-for="(article, i) in filteredArticles"
            :key="article.id"
            v-reveal
            class="art-cell"
            :class="{ 'art-cell--featured': i === 0 && filteredArticles.length > 1 }"
            :style="{ transitionDelay: `${(i % 3) * 90}ms` }"
          >
            <RouterLink :to="`/articles/${article.id}`" class="pub-card pub-lift art-card">
              <div class="pub-card-media art-media">
                <div class="media-fallback" :class="`media-fallback--${article.id % 3}`" aria-hidden="true">
                  <span class="media-fallback-icon"><i class="bi bi-journal-richtext"></i></span>
                </div>
                <img :src="coverOf(article)" :alt="article.title" loading="lazy" @error="onImageError" />
                <span v-if="article.format" class="pub-badge pub-badge--dark media-format">
                  <i :class="formatIcon(article.format)" aria-hidden="true"></i>
                  {{ formatLabel(article.format) }}
                </span>
                <span
                  v-if="isPremium(article)"
                  class="pub-badge media-premium"
                  :title="`Contenu premium · ${article.price} XOF`"
                >
                  <i class="bi bi-star-fill" aria-hidden="true"></i>
                  Premium<template v-if="article.price"> · {{ Number(article.price).toLocaleString('fr-FR') }} XOF</template>
                </span>
              </div>

              <div class="art-body">
                <p v-if="i === 0 && filteredArticles.length > 1" class="art-kicker">
                  <i class="bi bi-lightning-charge-fill" aria-hidden="true"></i> À la une
                </p>
                <div v-if="visibleTags(article).length" class="art-top">
                  <span v-for="tag in visibleTags(article).slice(0, 2)" :key="tag" class="pub-badge art-tag">{{ tag }}</span>
                </div>
                <h2 class="art-title pub-display">{{ article.title }}</h2>
                <p v-if="article.description" class="art-desc">{{ article.description }}</p>
                <div class="art-spacer"></div>
                <div class="art-foot">
                  <span class="art-meta">
                    <time :datetime="article.created_at">
                      {{ new Date(article.created_at).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' }) }}
                    </time>
                    <template v-if="article.author"> · {{ article.author.name }}</template>
                  </span>
                  <span class="art-cta">Lire <i class="bi bi-arrow-right" aria-hidden="true"></i></span>
                </div>
              </div>
            </RouterLink>
          </li>
        </ul>

        <!-- ═════ Aucun résultat ═════ -->
        <div v-else class="list-state">
          <i class="bi bi-journal-x" aria-hidden="true"></i>
          <template v-if="articles.length">
            <p class="list-state-title pub-display">Aucun article trouvé</p>
            <p>Essayez de modifier vos critères de recherche.</p>
            <button type="button" class="pub-btn pub-btn--ink" @click="resetFilters">
              <i class="bi bi-arrow-counterclockwise" aria-hidden="true"></i> Réinitialiser les filtres
            </button>
          </template>
          <template v-else>
            <p class="list-state-title pub-display">Aucun article pour le moment</p>
            <p>Revenez bientôt : de nouvelles publications arrivent régulièrement.</p>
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
const onImageError = fallbackImage('article')

// Les contenus n'ont pas encore d'image de couverture : image locale par défaut.
const coverOf = (item: Content) => {
  const raw = item as unknown as Record<string, string | null | undefined>
  return imageOrPlaceholder(resolveMediaUrl(raw.image_url || raw.cover_url || raw.thumbnail_url), 'article')
}

const FORMAT_ICONS: Record<string, string> = {
  video: 'bi bi-play-circle-fill',
  audio: 'bi bi-soundwave',
  pdf: 'bi bi-file-earmark-pdf-fill',
  text: 'bi bi-file-earmark-text-fill',
}
const formatIcon = (format?: string) => FORMAT_ICONS[format || 'text'] || FORMAT_ICONS.text

// « Premium » est déjà signalé par le badge : pas de doublon dans les mots-clés.
const isPremiumTag = (tag: string) => tag.trim().toLowerCase() === 'premium'
const visibleTags = (item: Content) => (item.tags || []).filter(tag => tag && !isPremiumTag(tag))

const articles = ref<Content[]>([])
const loading = ref(false)
const error = ref('')

// L'API DRF renvoie `is_premium` (snake_case) tandis que le type front utilise `isPremium`
const isPremium = (item: Content): boolean =>
  Boolean(item.isPremium || (item as unknown as Record<string, unknown>).is_premium)

const filters = ref({
  search: '',
  tag: '',
  sort: 'recent'
})

// Mots-clés réellement utilisés par les articles publiés.
const tags = computed(() =>
  [...new Set(articles.value.flatMap(visibleTags).map(tag => tag.trim()))]
    .sort((a, b) => a.localeCompare(b, 'fr'))
)

const loadArticles = async () => {
  loading.value = true
  error.value = ''
  try {
    const data = await contentStore.getContents('article')
    articles.value = data
  } catch (err: any) {
    error.value = typeof err === 'string' ? err : 'Les articles n’ont pas pu être chargés.'
  } finally {
    loading.value = false
  }
}

const filteredArticles = computed(() => {
  let filtered = [...articles.value]
  if (filters.value.search) {
    const search = filters.value.search.toLowerCase()
    filtered = filtered.filter(a =>
      a.title.toLowerCase().includes(search) ||
      (a.description || '').toLowerCase().includes(search)
    )
  }
  if (filters.value.tag) {
    filtered = filtered.filter(a => (a.tags || []).some(tag => tag.trim() === filters.value.tag))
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
  filters.value = { search: '', tag: '', sort: 'recent' }
}

onMounted(() => { loadArticles() })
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
    flex: 1 1 420px;
    min-width: 0;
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

/* ═════ Grille ═════ */
.art-grid {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 28px 24px;
}
.art-cell {
  display: flex;
  min-width: 0;
  > .art-card {
    flex: 1;
    min-width: 0;
  }
}
.art-media {
  img {
    position: relative;
  }
  // Image par défaut (grise) masquée : le fond aux couleurs de la charte prend le relais.
  img[src$='placeholder-article.svg'] {
    opacity: 0;
  }
}
.media-fallback {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  background: radial-gradient(circle at 85% 12%, rgba($gold, 0.3), rgba($gold, 0) 46%),
    repeating-radial-gradient(circle at 85% 12%, rgba($cream, 0.08) 0 1px, rgba($cream, 0) 1px 26px), $night;
  color: $gold;
}
.media-fallback--1 {
  background: radial-gradient(circle at 15% 88%, rgba($gold, 0.32), rgba($gold, 0) 48%),
    repeating-radial-gradient(circle at 15% 88%, rgba($cream, 0.1) 0 1px, rgba($cream, 0) 1px 26px), $teal;
  color: $cream;
}
.media-fallback--2 {
  background: radial-gradient(circle at 82% 85%, rgba($gold, 0.55), rgba($gold, 0) 50%),
    repeating-radial-gradient(circle at 82% 85%, rgba($ink, 0.06) 0 1px, rgba($ink, 0) 1px 26px), $sand;
  color: $brick;
}
.media-fallback-icon {
  display: grid;
  place-items: center;
  width: 84px;
  height: 84px;
  border: 1px solid rgba($cream, 0.16);
  border-radius: 24px;
  background: rgba($cream, 0.08);
  font-size: 38px;
  transition: transform 0.5s $ease;
  .media-fallback--2 & {
    border-color: $line;
    background: rgba(#fff, 0.7);
  }
}
.art-card:hover .media-fallback-icon {
  transform: scale(1.08) rotate(-4deg);
}
.media-format,
.media-premium {
  position: absolute;
  top: 14px;
  z-index: 1;
}
.media-format {
  left: 14px;
  backdrop-filter: blur(6px);
}
.media-premium {
  right: 14px;
  background: $gold;
  color: $ink;
  font-weight: 700;
  box-shadow: 0 10px 22px -12px rgba($deep, 0.8);
  i {
    color: $brick;
  }
}

/* ═════ Carte ═════ */
.art-body {
  flex: 1;
  display: flex;
  flex-direction: column;
  padding: 24px;
}
.art-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 16px;
}
.art-tag {
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.art-kicker {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 14px;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: $brick;
  i {
    color: $gold;
    font-size: 15px;
  }
}
.art-title {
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
.art-desc {
  margin: 10px 0 0;
  font-size: 15px;
  line-height: 1.6;
  color: $muted;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.art-spacer {
  flex: 1;
  min-height: 20px;
}
.art-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-top: 18px;
  border-top: 1px solid $line;
  font-size: 14px;
  color: $muted;
}
.art-meta {
  min-width: 0;
}
.art-cta {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
  font-weight: 700;
  color: $brick;
  i {
    font-size: 17px;
    transition: transform 0.25s ease;
  }
}
.art-card:hover .art-cta i {
  transform: translateX(5px);
}

/* Premier article mis en avant (carte large) */
@media (min-width: 640px) {
  .art-cell--featured {
    grid-column: span 2;
    .art-card {
      flex-direction: row;
    }
    .art-media {
      flex: 0 0 52%;
      aspect-ratio: auto;
      min-height: 320px;
    }
    .media-fallback-icon {
      width: 104px;
      height: 104px;
      border-radius: 28px;
      font-size: 48px;
    }
    .art-body {
      padding: 32px;
    }
    .art-title {
      font-size: clamp(24px, 2.4vw, 32px);
      line-height: 1.15;
      -webkit-line-clamp: 3;
    }
    .art-desc {
      font-size: 16px;
      -webkit-line-clamp: 4;
    }
  }
}

/* ═════ Chargement ═════ */
.skel-card {
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.skel {
  border-radius: 10px;
  background: $sand;
  animation: skel-pulse 1.4s ease-in-out infinite;
}
.skel-media {
  aspect-ratio: 16 / 10;
  border-radius: 0;
}
.skel-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 24px;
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
@media (max-width: 991.98px) {
  .art-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 639.98px) {
  .art-grid {
    grid-template-columns: minmax(0, 1fr);
  }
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
  .art-body {
    padding: 20px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .hero-accent path,
  .skel {
    animation: none;
  }
  .media-fallback-icon,
  .art-cta i {
    transition: none;
  }
}
</style>
