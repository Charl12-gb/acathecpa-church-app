<template>
  <div class="pub-page">
    <!-- ═════ Chargement ═════ -->
    <div v-if="loading" role="status">
      <span class="visually-hidden">Chargement du podcast…</span>
      <section class="pub-hero pub-hero--compact" aria-hidden="true">
        <div class="pub-wrap pub-wrap--narrow">
          <div class="sk sk--dark sk--crumbs"></div>
          <div class="sk sk--dark sk--title"></div>
          <div class="sk sk--dark sk--title sk--short"></div>
          <div class="sk sk--dark sk--meta"></div>
        </div>
      </section>
      <section class="pub-section" aria-hidden="true">
        <div class="pub-wrap pub-wrap--narrow">
          <div class="sk sk--card"></div>
        </div>
      </section>
    </div>

    <!-- ═════ Podcast introuvable ═════ -->
    <PageHero v-else-if="error" class="detail-missing" center eyebrow="Podcasts" title="Podcast introuvable" :lead="error">
      <template #crumbs>
        <RouterLink to="/">Accueil</RouterLink>
        <i class="bi bi-chevron-right crumb-sep" aria-hidden="true"></i>
        <RouterLink to="/podcasts">Podcasts</RouterLink>
      </template>
      <RouterLink to="/podcasts" class="pub-btn pub-btn--gold">
        Voir tous les podcasts <i class="bi bi-arrow-right" aria-hidden="true"></i>
      </RouterLink>
      <RouterLink to="/" class="pub-btn pub-btn--ghost">Retour à l'accueil</RouterLink>
    </PageHero>

    <!-- ═════ Podcast ═════ -->
    <template v-else-if="podcast">
      <PageHero class="detail-hero" narrow :eyebrow="eyebrow" :title="podcast.title" :lead="podcast.description || ''">
        <template #crumbs>
          <RouterLink to="/">Accueil</RouterLink>
          <i class="bi bi-chevron-right crumb-sep" aria-hidden="true"></i>
          <RouterLink to="/podcasts">Podcasts</RouterLink>
          <i class="bi bi-chevron-right crumb-sep" aria-hidden="true"></i>
          <span class="crumb-current" aria-current="page">{{ podcast.title }}</span>
        </template>

        <span v-if="podcast.author" class="meta-chip">
          <img v-if="podcast.author.avatar_url" class="meta-avatar meta-avatar--photo"
               :src="resolveMediaUrl(podcast.author.avatar_url)" alt="" />
          <span v-else class="meta-avatar" aria-hidden="true">{{ initials(podcast.author.name) }}</span>
          <span><span class="visually-hidden">Auteur : </span>{{ podcast.author.name }}</span>
        </span>
        <span class="meta-chip">
          <i class="bi bi-calendar3" aria-hidden="true"></i>
          <span class="visually-hidden">Publié le </span>
          <time :datetime="publishedOn">{{ formatDate(publishedOn) }}</time>
        </span>
        <span v-if="isPremium" class="meta-chip meta-chip--gold">
          <i class="bi bi-star-fill" aria-hidden="true"></i> Premium · {{ priceLabel }}
        </span>
      </PageHero>

      <section class="pub-section detail-body">
        <div class="pub-wrap pub-wrap--narrow">
          <!-- Accès premium -->
          <div v-if="pData.requires_payment" class="episode pub-rise">
            <div class="episode-glow" aria-hidden="true"></div>
            <div class="episode-cover" aria-hidden="true">
              <img v-if="showCover" :src="coverImage" alt="" @error="coverBroken = true" />
              <i v-else class="bi bi-mic-fill"></i>
            </div>
            <div class="episode-main">
              <div class="episode-head">
                <span class="pub-badge pub-badge--on-dark">
                  <i class="bi bi-lock-fill" aria-hidden="true"></i> Épisode premium
                </span>
                <h2 class="gate-title">Écoutez l'épisode complet</h2>
              </div>
              <p class="gate-text">
                Cet épisode est réservé à nos auditeurs premium. Débloquez-le pour profiter de
                <strong>l'enregistrement intégral</strong>, des <strong>notes d'épisode détaillées</strong> et soutenez
                la production de contenus de qualité.
              </p>
              <ul class="gate-perks">
                <li><i class="bi bi-check-lg" aria-hidden="true"></i>Écoute illimitée à vie</li>
                <li><i class="bi bi-check-lg" aria-hidden="true"></i>Streaming sur tous vos appareils</li>
                <li><i class="bi bi-check-lg" aria-hidden="true"></i>Soutien direct à l'auteur</li>
              </ul>
              <p class="gate-price">
                <span class="gate-amount">{{ priceNumber }}</span>
                <span class="gate-currency">XOF · paiement unique</span>
              </p>
              <button type="button" class="pub-btn pub-btn--gold" @click="openPurchaseModal">
                <i class="bi bi-unlock-fill" aria-hidden="true"></i>
                {{ authStore.isAuthenticated ? `Débloquer pour ${priceLabel}` : 'Se connecter pour acheter' }}
              </button>
              <p class="gate-note">
                <i class="bi bi-shield-check" aria-hidden="true"></i>
                Paiement sécurisé par Mobile Money ou carte · Accès dès la confirmation
              </p>
            </div>
          </div>

          <template v-else>
            <!-- Lecteur audio -->
            <div v-if="podcast.format === 'audio'" class="episode pub-rise">
              <div class="episode-glow" aria-hidden="true"></div>
              <div class="episode-cover" aria-hidden="true">
                <img v-if="showCover" :src="coverImage" alt="" @error="coverBroken = true" />
                <i v-else class="bi bi-mic-fill"></i>
              </div>
              <div class="episode-main">
                <div class="episode-head">
                  <p class="episode-kicker">
                    <i class="bi bi-headphones" aria-hidden="true"></i> Écouter l'épisode
                  </p>
                  <p class="episode-title">{{ podcast.title }}</p>
                  <p v-if="podcast.author" class="episode-by">Par {{ podcast.author.name }}</p>
                </div>
                <div class="eq" :class="{ 'is-playing': playing }" aria-hidden="true">
                  <span v-for="n in 28" :key="n" :style="eqBarStyle(n)"></span>
                </div>
                <audio
                  v-if="audioUrl"
                  :src="audioUrl"
                  controls
                  class="episode-audio"
                  @play="playing = true"
                  @pause="playing = false"
                  @ended="playing = false"
                >
                  Votre navigateur ne peut pas lire ce fichier audio.
                </audio>
                <p v-else class="pub-alert pub-alert--info media-missing" role="status">
                  <i class="bi bi-info-circle" aria-hidden="true"></i><span>{{ MEDIA_MISSING.audio }}</span>
                </p>
              </div>
            </div>

            <!-- Lecteur vidéo -->
            <div v-else-if="podcast.format === 'video'" class="pub-rise">
              <div v-if="video.kind === 'embed'" class="media-frame">
                <iframe
                  :src="video.src"
                  :title="podcast.title"
                  allowfullscreen
                  allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                ></iframe>
              </div>
              <div v-else-if="video.kind === 'file'" class="media-frame">
                <video :src="video.src" controls preload="metadata" :aria-label="podcast.title"></video>
              </div>
              <p v-else class="pub-alert pub-alert--info media-missing" role="status">
                <i class="bi bi-info-circle" aria-hidden="true"></i><span>{{ MEDIA_MISSING.video }}</span>
              </p>
            </div>

            <!-- Notes de l'épisode -->
            <div v-if="pData.content_body || podcast.content" v-reveal class="episode-notes">
              <h2 class="notes-title">Notes de l'épisode</h2>
              <div class="podcast-content pub-prose" v-html="safeContentHtml(pData.content_body || podcast.content)"></div>
            </div>
          </template>

          <!-- Mots-clés et retour -->
          <footer v-reveal class="detail-foot">
            <div v-if="podcast.tags?.length" class="detail-tags">
              <h2 class="detail-foot-title">Mots-clés</h2>
              <ul class="detail-tag-list">
                <li v-for="tag in podcast.tags" :key="tag" class="pub-badge">{{ tag }}</li>
              </ul>
            </div>
            <RouterLink to="/podcasts" class="pub-btn pub-btn--outline pub-btn--sm">
              <i class="bi bi-arrow-left" aria-hidden="true"></i> Tous les podcasts
            </RouterLink>
          </footer>
        </div>
      </section>
    </template>

    <PaymentModal
      :open="showPurchaseModal"
      :target="paymentTarget"
      @close="closePurchaseModal"
      @paid="onPaid"
      @continue="closePurchaseModal"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useContentStore } from '../../stores/content'
import { useAuthStore } from '../../stores/auth'
import type { Content } from '../../stores/content'
import PaymentModal, { type PaymentTarget } from '../../components/payment/PaymentModal.vue'
import PageHero from '../../components/layout/PageHero.vue'
import { vReveal } from '../../directives/reveal'
import { PLACEHOLDER_IMAGES, formatLabel } from '../../services/ui/media'
import { resolveMediaUrl } from '../../services/api/upload'
import { safeContentHtml, uploadedFileUrl, contentVideo, AUDIO_EXTENSIONS } from '../../services/ui/safeHtml'

const route = useRoute()
const router = useRouter()
const contentStore = useContentStore()
const authStore = useAuthStore()

const podcast = ref<Content | null>(null)
// Alias non typé utilisé dans le template pour accéder aux champs snake_case
// renvoyés par l'API DRF (media_url, content_body, requires_payment, is_premium)
const pData = computed<any>(() => podcast.value || {})
const loading = ref(true)
const error = ref('')
const showPurchaseModal = ref(false)
const paid = ref(false)
// Couverture absente ou qui ne se charge pas : pochette aux couleurs du site.
const coverBroken = ref(false)
// Lecteur audio en cours de lecture : anime l'égaliseur décoratif.
const playing = ref(false)

const isPremium = computed(() => !!(podcast.value?.is_premium ?? podcast.value?.isPremium))
const priceNumber = computed(() => Math.round(podcast.value?.price ?? 0).toLocaleString('fr-FR'))
const priceLabel = computed(() => `${priceNumber.value} XOF`)
const mediaUrl = computed(() => podcast.value?.media_url || podcast.value?.mediaUrl || '')
// Le média ne sert que s'il est sûr (fichier de la plateforme, YouTube ou Vimeo).
const audioUrl = computed(() => uploadedFileUrl(mediaUrl.value, AUDIO_EXTENSIONS))
const video = computed(() => contentVideo(mediaUrl.value))
const MEDIA_MISSING = {
  video: 'La vidéo n’est pas disponible pour le moment.',
  audio: 'Le fichier audio n’est pas disponible pour le moment.',
}
// L'image de couverture choisie par l'auteur. Le média d'un podcast est un son ou une
// vidéo : il ne sert de couverture que s'il s'agit d'une image (anciens contenus).
const coverImage = computed(() => {
  if (podcast.value?.cover_url) return resolveMediaUrl(podcast.value.cover_url)
  return /\.(png|jpe?g|webp|gif|svg)(\?.*)?$/i.test(mediaUrl.value) ? mediaUrl.value : PLACEHOLDER_IMAGES.podcast
})
// Date affichée : celle de la publication, pas de la création.
const publishedOn = computed(() => podcast.value?.published_at || podcast.value?.created_at || '')
const showCover = computed(() => coverImage.value !== PLACEHOLDER_IMAGES.podcast && !coverBroken.value)
// « Podcast », ou « Podcast · Vidéo » pour un épisode filmé.
const eyebrow = computed(() =>
  podcast.value?.format === 'video' ? `Podcast · ${formatLabel('video')}` : 'Podcast')

const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })
const initials = (name: string) =>
  name.split(/\s+/).filter(Boolean).slice(0, 2).map(word => word[0]).join('').toUpperCase()
// Hauteurs et décalages variés pour les barres de l'égaliseur.
const eqBarStyle = (n: number) => ({ height: `${30 + ((n * 37) % 70)}%`, animationDelay: `${(n * 137) % 900}ms` })

const paymentTarget = computed<PaymentTarget | null>(() =>
  podcast.value
    ? {
        kind: 'podcast',
        id: podcast.value.id,
        title: podcast.value.title,
        price: podcast.value.price ?? 0,
        author: podcast.value.author?.name,
      }
    : null)

const openPurchaseModal = () => {
  if (!authStore.isAuthenticated) {
    router.push({ name: 'login', query: { redirect: route.fullPath } })
    return
  }
  showPurchaseModal.value = true
}

// Le serveur débloque le podcast dès que FeexPay confirme le paiement.
const onPaid = () => {
  paid.value = true
}

const closePurchaseModal = async () => {
  showPurchaseModal.value = false
  if (paid.value) {
    paid.value = false
    await loadPodcast()
  }
}

const loadPodcast = async () => {
  loading.value = true
  error.value = ''
  try {
    const podcastId = parseInt(route.params.id as string)
    podcast.value = await contentStore.getContent(podcastId)
  } catch {
    error.value = "Ce podcast est introuvable ou n'est plus disponible."
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  loadPodcast()
})
</script>

<style scoped lang="scss">
@use '../../styles/brand' as *;

/* ═════ En-tête ═════ */
.detail-hero :deep(.pub-title) {
  max-width: 900px;
  font-size: clamp(30px, 4.2vw, 50px);
  overflow-wrap: break-word;
}
.detail-hero :deep(.pub-lead) {
  max-width: 720px;
}
// Contenu introuvable : bandeau plein écran, comme la page 404.
.detail-missing {
  display: flex;
  align-items: center;
  min-height: calc(100vh - 64px);
  padding: 72px 0 96px;
  :deep(.pub-wrap) {
    width: 100%;
  }
}
.crumb-sep {
  font-size: 11px;
  color: rgba($cream, 0.4);
}
.crumb-current {
  max-width: min(100%, 420px);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: rgba($cream, 0.6);
}
.meta-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 40px;
  padding: 6px 16px;
  border: 1px solid rgba($cream, 0.16);
  border-radius: 999px;
  background: rgba($cream, 0.05);
  color: rgba($cream, 0.88);
  font-size: 14px;
  font-weight: 500;
  > i {
    color: $teal-light;
  }
}
.meta-chip:has(.meta-avatar) {
  padding-left: 6px;
}
.meta-avatar {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: $gold;
  color: $ink;
  font-family: $display;
  font-size: 12px;
  font-weight: 700;
}
.meta-avatar--photo {
  object-fit: cover;
}
.meta-chip--gold {
  border-color: rgba($gold, 0.4);
  background: rgba($gold, 0.12);
  color: $gold;
  font-weight: 600;
  > i {
    color: $gold;
  }
}

/* ═════ Chargement ═════ */
@keyframes sk-pulse {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.45;
  }
}
.sk {
  height: 18px;
  margin-bottom: 16px;
  border-radius: 999px;
  background: rgba($ink, 0.08);
  animation: sk-pulse 1.4s ease-in-out infinite;
}
.sk--dark {
  background: rgba($cream, 0.12);
}
.sk--crumbs {
  width: 220px;
  height: 14px;
  margin-bottom: 28px;
}
.sk--title {
  width: min(100%, 760px);
  height: 44px;
  border-radius: 14px;
}
.sk--short {
  width: min(70%, 460px);
}
.sk--meta {
  width: min(100%, 380px);
  height: 40px;
  margin: 32px 0 0;
}
.sk--card {
  height: 260px;
  border-radius: 28px;
}

/* ═════ Épisode (lecteur ou accès premium) ═════ */
.detail-body {
  padding-top: 64px;
}
.episode {
  position: relative;
  overflow: hidden;
  display: grid;
  grid-template-columns: 200px minmax(0, 1fr);
  align-items: start;
  gap: 32px;
  padding: 32px;
  border-radius: 32px;
  background: $night;
  color: $cream;
  box-shadow: 0 40px 80px -40px rgba($night, 0.6);
  > * {
    position: relative;
  }
}
.episode-glow {
  position: absolute;
  top: -200px;
  right: -160px;
  width: 480px;
  height: 480px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba($teal, 0.5), rgba($teal, 0) 65%);
  pointer-events: none;
}
.episode-cover {
  display: grid;
  place-items: center;
  aspect-ratio: 1;
  overflow: hidden;
  border-radius: 22px;
  background: radial-gradient(circle at 30% 25%, rgba($gold, 0.3), rgba($gold, 0) 55%), $teal;
  box-shadow: 0 24px 48px -24px rgba($deep, 0.9);
  img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
  i {
    font-size: 64px;
    color: $gold;
  }
}
.episode-main {
  min-width: 0;
  align-self: center;
}
.episode-kicker {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: $teal-light;
}
.episode-title {
  margin: 8px 0 0;
  font-family: $display;
  font-size: 26px;
  font-weight: 700;
  line-height: 1.15;
  letter-spacing: -0.01em;
  color: $cream;
  overflow-wrap: break-word;
}
.episode-by {
  margin: 6px 0 0;
  font-size: 15px;
  color: rgba($cream, 0.7);
}
.episode-audio {
  display: block;
  width: 100%;
  margin-top: 20px;
}

/* Égaliseur décoratif (s'anime pendant la lecture) */
@keyframes eq {
  0%,
  100% {
    transform: scaleY(0.35);
  }
  50% {
    transform: scaleY(1);
  }
}
.eq {
  display: flex;
  align-items: flex-end;
  gap: 4px;
  height: 44px;
  margin-top: 22px;
  span {
    flex: 1;
    border-radius: 3px;
    background: rgba($cream, 0.22);
    transform-origin: bottom;
    &:nth-child(4n + 1) {
      background: $gold;
    }
  }
  &.is-playing span {
    animation: eq 1.1s ease-in-out infinite;
  }
}

/* Accès premium (dans la carte de l'épisode) */
.gate-title {
  margin: 16px 0 0;
  font-family: $display;
  font-size: clamp(24px, 3vw, 30px);
  font-weight: 800;
  line-height: 1.12;
  letter-spacing: -0.02em;
  color: $cream;
}
.gate-text {
  margin: 12px 0 0;
  font-size: 16px;
  line-height: 1.65;
  color: rgba($cream, 0.78);
  strong {
    color: $cream;
  }
}
.gate-perks {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 22px 0 0;
  padding: 0;
  list-style: none;
  li {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 7px 14px;
    border: 1px solid rgba($cream, 0.14);
    border-radius: 999px;
    font-size: 14px;
    color: rgba($cream, 0.9);
  }
  i {
    color: $teal-light;
  }
}
.gate-price {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 12px;
  margin: 28px 0 20px;
}
.gate-amount {
  font-family: $display;
  font-size: clamp(44px, 6vw, 56px);
  font-weight: 800;
  line-height: 1;
  letter-spacing: -0.03em;
  color: $gold;
}
.gate-currency {
  font-size: 15px;
  color: rgba($cream, 0.7);
}
.gate-note {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 18px 0 0;
  font-size: 14px;
  color: rgba($cream, 0.62);
  i {
    color: $teal-light;
  }
}

/* Vidéo */
.media-frame {
  overflow: hidden;
  aspect-ratio: 16 / 9;
  border-radius: 24px;
  background: $night;
  box-shadow: 0 30px 60px -36px rgba($night, 0.55);
  iframe,
  video {
    display: block;
    width: 100%;
    height: 100%;
    border: 0;
  }
}
.media-missing {
  margin: 0;
}

/* ═════ Notes de l'épisode (texte saisi dans l'éditeur) ═════ */
.episode-notes {
  margin-top: 56px;
}
.notes-title {
  margin: 0 0 20px;
  font-family: $display;
  font-size: 28px;
  font-weight: 800;
  letter-spacing: -0.02em;
  color: $ink;
}
/* ═════ Pied de page de l'épisode ═════ */
.detail-foot {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  margin-top: 56px;
  padding-top: 32px;
  border-top: 1px solid $line;
}
.detail-foot-title {
  margin: 0 0 12px;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: $muted;
}
.detail-tag-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
}

// Petits écrans : pochette réduite à côté du titre, le reste en dessous.
@media (max-width: 767.98px) {
  .episode {
    grid-template-columns: 88px minmax(0, 1fr);
    gap: 20px 16px;
  }
  .episode-main {
    display: contents;
    > * {
      position: relative;
      grid-column: 1 / -1;
    }
    > .episode-head {
      grid-column: 2;
      grid-row: 1;
      align-self: center;
    }
  }
  .episode-cover {
    grid-column: 1;
    grid-row: 1;
    border-radius: 18px;
    i {
      font-size: 36px;
    }
  }
  .episode-head {
    .gate-title {
      margin-top: 10px;
    }
  }
  .episode-kicker {
    font-size: 12px;
    letter-spacing: 0.1em;
  }
  .eq,
  .gate-text,
  .gate-perks,
  .gate-price {
    margin-top: 0;
  }
  .gate-price {
    margin-bottom: 0;
  }
  .episode-audio,
  .gate-note {
    margin-top: 0;
  }
}
@media (max-width: 575.98px) {
  .detail-body {
    padding-top: 40px;
  }
  .episode {
    padding: 24px 20px;
    border-radius: 24px;
  }
  .episode-title {
    font-size: 20px;
  }
  .media-frame {
    border-radius: 18px;
  }

}

@media (prefers-reduced-motion: reduce) {
  .sk,
  .eq.is-playing span {
    animation: none !important;
  }
}
</style>
