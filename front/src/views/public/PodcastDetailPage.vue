<template>
    <div class="container py-5">
        <div v-if="loading" class="text-center py-5">
            <div class="spinner-border text-primary" role="status">
                <span class="visually-hidden">Chargement…</span>
            </div>
        </div>

        <div v-else-if="error" class="alert alert-danger" role="alert">
            {{ error }}
            <RouterLink to="/podcasts" class="alert-link ms-2">Retour aux podcasts</RouterLink>
        </div>

        <template v-else-if="podcast">
            <!-- Podcast Header -->
            <div class="row mb-4">
                <div class="col-lg-8 mx-auto">
                    <nav aria-label="breadcrumb" class="mb-4">
                        <ol class="breadcrumb">
                            <li class="breadcrumb-item">
                                <RouterLink to="/podcasts">Podcasts</RouterLink>
                            </li>
                            <li class="breadcrumb-item active" aria-current="page">
                                {{ podcast.title }}
                            </li>
                        </ol>
                    </nav>

                    <div class="card border-0 shadow-sm">
                        <div class="card-body">
                            <div class="row">
                                <div class="col-md-4 mb-4 mb-md-0">
                                    <img :src="coverImage" class="img-fluid rounded podcast-cover" :alt="podcast.title"
                                        @error="fallbackImage('podcast')($event)">
                                </div>
                                <div class="col-md-8">
                                    <h1 class="mb-3">{{ podcast.title }}</h1>

                                    <div class="d-flex flex-wrap gap-3 mb-3">
                                        <span v-if="podcast.format" class="badge"
                                            :class="podcast.format === 'audio' ? 'bg-success' : 'bg-danger'">
                                            {{ formatLabel(podcast.format) }}
                                        </span>
                                        <span v-if="isPremium" class="badge bg-warning text-dark">
                                            <i class="bi bi-star-fill me-1"></i> Premium · {{ priceLabel }}
                                        </span>
                                        <div class="d-flex align-items-center">
                                            <i class="bi bi-calendar me-2"></i>
                                            <span>{{ new Date(podcast.created_at).toLocaleDateString('fr-FR') }}</span>
                                        </div>
                                    </div>

                                    <div class="d-flex align-items-center mb-4" v-if="podcast.author">
                                        <div class="rounded-circle bg-light p-2 me-2">
                                            <i class="bi bi-person-circle text-primary"></i>
                                        </div>
                                        <span>{{ podcast.author.name }}</span>
                                    </div>

                                    <p class="lead mb-4">{{ podcast.description }}</p>

                                    <div class="d-flex flex-wrap gap-2 mb-4">
                                        <span v-for="tag in podcast.tags" :key="tag" class="badge bg-light text-dark">
                                            {{ tag }}
                                        </span>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Podcast Content -->
            <div class="row">
                <div class="col-lg-8 mx-auto">
                    <div class="card border-0 shadow-sm mb-4">
                        <div class="card-body">
                            <!-- Premium gate -->
                            <div v-if="pData.requires_payment" class="premium-gate text-center py-5">
                                <div class="premium-icon mb-3">
                                    <i class="bi bi-headphones"></i>
                                </div>
                                <h3 class="mb-2 fw-bold">Écoutez l'épisode complet</h3>
                                <p class="text-muted mb-2">
                                    Cet épisode est réservé à nos auditeurs premium. Débloquez-le pour
                                    profiter de <strong>l'enregistrement intégral</strong>, des
                                    <strong>notes d'épisode détaillées</strong> et soutenez la production
                                    de contenus de qualité.
                                </p>
                                <ul class="list-unstyled text-start d-inline-block mt-3 mb-4">
                                    <li><i class="bi bi-check2-circle text-success me-2"></i>Écoute illimitée à vie</li>
                                    <li><i class="bi bi-check2-circle text-success me-2"></i>Streaming sur tous vos appareils</li>
                                    <li><i class="bi bi-check2-circle text-success me-2"></i>Soutien direct à l'auteur</li>
                                </ul>
                                <div class="price-tag mb-3">
                                    <span class="display-5 fw-bold text-primary">{{ priceNumber }}</span>
                                    <span class="text-muted ms-2">XOF · paiement unique</span>
                                </div>
                                <button
                                    class="btn btn-warning btn-lg px-4 mt-2"
                                    @click="openPurchaseModal"
                                >
                                    <i class="bi bi-unlock-fill me-2"></i>
                                    {{ authStore.isAuthenticated ? `Débloquer pour ${priceLabel}` : 'Se connecter pour acheter' }}
                                </button>
                                <p class="small text-muted mt-3 mb-0">
                                    <i class="bi bi-shield-check me-1"></i>
                                    Paiement sécurisé par Mobile Money ou carte · Accès dès la confirmation
                                </p>
                            </div>

                            <template v-else>
                            <!-- Audio Player -->
                            <div v-if="podcast.format === 'audio'" class="audio-player mb-4">
                                <audio controls class="w-100">
                                    <source :src="mediaUrl" type="audio/mpeg">
                                    Votre navigateur ne peut pas lire ce fichier audio.
                                </audio>
                            </div>

                            <!-- Video Player -->
                            <div v-else-if="podcast.format === 'video'" class="ratio ratio-16x9 mb-4">
                                <iframe :src="mediaUrl" :title="podcast.title" allowfullscreen
                                    allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"></iframe>
                            </div>

                            <!-- Text Content -->
                            <div v-if="pData.content_body || podcast.content" class="podcast-content" v-html="pData.content_body || podcast.content"></div>
                            </template>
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
import { PLACEHOLDER_IMAGES, fallbackImage, formatLabel } from '../../services/ui/media'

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

const isPremium = computed(() => !!(podcast.value?.is_premium ?? podcast.value?.isPremium))
const priceNumber = computed(() => Math.round(podcast.value?.price ?? 0).toLocaleString('fr-FR'))
const priceLabel = computed(() => `${priceNumber.value} XOF`)
const mediaUrl = computed(() => podcast.value?.media_url || podcast.value?.mediaUrl || '')
// Le média d'un podcast est un fichier audio ou une vidéo, pas une image :
// on ne l'utilise comme couverture que s'il s'agit bien d'une image.
const coverImage = computed(() =>
    /\.(png|jpe?g|webp|gif|svg)(\?.*)?$/i.test(mediaUrl.value) ? mediaUrl.value : PLACEHOLDER_IMAGES.podcast)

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

<style scoped>
/* Tables written in the content editor */
.podcast-content :deep(table) { width: 100%; border-collapse: collapse; margin: 1rem 0; display: block; overflow-x: auto; }
.podcast-content :deep(th), .podcast-content :deep(td) { border: 1px solid #cbd5e1; padding: 8px 10px; vertical-align: top; }
.podcast-content :deep(th) { background: #f4f7fb; font-weight: 700; text-align: left; }
.podcast-content :deep(td p), .podcast-content :deep(th p) { margin: 0; }

.badge {
    padding: 0.5rem 1rem;
}

.audio-player {
    background: #f8f9fa;
    padding: 1rem;
    border-radius: 0.5rem;
}

.podcast-content {
    font-size: 1.1rem;
    line-height: 1.8;
}

.podcast-content :deep(h2),
.podcast-content :deep(h3) {
    margin: 2rem 0 1rem;
}

.podcast-content :deep(p) {
    margin-bottom: 1.5rem;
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

.podcast-cover {
    width: 100%;
    aspect-ratio: 1;
    object-fit: cover;
}
</style>