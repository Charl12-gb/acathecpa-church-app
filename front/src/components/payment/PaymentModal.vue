<script setup lang="ts">
// Fenêtre de paiement commune (cours, articles et podcasts premium, abonnements IA).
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
  kind: 'course' | 'article' | 'podcast' | 'ai_plan'
  id: number
  title: string
  price: number
  currency?: string
  /** Formateur ou auteur, affiché dans le récapitulatif. */
  author?: string | null
  /** Ligne de plus dans le récapitulatif (abonnement IA : « 60 crédits, valables 90 jours »). */
  detail?: { label: string; value: string } | null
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
// Demande déjà envoyée au téléphone lors d'un essai précédent (pas de second débit).
const reused = ref(false)
// Plus de 5 minutes sans confirmation : on arrête d'interroger le serveur.
const timedOut = ref(false)

const method = ref<PaymentMethodId>('mobile_money')
const country = ref('')
const channel = ref('')
const localNumber = ref('')
const cardPhone = ref('')

const KIND_LABELS = { course: 'Cours', article: 'Article premium', podcast: 'Podcast premium', ai_plan: 'Abonnement IA' }
const SUCCESS_ACTIONS = {
  course: 'Accéder au cours', article: "Lire l'article", podcast: 'Écouter le podcast', ai_plan: 'Voir mes crédits',
}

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
  reused.value = false
  timedOut.value = false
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
// Le serveur explique toujours un refus en français (« detail »), y compris quand
// le service de paiement ne répond pas (503) ou qu'un paiement attend déjà (409).
const paymentError = (err: unknown, fallback: string) => {
  const detail = (err as { response?: { data?: { detail?: unknown } } } | null)?.response?.data?.detail
  return typeof detail === 'string' && detail ? detail : getApiErrorMessage(err, fallback)
}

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
    timedOut.value = true
    error.value =
      "Nous n'avons pas encore reçu la confirmation. Si vous avez validé sur votre téléphone, l'accès sera débloqué automatiquement dans quelques minutes."
    return
  }
  pollTimer = setTimeout(poll, 4000)
}

// « Vérifier à nouveau » après le délai d'attente : deux minutes de plus.
const checkAgain = () => {
  timedOut.value = false
  error.value = ''
  pollDeadline = Date.now() + 2 * 60 * 1000
  void poll()
}

const pay = async () => {
  if (!props.target || !canSubmit.value) return
  submitting.value = true
  error.value = ''
  const targetField = props.target.kind === 'course'
    ? { course_id: props.target.id }
    : props.target.kind === 'ai_plan' ? { ai_plan_id: props.target.id } : { content_id: props.target.id }
  try {
    let result = await initiatePayment({
      ...targetField,
      payment_method: method.value,
      channel: method.value === 'mobile_money' ? channel.value : undefined,
      phone_number:
        method.value === 'card' ? cardPhone.value : `${dialCode.value}${localNumber.value.replace(/\D/g, '')}`,
    })
    reused.value = !!result.reused
    if (isSimulation.value && result.status === 'pending') result = await confirmPayment(result.id)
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
      timedOut.value = false
      pollDeadline = Date.now() + 5 * 60 * 1000
      pollTimer = setTimeout(poll, 4000)
    }
  } catch (err) {
    error.value = paymentError(err, "Le paiement n'a pas pu être lancé. Réessayez dans un instant.")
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
          <i class="bi bi-x-lg" aria-hidden="true"></i>
        </button>

        <!-- Paiement confirmé -->
        <div v-if="step === 'success'" class="pay-state">
          <span class="pay-result pay-result--success"><i class="bi bi-check-lg" aria-hidden="true"></i></span>
          <h2 id="pay-modal-title" class="pay-title">Paiement confirmé</h2>
          <p v-if="target.kind === 'ai_plan'" class="pay-text">
            Les crédits de l'abonnement <strong>{{ target.title }}</strong> sont disponibles.
          </p>
          <p v-else class="pay-text">
            Vous avez maintenant accès à <strong>{{ target.title }}</strong>.
          </p>
          <button class="pub-btn pub-btn--gold" type="button" @click="emit('continue')">
            {{ SUCCESS_ACTIONS[target.kind] }} <i class="bi bi-arrow-right" aria-hidden="true"></i>
          </button>
        </div>

        <!-- Paiement refusé -->
        <div v-else-if="step === 'failed'" class="pay-state">
          <span class="pay-result pay-result--error"><i class="bi bi-x-lg" aria-hidden="true"></i></span>
          <h2 id="pay-modal-title" class="pay-title">Paiement non abouti</h2>
          <p class="pay-text">{{ error }}</p>
          <div class="pay-actions">
            <button class="pub-btn pub-btn--outline" type="button" @click="close">Fermer</button>
            <button class="pub-btn pub-btn--gold" type="button" @click="retry">
              <i class="bi bi-arrow-clockwise" aria-hidden="true"></i> Réessayer
            </button>
          </div>
        </div>

        <!-- En attente de validation sur le téléphone -->
        <div v-else-if="step === 'waiting'" class="pay-state">
          <span class="pay-result pay-result--pending">
            <i v-if="timedOut" class="bi bi-hourglass-split" aria-hidden="true"></i>
            <span v-else class="pay-spinner" role="status" aria-label="En attente"></span>
          </span>
          <h2 id="pay-modal-title" class="pay-title">{{ timedOut ? 'Confirmation en attente' : 'Validez sur votre téléphone' }}</h2>
          <p class="pay-text">
            <template v-if="reused">
              Une demande de paiement de <strong>{{ priceLabel }}</strong> attend déjà votre validation sur le
              <strong class="text-nowrap">+{{ dialCode }} {{ localNumber }}</strong> : aucune nouvelle demande n'a été
              envoyée. Saisissez votre code secret Mobile Money pour la valider.
            </template>
            <template v-else>
              Une demande de paiement de <strong>{{ priceLabel }}</strong> a été envoyée au
              <strong class="text-nowrap">+{{ dialCode }} {{ localNumber }}</strong>. Saisissez votre code secret
              Mobile Money pour la valider.
            </template>
          </p>
          <p v-if="timedOut" class="pub-alert pub-alert--info pay-state-alert">
            <i class="bi bi-info-circle" aria-hidden="true"></i><span>{{ error }}</span>
          </p>
          <p v-else class="pay-hint"><i class="bi bi-arrow-repeat" aria-hidden="true"></i> Cette fenêtre se met à jour automatiquement.</p>
          <div v-if="timedOut" class="pay-actions">
            <button class="pub-btn pub-btn--outline" type="button" @click="close">Fermer</button>
            <button class="pub-btn pub-btn--gold" type="button" @click="checkAgain">
              <i class="bi bi-arrow-clockwise" aria-hidden="true"></i> Vérifier à nouveau
            </button>
          </div>
          <button v-else class="pub-btn pub-btn--outline" type="button" @click="close">Fermer</button>
        </div>

        <!-- Redirection vers la page FeexPay -->
        <div v-else-if="step === 'redirecting'" class="pay-state">
          <span class="pay-result pay-result--pending"><span class="pay-spinner" role="status" aria-label="Redirection"></span></span>
          <h2 id="pay-modal-title" class="pay-title">Redirection vers la page de paiement…</h2>
          <p class="pay-text mb-0">Vous reviendrez automatiquement sur ACATHECPA après le paiement.</p>
        </div>

        <!-- Email non confirmé -->
        <div v-else-if="step === 'email'" class="pay-state">
          <span class="pay-result pay-result--pending"><i class="bi bi-envelope-exclamation" aria-hidden="true"></i></span>
          <h2 id="pay-modal-title" class="pay-title">Confirmez votre adresse email</h2>
          <p class="pay-text">
            Pour effectuer un achat, confirmez d'abord votre adresse
            <strong>{{ authStore.user?.email }}</strong> avec le lien reçu par email.
          </p>
          <p v-if="emailMessage" class="pub-alert pub-alert--info pay-state-alert">
            <i class="bi bi-info-circle" aria-hidden="true"></i><span>{{ emailMessage }}</span>
          </p>
          <div class="pay-actions">
            <button class="pub-btn pub-btn--outline" type="button" @click="resendLink">Renvoyer le lien</button>
            <button class="pub-btn pub-btn--gold" type="button" @click="recheckEmail">J'ai confirmé mon adresse</button>
          </div>
        </div>

        <!-- Récapitulatif et choix du moyen de paiement -->
        <template v-else>
          <div class="pay-header">
            <span class="pay-icon"><i class="bi bi-credit-card-2-front" aria-hidden="true"></i></span>
            <h2 id="pay-modal-title" class="pay-title">Paiement</h2>
            <p class="pay-subtitle">{{ target.title }}</p>
          </div>

          <div class="pay-body">
            <div v-if="step === 'loading'" class="pay-loading">
              <span class="pay-spinner" role="status" aria-label="Chargement"></span>
            </div>

            <form v-else @submit.prevent="pay">
              <dl class="pay-summary">
                <div class="pay-row">
                  <dt><i class="bi bi-bag" aria-hidden="true"></i> Achat</dt>
                  <dd>{{ KIND_LABELS[target.kind] }}</dd>
                </div>
                <div v-if="target.detail" class="pay-row">
                  <dt><i class="bi bi-stars" aria-hidden="true"></i> {{ target.detail.label }}</dt>
                  <dd>{{ target.detail.value }}</dd>
                </div>
                <div v-if="target.author" class="pay-row">
                  <dt><i class="bi bi-person" aria-hidden="true"></i> {{ target.kind === 'course' ? 'Formateur' : 'Auteur' }}</dt>
                  <dd>{{ target.author }}</dd>
                </div>
                <div class="pay-row pay-row--total">
                  <dt>Total</dt>
                  <dd class="pay-price">{{ priceLabel }}</dd>
                </div>
              </dl>

              <fieldset v-if="config?.available" class="pay-fieldset">
                <legend class="pub-label">Moyen de paiement</legend>
                <div class="pay-methods">
                  <label class="pay-method" :class="{ active: method === 'mobile_money' }">
                    <input v-model="method" type="radio" value="mobile_money" class="visually-hidden" />
                    <i class="bi bi-phone" aria-hidden="true"></i> Mobile Money
                  </label>
                  <label v-if="config.card || isSimulation" class="pay-method" :class="{ active: method === 'card' }">
                    <input v-model="method" type="radio" value="card" class="visually-hidden" />
                    <i class="bi bi-credit-card-2-front" aria-hidden="true"></i> Carte bancaire
                  </label>
                </div>

                <template v-if="!isSimulation && method === 'mobile_money'">
                  <div class="pay-grid">
                    <div class="pub-field">
                      <label class="pub-label" for="pay-country">Pays</label>
                      <select id="pay-country" v-model="country" class="pub-input">
                        <option v-for="c in countries" :key="c.code" :value="c.code">{{ c.label }}</option>
                      </select>
                    </div>
                    <div class="pub-field">
                      <label class="pub-label" for="pay-network">Réseau</label>
                      <select id="pay-network" v-model="channel" class="pub-input">
                        <option v-for="n in networks" :key="n.id" :value="n.id">{{ n.label }}</option>
                      </select>
                    </div>
                  </div>
                  <div class="pub-field pay-field">
                    <label class="pub-label" for="pay-phone">Numéro Mobile Money</label>
                    <div class="pay-phone">
                      <span class="pay-phone-prefix">+{{ dialCode }}</span>
                      <input
                        id="pay-phone"
                        v-model="localNumber"
                        type="tel"
                        inputmode="numeric"
                        autocomplete="tel-national"
                        class="pay-phone-input"
                        placeholder="01 97 00 00 00"
                        required
                      />
                    </div>
                  </div>
                </template>

                <div v-else-if="!isSimulation && method === 'card'" class="pub-field pay-field">
                  <label class="pub-label" for="pay-card-phone">Téléphone (avec l'indicatif)</label>
                  <input
                    id="pay-card-phone"
                    v-model="cardPhone"
                    type="tel"
                    autocomplete="tel"
                    class="pub-input"
                    placeholder="+229 01 97 00 00 00"
                    required
                  />
                  <p class="pay-hint mb-0">
                    <i class="bi bi-shield-lock" aria-hidden="true"></i> Vous saisirez votre carte sur la page
                    sécurisée de FeexPay.
                  </p>
                </div>
              </fieldset>

              <div v-if="error" class="pub-alert pub-alert--error pay-alert" role="alert">
                <i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i><span>{{ error }}</span>
              </div>

              <p v-if="config?.mode === 'simulation'" class="pay-notice">
                <i class="bi bi-info-circle" aria-hidden="true"></i>
                <span>Mode démo : aucun paiement réel, le paiement est simulé.</span>
              </p>
              <p v-else-if="config?.mode === 'sandbox'" class="pay-notice">
                <i class="bi bi-info-circle" aria-hidden="true"></i>
                <!-- Numéros de test : texte du serveur, le même que son message d'erreur. -->
                <span>{{ config.sandbox_notice || "Paiement de test FeexPay : aucun argent réel n'est débité." }}</span>
              </p>
              <p v-else-if="config" class="pay-notice">
                <i class="bi bi-shield-lock" aria-hidden="true"></i>
                <span>Paiement sécurisé par FeexPay.</span>
              </p>

              <div class="pay-actions">
                <button class="pub-btn pub-btn--outline" type="button" :disabled="submitting" @click="close">
                  Annuler
                </button>
                <button class="pub-btn pub-btn--gold" type="submit" :disabled="!canSubmit">
                  <span v-if="submitting" class="pay-spinner pay-spinner--sm" aria-hidden="true"></span>
                  <i v-else class="bi bi-lock-fill" aria-hidden="true"></i>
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

<style scoped lang="scss">
@use '../../styles/brand' as *;

/* ═════ Fenêtre ═════ */
.pay-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1080;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  background: rgba($night, 0.62);
  backdrop-filter: blur(4px);
  animation: pay-fade 0.2s ease;
}
.pay-modal {
  position: relative;
  width: 100%;
  max-width: 500px;
  max-height: calc(100vh - 32px);
  max-height: calc(100dvh - 32px);
  overflow-y: auto;
  border-radius: 24px;
  background: $cream;
  color: $ink;
  box-shadow: 0 40px 80px -32px rgba($deep, 0.7);
  animation: pay-rise 0.3s $ease;
}
.pay-close {
  position: absolute;
  top: 14px;
  right: 14px;
  z-index: 1;
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border: 0;
  border-radius: 50%;
  background: $sand;
  color: $ink;
  cursor: pointer;
  transition: background 0.2s ease;
  &:hover {
    background: $line;
  }
  &:focus-visible {
    outline: 3px solid $teal;
    outline-offset: 2px;
  }
}

/* ═════ En-tête et titres ═════ */
.pay-header {
  padding: 36px 56px 8px;
  text-align: center;
}
.pay-icon,
.pay-result {
  display: inline-grid;
  place-items: center;
  width: 64px;
  height: 64px;
  margin-bottom: 16px;
  border-radius: 50%;
  font-size: 26px;
}
.pay-icon {
  background: $gold;
  color: $ink;
  box-shadow: 0 14px 28px -14px rgba($gold, 0.9);
}
.pay-result {
  width: 72px;
  height: 72px;
  font-size: 32px;
}
.pay-result--success {
  background: $teal;
  color: #fff;
}
.pay-result--error {
  background: $brick-soft;
  color: $brick;
}
.pay-result--pending {
  background: $gold-soft;
  color: #5c4100;
}
.pay-title {
  margin: 0;
  font-family: $display;
  font-size: 26px;
  font-weight: 700;
  line-height: 1.2;
  letter-spacing: -0.02em;
  color: $ink;
}
.pay-subtitle {
  margin: 6px 0 0;
  color: $muted;
  overflow-wrap: anywhere;
}

/* ═════ Formulaire ═════ */
.pay-body {
  padding: 20px 28px 28px;
}
.pay-loading {
  display: grid;
  place-items: center;
  padding: 32px 0;
}
.pay-summary {
  margin: 0;
  border: 1px solid $line;
  border-radius: 16px;
  background: #fff;
}
.pay-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  font-size: 15px;
  &:not(:last-child) {
    border-bottom: 1px solid $sand;
  }
  dt {
    display: flex;
    align-items: center;
    gap: 8px;
    font-weight: 400;
    color: $muted;
    i {
      color: $teal;
    }
  }
  dd {
    margin: 0;
    font-weight: 600;
    text-align: right;
    overflow-wrap: anywhere;
  }
}
.pay-row--total {
  background: $cream;
  border-radius: 0 0 15px 15px;
  dt {
    font-weight: 600;
    color: $ink;
  }
}
.pay-price {
  font-family: $display;
  font-size: 22px;
  font-weight: 800 !important;
  color: $brick;
  white-space: nowrap;
}
.pay-fieldset {
  margin: 24px 0 0;
  padding: 0;
  border: 0;
  legend {
    float: none;
    width: auto;
    margin-bottom: 10px;
    padding: 0;
  }
}
.pay-methods {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 10px;
}
.pay-method {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 52px;
  padding: 10px 14px;
  border: 1.5px solid $field;
  border-radius: 14px;
  background: #fff;
  font-weight: 600;
  cursor: pointer;
  transition: border-color 0.2s ease, background 0.2s ease, box-shadow 0.2s ease;
  i {
    font-size: 18px;
    color: $teal;
  }
  &:hover {
    border-color: $teal;
  }
  &.active {
    border-color: $teal;
    background: $teal-soft;
    box-shadow: inset 0 0 0 1px $teal;
    color: $teal-ink;
  }
  &:focus-within {
    outline: 3px solid rgba($teal, 0.35);
    outline-offset: 2px;
  }
}
.pay-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: 12px;
  margin-top: 16px;
}
.pay-field {
  margin-top: 14px;
}
.pay-phone {
  display: flex;
  align-items: stretch;
  min-height: 48px;
  overflow: hidden;
  border: 1px solid $field;
  border-radius: 14px;
  background: #fff;
  transition: border-color 0.2s, box-shadow 0.2s;
  &:focus-within {
    border-color: $teal;
    box-shadow: 0 0 0 4px rgba($teal, 0.16);
  }
}
.pay-phone-prefix {
  display: flex;
  align-items: center;
  padding: 0 14px;
  border-right: 1px solid $field;
  background: $sand;
  font-weight: 600;
  color: $ink;
}
.pay-phone-input {
  flex: 1;
  min-width: 0;
  padding: 12px 16px;
  border: 0;
  background: transparent;
  color: $ink;
  font: inherit;
  font-size: 16px;
  &::placeholder {
    color: #7d8682;
  }
  &:focus {
    outline: none;
  }
}
.pay-alert {
  margin-top: 18px;
  i {
    margin-top: 3px;
  }
}
.pay-notice,
.pay-hint {
  display: flex;
  gap: 8px;
  margin: 16px 0 0;
  font-size: 13.5px;
  line-height: 1.5;
  color: $muted;
  i {
    margin-top: 1px;
    color: $teal;
  }
}
.pay-hint {
  justify-content: center;
}
.pay-field .pay-hint {
  justify-content: flex-start;
  margin-top: 4px;
}
.pay-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 22px;
  .pub-btn {
    flex: 1 1 150px;
  }
}

/* ═════ États (confirmé, refusé, attente, email) ═════ */
.pay-state {
  padding: 44px 32px 32px;
  text-align: center;
  > .pub-btn {
    min-width: 200px;
  }
}
.pay-text {
  margin: 12px 0 24px;
  font-size: 16px;
  line-height: 1.6;
  color: $muted;
  strong {
    color: $ink;
  }
}
.pay-state-alert {
  margin: 0 0 20px;
  text-align: left;
  i {
    margin-top: 3px;
  }
}
.pay-state .pay-hint {
  margin: -8px 0 24px;
}

/* ═════ Indicateur de chargement ═════ */
.pay-spinner {
  display: inline-block;
  width: 30px;
  height: 30px;
  border: 3px solid rgba($ink, 0.15);
  border-top-color: $ink;
  border-radius: 50%;
  animation: pay-spin 0.9s linear infinite;
}
.pay-spinner--sm {
  width: 18px;
  height: 18px;
  border-width: 2px;
}
.pay-loading .pay-spinner {
  border-color: rgba($teal, 0.2);
  border-top-color: $teal;
}

@keyframes pay-spin {
  to {
    transform: rotate(360deg);
  }
}
@keyframes pay-fade {
  from {
    opacity: 0;
  }
}
@keyframes pay-rise {
  from {
    opacity: 0;
    transform: translateY(20px);
  }
}

@media (max-width: 575.98px) {
  .pay-header {
    padding: 32px 48px 4px;
  }
  .pay-body {
    padding: 18px 20px 22px;
  }
  .pay-state {
    padding: 40px 20px 24px;
  }
  .pay-title {
    font-size: 23px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .pay-backdrop,
  .pay-modal {
    animation: none;
  }
  .pay-spinner {
    animation-duration: 2.5s;
  }
}
</style>
