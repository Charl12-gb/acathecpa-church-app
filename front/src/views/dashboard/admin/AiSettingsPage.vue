<template>
  <div class="ai-settings-page">
    <div class="page-header mb-4">
      <h1 class="page-title mb-1">Assistant IA</h1>
      <p class="page-subtitle mb-0">
        Abonnements vendus aux professeurs et à l’administration, coût en crédits de chaque action de Claude, et suivi.
      </p>
    </div>

    <div v-if="ai.state === 'ready' && ai.account && !ai.account.configured" class="alert alert-info d-flex gap-2" role="status">
      <i class="bi bi-info-circle-fill" aria-hidden="true"></i>
      <span>
        L’assistant IA n’est pas encore disponible : la clé du service Claude n’est pas configurée sur le serveur.
        Les abonnements ne peuvent pas être achetés tant qu’elle manque.
      </span>
    </div>

    <ul class="nav nav-tabs ai-tabs mb-4" role="tablist">
      <li v-for="t in TABS" :key="t.id" class="nav-item" role="presentation">
        <button
          :id="`ai-tab-${t.id}`"
          type="button"
          class="nav-link"
          :class="{ active: tab === t.id }"
          role="tab"
          :aria-selected="tab === t.id"
          :aria-controls="`ai-panel-${t.id}`"
          @click="tab = t.id"
        >
          <i class="bi me-1" :class="t.icon" aria-hidden="true"></i>{{ t.label }}
        </button>
      </li>
    </ul>

    <!-- ═══ Abonnements ═══ -->
    <section v-show="tab === 'plans'" id="ai-panel-plans" role="tabpanel" aria-labelledby="ai-tab-plans">
      <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <p class="text-muted mb-0 small">
          Un abonnement donne des crédits valables un certain nombre de jours. Rien n’est gratuit : il faut avoir payé pour
          utiliser Claude.
        </p>
        <button type="button" class="btn btn-primary-custom" @click="openCreate">
          <i class="bi bi-plus-lg me-2" aria-hidden="true"></i>Nouvel abonnement
        </button>
      </div>
      <div class="card app-card">
        <div class="card-body">
          <div v-if="plansLoading" class="text-center py-4 text-muted">
            <div class="spinner-border spinner-border-sm me-2"></div> Chargement…
          </div>
          <div v-else-if="plansError" class="alert alert-danger mb-0">{{ plansError }}</div>
          <div v-else-if="!plans.length" class="empty-state">
            <div class="empty-icon"><i class="bi bi-stars"></i></div>
            <h3>Aucun abonnement</h3>
            <p class="text-muted mb-0">Créez le premier abonnement : nom, prix, crédits et durée.</p>
          </div>
          <div v-else class="table-responsive">
            <table class="table table-hover align-middle table-stack">
              <thead>
                <tr>
                  <th scope="col">Nom</th>
                  <th scope="col">Prix</th>
                  <th scope="col">Crédits</th>
                  <th scope="col">Durée</th>
                  <th scope="col">Actif</th>
                  <th scope="col">Achats</th>
                  <th scope="col" class="text-end">Actions</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="plan in plans" :key="plan.id" :class="{ 'plan-off': !plan.is_active }">
                  <td class="fw-semibold text-break stack-title">
                    {{ plan.name }}
                    <small v-if="plan.description" class="d-block fw-normal text-muted">{{ plan.description }}</small>
                  </td>
                  <td class="text-nowrap" data-label="Prix">{{ fcfa(plan.price) }}</td>
                  <td class="text-nowrap" data-label="Crédits">{{ plan.credits.toLocaleString('fr-FR') }}</td>
                  <td class="text-nowrap" data-label="Durée">{{ plural(plan.validity_days, 'jour') }}</td>
                  <td data-label="Actif">
                    <div class="form-check form-switch mb-0">
                      <input
                        :id="`plan-active-${plan.id}`"
                        class="form-check-input"
                        type="checkbox"
                        role="switch"
                        :checked="plan.is_active"
                        :disabled="toggling === plan.id"
                        @change="toggleActive(plan)"
                      >
                      <label class="form-check-label small" :for="`plan-active-${plan.id}`">
                        {{ plan.is_active ? 'Proposé' : 'Désactivé' }}
                      </label>
                    </div>
                  </td>
                  <td class="text-nowrap" data-label="Achats">{{ plan.purchases_count }}</td>
                  <td class="text-end text-nowrap stack-actions">
                    <div class="action-group">
                      <button type="button" class="btn btn-sm btn-outline-custom" title="Modifier"
                        :aria-label="`Modifier l’abonnement ${plan.name}`" @click="openEdit(plan)">
                        <i class="bi bi-pencil"></i>
                      </button>
                      <button type="button" class="btn btn-sm btn-outline-danger-custom" title="Supprimer"
                        :aria-label="`Supprimer l’abonnement ${plan.name}`" @click="removePlan(plan)">
                        <i class="bi bi-trash"></i>
                      </button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>

    <!-- ═══ Coûts des actions ═══ -->
    <section v-show="tab === 'costs'" id="ai-panel-costs" role="tabpanel" aria-labelledby="ai-tab-costs">
      <div class="card app-card">
        <div class="card-body">
          <p class="text-muted small">
            Nombre de crédits débités pour chaque action de Claude (au moins 1 crédit : rien n’est gratuit).
            Les crédits ne sont débités que si Claude répond.
          </p>
          <div v-if="costsLoading" class="text-center py-4 text-muted">
            <div class="spinner-border spinner-border-sm me-2"></div> Chargement…
          </div>
          <div v-else-if="costsLoadError" class="alert alert-danger mb-0">{{ costsLoadError }}</div>
          <form v-else novalidate @submit.prevent="saveCosts">
            <div v-if="costsError" class="alert alert-danger py-2" role="alert">{{ costsError }}</div>
            <div class="table-responsive">
              <table class="table align-middle costs-table">
                <thead>
                  <tr><th scope="col">Action</th><th scope="col">Crédits</th></tr>
                </thead>
                <tbody>
                  <tr v-for="item in costs" :key="item.action">
                    <td><label :for="`cost-${item.action}`" class="mb-0">{{ item.label }}</label></td>
                    <td>
                      <input
                        :id="`cost-${item.action}`"
                        v-model.number="costDraft[item.action]"
                        type="number"
                        min="1"
                        max="1000"
                        step="1"
                        class="form-control cost-input"
                        :class="{ 'is-invalid': costInvalid(item.action) }"
                      >
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="d-flex justify-content-end mt-3">
              <button type="submit" class="btn btn-main" :disabled="costsSaving">
                <span v-if="costsSaving" class="spinner-border spinner-border-sm me-2"></span>
                Enregistrer les coûts
              </button>
            </div>
          </form>
        </div>
      </div>
    </section>

    <!-- ═══ Statistiques ═══ -->
    <section v-show="tab === 'stats'" id="ai-panel-stats" role="tabpanel" aria-labelledby="ai-tab-stats">
      <form class="card app-card mb-4" @submit.prevent="loadStats">
        <div class="card-body stats-period">
          <div>
            <label class="form-label" for="stats-from">Du</label>
            <DateFieldFr id="stats-from" v-model="statsFrom" :min-year="2026" :max-year="currentYear" />
          </div>
          <div>
            <label class="form-label" for="stats-to">Au</label>
            <DateFieldFr id="stats-to" v-model="statsTo" :min-year="2026" :max-year="currentYear" />
          </div>
          <button type="submit" class="btn btn-main" :disabled="statsLoading">
            <span v-if="statsLoading" class="spinner-border spinner-border-sm me-2"></span>Afficher
          </button>
        </div>
      </form>

      <div v-if="statsError" class="alert alert-danger">{{ statsError }}</div>
      <div v-else-if="statsLoading && !stats" class="text-center py-4 text-muted">
        <div class="spinner-border spinner-border-sm me-2"></div> Chargement…
      </div>
      <template v-else-if="stats">
        <div class="stats-grid mb-4">
          <div class="stat-tile"><span class="stat-label">Chiffre d’affaires</span><span class="stat-value">{{ fcfa(stats.revenue) }}</span></div>
          <div class="stat-tile"><span class="stat-label">Abonnements vendus</span><span class="stat-value">{{ stats.plans_sold.toLocaleString('fr-FR') }}</span></div>
          <div class="stat-tile"><span class="stat-label">Crédits vendus</span><span class="stat-value">{{ stats.credits_sold.toLocaleString('fr-FR') }}</span></div>
          <div class="stat-tile"><span class="stat-label">Crédits utilisés</span><span class="stat-value">{{ stats.credits_used.toLocaleString('fr-FR') }}</span></div>
          <div class="stat-tile"><span class="stat-label">Crédits expirés</span><span class="stat-value">{{ stats.credits_expired.toLocaleString('fr-FR') }}</span></div>
          <div class="stat-tile"><span class="stat-label">Demandes échouées</span><span class="stat-value">{{ stats.failed_requests.toLocaleString('fr-FR') }}</span></div>
          <div class="stat-tile">
            <span class="stat-label">Coût estimé de Claude</span>
            <span class="stat-value">{{ approxUsd(stats.estimated_cost_usd) }}</span>
          </div>
        </div>

        <div class="row g-4">
          <div class="col-lg-5">
            <div class="card app-card h-100">
              <div class="card-body">
                <h2 class="section-title">Demandes par action</h2>
                <table class="table align-middle mb-0">
                  <thead><tr><th scope="col">Action</th><th scope="col" class="text-end">Demandes</th></tr></thead>
                  <tbody>
                    <tr v-for="row in requestRows" :key="row.action">
                      <td>{{ row.label }}</td>
                      <td class="text-end">{{ row.count.toLocaleString('fr-FR') }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>
          <div class="col-lg-7">
            <div class="card app-card h-100">
              <div class="card-body">
                <h2 class="section-title">Plus gros utilisateurs</h2>
                <p v-if="!stats.users.length" class="text-muted mb-0">Personne n’a encore utilisé l’assistant sur cette période.</p>
                <div v-else class="table-responsive">
                  <table class="table align-middle mb-0 table-stack">
                    <thead>
                      <tr>
                        <th scope="col">Personne</th>
                        <th scope="col" class="text-end">Achetés</th>
                        <th scope="col" class="text-end">Utilisés</th>
                        <th scope="col" class="text-end">Solde</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="u in stats.users" :key="u.user_id">
                        <td class="text-break stack-title">
                          <span class="fw-semibold">{{ u.name || u.email }}</span>
                          <small v-if="u.name" class="d-block text-muted">{{ u.email }}</small>
                        </td>
                        <td class="text-end" data-label="Achetés">{{ u.credits_bought.toLocaleString('fr-FR') }}</td>
                        <td class="text-end" data-label="Utilisés">{{ u.credits_used.toLocaleString('fr-FR') }}</td>
                        <td class="text-end" data-label="Solde">{{ u.balance.toLocaleString('fr-FR') }}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </div>
        </div>
      </template>
    </section>

    <!-- Fenêtre : créer / modifier un abonnement -->
    <div v-if="showModal" class="modal-backdrop-custom" @click.self="closeModal">
      <div class="modal-card" role="dialog" aria-modal="true" aria-labelledby="plan-modal-title">
        <div class="modal-head">
          <h5 id="plan-modal-title">{{ editing ? 'Modifier l’abonnement' : 'Nouvel abonnement' }}</h5>
          <button type="button" class="btn-close" aria-label="Fermer" @click="closeModal"></button>
        </div>
        <form novalidate @submit.prevent="savePlan">
          <div class="modal-body-custom">
            <div v-if="formError" class="alert alert-danger py-2">{{ formError }}</div>
            <div v-if="editing && editing.purchases_count > 0" class="alert alert-info py-2 small">
              Déjà acheté {{ plural(editing.purchases_count, 'fois', 'fois') }} : les changements valent pour les prochains achats ;
              les crédits déjà achetés ne changent pas.
            </div>
            <div class="mb-3">
              <label class="form-label" for="plan-name">Nom <span class="text-danger">*</span></label>
              <input id="plan-name" v-model="form.name" type="text" class="form-control" maxlength="100"
                placeholder="Ex : Essentiel" :class="{ 'is-invalid': fieldErrors.name }">
              <div v-if="fieldErrors.name" class="invalid-feedback">{{ fieldErrors.name }}</div>
            </div>
            <div class="mb-3">
              <label class="form-label" for="plan-description">Description</label>
              <textarea id="plan-description" v-model="form.description" class="form-control" rows="2" maxlength="500"
                placeholder="Ex : Pour rédiger un cours complet et quelques articles" :class="{ 'is-invalid': fieldErrors.description }"></textarea>
              <div v-if="fieldErrors.description" class="invalid-feedback">{{ fieldErrors.description }}</div>
            </div>
            <div class="row g-3">
              <div class="col-sm-4">
                <label class="form-label" for="plan-price">Prix (FCFA) <span class="text-danger">*</span></label>
                <input id="plan-price" v-model.number="form.price" type="number" min="100" max="10000000" step="1"
                  class="form-control" :class="{ 'is-invalid': fieldErrors.price }">
                <div v-if="fieldErrors.price" class="invalid-feedback">{{ fieldErrors.price }}</div>
              </div>
              <div class="col-sm-4">
                <label class="form-label" for="plan-credits">Crédits <span class="text-danger">*</span></label>
                <input id="plan-credits" v-model.number="form.credits" type="number" min="1" max="100000" step="1"
                  class="form-control" :class="{ 'is-invalid': fieldErrors.credits }">
                <div v-if="fieldErrors.credits" class="invalid-feedback">{{ fieldErrors.credits }}</div>
              </div>
              <div class="col-sm-4">
                <label class="form-label" for="plan-days">Valable (jours) <span class="text-danger">*</span></label>
                <input id="plan-days" v-model.number="form.validity_days" type="number" min="1" max="730" step="1"
                  class="form-control" :class="{ 'is-invalid': fieldErrors.validity_days }">
                <div v-if="fieldErrors.validity_days" class="invalid-feedback">{{ fieldErrors.validity_days }}</div>
              </div>
            </div>
            <div class="row g-3 mt-1 align-items-end">
              <div class="col-sm-4">
                <label class="form-label" for="plan-order">Ordre d’affichage</label>
                <input id="plan-order" v-model.number="form.sort_order" type="number" min="0" step="1" class="form-control"
                  :class="{ 'is-invalid': fieldErrors.sort_order }">
                <div v-if="fieldErrors.sort_order" class="invalid-feedback">{{ fieldErrors.sort_order }}</div>
              </div>
              <div class="col-sm-8">
                <div class="form-check form-switch">
                  <input id="plan-active" v-model="form.is_active" class="form-check-input" type="checkbox" role="switch">
                  <label class="form-check-label" for="plan-active">Proposé à l’achat</label>
                </div>
              </div>
            </div>
          </div>
          <div class="modal-foot">
            <button type="button" class="btn btn-cancel" @click="closeModal">Annuler</button>
            <button type="submit" class="btn btn-main" :disabled="saving">
              <span v-if="saving" class="spinner-border spinner-border-sm me-2"></span>
              {{ editing ? 'Enregistrer' : 'Créer' }}
            </button>
          </div>
        </form>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import axios from 'axios'
import DateFieldFr from '../../../components/ui/DateFieldFr.vue'
import { useAiStore } from '../../../stores/aiAssistant'
import {
  AI_ACTION_LABELS,
  approxUsd,
  createAdminAiPlan,
  deleteAdminAiPlan,
  fcfa,
  getAdminAiCosts,
  getAdminAiPlans,
  getAdminAiStats,
  updateAdminAiCosts,
  updateAdminAiPlan,
  type AiActionCost,
  type AiActionKey,
  type AiAdminPlan,
  type AiAdminPlanPayload,
  type AiStats,
} from '../../../services/api/ai'
import { getApiErrorMessage, getApiFieldErrors } from '../../../services/api/errors'
import { confirmAction, notifyError, notifySuccess } from '../../../services/ui/feedback'
import { plural } from '../../../services/ui/plural'

type Tab = 'plans' | 'costs' | 'stats'
const TABS: Array<{ id: Tab; label: string; icon: string }> = [
  { id: 'plans', label: 'Abonnements', icon: 'bi-bag' },
  { id: 'costs', label: 'Coûts des actions', icon: 'bi-sliders' },
  { id: 'stats', label: 'Statistiques', icon: 'bi-graph-up' },
]
const tab = ref<Tab>('plans')

const ai = useAiStore()
const PLAN_LABELS = {
  name: 'Nom', description: 'Description', price: 'Prix', credits: 'Crédits',
  validity_days: 'Durée de validité', sort_order: 'Ordre d’affichage', is_active: 'Actif',
}

// ── Abonnements ──
const plans = ref<AiAdminPlan[]>([])
const plansLoading = ref(true)
const plansError = ref('')
const toggling = ref<number | null>(null)

const loadPlans = async () => {
  plansLoading.value = true
  plansError.value = ''
  try {
    plans.value = await getAdminAiPlans()
  } catch (err) {
    plansError.value = getApiErrorMessage(err, 'Impossible de charger les abonnements.')
  } finally {
    plansLoading.value = false
  }
}

const emptyForm = (): AiAdminPlanPayload => ({
  name: '', description: '', price: 5000, credits: 60, validity_days: 90, is_active: true, sort_order: 0,
})
const showModal = ref(false)
const editing = ref<AiAdminPlan | null>(null)
const form = ref<AiAdminPlanPayload>(emptyForm())
const saving = ref(false)
const formError = ref('')
const fieldErrors = ref<Record<string, string>>({})

const openCreate = () => {
  editing.value = null
  form.value = { ...emptyForm(), sort_order: plans.value.length }
  formError.value = ''
  fieldErrors.value = {}
  showModal.value = true
}
const openEdit = (plan: AiAdminPlan) => {
  editing.value = plan
  form.value = {
    name: plan.name, description: plan.description || '', price: plan.price, credits: plan.credits,
    validity_days: plan.validity_days, is_active: plan.is_active, sort_order: plan.sort_order,
  }
  formError.value = ''
  fieldErrors.value = {}
  showModal.value = true
}
const closeModal = () => { if (!saving.value) showModal.value = false }

const isInt = (value: unknown, min: number, max: number) =>
  Number.isInteger(value) && (value as number) >= min && (value as number) <= max

/** Mêmes bornes que l'API (vérifiées aussi par elle). */
const checkPlan = (): Record<string, string> => {
  const errors: Record<string, string> = {}
  const f = form.value
  if (!f.name.trim()) errors.name = 'Le nom est obligatoire.'
  if (!isInt(f.price, 100, 10_000_000)) errors.price = 'Un prix entier entre 100 et 10 000 000 FCFA.'
  if (!isInt(f.credits, 1, 100_000)) errors.credits = 'Un nombre entier entre 1 et 100 000.'
  if (!isInt(f.validity_days, 1, 730)) errors.validity_days = 'Entre 1 et 730 jours.'
  if (!isInt(f.sort_order, 0, 100_000)) errors.sort_order = 'Un nombre entier, 0 ou plus.'
  return errors
}

const savePlan = async () => {
  formError.value = ''
  fieldErrors.value = checkPlan()
  if (Object.keys(fieldErrors.value).length) return
  saving.value = true
  const payload = { ...form.value, name: form.value.name.trim(), description: form.value.description.trim() }
  try {
    if (editing.value) {
      const updated = await updateAdminAiPlan(editing.value.id, payload)
      plans.value = plans.value.map(p => (p.id === updated.id ? { ...p, ...updated } : p))
      notifySuccess('Abonnement enregistré.')
    } else {
      plans.value.push(await createAdminAiPlan(payload))
      notifySuccess('Abonnement créé.')
    }
    plans.value.sort((a, b) => a.sort_order - b.sort_order || a.price - b.price)
    showModal.value = false
  } catch (err) {
    fieldErrors.value = getApiFieldErrors(err)
    if (!Object.keys(fieldErrors.value).length) {
      formError.value = getApiErrorMessage(err, 'L’abonnement n’a pas pu être enregistré.', PLAN_LABELS)
    }
  } finally {
    saving.value = false
  }
}

const toggleActive = async (plan: AiAdminPlan) => {
  toggling.value = plan.id
  try {
    const updated = await updateAdminAiPlan(plan.id, { is_active: !plan.is_active })
    plans.value = plans.value.map(p => (p.id === plan.id ? { ...p, ...updated } : p))
    notifySuccess(updated.is_active ? 'Abonnement proposé à l’achat.' : 'Abonnement désactivé : il n’est plus proposé.')
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'L’abonnement n’a pas pu être modifié.'))
  } finally {
    toggling.value = null
  }
}

const removePlan = async (plan: AiAdminPlan) => {
  const confirmed = await confirmAction({
    title: `Supprimer l’abonnement « ${plan.name} » ?`,
    text: 'Un abonnement déjà acheté ne peut pas être supprimé : désactivez-le plutôt.',
    confirmText: 'Supprimer',
    danger: true,
  })
  if (!confirmed) return
  try {
    await deleteAdminAiPlan(plan.id)
    plans.value = plans.value.filter(p => p.id !== plan.id)
    notifySuccess('Abonnement supprimé.')
  } catch (err) {
    const purchased = axios.isAxiosError(err) && err.response?.status === 409
    const message = getApiErrorMessage(err, 'L’abonnement n’a pas pu être supprimé.')
    if (!purchased) {
      notifyError(message)
      return
    }
    // Refus 409 : le message de l'API, et la désactivation proposée.
    if (!plan.is_active) {
      notifyError(message)
      return
    }
    const deactivate = await confirmAction({
      title: message,
      text: `Désactiver « ${plan.name} » ? Il ne sera plus proposé à l’achat ; les crédits déjà achetés restent valables.`,
      confirmText: 'Désactiver',
      cancelText: 'Annuler',
    })
    if (deactivate) await toggleActive(plan)
  }
}

// ── Coûts des actions ──
const costs = ref<AiActionCost[]>([])
const costDraft = ref<Partial<Record<AiActionKey, number>>>({})
const costsLoading = ref(true)
const costsLoadError = ref('')
const costsError = ref('')
const costsSaving = ref(false)

const loadCosts = async () => {
  costsLoading.value = true
  costsLoadError.value = ''
  try {
    costs.value = await getAdminAiCosts()
    costDraft.value = Object.fromEntries(costs.value.map(c => [c.action, c.credits]))
  } catch (err) {
    costsLoadError.value = getApiErrorMessage(err, 'Impossible de charger les coûts.')
  } finally {
    costsLoading.value = false
  }
}
const costInvalid = (action: AiActionKey) => !isInt(costDraft.value[action], 1, 1000)

const saveCosts = async () => {
  costsError.value = ''
  if (costs.value.some(c => costInvalid(c.action))) {
    costsError.value = 'Chaque coût est un nombre entier entre 1 et 1 000 crédits (rien n’est gratuit).'
    return
  }
  costsSaving.value = true
  try {
    const saved = await updateAdminAiCosts(costDraft.value)
    if (Array.isArray(saved) && saved.length) {
      costs.value = saved
      costDraft.value = Object.fromEntries(saved.map(c => [c.action, c.credits]))
    }
    notifySuccess('Coûts enregistrés.')
    void ai.refresh() // les boutons de l'éditeur affichent les nouveaux coûts
  } catch (err) {
    costsError.value = getApiErrorMessage(err, 'Les coûts n’ont pas pu être enregistrés.')
  } finally {
    costsSaving.value = false
  }
}

// ── Statistiques ──
const pad = (n: number) => String(n).padStart(2, '0')
const isoDay = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
const today = new Date()
const currentYear = today.getFullYear()
// Par défaut : le mois en cours.
const statsFrom = ref(isoDay(new Date(today.getFullYear(), today.getMonth(), 1)))
const statsTo = ref(isoDay(today))
const stats = ref<AiStats | null>(null)
const statsLoading = ref(false)
const statsError = ref('')

const requestRows = computed(() => {
  const labels = new Map<string, string>(costs.value.map(c => [c.action, c.label]))
  const keys = Object.keys(AI_ACTION_LABELS) as AiActionKey[]
  return keys.map(action => ({
    action,
    label: labels.get(action) || AI_ACTION_LABELS[action],
    count: stats.value?.requests?.[action] ?? 0,
  }))
})

const loadStats = async () => {
  statsError.value = ''
  if (!statsFrom.value || !statsTo.value) {
    statsError.value = 'Choisissez une date de début et une date de fin.'
    return
  }
  if (statsFrom.value > statsTo.value) {
    statsError.value = 'La date de début doit précéder la date de fin.'
    return
  }
  statsLoading.value = true
  try {
    stats.value = await getAdminAiStats(statsFrom.value, statsTo.value)
  } catch (err) {
    statsError.value = getApiErrorMessage(err, 'Impossible de charger les statistiques.')
  } finally {
    statsLoading.value = false
  }
}

onMounted(() => {
  void ai.load()
  void loadPlans()
  void loadCosts()
  void loadStats()
})
</script>

<style scoped lang="scss">
@use './admin-buttons';

.ai-settings-page { max-width: 1100px; margin: 0 auto; }
.page-title { font-size: 1.75rem; font-weight: 700; color: #1a2332; }
.page-subtitle { color: #6b7280; font-size: 0.95rem; }
.section-title { font-size: 1.05rem; font-weight: 700; color: #1a2332; margin-bottom: 0.9rem; }
.ai-tabs {
  flex-wrap: nowrap;
  overflow-x: auto;
  .nav-link { white-space: nowrap; color: #4b5563; font-weight: 500; }
  .nav-link.active { color: #2453a7; font-weight: 600; }
}
.btn-primary-custom {
  background: #2453a7; color: #fff; border: none; border-radius: 8px;
  padding: 0.5rem 1.2rem; font-weight: 500; font-size: 0.875rem;
  &:hover { background: #1a3f8a; color: #fff; }
}
.btn-outline-custom {
  background: #fff; border: 1px solid #e7edf5; color: #4b5563; border-radius: 6px; font-size: 0.8rem;
  &:hover { background: #f6f8fc; border-color: #2453a7; color: #2453a7; }
}
.btn-outline-danger-custom {
  background: #fff; border: 1px solid #fecaca; color: #dc2626; border-radius: 6px; font-size: 0.8rem;
  &:hover { background: #fef2f2; color: #dc2626; }
}
.action-group { display: inline-flex; gap: 4px; }
.btn.btn-outline-custom,
.btn.btn-outline-danger-custom {
  width: 32px; height: 32px; padding: 0;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 0.85rem; box-shadow: none; transform: none;
}
.app-card { border: 1px solid #e7edf5; border-radius: 12px; box-shadow: none; }
.table { margin-bottom: 0; }
.table thead th { background: #f8fafc; color: #4b5563; font-size: 0.8rem; font-weight: 600; border-bottom: 1px solid #e7edf5; }
.plan-off td { color: #9ca3af; }
.form-check-input:checked { background-color: #2453a7; border-color: #2453a7; }
.costs-table { max-width: 560px; }
.cost-input { width: 110px; }
.empty-state { text-align: center; padding: 2.5rem 1.5rem; }

/* Téléphone : onglets à la largeur de l'écran, tableaux en cartes */
@media (max-width: 575.98px) {
  .ai-tabs {
    .nav-item { flex: 1 1 0; }
    .nav-link {
      width: 100%; height: 100%; white-space: normal; text-align: center;
      padding: 0.5rem 0.35rem; font-size: 0.85rem; line-height: 1.25;
    }
    .nav-link .bi { display: none; }
  }
  .table-stack {
    thead { display: none; }
    tr { display: flex; flex-direction: column; padding: 0.75rem 0; border-bottom: 1px solid #e7edf5; }
    td { display: flex; justify-content: space-between; align-items: center; gap: 1rem; padding: 0.15rem 0; border: 0; text-align: right; }
    td[data-label]::before { content: attr(data-label); color: #6b7280; font-size: 0.82rem; font-weight: 500; text-align: left; }
    td.stack-title { display: block; order: -1; padding-bottom: 0.35rem; text-align: left; }
    td.stack-actions { justify-content: flex-end; padding-top: 0.5rem; }
  }
}
.empty-icon {
  width: 72px; height: 72px; border-radius: 50%; background: rgba(36,83,167,0.08);
  display: flex; align-items: center; justify-content: center; margin: 0 auto 1.2rem;
  .bi { font-size: 1.8rem; color: #2453a7; }
}
.empty-state h3 { font-size: 1.15rem; font-weight: 600; color: #1a2332; margin-bottom: 0.4rem; }

.stats-period { display: flex; flex-wrap: wrap; align-items: flex-end; gap: 1rem 1.5rem; }
.stats-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 12px; }
.stat-tile {
  display: flex; flex-direction: column; gap: 4px;
  padding: 14px 16px; border: 1px solid #e7edf5; border-radius: 12px; background: #fff;
}
.stat-label { font-size: 0.8rem; color: #6b7280; font-weight: 500; }
.stat-value { font-size: 1.35rem; font-weight: 700; color: #1a2332; }

/* Fenêtre */
.modal-backdrop-custom {
  position: fixed; inset: 0; background: rgba(15,23,42,0.5); z-index: 1050;
  display: flex; align-items: center; justify-content: center; padding: 1rem;
}
.modal-card {
  background: #fff; border-radius: 14px; width: 100%; max-width: 560px;
  max-height: calc(100dvh - 2rem); overflow-y: auto;
  box-shadow: 0 20px 60px rgba(0,0,0,0.2);
}
.modal-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 1rem 1.25rem; border-bottom: 1px solid #eef2f7;
  h5 { margin: 0; font-weight: 700; color: #1a2332; }
}
.modal-body-custom { padding: 1.25rem; }
.modal-foot {
  display: flex; justify-content: flex-end; gap: 0.5rem;
  padding: 1rem 1.25rem; border-top: 1px solid #eef2f7;
}
</style>
