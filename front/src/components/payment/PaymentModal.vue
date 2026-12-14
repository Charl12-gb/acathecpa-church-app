<script setup lang="ts">
// Fenêtre de paiement commune (cours, articles et podcasts premium).
// Le navigateur ne confirme jamais un paiement : il lance le paiement, puis
// interroge le serveur, qui vérifie la transaction auprès de FeexPay.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useAuthStore } from '../../stores/auth'
import {
  confirmPayment,
  getPaymentConfig,
  getPaymentDetail,
  initiatePayment,
  type PaymentConfig,
  type PaymentMethodId,
  type PaymentResponse,
} from '../../services/api/payment'
import { resendVerification } from '../../services/api/auth'
import { getApiErrorMessage } from '../../services/api/errors'

export interface PaymentTarget {
  kind: 'course' | 'article' | 'podcast'
  id: number
  title: string
  price: number
  currency?: string
  /** Formateur ou auteur, affiché dans le récapitulatif. */
  author?: string | null
}

const props = defineProps<{ open: boolean; target: PaymentTarget | null }>()
const emit = defineEmits<{
  (e: 'close'): void
  (e: 'paid', payment: PaymentResponse): void
  /** Bouton « Accéder au cours / Lire l'article… » après un paiement confirmé. */
  (e: 'continue'): void
}>()

const authStore = useAuthStore()

type Step = 'loading' | 'email' | 'form' | 'waiting' | 'redirecting' | 'success' | 'failed'
const step = ref<Step>('loading')
const config = ref<PaymentConfig | null>(null)
const error = ref('')
const submitting = ref(false)
const payment = ref<PaymentResponse | null>(null)

const method = ref<PaymentMethodId>('mobile_money')
const country = ref('')
const channel = ref('')
const localNumber = ref('')
const cardPhone = ref('')

const KIND_LABELS = { course: 'Cours', article: 'Article premium', podcast: 'Podcast premium' }
const SUCCESS_ACTIONS = { course: 'Accéder au cours', article: "Lire l'article", podcast: 'Écouter le podcast' }

const currency = computed(() => props.target?.currency || 'XOF')
const priceLabel = computed(() =>
  props.target ? `${Math.round(props.target.price).toLocaleString('fr-FR')} ${currency.value}` : '',
)

const isSimulation = computed(() => config.value?.mode === 'simulation')
const countries = computed(() => {
  const seen = new Map<string, string>()
  for (const c of config.value?.mobile_money ?? []) {
    if (!seen.has(c.country)) seen.set(c.country, c.country_label)
  }
  return [...seen.entries()].map(([code, label]) => ({ code, label }))
})
const networks = computed(() => (config.value?.mobile_money ?? []).filter((c) => c.country === country.value))
const dialCode = computed(() => networks.value[0]?.dial_code ?? '')

watch(country, () => {
  if (!networks.value.some((n) => n.id === channel.value)) channel.value = networks.value[0]?.id ?? ''
})

// ── Ouverture / fermeture ────────────────────────────────────────────────
let pollTimer: ReturnType<typeof setTimeout> | undefined
let pollDeadline = 0
const stopPolling = () => {
  clearTimeout(pollTimer)
  pollTimer = undefined
}

const reset = async () => {
  stopPolling()
  error.value = ''
  payment.value = null
  submitting.value = false
  step.value = 'loading'
  if (authStore.user && authStore.user.email_verified === false) {
    step.value = 'email'
    return
  }
  try {
    config.value = await getPaymentConfig()
    if (!country.value && countries.value.length) country.value = countries.value[0].code
    if (!config.value.available) {
      error.value = "Le paiement en ligne n'est pas encore disponible. Réessayez plus tard ou contactez-nous."
    }
    if (!config.value.card) method.value = 'mobile_money'
    step.value = 'form'
  } catch (err) {
    error.value = getApiErrorMessage(err, 'Impossible de préparer le paiement. Réessayez dans un instant.')
    step.value = 'form'
  }
}

watch(
  () => props.open,
  (open) => {
    if (open) void reset()
    else stopPolling()
  },
  { immediate: true },
)
onBeforeUnmount(stopPolling)

const close = () => {
  stopPolling()
  emit('close')
}

// ── Email non confirmé ───────────────────────────────────────────────────
const emailMessage = ref('')
const resendLink = async () => {
  try {
    emailMessage.value = (await resendVerification()).message
  } catch (err) {
    emailMessage.value = getApiErrorMessage(err, "L'envoi a échoué, réessayez dans un instant.")
  }
}
const recheckEmail = async () => {
  await authStore.refreshMe()
  if (authStore.user?.email_verified) await reset()
  else emailMessage.value = "Votre adresse n'est pas encore confirmée : ouvrez le lien reçu par email."
}

// ── Paiement ─────────────────────────────────────────────────────────────
const canSubmit = computed(() => {
  if (!config.value?.available || submitting.value) return false
  if (isSimulation.value) return true
  if (method.value === 'card') return cardPhone.value.replace(/\D/g, '').length >= 8
  return !!channel.value && localNumber.value.replace(/\D/g, '').length >= 8
})

const finish = (result: PaymentResponse) => {
  payment.value = result
  if (result.status === 'completed') {
    stopPolling()
    step.value = 'success'
    emit('paid', result)
  } else if (result.status === 'failed') {
    stopPolling()
    error.value = result.failure_message || 'Le paiement a échoué. Vous pouvez réessayer.'
    step.value = 'failed'
  }
}

const poll = async () => {
  if (!payment.value) return
  try {
    finish(await getPaymentDetail(payment.value.id))
  } catch {
    /* coupure réseau passagère : on réessaie */
  }
  if (step.value !== 'waiting') return
  if (Date.now() > pollDeadline) {
    error.value =
      "Nous n'avons pas encore reçu la confirmation. Si vous avez validé sur votre téléphone, l'accès sera débloqué automatiquement dans quelques minutes."
    return
  }
  pollTimer = setTimeout(poll, 4000)
}

const pay = async () => {
  if (!props.target || !canSubmit.value) return
  submitting.value = true
  error.value = ''
  const targetField = props.target.kind === 'course' ? { course_id: props.target.id } : { content_id: props.target.id }
  try {
    let result = await initiatePayment({
      ...targetField,
      payment_method: method.value,
      channel: method.value === 'mobile_money' ? channel.value : undefined,
      phone_number:
        method.value === 'card' ? cardPhone.value : `${dialCode.value}${localNumber.value.replace(/\D/g, '')}`,
    })
    if (isSimulation.value) result = await confirmPayment(result.id)
    payment.value = result
    if (result.status !== 'pending') {
      finish(result)
    } else if (result.payment_url) {
      // Carte, Wave, Orange : le paiement se termine sur la page FeexPay,
      // qui renvoie ensuite vers /paiement/retour.
      step.value = 'redirecting'
      window.location.assign(result.payment_url)
    } else {
      step.value = 'waiting'
      pollDeadline = Date.now() + 5 * 60 * 1000
      pollTimer = setTimeout(poll, 4000)
    }
  } catch (err) {
    error.value = getApiErrorMessage(err, "Le paiement n'a pas pu être lancé. Réessayez dans un instant.", {
      phone_number: 'Numéro',
      channel: 'Réseau',
    })
  } finally {
    submitting.value = false
  }
}

const retry = () => {
  error.value = ''
  payment.value = null
  step.value = 'form'
}
</script>

<template>
  <Teleport to="body">
    <div v-if="open && target" class="pay-backdrop" @click.self="close">
      <div class="pay-modal" role="dialog" aria-modal="true" aria-labelledby="pay-modal-title">
        <button class="pay-close" type="button" aria-label="Fermer" @click="close">
          <i class="bi bi-x-lg"></i>
        </button>

        <!-- Paiement confirmé -->
        <div v-if="step === 'success'" class="pay-body text-center">
          <div class="pay-result success"><i class="bi bi-check-circle-fill"></i></div>
          <h3 id="pay-modal-title" class="mb-2">Paiement confirmé</h3>
          <p class="text-muted mb-4">
            Vous avez maintenant accès à <strong>{{ target.title }}</strong>.
          </p>
          <button class="btn btn-warning btn-lg px-4" type="button" @click="emit('continue')">
            {{ SUCCESS_ACTIONS[target.kind] }}
          </button>
        </div>

        <!-- Paiement refusé -->
        <div v-else-if="step === 'failed'" class="pay-body text-center">
          <div class="pay-result failure"><i class="bi bi-x-circle-fill"></i></div>
          <h3 id="pay-modal-title" class="mb-2">Paiement non abouti</h3>
          <p class="text-muted mb-4">{{ error }}</p>
          <div class="pay-actions">
            <button class="btn btn-cancel" type="button" @click="close">Fermer</button>
            <button class="btn btn-warning" type="button" @click="retry">Réessayer</button>
          </div>
        </div>

        <!-- En attente de validation sur le téléphone -->
        <div v-else-if="step === 'waiting'" class="pay-body text-center">
          <div class="spinner-border text-warning my-3" role="status"></div>
          <h3 id="pay-modal-title" class="mb-2">Validez sur votre téléphone</h3>
          <p class="text-muted">
            Une demande de paiement de <strong>{{ priceLabel }}</strong> a été envoyée au
            <strong>+{{ dialCode }} {{ localNumber }}</strong>. Saisissez votre code secret Mobile Money pour la valider.
          </p>
          <p v-if="error" class="alert alert-info small mb-3">{{ error }}</p>
          <p v-else class="small text-muted mb-3">Cette fenêtre se met à jour automatiquement.</p>
          <button class="btn btn-cancel" type="button" @click="close">Fermer</button>
        </div>

        <!-- Redirection vers la page FeexPay -->
        <div v-else-if="step === 'redirecting'" class="pay-body text-center">
          <div class="spinner-border text-warning my-3" role="status"></div>
          <h3 id="pay-modal-title" class="mb-2">Redirection vers la page de paiement…</h3>
          <p class="text-muted mb-0">Vous reviendrez automatiquement sur ACATHECPA après le paiement.</p>
        </div>

        <!-- Email non confirmé -->
        <div v-else-if="step === 'email'" class="pay-body text-center">
          <div class="pay-result info"><i class="bi bi-envelope-exclamation-fill"></i></div>
          <h3 id="pay-modal-title" class="mb-2">Confirmez votre adresse email</h3>
          <p class="text-muted">
            Pour effectuer un achat, confirmez d'abord votre adresse
            <strong>{{ authStore.user?.email }}</strong> avec le lien reçu par email.
          </p>
          <p v-if="emailMessage" class="small alert alert-info">{{ emailMessage }}</p>
          <div class="pay-actions">
            <button class="btn btn-cancel" type="button" @click="resendLink">Renvoyer le lien</button>
            <button class="btn btn-warning" type="button" @click="recheckEmail">J'ai confirmé mon adresse</button>
          </div>
        </div>

        <!-- Récapitulatif et choix du moyen de paiement -->
        <template v-else>
          <div class="pay-header text-center">
            <div class="pay-icon"><i class="bi bi-credit-card-fill"></i></div>
            <h3 id="pay-modal-title">Paiement</h3>
            <p class="text-muted mb-0">{{ target.title }}</p>
          </div>

          <div class="pay-body">
            <div v-if="step === 'loading'" class="text-center py-4">
              <div class="spinner-border text-warning" role="status"></div>
            </div>

            <form v-else @submit.prevent="pay">
              <div class="pay-row">
                <span>Achat</span>
                <strong>{{ KIND_LABELS[target.kind] }}</strong>
              </div>
              <div v-if="target.author" class="pay-row">
                <span>{{ target.kind === 'course' ? 'Formateur' : 'Auteur' }}</span>
                <strong>{{ target.author }}</strong>
              </div>
              <div class="pay-row total">
                <span>Total</span>
                <strong class="price">{{ priceLabel }}</strong>
              </div>

              <fieldset v-if="config?.available" class="mt-3">
                <legend class="form-label fw-semibold fs-6">Moyen de paiement</legend>
                <div class="pay-methods">
                  <label class="pay-method" :class="{ active: method === 'mobile_money' }">
                    <input v-model="method" type="radio" value="mobile_money" class="visually-hidden" />
                    <i class="bi bi-phone"></i> Mobile Money
                  </label>
                  <label v-if="config.card || isSimulation" class="pay-method" :class="{ active: method === 'card' }">
                    <input v-model="method" type="radio" value="card" class="visually-hidden" />
                    <i class="bi bi-credit-card-2-front"></i> Carte bancaire
                  </label>
                </div>

                <template v-if="!isSimulation && method === 'mobile_money'">
                  <div class="row g-2 mt-1">
                    <div class="col-sm-6">
                      <label class="form-label small" for="pay-country">Pays</label>
                      <select id="pay-country" v-model="country" class="form-select">
                        <option v-for="c in countries" :key="c.code" :value="c.code">{{ c.label }}</option>
                      </select>
                    </div>
                    <div class="col-sm-6">
                      <label class="form-label small" for="pay-network">Réseau</label>
                      <select id="pay-network" v-model="channel" class="form-select">
                        <option v-for="n in networks" :key="n.id" :value="n.id">{{ n.label }}</option>
                      </select>
                    </div>
                  </div>
                  <label class="form-label small mt-2" for="pay-phone">Numéro Mobile Money</label>
                  <div class="input-group">
                    <span class="input-group-text">+{{ dialCode }}</span>
                    <input
                      id="pay-phone"
                      v-model="localNumber"
                      type="tel"
                      inputmode="numeric"
                      autocomplete="tel-national"
                      class="form-control"
                      placeholder="01 97 00 00 00"
                      required
                    />
                  </div>
                </template>

                <template v-else-if="!isSimulation && method === 'card'">
                  <label class="form-label small mt-2" for="pay-card-phone">Téléphone (avec l'indicatif)</label>
                  <input
                    id="pay-card-phone"
                    v-model="cardPhone"
                    type="tel"
                    autocomplete="tel"
                    class="form-control"
                    placeholder="+229 01 97 00 00 00"
                    required
                  />
                  <p class="small text-muted mt-2 mb-0">
                    Vous saisirez votre carte sur la page sécurisée de FeexPay.
                  </p>
                </template>
              </fieldset>

              <div v-if="error" class="alert alert-danger mt-3 mb-0 small" role="alert">{{ error }}</div>

              <p v-if="config?.mode === 'simulation'" class="pay-notice">
                <i class="bi bi-info-circle me-1"></i>
                Mode démo : aucun paiement réel, le paiement est simulé.
              </p>
              <p v-else-if="config?.mode === 'sandbox'" class="pay-notice">
                <i class="bi bi-info-circle me-1"></i>
                Paiement de test FeexPay : aucun argent réel n'est débité. Utilisez un numéro de test se
                terminant par 00 (paiement accepté) ou 01 (paiement refusé).
              </p>
              <p v-else-if="config" class="pay-notice">
                <i class="bi bi-shield-lock me-1"></i>
                Paiement sécurisé par FeexPay.
              </p>

              <div class="pay-actions">
                <button class="btn btn-cancel" type="button" :disabled="submitting" @click="close">
                  Annuler
                </button>
                <button class="btn btn-warning" type="submit" :disabled="!canSubmit">
                  <span v-if="submitting" class="spinner-border spinner-border-sm me-2"></span>
                  <i v-else class="bi bi-lock-fill me-2"></i>
                  Payer {{ priceLabel }}
                </button>
              </div>
            </form>
          </div>
        </template>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.pay-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1080;
  background: rgba(0, 0, 0, 0.55);
  display: grid;
  place-items: center;
  padding: 1rem;
  overflow-y: auto;
}
.pay-modal {
  position: relative;
  width: 100%;
  max-width: 500px;
  background: #fff;
  border-radius: 16px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.25);
  overflow: hidden;
}
.pay-close {
  position: absolute;
  top: 12px;
  right: 12px;
  width: 34px;
  height: 34px;
  border: none;
  background: rgba(0, 0, 0, 0.05);
  border-radius: 50%;
  display: grid;
  place-items: center;
  z-index: 2;
}
.pay-close:hover { background: rgba(0, 0, 0, 0.12); }
.pay-header {
  padding: 28px 24px 12px;
  background: linear-gradient(160deg, #fff8eb 0%, #fff 100%);
}
.pay-header h3 { font-size: 1.35rem; margin-bottom: 4px; }
.pay-icon {
  width: 60px;
  height: 60px;
  margin: 0 auto 10px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: linear-gradient(135deg, #ffd86b 0%, #f4a300 100%);
}
.pay-icon i { font-size: 1.7rem; color: #fff; }
.pay-body { padding: 20px 24px 24px; }
.pay-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid #f0eadf;
  color: #5a6474;
}
.pay-row strong { color: #1a2332; text-align: right; }
.pay-row.total { border-bottom: none; }
.pay-row .price { color: #c14428; font-size: 1.35rem; font-weight: 800; }
.pay-methods { display: flex; gap: 10px; flex-wrap: wrap; }
.pay-method {
  flex: 1;
  min-width: 140px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 10px;
  border: 2px solid #e7edf5;
  border-radius: 10px;
  cursor: pointer;
  font-weight: 600;
}
.pay-method.active { border-color: #f4a300; background: #fff8eb; }
.pay-method:focus-within { outline: 2px solid #2453a7; outline-offset: 2px; }
.pay-notice { font-size: 0.82rem; color: #6b7280; margin: 14px 0 0; }
.pay-actions { display: flex; gap: 12px; margin-top: 18px; }
.pay-actions .btn { flex: 1; font-weight: 600; }
/* Le thème global colore tous les .btn : bouton secondaire neutre ici. */
.btn-cancel { background: #fff; color: #374151; border: 1px solid #d1d5db; }
.btn-cancel:hover { background: #f3f4f6; color: #111827; }
.pay-result {
  width: 76px;
  height: 76px;
  margin: 0 auto 14px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-size: 2.6rem;
}
.pay-result.success { background: rgba(39, 102, 75, 0.1); color: #27664b; }
.pay-result.failure { background: rgba(193, 68, 40, 0.1); color: #c14428; }
.pay-result.info { background: rgba(36, 83, 167, 0.1); color: #2453a7; }
</style>
