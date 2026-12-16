<template>
  <div class="pub-page">
    <!-- ═════ Chargement ═════ -->
    <div v-if="loading" role="status">
      <span class="visually-hidden">Chargement de l'article…</span>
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
          <div v-for="n in 7" :key="n" class="sk sk--line"></div>
        </div>
      </section>
    </div>

    <!-- ═════ Article introuvable ═════ -->
    <PageHero v-else-if="error" class="detail-missing" center eyebrow="Articles" title="Article introuvable" :lead="error">
      <template #crumbs>
        <RouterLink to="/">Accueil</RouterLink>
        <i class="bi bi-chevron-right crumb-sep" aria-hidden="true"></i>
        <RouterLink to="/articles">Articles</RouterLink>
      </template>
      <RouterLink to="/articles" class="pub-btn pub-btn--gold">
        Voir tous les articles <i class="bi bi-arrow-right" aria-hidden="true"></i>
      </RouterLink>
      <RouterLink to="/" class="pub-btn pub-btn--ghost">Retour à l'accueil</RouterLink>
    </PageHero>

    <!-- ═════ Article ═════ -->
    <template v-else-if="article">
      <PageHero class="detail-hero" narrow :eyebrow="eyebrow" :title="article.title" :lead="article.description || ''">
        <template #crumbs>
          <RouterLink to="/">Accueil</RouterLink>
          <i class="bi bi-chevron-right crumb-sep" aria-hidden="true"></i>
          <RouterLink to="/articles">Articles</RouterLink>
          <i class="bi bi-chevron-right crumb-sep" aria-hidden="true"></i>
          <span class="crumb-current" aria-current="page">{{ article.title }}</span>
        </template>

        <span v-if="article.author" class="meta-chip">
          <img v-if="article.author.avatar_url" class="meta-avatar meta-avatar--photo"
               :src="resolveMediaUrl(article.author.avatar_url)" alt="" />
          <span v-else class="meta-avatar" aria-hidden="true">{{ initials(article.author.name) }}</span>
          <span><span class="visually-hidden">Auteur : </span>{{ article.author.name }}</span>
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
          <!-- Image de couverture -->
          <figure v-if="coverImage && !coverBroken" class="detail-cover pub-rise">
            <img :src="coverImage" alt="" @error="coverBroken = true" />
          </figure>

          <!-- Accès premium -->
          <div v-if="aData.requires_payment" class="gate pub-rise">
            <div class="gate-glow" aria-hidden="true"></div>
            <div class="gate-inner">
              <span class="gate-icon" aria-hidden="true"><i class="bi bi-stars"></i></span>
              <h2 class="gate-title">Cet article est réservé aux lecteurs premium</h2>
              <p class="gate-text">
                <template v-if="article.description">Vous avez lu le résumé ci-dessus. </template>
                Pour lire l'<strong>article complet</strong>, soutenez l'auteur par un paiement unique.
              </p>
              <ul class="gate-perks">
                <li><i class="bi bi-check-lg" aria-hidden="true"></i>Accès à vie à cet article</li>
                <li><i class="bi bi-check-lg" aria-hidden="true"></i>Lecture sur tous vos appareils</li>
                <li><i class="bi bi-check-lg" aria-hidden="true"></i>Soutien direct à nos auteurs</li>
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
            <!-- Texte -->
            <div
              v-if="article.format === 'text' || !article.format"
              class="article-content pub-prose pub-rise"
              v-html="safeContentHtml(aData.content_body || article.content)"
            ></div>

            <!-- PDF : seulement un fichier PDF téléversé sur la plateforme -->
            <div v-else-if="article.format === 'pdf'" class="pub-rise">
              <template v-if="pdfUrl">
                <div class="media-frame media-frame--pdf">
                  <iframe :src="pdfUrl" :title="article.title" allowfullscreen></iframe>
                </div>
                <a :href="pdfUrl" target="_blank" rel="noopener noreferrer" class="media-open">
                  Ouvrir le PDF dans un nouvel onglet <i class="bi bi-box-arrow-up-right" aria-hidden="true"></i>
                </a>
              </template>
              <p v-else class="pub-alert pub-alert--info media-missing" role="status">
                <i class="bi bi-info-circle" aria-hidden="true"></i><span>{{ MEDIA_MISSING.pdf }}</span>
              </p>
            </div>

            <!-- Vidéo : YouTube, Vimeo ou fichier téléversé -->
            <div v-else-if="article.format === 'video'" class="pub-rise">
              <div v-if="video.kind === 'embed'" class="media-frame media-frame--video">
                <iframe
                  :src="video.src"
                  :title="article.title"
                  allowfullscreen
                  allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                ></iframe>
              </div>
              <div v-else-if="video.kind === 'file'" class="media-frame media-frame--video">
                <video :src="video.src" controls preload="metadata" :aria-label="article.title"></video>
              </div>
              <p v-else class="pub-alert pub-alert--info media-missing" role="status">
                <i class="bi bi-info-circle" aria-hidden="true"></i><span>{{ MEDIA_MISSING.video }}</span>
              </p>
            </div>

            <!-- Audio -->
            <div v-else-if="article.format === 'audio'" class="listen pub-rise">
              <div class="listen-head">
                <span class="listen-icon" aria-hidden="true"><i class="bi bi-headphones"></i></span>
                <div class="listen-text">
                  <p class="listen-kicker">Version audio</p>
                  <p class="listen-title">{{ article.title }}</p>
                </div>
              </div>
              <div class="eq" :class="{ 'is-playing': playing }" aria-hidden="true">
                <span v-for="n in 28" :key="n" :style="eqBarStyle(n)"></span>
              </div>
              <audio
                v-if="audioUrl"
                :src="audioUrl"
                controls
                class="listen-audio"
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
          </template>

          <!-- Mots-clés et retour -->
          <footer v-reveal class="detail-foot">
            <div v-if="article.tags?.length" class="detail-tags">
              <h2 class="detail-foot-title">Mots-clés</h2>
              <ul class="detail-tag-list">
                <li v-for="tag in article.tags" :key="tag" class="pub-badge">{{ tag }}</li>
              </ul>
            </div>
            <RouterLink to="/articles" class="pub-btn pub-btn--outline pub-btn--sm">
              <i class="bi bi-arrow-left" aria-hidden="true"></i> Tous les articles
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
import { formatLabel } from '../../services/ui/media'
import { resolveMediaUrl } from '../../services/api/upload'
import {
  safeContentHtml, uploadedFileUrl, contentVideo, PDF_EXTENSIONS, AUDIO_EXTENSIONS,
} from '../../services/ui/safeHtml'

const route = useRoute()
const router = useRouter()
const contentStore = useContentStore()
const authStore = useAuthStore()

const article = ref<Content | null>(null)
// Alias non typé pour les champs snake_case renvoyés par l'API DRF
const aData = computed<any>(() => article.value || {})
const loading = ref(true)
const error = ref('')
const showPurchaseModal = ref(false)
const paid = ref(false)
// Couverture qui ne se charge pas : on la masque plutôt que d'afficher une image grise.
const coverBroken = ref(false)
// Lecteur audio en cours de lecture : anime l'égaliseur décoratif.
const playing = ref(false)

const isPremium = computed(() => !!(article.value?.is_premium ?? article.value?.isPremium))
const priceNumber = computed(() => Math.round(article.value?.price ?? 0).toLocaleString('fr-FR'))
const priceLabel = computed(() => `${priceNumber.value} XOF`)
const mediaUrl = computed(() => article.value?.media_url || article.value?.mediaUrl || '')
// Le média ne sert que s'il est sûr (fichier de la plateforme, YouTube ou Vimeo).
const pdfUrl = computed(() => uploadedFileUrl(mediaUrl.value, PDF_EXTENSIONS))
const audioUrl = computed(() => uploadedFileUrl(mediaUrl.value, AUDIO_EXTENSIONS))
const video = computed(() => contentVideo(mediaUrl.value))
const MEDIA_MISSING = {
  pdf: 'Le document PDF n’est pas disponible pour le moment.',
  video: 'La vidéo n’est pas disponible pour le moment.',
  audio: 'Le fichier audio n’est pas disponible pour le moment.',
}
// L'image de couverture choisie par l'auteur ; pour un ancien article texte sans
// couverture, son média (qui servait alors d'image).
const coverImage = computed(() => {
  const a = article.value
  if (!a) return ''
  if (a.cover_url) return resolveMediaUrl(a.cover_url)
  return a.format === 'text' || !a.format ? mediaUrl.value : ''
})
// Date affichée : celle de la publication, pas de la création.
const publishedOn = computed(() => article.value?.published_at || article.value?.created_at || '')
// « Article », ou « Article · Vidéo » pour un article audio, vidéo ou PDF.
const eyebrow = computed(() => {
  const format = article.value?.format
  return format && format !== 'text' ? `Article · ${formatLabel(format)}` : 'Article'
})

const formatDate = (iso: string) => new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })
const initials = (name: string) =>
  name.split(/\s+/).filter(Boolean).slice(0, 2).map(word => word[0]).join('').toUpperCase()
// Hauteurs et décalages variés pour les barres de l'égaliseur.
const eqBarStyle = (n: number) => ({ height: `${30 + ((n * 37) % 70)}%`, animationDelay: `${(n * 137) % 900}ms` })

const paymentTarget = computed<PaymentTarget | null>(() =>
  article.value
    ? {
        kind: 'article',
        id: article.value.id,
        title: article.value.title,
        price: article.value.price ?? 0,
        author: article.value.author?.name,
      }
    : null)

const openPurchaseModal = () => {
  if (!authStore.isAuthenticated) {
    router.push({ name: 'login', query: { redirect: route.fullPath } })
    return
  }
  showPurchaseModal.value = true
}

// Le serveur débloque l'article dès que FeexPay confirme le paiement.
const onPaid = () => {
  paid.value = true
}

const closePurchaseModal = async () => {
  showPurchaseModal.value = false
  if (paid.value) {
    paid.value = false
    await loadArticle()
  }
}

const loadArticle = async () => {
  loading.value = true
  error.value = ''
  try {
    const articleId = parseInt(route.params.id as string)
    article.value = await contentStore.getContent(articleId)
  } catch {
    error.value = "Cet article est introuvable ou n'est plus disponible."
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  loadArticle()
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
.sk--line:nth-child(3n) {
  width: 82%;
}
.sk--line:nth-child(7n) {
  width: 55%;
}

/* ═════ Corps de l'article ═════ */
.detail-body {
  padding-top: 64px;
}
.detail-cover {
  margin: 0 0 48px;
  overflow: hidden;
  border-radius: 24px;
  background: $teal-soft;
  box-shadow: 0 30px 60px -36px rgba($night, 0.5);
  img {
    display: block;
    width: 100%;
    max-height: 480px;
    object-fit: cover;
  }
}

// Texte saisi dans l'éditeur (v-html) : mise en forme par la classe globale
// .pub-prose (tableaux et code défilent dans leur cadre).
.article-content {
  font-size: 18px;
  animation-delay: 0.1s;
}

/* Médias : PDF, vidéo */
.media-frame {
  position: relative;
  overflow: hidden;
  border-radius: 24px;
  background: $night;
  box-shadow: 0 30px 60px -36px rgba($night, 0.55);
  iframe {
    display: block;
    width: 100%;
    height: 100%;
    border: 0;
  }
}
.media-frame--video {
  aspect-ratio: 16 / 9;
  video {
    display: block;
    width: 100%;
    height: 100%;
    background: $night;
  }
}
.media-missing {
  margin: 0;
}
.media-frame--pdf {
  height: min(80vh, 860px);
  border: 1px solid $line;
  background: #fff;
}
.media-open {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-top: 16px;
  font-weight: 600;
  color: $teal;
  text-decoration: underline;
  text-underline-offset: 3px;
  &:hover {
    color: $brick;
  }
}

/* Lecteur audio */
.listen {
  position: relative;
  overflow: hidden;
  padding: 32px;
  border-radius: 28px;
  background: $night;
  color: $cream;
  box-shadow: 0 40px 80px -40px rgba($night, 0.6);
  &::before {
    content: '';
    position: absolute;
    top: -180px;
    right: -140px;
    width: 420px;
    height: 420px;
    border-radius: 50%;
    background: radial-gradient(circle, rgba($teal, 0.45), rgba($teal, 0) 65%);
    pointer-events: none;
  }
  > * {
    position: relative;
  }
}
.listen-head {
  display: flex;
  align-items: center;
  gap: 16px;
}
.listen-icon {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 56px;
  height: 56px;
  border-radius: 16px;
  background: $gold;
  color: $ink;
  font-size: 24px;
}
.listen-text {
  min-width: 0;
}
.listen-kicker {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: $teal-light;
}
.listen-title {
  margin: 4px 0 0;
  font-family: $display;
  font-size: 22px;
  font-weight: 700;
  line-height: 1.2;
  color: $cream;
}
.listen-audio {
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
  margin-top: 24px;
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

/* ═════ Accès premium ═════ */
.gate {
  position: relative;
  overflow: hidden;
  padding: 56px 40px;
  border-radius: 32px;
  background: $night;
  color: $cream;
  text-align: center;
  box-shadow: 0 40px 80px -40px rgba($night, 0.6);
}
.gate-glow {
  position: absolute;
  top: -220px;
  left: 50%;
  width: 560px;
  height: 560px;
  margin-left: -280px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba($gold, 0.2), rgba($gold, 0) 65%);
  pointer-events: none;
}
.gate-inner {
  position: relative;
  max-width: 560px;
  margin: 0 auto;
}
.gate-icon {
  display: inline-grid;
  place-items: center;
  width: 72px;
  height: 72px;
  border-radius: 22px;
  background: $gold;
  color: $ink;
  font-size: 32px;
  box-shadow: 0 18px 36px -16px rgba($gold, 0.7);
}
.gate-title {
  margin: 24px 0 0;
  font-family: $display;
  font-size: clamp(24px, 3vw, 32px);
  font-weight: 800;
  line-height: 1.12;
  letter-spacing: -0.02em;
  color: $cream;
}
.gate-text {
  margin: 14px 0 0;
  font-size: 17px;
  line-height: 1.65;
  color: rgba($cream, 0.78);
  strong {
    color: $cream;
  }
}
.gate-perks {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
  margin: 28px 0 0;
  padding: 0;
  list-style: none;
  li {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 8px 14px;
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
  justify-content: center;
  gap: 4px 12px;
  margin: 36px 0 24px;
}
.gate-amount {
  font-family: $display;
  font-size: clamp(48px, 7vw, 64px);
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
  align-items: center;
  justify-content: center;
  gap: 8px;
  margin: 20px 0 0;
  font-size: 14px;
  color: rgba($cream, 0.62);
  i {
    color: $teal-light;
  }
}

/* ═════ Pied de l'article ═════ */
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

@media (max-width: 575.98px) {
  .detail-body {
    padding-top: 40px;
  }
  .detail-cover {
    margin-bottom: 32px;
    border-radius: 18px;
  }
  .article-content {
    font-size: 17px;
  }
  .gate {
    padding: 40px 22px;
    border-radius: 24px;
  }
  .listen {
    padding: 24px 20px;
    border-radius: 24px;
  }
  .media-frame {
    border-radius: 18px;
  }
  .media-frame--pdf {
    height: 70vh;
  }

}

@media (prefers-reduced-motion: reduce) {
  .sk,
  .eq.is-playing span {
    animation: none !important;
  }
}
</style>
