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

onMounted(load)
onBeforeUnmount(() => clearTimeout(timer))
</script>

<template>
  <div class="container py-5">
    <div class="return-card mx-auto text-center">
      <template v-if="error">
        <i class="bi bi-exclamation-triangle-fill text-danger display-5"></i>
        <h1 class="h4 mt-3">Vérification impossible</h1>
        <p class="text-muted">{{ error }}</p>
        <RouterLink to="/dashboard" class="btn btn-outline-primary">Mon tableau de bord</RouterLink>
      </template>

      <template v-else-if="!payment || payment.status === 'pending'">
        <div class="spinner-border text-warning" role="status"></div>
        <h1 class="h4 mt-3">Vérification du paiement…</h1>
        <p v-if="timedOut" class="text-muted">
          La confirmation n'est pas encore arrivée. Si votre paiement a abouti, l'accès sera débloqué
          automatiquement dans quelques minutes.
        </p>
        <p v-else class="text-muted">Nous confirmons votre paiement auprès de FeexPay.</p>
      </template>

      <template v-else-if="payment.status === 'completed'">
        <i class="bi bi-check-circle-fill text-success display-5"></i>
        <h1 class="h4 mt-3">Paiement confirmé</h1>
        <p class="text-muted">
          Vous avez maintenant accès à <strong>{{ target?.title }}</strong>.
        </p>
        <RouterLink v-if="target" :to="target.to" class="btn btn-warning">{{ target.label }}</RouterLink>
      </template>

      <template v-else>
        <i class="bi bi-x-circle-fill text-danger display-5"></i>
        <h1 class="h4 mt-3">Paiement non abouti</h1>
        <p class="text-muted">{{ payment.failure_message || 'Le paiement a échoué. Vous pouvez réessayer.' }}</p>
        <RouterLink v-if="target" :to="target.to" class="btn btn-outline-primary">Revenir et réessayer</RouterLink>
      </template>
    </div>
  </div>
</template>

<style scoped>
.return-card {
  max-width: 520px;
  padding: 40px 28px;
  background: #fff;
  border-radius: 16px;
  box-shadow: 0 10px 30px rgba(26, 35, 50, 0.08);
}
</style>
