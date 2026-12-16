<script setup lang="ts">
// Retour de la page FeexPay (carte, Wave, Orange). Le paramètre « status » de
// l'adresse peut être modifié par le visiteur : seul le serveur fait foi.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { getPaymentDetail, type PaymentResponse } from '../../services/api/payment'
import { getApiErrorMessage } from '../../services/api/errors'

const route = useRoute()
const payment = ref<PaymentResponse | null>(null)
const error = ref('')
const timedOut = ref(false)
let timer: ReturnType<typeof setTimeout> | undefined
let attempts = 0

const target = computed(() => {
  const p = payment.value
  if (!p) return null
  if (p.course_id) return { to: `/course/${p.course_id}`, label: 'Accéder au cours', title: p.course_title }
  // Abonnement IA : retour à la page des crédits (solde relu à l'ouverture).
  if (p.ai_plan_id) return { to: '/ai-credits', label: 'Voir mes crédits IA', title: p.ai_plan_name }
  if (p.content_id) {
    const isPodcast = p.content_type === 'podcast'
    return {
      to: isPodcast ? `/podcasts/${p.content_id}` : `/articles/${p.content_id}`,
      label: isPodcast ? 'Écouter le podcast' : "Lire l'article",
      title: p.content_title,
    }
  }
  return null
})

const load = async () => {
  clearTimeout(timer)
  const id = Number(route.query.payment)
  if (!id) {
    error.value = 'Paiement introuvable.'
    return
  }
  try {
    payment.value = await getPaymentDetail(id)
  } catch (err) {
    error.value = getApiErrorMessage(err, 'Impossible de vérifier le paiement pour le moment.')
    return
  }
  if (payment.value.status === 'pending') {
    attempts += 1
    if (attempts > 45) {
      timedOut.value = true
      return
    }
    timer = setTimeout(load, 4000)
  }
}

// « Vérifier à nouveau » après le délai d'attente : une nouvelle série de vérifications.
const checkAgain = () => {
  attempts = 0
  timedOut.value = false
  void load()
}

onMounted(load)
onBeforeUnmount(() => clearTimeout(timer))
</script>

<template>
  <div class="pub-page return-page">
    <section class="pub-section">
      <div class="pub-wrap">
        <div class="return-card pub-card pub-rise" aria-live="polite">
          <template v-if="error">
            <span class="return-icon return-icon--error"><i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i></span>
            <h1 class="return-title pub-display">Vérification impossible</h1>
            <p class="return-text">{{ error }}</p>
            <RouterLink to="/dashboard" class="pub-btn pub-btn--outline">Mon tableau de bord</RouterLink>
          </template>

          <!-- Délai d'attente dépassé : plus d'indicateur qui tourne -->
          <template v-else-if="timedOut && payment?.status === 'pending'">
            <span class="return-icon return-icon--pending"><i class="bi bi-hourglass-split" aria-hidden="true"></i></span>
            <h1 class="return-title pub-display">Confirmation en attente</h1>
            <p class="return-text">
              La confirmation n'est pas encore arrivée. Si votre paiement a abouti, l'accès sera débloqué
              automatiquement dans quelques minutes.
            </p>
            <div class="return-actions">
              <button type="button" class="pub-btn pub-btn--gold" @click="checkAgain">
                <i class="bi bi-arrow-clockwise" aria-hidden="true"></i> Vérifier à nouveau
              </button>
              <RouterLink to="/dashboard" class="pub-btn pub-btn--outline">Mon tableau de bord</RouterLink>
            </div>
          </template>

          <template v-else-if="!payment || payment.status === 'pending'">
            <span class="return-icon return-icon--pending"><span class="return-spinner" role="status"></span></span>
            <h1 class="return-title pub-display">Vérification du paiement…</h1>
            <p class="return-text">Nous confirmons votre paiement auprès de FeexPay.</p>
          </template>

          <template v-else-if="payment.status === 'completed'">
            <span class="return-icon return-icon--success"><i class="bi bi-check-lg" aria-hidden="true"></i></span>
            <h1 class="return-title pub-display">Paiement confirmé</h1>
            <p v-if="payment.ai_plan_id" class="return-text">
              Les crédits de l'abonnement <strong>{{ target?.title }}</strong> sont disponibles.
            </p>
            <p v-else class="return-text">
              Vous avez maintenant accès à <strong>{{ target?.title }}</strong>.
            </p>
            <RouterLink v-if="target" :to="target.to" class="pub-btn pub-btn--gold">
              {{ target.label }} <i class="bi bi-arrow-right" aria-hidden="true"></i>
            </RouterLink>
          </template>

          <template v-else>
            <span class="return-icon return-icon--error"><i class="bi bi-x-lg" aria-hidden="true"></i></span>
            <h1 class="return-title pub-display">Paiement non abouti</h1>
            <p class="return-text">{{ payment.failure_message || 'Le paiement a échoué. Vous pouvez réessayer.' }}</p>
            <RouterLink v-if="target" :to="target.to" class="pub-btn pub-btn--outline">Revenir et réessayer</RouterLink>
          </template>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped lang="scss">
@use '../../styles/brand' as *;

.return-page {
  min-height: calc(100vh - 64px);
}
.return-card {
  max-width: 560px;
  margin: 0 auto;
  padding: 48px 32px;
  text-align: center;
  box-shadow: 0 40px 80px -48px rgba($night, 0.45);
}
.return-icon {
  display: inline-grid;
  place-items: center;
  width: 72px;
  height: 72px;
  border-radius: 50%;
  font-size: 32px;
}
.return-icon--success {
  background: $teal;
  color: #fff;
}
.return-icon--error {
  background: $brick-soft;
  color: $brick;
}
.return-icon--pending {
  background: $gold-soft;
  color: #5c4100;
}
.return-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 12px;
}
.return-spinner {
  width: 32px;
  height: 32px;
  border: 3px solid rgba($ink, 0.15);
  border-top-color: $ink;
  border-radius: 50%;
  animation: return-spin 0.9s linear infinite;
}
@keyframes return-spin {
  to {
    transform: rotate(360deg);
  }
}
.return-title {
  margin: 20px 0 0;
  font-size: 28px;
  font-weight: 700;
  color: $ink;
}
.return-text {
  margin: 12px 0 28px;
  font-size: 16px;
  line-height: 1.6;
  color: $muted;
}
@media (prefers-reduced-motion: reduce) {
  .return-spinner {
    animation-duration: 2.5s;
  }
}
</style>
