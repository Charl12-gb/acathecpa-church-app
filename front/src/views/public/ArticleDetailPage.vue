<template>
    <div class="container py-5">
      <div v-if="loading" class="text-center py-5">
        <div class="spinner-border text-primary" role="status">
          <span class="visually-hidden">Chargement…</span>
        </div>
      </div>

      <div v-else-if="error" class="alert alert-danger" role="alert">
        {{ error }}
        <RouterLink to="/articles" class="alert-link ms-2">Retour aux articles</RouterLink>
      </div>

      <template v-else-if="article">
        <!-- Article Header -->
        <div class="row mb-4">
          <div class="col-lg-8 mx-auto">
            <nav aria-label="breadcrumb" class="mb-4">
              <ol class="breadcrumb">
                <li class="breadcrumb-item">
                  <RouterLink to="/articles">Articles</RouterLink>
                </li>
                <li class="breadcrumb-item active" aria-current="page">
                  {{ article.title }}
                </li>
              </ol>
            </nav>

            <h1 class="mb-3">{{ article.title }}</h1>

            <div class="d-flex flex-wrap align-items-center gap-3 mb-4">
              <span v-if="article.format" class="badge bg-primary">{{ formatLabel(article.format) }}</span>
              <span v-if="isPremium" class="badge bg-warning text-dark">
                <i class="bi bi-star-fill me-1"></i> Premium · {{ priceLabel }}
              </span>
              <div class="d-flex align-items-center">
                <i class="bi bi-calendar me-2"></i>
                <span>{{ new Date(article.created_at).toLocaleDateString('fr-FR') }}</span>
              </div>
              <div class="d-flex align-items-center" v-if="article.author">
                <i class="bi bi-person-circle me-2"></i>
                <span>{{ article.author.name }}</span>
              </div>
            </div>

            <!-- Image de couverture : seulement pour un article texte -->
            <div v-if="coverImage" class="mb-4">
              <img
                :src="coverImage"
                :alt="article.title"
                class="article-cover rounded"
                @error="fallbackImage('article')($event)"
              >
            </div>

            <p v-if="article.description" class="article-lead">{{ article.description }}</p>
          </div>
        </div>

        <!-- Article Content -->
        <div class="row">
          <div class="col-lg-8 mx-auto">
            <div class="card border-0 shadow-sm mb-4">
              <div class="card-body">
                <!-- Premium gate -->
                <div v-if="aData.requires_payment" class="premium-gate text-center py-5">
                  <div class="premium-icon mb-3">
                    <i class="bi bi-stars"></i>
                  </div>
                  <h3 class="mb-2 fw-bold">Cet article est réservé aux lecteurs premium</h3>
                  <p class="text-muted mb-2">
                    <template v-if="article.description">Vous avez lu le résumé ci-dessus. </template>
                    Pour lire l'<strong>article complet</strong>, soutenez l'auteur par un paiement unique.
                  </p>
                  <ul class="list-unstyled text-start d-inline-block mt-3 mb-4">
                    <li><i class="bi bi-check2-circle text-success me-2"></i>Accès à vie à cet article</li>
                    <li><i class="bi bi-check2-circle text-success me-2"></i>Lecture sur tous vos appareils</li>
                    <li><i class="bi bi-check2-circle text-success me-2"></i>Soutien direct à nos auteurs</li>
                  </ul>
                  <div class="price-tag mb-3">
                    <span class="display-5 fw-bold text-primary">{{ priceNumber }}</span>
                    <span class="text-muted ms-2">XOF · paiement unique</span>
                  </div>
                  <button class="btn btn-warning btn-lg px-4 mt-2" @click="openPurchaseModal">
                    <i class="bi bi-unlock-fill me-2"></i>
                    {{ authStore.isAuthenticated ? `Débloquer pour ${priceLabel}` : 'Se connecter pour acheter' }}
                  </button>
                  <p class="small text-muted mt-3 mb-0">
                    <i class="bi bi-shield-check me-1"></i>
                    Paiement sécurisé par Mobile Money ou carte · Accès dès la confirmation
                  </p>
                </div>

                <template v-else>
                <!-- Text Content -->
                <div v-if="article.format === 'text' || !article.format" v-html="aData.content_body || article.content" class="article-content"></div>

                <!-- PDF Viewer -->
                <div v-else-if="article.format === 'pdf'" class="ratio ratio-16x9">
                  <iframe :src="mediaUrl" :title="article.title" allowfullscreen></iframe>
                </div>

                <!-- Video Player -->
                <div v-else-if="article.format === 'video'" class="ratio ratio-16x9">
                  <iframe
                    :src="mediaUrl"
                    :title="article.title"
                    allowfullscreen
                    allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                  ></iframe>
                </div>

                <!-- Audio Player -->
                <div v-else-if="article.format === 'audio'" class="audio-player">
                  <audio controls class="w-100">
                    <source :src="mediaUrl" type="audio/mpeg">
                    Votre navigateur ne peut pas lire ce fichier audio.
                  </audio>
                </div>
                </template>
              </div>
            </div>

            <!-- Tags -->
            <div v-if="article.tags?.length" class="mb-4">
              <h5 class="mb-3">Tags</h5>
              <div class="d-flex flex-wrap gap-2">
                <span v-for="tag in article.tags" :key="tag" class="badge bg-light text-dark">
                  {{ tag }}
                </span>
              </div>
            </div>
          </div>
        </div>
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
  import { fallbackImage, formatLabel } from '../../services/ui/media'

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

  const isPremium = computed(() => !!(article.value?.is_premium ?? article.value?.isPremium))
  const priceNumber = computed(() => Math.round(article.value?.price ?? 0).toLocaleString('fr-FR'))
  const priceLabel = computed(() => `${priceNumber.value} XOF`)
  const mediaUrl = computed(() => article.value?.media_url || article.value?.mediaUrl || '')
  // Pour un article texte, le média est son image de couverture.
  const coverImage = computed(() =>
    article.value && (article.value.format === 'text' || !article.value.format) ? mediaUrl.value : '')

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

  <style scoped>
/* Tables written in the content editor */
.article-content :deep(table) { width: 100%; border-collapse: collapse; margin: 1rem 0; display: block; overflow-x: auto; }
.article-content :deep(th), .article-content :deep(td) { border: 1px solid #cbd5e1; padding: 8px 10px; vertical-align: top; }
.article-content :deep(th) { background: #f4f7fb; font-weight: 700; text-align: left; }
.article-content :deep(td p), .article-content :deep(th p) { margin: 0; }

  .article-content {
    font-size: 1.1rem;
    line-height: 1.8;
  }
  
  .article-content :deep(img) {
    max-width: 100%;
    height: auto;
    margin: 1rem 0;
  }
  
  .article-content :deep(h2),
  .article-content :deep(h3) {
    margin: 2rem 0 1rem;
  }
  
  .article-content :deep(blockquote) {
    border-left: 4px solid var(--bs-primary);
    padding-left: 1rem;
    margin: 1.5rem 0;
    font-style: italic;
  }
  
  .badge {
    padding: 0.5rem 1rem;
  }
  
  .audio-player {
    background: #f8f9fa;
    padding: 1rem;
    border-radius: 0.5rem;
  }

  .premium-gate {
    background: linear-gradient(160deg, #fff8eb 0%, #fff 100%);
    border-radius: 0.75rem;
  }
  .premium-icon {
    width: 80px;
    height: 80px;
    margin: 0 auto;
    display: grid;
    place-items: center;
    background: linear-gradient(135deg, #FFD86B 0%, #F4A300 100%);
    border-radius: 50%;
    box-shadow: 0 8px 24px rgba(244, 163, 0, 0.35);
  }
  .premium-icon i { font-size: 2.5rem; color: #fff; }
  .price-tag { line-height: 1; }
  .article-lead {
    font-size: 1.15rem;
    line-height: 1.7;
    color: #4b5563;
  }
  .article-cover {
    width: 100%;
    max-height: 420px;
    object-fit: cover;
  }
  </style>
