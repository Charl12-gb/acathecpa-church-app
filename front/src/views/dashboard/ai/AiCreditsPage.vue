<template>
  <div class="ai-credits-page">
    <div class="page-header mb-4">
      <h1 class="page-title mb-1">Mes crédits IA</h1>
      <p class="page-subtitle mb-0">
        Les crédits permettent de faire rédiger vos cours et vos articles par Claude, l’assistant IA.
      </p>
    </div>

    <PageLoader v-if="loading" text="Chargement de vos crédits…" />

    <div v-else-if="ai.state === 'forbidden'" class="alert alert-warning">
      Vous n’avez pas accès à l’assistant IA. Contactez l’administration si vous en avez besoin.
    </div>
    <div v-else-if="loadError" class="alert alert-danger d-flex flex-wrap align-items-center gap-2">
      <span class="flex-grow-1">{{ loadError }}</span>
      <button type="button" class="btn btn-sm btn-outline-danger" @click="loadAll">Réessayer</button>
    </div>

    <template v-else-if="account">
      <div v-if="!account.configured" class="alert alert-info d-flex gap-2" role="status">
        <i class="bi bi-info-circle-fill" aria-hidden="true"></i>
        <span>L’assistant IA n’est pas encore disponible. Revenez bientôt.</span>
      </div>

      <!-- Solde -->
      <section class="card app-card balance-card mb-4" aria-labelledby="balance-title">
        <div class="card-body">
          <h2 id="balance-title" class="section-title">Mon solde</h2>
          <p class="balance-value">{{ plural(account.balance, 'crédit') }}</p>
          <!-- Tout le solde expire le même jour : « valables jusqu'au », sinon « dont N expirent le ». -->
          <p
            v-if="account.next_expiry && account.next_expiry.credits > 0 && account.next_expiry.credits >= account.balance"
            class="balance-expiry"
          >
            {{ pluralWord(account.balance, 'valable', 'valables') }} jusqu’au {{ academyDate(account.next_expiry.expires_at) }}
          </p>
          <p v-else-if="account.next_expiry && account.next_expiry.credits > 0" class="balance-expiry">
            dont {{ account.next_expiry.credits }} {{ pluralWord(account.next_expiry.credits, 'expire', 'expirent') }}
            le {{ academyDate(account.next_expiry.expires_at) }}
          </p>
          <p v-else-if="account.balance === 0" class="balance-expiry">
            Achetez un abonnement ci-dessous pour utiliser Claude dans vos éditeurs.
          </p>
          <p class="balance-help">
            Chaque action de Claude coûte des crédits, débités seulement si Claude répond. Les crédits d’un abonnement
            sont valables pendant la durée indiquée ; ceux qui expirent le plus tôt sont utilisés d’abord.
          </p>
        </div>
      </section>

      <!-- Abonnements -->
      <section class="mb-4" aria-labelledby="plans-title">
        <h2 id="plans-title" class="section-title">Abonnements disponibles</h2>
        <div v-if="plansError" class="alert alert-danger">{{ plansError }}</div>
        <p v-else-if="!plans.length" class="text-muted">Aucun abonnement n’est proposé pour le moment.</p>
        <div v-else class="plans-grid">
          <article v-for="plan in plans" :key="plan.id" class="card app-card plan-card">
            <div class="card-body">
              <h3 class="plan-name">{{ plan.name }}</h3>
              <p v-if="plan.description" class="plan-desc">{{ plan.description }}</p>
              <p class="plan-price">{{ fcfa(plan.price) }}</p>
              <ul class="plan-facts">
                <li><i class="bi bi-stars" aria-hidden="true"></i> {{ plural(plan.credits, 'crédit') }}</li>
                <li><i class="bi bi-calendar-check" aria-hidden="true"></i> valable {{ plural(plan.validity_days, 'jour') }}</li>
              </ul>
              <button type="button" class="btn btn-main w-100" :disabled="!account.configured" @click="buy(plan)">
                <i class="bi bi-bag-check me-2" aria-hidden="true"></i>Acheter
              </button>
            </div>
          </article>
        </div>
      </section>

      <!-- Coûts -->
      <section class="card app-card mb-4" aria-labelledby="costs-title">
        <div class="card-body">
          <h2 id="costs-title" class="section-title">Ce que coûte chaque action</h2>
          <div class="table-responsive">
            <table class="table align-middle mb-0">
              <thead>
                <tr><th scope="col">Action</th><th scope="col" class="text-end">Coût</th></tr>
              </thead>
              <tbody>
                <tr v-for="item in account.actions" :key="item.action">
                  <td>{{ item.label }}</td>
                  <td class="text-end text-nowrap fw-semibold">{{ plural(item.credits, 'crédit') }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- Lots achetés -->
      <section class="card app-card mb-4" aria-labelledby="batches-title">
        <div class="card-body">
          <h2 id="batches-title" class="section-title">Mes abonnements achetés</h2>
          <p v-if="!account.batches.length" class="text-muted mb-0">Vous n’avez encore acheté aucun abonnement.</p>
          <div v-else class="table-responsive">
            <table class="table align-middle mb-0 table-stack">
              <thead>
                <tr>
                  <th scope="col">Abonnement</th>
                  <th scope="col">Acheté le</th>
                  <th scope="col">Crédits restants</th>
                  <th scope="col">Valable jusqu’au</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="batch in account.batches" :key="batch.id" :class="{ 'batch-expired': batch.expired }">
                  <td class="fw-semibold stack-title">
                    {{ batch.plan_name }}
                    <span v-if="batch.expired" class="badge bg-secondary ms-1">Expiré</span>
                    <span v-else-if="batch.credits_remaining === 0" class="badge bg-light text-dark ms-1">Épuisé</span>
                  </td>
                  <td class="text-nowrap" data-label="Acheté le">{{ academyDate(batch.purchased_at) }}</td>
                  <td class="text-nowrap" data-label="Crédits restants">{{ batch.credits_remaining }} sur {{ batch.credits_granted }}</td>
                  <td class="text-nowrap" data-label="Valable jusqu’au">{{ academyDate(batch.expires_at) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- Historique -->
      <section class="card app-card" aria-labelledby="usage-title">
        <div class="card-body">
          <h2 id="usage-title" class="section-title">Historique de mes demandes</h2>
          <div v-if="usageError" class="alert alert-danger">{{ usageError }}</div>
          <p v-else-if="!usage.length && !usageLoading" class="text-muted mb-0">Aucune demande pour le moment.</p>
          <div v-else class="table-responsive">
            <table class="table align-middle mb-0 table-stack" :aria-busy="usageLoading">
              <thead>
                <tr>
                  <th scope="col">Date</th>
                  <th scope="col">Action</th>
                  <th scope="col">Crédits</th>
                  <th scope="col">État</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in usage" :key="item.id">
                  <td class="text-nowrap small" data-label="Date">{{ academyDateTime(item.created_at) }}</td>
                  <td class="stack-title">
                    {{ item.action_label || aiActionLabel(item.action) }}
                    <small v-if="item.target_label" class="d-block text-muted">{{ item.target_label }}</small>
                  </td>
                  <td class="text-nowrap" data-label="Crédits">
                    <span v-if="item.status === 'refunded'">
                      0 crédit <small class="text-muted">({{ plural(item.credits, 'rendu') }})</small>
                    </span>
                    <span v-else>{{ plural(item.credits, 'crédit') }}</span>
                  </td>
                  <td data-label="État">
                    <span class="badge" :class="item.status === 'succeeded' ? 'bg-success' : 'bg-secondary'">
                      {{ item.status_label || (item.status === 'succeeded' ? 'Réussie' : 'Échouée, crédits rendus') }}
                    </span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <nav v-if="pageCount > 1" class="usage-pager" aria-label="Pages de l’historique">
            <button type="button" class="btn btn-cancel btn-sm" :disabled="usagePage <= 1 || usageLoading" @click="loadUsage(usagePage - 1)">
              <i class="bi bi-chevron-left" aria-hidden="true"></i> Précédent
            </button>
            <span>Page {{ usagePage }} sur {{ pageCount }}</span>
            <button type="button" class="btn btn-cancel btn-sm" :disabled="usagePage >= pageCount || usageLoading" @click="loadUsage(usagePage + 1)">
              Suivant <i class="bi bi-chevron-right" aria-hidden="true"></i>
            </button>
          </nav>
        </div>
      </section>
    </template>

    <PaymentModal
      :open="!!payTarget"
      :target="payTarget"
      @close="payTarget = null"
      @paid="onPaid"
      @continue="payTarget = null"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import PageLoader from '../../../components/ui/PageLoader.vue'
import PaymentModal, { type PaymentTarget } from '../../../components/payment/PaymentModal.vue'
import { useAiStore } from '../../../stores/aiAssistant'
import {
  AI_USAGE_PAGE_SIZE,
  academyDate,
  academyDateTime,
  aiActionLabel,
  fcfa,
  getAiPlans,
  getAiUsage,
  type AiPlan,
  type AiUsageItem,
} from '../../../services/api/ai'
import { getApiErrorMessage } from '../../../services/api/errors'
import { plural, pluralWord } from '../../../services/ui/plural'

const ai = useAiStore()
const account = computed(() => ai.account)

const loading = ref(true)
const loadError = ref('')
const plans = ref<AiPlan[]>([])
const plansError = ref('')
const usage = ref<AiUsageItem[]>([])
const usageCount = ref(0)
const usagePage = ref(1)
const usageLoading = ref(false)
const usageError = ref('')
const pageCount = computed(() => Math.max(1, Math.ceil(usageCount.value / AI_USAGE_PAGE_SIZE)))

const loadPlans = async () => {
  plansError.value = ''
  try {
    plans.value = await getAiPlans()
  } catch (err) {
    plansError.value = getApiErrorMessage(err, 'Impossible de charger les abonnements. Réessayez dans un instant.')
  }
}

const loadUsage = async (page = 1) => {
  usageLoading.value = true
  usageError.value = ''
  try {
    const result = await getAiUsage(page)
    usage.value = result.results
    usageCount.value = result.count
    usagePage.value = page
  } catch (err) {
    usageError.value = getApiErrorMessage(err, 'Impossible de charger l’historique. Réessayez dans un instant.')
  } finally {
    usageLoading.value = false
  }
}

const loadAll = async () => {
  loading.value = true
  loadError.value = ''
  await ai.refresh()
  if (ai.state === 'error') {
    loadError.value = 'Impossible de charger vos crédits. Vérifiez votre connexion puis réessayez.'
  } else if (ai.state === 'ready') {
    await Promise.all([loadPlans(), loadUsage(1)])
  }
  loading.value = false
}
onMounted(loadAll)

// ── Achat (fenêtre de paiement commune) ──
const payTarget = ref<PaymentTarget | null>(null)
const buy = (plan: AiPlan) => {
  payTarget.value = {
    kind: 'ai_plan',
    id: plan.id,
    title: plan.name,
    price: plan.price,
    currency: 'FCFA',
    detail: {
      label: 'Crédits',
      value: `${plural(plan.credits, 'crédit')}, ${pluralWord(plan.credits, 'valable', 'valables')} ${plural(plan.validity_days, 'jour')}`,
    },
  }
}
// Paiement confirmé : solde, abonnements achetés et historique relus.
const onPaid = async () => {
  await ai.refresh()
  await loadUsage(usagePage.value)
}
</script>

<style scoped lang="scss">
@use '../admin/admin-buttons';

$ai: #6d28d9;

.ai-credits-page { max-width: 1100px; margin: 0 auto; }
.page-title { font-size: 1.75rem; font-weight: 700; color: #1a2332; }
.page-subtitle { color: #6b7280; font-size: 0.95rem; }
.section-title { font-size: 1.05rem; font-weight: 700; color: #1a2332; margin-bottom: 0.9rem; }
.app-card { border: 1px solid #e7edf5; border-radius: 12px; box-shadow: none; }
.table { margin-bottom: 0; }
.table thead th { background: #f8fafc; color: #4b5563; font-size: 0.8rem; font-weight: 600; border-bottom: 1px solid #e7edf5; }
.badge { padding: 0.4rem 0.7rem; font-weight: 600; }

.balance-card { background: linear-gradient(135deg, #f7f4ff, #ffffff); border-color: rgba($ai, 0.2); }
.balance-value { margin: 0; font-size: 2.4rem; font-weight: 800; color: $ai; line-height: 1.1; }
.balance-expiry { margin: 0.35rem 0 0; color: #374151; font-weight: 500; }
.balance-help { margin: 0.9rem 0 0; color: #6b7280; font-size: 0.86rem; max-width: 720px; }

.plans-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 16px; }
.plan-card .card-body { display: flex; flex-direction: column; height: 100%; }
.plan-name { font-size: 1.1rem; font-weight: 700; color: #1a2332; margin: 0 0 0.35rem; }
.plan-desc { color: #6b7280; font-size: 0.88rem; margin: 0 0 0.6rem; }
.plan-price { font-size: 1.5rem; font-weight: 800; color: #1a2332; margin: auto 0 0.4rem; }
.plan-facts {
  list-style: none; padding: 0; margin: 0 0 1rem;
  li { display: flex; align-items: center; gap: 0.45rem; color: #374151; font-size: 0.9rem; margin-bottom: 0.2rem; }
  i { color: $ai; }
}
.batch-expired td { color: #9ca3af; }
// Téléphone : chaque ligne devient une petite fiche (titre, puis « Libellé : valeur »).
@media (max-width: 767.98px) {
  .table-stack {
    thead { display: none; }
    tr { display: flex; flex-direction: column; padding: 0.75rem 0; border-bottom: 1px solid #e7edf5; }
    td { display: flex; justify-content: space-between; gap: 1rem; padding: 0.15rem 0; border: 0; }
    td[data-label]::before { content: attr(data-label); color: #6b7280; font-size: 0.82rem; font-weight: 500; }
    td.stack-title { display: block; order: -1; padding-bottom: 0.35rem; }
  }
}
.usage-pager {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 0.75rem;
  margin-top: 1rem; font-size: 0.88rem; color: #4b5563;
}
</style>
