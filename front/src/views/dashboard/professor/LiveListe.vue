<template>
  <div class="live-sessions-page">
    <!-- Page Header -->
    <div class="page-header mb-4">
      <div class="page-header-row">
        <div class="min-w-0">
          <h1 class="page-title mb-1">Sessions en direct</h1>
          <p class="page-subtitle mb-0">
            {{ isAdmin ? 'Toutes les sessions en direct de la plateforme.' : 'Programmez et animez vos sessions en direct.' }}
          </p>
          <RouterLink v-if="!isAdmin" to="/my-live-sessions" class="participant-link">
            <i class="bi bi-people me-1"></i>Voir les sessions auxquelles vous pouvez participer
          </RouterLink>
        </div>
        <RouterLink to="/live-session" class="btn btn-primary-custom new-session-btn">
          <i class="bi bi-plus-lg me-2"></i>Nouvelle session
        </RouterLink>
      </div>
    </div>

    <!-- Loading -->
    <div v-if="loading" class="text-center py-5">
      <div class="spinner-border text-primary" role="status">
        <span class="visually-hidden">Chargement...</span>
      </div>
      <p class="text-muted mt-3">Chargement des sessions...</p>
    </div>

    <!-- Error -->
    <div v-else-if="error" class="alert alert-danger d-flex align-items-center flex-wrap gap-2">
      <i class="bi bi-exclamation-triangle"></i>
      <span>{{ error }}</span>
      <button class="btn btn-sm btn-outline-danger ms-auto" @click="fetchSessions()">Réessayer</button>
    </div>

    <template v-else>
      <!-- Stats Strip -->
      <div class="stats-strip mb-4">
        <div class="stat-card">
          <div class="stat-icon" style="background: rgba(36,83,167,0.1);">
            <i class="bi bi-camera-video" style="color: #2453a7;"></i>
          </div>
          <div class="stat-info">
            <span class="stat-label">Total</span>
            <span class="stat-value">{{ counts.all }}</span>
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-icon" style="background: rgba(24,121,78,0.1);">
            <i class="bi bi-broadcast" style="color: #18794e;"></i>
          </div>
          <div class="stat-info">
            <span class="stat-label">En direct</span>
            <span class="stat-value">{{ counts.live }}</span>
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-icon" style="background: rgba(180,83,9,0.1);">
            <i class="bi bi-calendar-event" style="color: #b45309;"></i>
          </div>
          <div class="stat-info">
            <span class="stat-label">Programmées</span>
            <span class="stat-value">{{ counts.scheduled }}</span>
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-icon" style="background: rgba(107,114,128,0.1);">
            <i class="bi bi-check-circle" style="color: #6b7280;"></i>
          </div>
          <div class="stat-info">
            <span class="stat-label">Terminées</span>
            <span class="stat-value">{{ counts.ended }}</span>
          </div>
        </div>
      </div>

      <!-- Filter Tabs -->
      <div class="filter-tabs mb-4" role="tablist">
        <button
          v-for="tab in filterTabs"
          :key="tab.value"
          class="filter-tab"
          role="tab"
          :aria-selected="activeFilter === tab.value"
          :class="{ active: activeFilter === tab.value }"
          @click="selectFilter(tab.value)"
        >
          {{ tab.label }}
          <span v-if="tab.count > 0" class="filter-count">{{ tab.count }}</span>
        </button>
      </div>

      <div v-if="tabLoading" class="text-center py-4">
        <div class="spinner-border spinner-border-sm text-primary" role="status">
          <span class="visually-hidden">Chargement...</span>
        </div>
      </div>

      <!-- Sessions List -->
      <div class="sessions-list" v-else-if="sessions.length > 0">
        <div v-for="session in sessions" :key="session.id" class="session-card">
          <div class="session-card-left">
            <div class="session-status-indicator" :class="'status-' + session.status"></div>
            <div class="session-info">
              <div class="session-heading mb-1">
                <h5 class="session-title mb-0">{{ session.title }}</h5>
                <span class="status-badge" :class="'badge-' + session.status">
                  <i class="bi" :class="statusIcon(session.status)"></i>
                  {{ statusLabel(session.status) }}
                </span>
                <span v-if="isOverdue(session)" class="status-badge badge-overdue" title="L'heure prévue est passée et la session n'a pas été démarrée">
                  <i class="bi bi-exclamation-triangle"></i> Date dépassée
                </span>
              </div>
              <p class="session-desc mb-2" v-if="session.description">{{ session.description }}</p>
              <div class="session-meta">
                <span class="meta-item meta-course" :class="{ 'is-open': session.open_to_all }">
                  <i class="bi" :class="session.open_to_all ? 'bi-globe2' : 'bi-journal-bookmark'"></i>
                  <span>{{ liveSessionCourseLabel(session) }}</span>
                </span>
                <span class="meta-item">
                  <i class="bi bi-calendar3"></i>
                  <span>{{ formatDate(session.scheduled_for) }}</span>
                </span>
                <span class="meta-item" v-if="session.duration_minutes">
                  <i class="bi bi-clock"></i>
                  <span>{{ session.duration_minutes }} min</span>
                </span>
                <span class="meta-item" v-if="session.host">
                  <i class="bi bi-person"></i>
                  <span>{{ session.host.name }}</span>
                </span>
              </div>
            </div>
          </div>
          <div class="session-card-right">
            <div class="session-actions">
              <button
                v-if="session.status === 'scheduled'"
                class="btn btn-sm btn-success-custom"
                @click="startSession(session.id)"
                :disabled="actionLoading === session.id"
              >
                <i class="bi bi-play-fill me-1"></i>Démarrer
              </button>
              <button
                v-if="session.status === 'live'"
                class="btn btn-sm btn-danger-custom"
                @click="endSession(session.id)"
                :disabled="actionLoading === session.id"
              >
                <i class="bi bi-stop-fill me-1"></i>Terminer
              </button>
              <RouterLink
                v-if="session.status === 'live'"
                :to="`/live-session/${session.id}`"
                class="btn btn-sm btn-primary-custom"
              >
                <i class="bi bi-box-arrow-up-right me-1"></i>Rejoindre
              </RouterLink>
              <button
                v-if="session.status !== 'ended'"
                class="btn btn-sm btn-outline-custom"
                @click="copySessionLink(session)"
                title="Copier le lien à partager avec les participants"
                aria-label="Copier le lien à partager avec les participants"
              >
                <i class="bi bi-link-45deg"></i>
              </button>
              <button
                v-if="session.status === 'ended'"
                class="btn btn-sm btn-outline-custom"
                @click="rescheduleSession(session.id)"
                :disabled="actionLoading === session.id"
              >
                <i class="bi bi-arrow-repeat me-1"></i>Reprogrammer
              </button>
              <RouterLink
                v-if="session.status !== 'ended'"
                :to="`/live-session/${session.id}`"
                class="btn btn-sm btn-outline-custom"
                title="Ouvrir / modifier la session"
                aria-label="Ouvrir ou modifier la session"
              >
                <i class="bi bi-pencil"></i>
              </RouterLink>
              <RouterLink
                v-if="session.status === 'ended'"
                :to="`/live-session/${session.id}`"
                class="btn btn-sm btn-outline-custom"
              >
                <i class="bi bi-eye me-1"></i>Détails
              </RouterLink>
              <button
                class="btn btn-sm btn-outline-danger-custom"
                @click="deleteSession(session)"
                :disabled="actionLoading === session.id"
                title="Supprimer la session"
                aria-label="Supprimer la session"
              >
                <i class="bi bi-trash3"></i>
              </button>
            </div>
          </div>
        </div>

        <div v-if="sessions.length < total" class="text-center mt-2">
          <button class="btn btn-outline-custom show-more-btn" :disabled="loadingMore" @click="loadMore">
            <span v-if="loadingMore" class="spinner-border spinner-border-sm me-2"></span>
            Afficher plus ({{ sessions.length }} sur {{ total }})
          </button>
        </div>
      </div>

      <!-- Empty State -->
      <div v-else class="empty-state">
        <div class="empty-icon">
          <i class="bi bi-camera-video"></i>
        </div>
        <h3>{{ activeFilter === 'all' ? 'Aucune session programmée' : 'Aucune session ' + filterLabel }}</h3>
        <p class="text-muted">
          {{ activeFilter === 'all' ? 'Commencez par créer votre première session en direct.' : 'Aucune session ne correspond à ce filtre.' }}
        </p>
        <RouterLink v-if="activeFilter === 'all'" to="/live-session" class="btn btn-primary-custom">
          <i class="bi bi-plus-lg me-2"></i>Créer une session
        </RouterLink>
      </div>
    </template>

    <!-- Toast for copy feedback -->
    <div v-if="toastMessage" class="copy-toast">
      <i class="bi bi-check-circle me-2"></i>{{ toastMessage }}
    </div>

    <!-- Reschedule Modal -->
    <Teleport to="body">
      <div v-if="showRescheduleModal" class="modal-overlay" @click.self="closeRescheduleModal">
        <div class="modal-dialog-custom" role="dialog" aria-modal="true" aria-labelledby="reschedule-title">
          <div class="modal-header-custom">
            <h5 id="reschedule-title" class="modal-title-custom"><i class="bi bi-arrow-repeat me-2"></i>Reprogrammer la session</h5>
            <button class="modal-close-btn" aria-label="Fermer" @click="closeRescheduleModal">&times;</button>
          </div>
          <div class="modal-body-custom">
            <div class="form-group mb-3">
              <label class="form-label-custom" for="reschedule-date">Nouvelle date <span class="text-danger">*</span></label>
              <input id="reschedule-date" type="date" class="form-input-custom" :class="{ 'is-invalid': rescheduleError }" v-model="rescheduleForm.date" :min="todayLocal" required>
            </div>
            <div class="form-group mb-3">
              <label class="form-label-custom" for="reschedule-time">Nouvelle heure <span class="text-danger">*</span></label>
              <input id="reschedule-time" type="time" class="form-input-custom" :class="{ 'is-invalid': rescheduleError }" v-model="rescheduleForm.time" required>
            </div>
            <div class="form-group mb-3">
              <label class="form-label-custom" for="reschedule-duration">Durée (minutes) <span class="text-muted fw-normal">(facultatif)</span></label>
              <input id="reschedule-duration" type="number" class="form-input-custom" :class="{ 'is-invalid': rescheduleDurationError }" v-model.number="rescheduleForm.duration_minutes" :min="MIN_DURATION_MINUTES" :max="MAX_DURATION_MINUTES" placeholder="60">
              <div v-if="rescheduleDurationError" class="field-error-text mt-1" role="alert"><i class="bi bi-exclamation-circle me-1"></i>{{ rescheduleDurationError }}</div>
            </div>
            <div v-if="rescheduleError" class="field-error-text" role="alert"><i class="bi bi-exclamation-circle me-1"></i>{{ rescheduleError }}</div>
            <small class="text-muted">Heure de votre appareil. Une nouvelle session est créée et les étudiants sont prévenus par email.</small>
          </div>
          <div class="modal-footer-custom">
            <button class="btn btn-outline-custom" @click="closeRescheduleModal">Annuler</button>
            <button class="btn btn-primary-custom" @click="confirmReschedule" :disabled="!rescheduleForm.date || !rescheduleForm.time || rescheduleLoading">
              <span v-if="rescheduleLoading" class="spinner-border spinner-border-sm me-2"></span>
              Reprogrammer
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import {
  getManagedLiveSessions,
  updateLiveSessionStatus,
  deleteLiveSession as apiDeleteSession,
  rescheduleLiveSession,
  localDateTimeToIso,
  defaultLocalDateTime,
  isPastLocalDateTime,
  liveSessionCourseLabel,
  linkCopiedMessage,
  notificationFeedback,
  durationError,
  liveSessionPhase,
  MIN_DURATION_MINUTES,
  MAX_DURATION_MINUTES,
  PAST_DATE_MESSAGE,
} from '../../../services/api/liveSession'
import type { LiveSession, LiveSessionReschedulePayload, ManagedLiveSessionsPage } from '../../../types/api/liveSessionTypes'
import { UserRole } from '../../../types/api/userTypes'
import { useAuthStore } from '../../../stores/auth'
import { confirmAction, notifyError, notifySuccess } from '../../../services/ui/feedback'
import { getApiErrorMessage, getApiFieldErrors } from '../../../services/api/errors'

const PAGE_SIZE = 20

const authStore = useAuthStore()
const isAdmin = computed(() => authStore.hasMinRole(UserRole.ADMIN))

const sessions = ref<LiveSession[]>([])
const counts = ref<ManagedLiveSessionsPage['counts']>({ all: 0, scheduled: 0, live: 0, ended: 0 })
const total = ref(0)
const loading = ref(true)
const tabLoading = ref(false)
const loadingMore = ref(false)
const error = ref('')
const actionLoading = ref<number | null>(null)
const activeFilter = ref<'all' | 'live' | 'scheduled' | 'ended'>('all')
const toastMessage = ref('')

const filterTabs = computed(() => [
  { label: 'Toutes', value: 'all' as const, count: counts.value.all },
  { label: 'En direct', value: 'live' as const, count: counts.value.live },
  { label: 'Programmées', value: 'scheduled' as const, count: counts.value.scheduled },
  { label: 'Terminées', value: 'ended' as const, count: counts.value.ended },
])

const filterLabel = computed(() => {
  const tab = filterTabs.value.find(t => t.value === activeFilter.value)
  return tab ? tab.label.toLowerCase() : ''
})

const statusLabel = (status: string) => {
  switch (status) {
    case 'live': return 'En direct'
    case 'scheduled': return 'Programmée'
    case 'ended': return 'Terminée'
    default: return status
  }
}

const statusIcon = (status: string) => {
  switch (status) {
    case 'live': return 'bi-broadcast'
    case 'scheduled': return 'bi-calendar-event'
    case 'ended': return 'bi-check-circle'
    default: return 'bi-circle'
  }
}

// A scheduled session whose time is over but that was never started.
const isOverdue = (session: LiveSession) =>
  session.status === 'scheduled' && new Date(session.scheduled_for).getTime() < Date.now()

// ISO dates from the API (UTC) are displayed in the browser's local time.
const formatDate = (date: string) => new Date(date).toLocaleString('fr-FR', {
  weekday: 'short',
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit'
})

const showToast = (message: string) => {
  toastMessage.value = message
  setTimeout(() => { toastMessage.value = '' }, 2500)
}

// Pages de la liste de gestion (les sessions animées ; toutes pour un admin).
const statusParam = () => (activeFilter.value === 'all' ? undefined : activeFilter.value)

const applyPage = (page: ManagedLiveSessionsPage) => {
  counts.value = page.counts
  total.value = page.count
}

/** Recharge la liste depuis le début (au moins autant de sessions qu'affichées). */
const fetchSessions = async (keep = PAGE_SIZE) => {
  error.value = ''
  const rows: LiveSession[] = []
  try {
    for (let skip = 0; skip < Math.max(keep, PAGE_SIZE); skip += PAGE_SIZE) {
      const page = await getManagedLiveSessions({ status: statusParam(), skip, limit: PAGE_SIZE })
      applyPage(page)
      rows.push(...page.results)
      if (page.results.length < PAGE_SIZE) break
    }
    sessions.value = rows
  } catch (err) {
    error.value = getApiErrorMessage(err, 'Impossible de charger les sessions.')
  }
}

const reload = () => fetchSessions(sessions.value.length)

const loadMore = async () => {
  loadingMore.value = true
  try {
    const page = await getManagedLiveSessions({ status: statusParam(), skip: sessions.value.length, limit: PAGE_SIZE })
    applyPage(page)
    const known = new Set(sessions.value.map(s => s.id))
    sessions.value = [...sessions.value, ...page.results.filter(s => !known.has(s.id))]
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'Impossible de charger la suite des sessions.'))
  } finally {
    loadingMore.value = false
  }
}

const selectFilter = (value: typeof activeFilter.value) => {
  if (activeFilter.value === value) return
  activeFilter.value = value
}

watch(activeFilter, async () => {
  tabLoading.value = true
  await fetchSessions()
  tabLoading.value = false
})

const startSession = async (sessionId: number) => {
  actionLoading.value = sessionId
  try {
    await updateLiveSessionStatus(sessionId, 'live')
    notifySuccess('Session démarrée : cliquez sur « Rejoindre » pour l’animer.')
    await reload()
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'La session n’a pas pu être démarrée.'))
  } finally {
    actionLoading.value = null
  }
}

const endSession = async (sessionId: number) => {
  const ok = await confirmAction({
    title: 'Terminer cette session ?',
    text: 'Les participants seront déconnectés de la visioconférence et elle ne pourra plus être rejointe ; vous pourrez la reprogrammer.',
    confirmText: 'Terminer',
    danger: true,
  })
  if (!ok) return
  actionLoading.value = sessionId
  try {
    await updateLiveSessionStatus(sessionId, 'ended')
    notifySuccess('Session terminée.')
    await reload()
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'La session n’a pas pu être terminée.'))
  } finally {
    actionLoading.value = null
  }
}

const deleteSession = async (session: LiveSession) => {
  // Une session à venir est annulée : les étudiants en sont prévenus par email.
  const upcoming = session.status === 'scheduled' && liveSessionPhase(session) === 'upcoming'
  const ok = await confirmAction({
    title: 'Supprimer cette session ?',
    text: upcoming
      ? 'Elle sera supprimée définitivement et les étudiants seront prévenus de l’annulation par email.'
      : 'Elle sera supprimée définitivement, avec ses données de présence.',
    confirmText: 'Supprimer',
    danger: true,
  })
  if (!ok) return
  actionLoading.value = session.id
  try {
    const deleted = await apiDeleteSession(session.id)
    const feedback = notificationFeedback('deleted', deleted?.notification)
    if (feedback.ok) notifySuccess(feedback.message)
    else notifyError(feedback.message)
    await reload()
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'La session n’a pas pu être supprimée.'))
  } finally {
    actionLoading.value = null
  }
}

// The link shared with the participants opens the students' page, where they
// join the session (the trainer's page /live-session/:id is not theirs).
const copySessionLink = async (session: LiveSession) => {
  try {
    await navigator.clipboard.writeText(`${window.location.origin}/my-live-sessions?session=${session.id}`)
    showToast(linkCopiedMessage(session))
  } catch {
    notifyError('Le lien n’a pas pu être copié.')
  }
}

// Modal state
const showRescheduleModal = ref(false)
const rescheduleTargetId = ref<number | null>(null)
const rescheduleLoading = ref(false)
const rescheduleError = ref('')
const rescheduleDurationError = ref('')
const rescheduleForm = ref<{ date: string; time: string; duration_minutes: number | '' | null }>({ date: '', time: '', duration_minutes: null })
const todayLocal = computed(() => defaultLocalDateTime(0).date)

// Les erreurs disparaissent dès que l'on corrige le champ concerné.
watch(() => [rescheduleForm.value.date, rescheduleForm.value.time], () => { rescheduleError.value = '' })
watch(() => rescheduleForm.value.duration_minutes, () => { rescheduleDurationError.value = '' })

const rescheduleSession = (sessionId: number) => {
  rescheduleTargetId.value = sessionId
  const def = defaultLocalDateTime(60)
  const original = sessions.value.find(s => s.id === sessionId)
  rescheduleForm.value = { date: def.date, time: def.time, duration_minutes: original?.duration_minutes || null }
  rescheduleError.value = ''
  rescheduleDurationError.value = ''
  showRescheduleModal.value = true
}

const closeRescheduleModal = () => {
  showRescheduleModal.value = false
  rescheduleTargetId.value = null
}

const confirmReschedule = async () => {
  if (!rescheduleTargetId.value || !rescheduleForm.value.date || !rescheduleForm.value.time) return
  rescheduleError.value = ''
  rescheduleDurationError.value = durationError(rescheduleForm.value.duration_minutes)
  if (isPastLocalDateTime(rescheduleForm.value.date, rescheduleForm.value.time)) {
    rescheduleError.value = PAST_DATE_MESSAGE
  }
  if (rescheduleError.value || rescheduleDurationError.value) return
  rescheduleLoading.value = true
  try {
    const payload: LiveSessionReschedulePayload = {
      scheduled_for: localDateTimeToIso(rescheduleForm.value.date, rescheduleForm.value.time),
    }
    if (rescheduleForm.value.duration_minutes) payload.duration_minutes = Number(rescheduleForm.value.duration_minutes)
    // The API creates a new session (the ended one stays in the history).
    const created = await rescheduleLiveSession(rescheduleTargetId.value, payload)
    const feedback = notificationFeedback('rescheduled', created.notification)
    if (feedback.ok) notifySuccess(feedback.message)
    else notifyError(feedback.message)
    closeRescheduleModal()
    await reload()
  } catch (err) {
    const fields = getApiFieldErrors(err)
    rescheduleDurationError.value = fields.duration_minutes || ''
    rescheduleError.value = fields.scheduled_for
      || (rescheduleDurationError.value ? '' : getApiErrorMessage(err, 'La session n’a pas pu être reprogrammée.'))
  } finally {
    rescheduleLoading.value = false
  }
}

onMounted(async () => {
  await fetchSessions()
  loading.value = false
})
</script>

<style scoped lang="scss">
.live-sessions-page {
  max-width: 1100px;
  margin: 0 auto;
}

.page-title {
  font-size: 1.75rem;
  font-weight: 700;
  color: #1a2332;
}

.page-subtitle {
  color: #6b7280;
  font-size: 0.95rem;
}

.page-header-row {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 1rem;
}

.min-w-0 { min-width: 0; }

.new-session-btn {
  flex-shrink: 0;
  white-space: nowrap;
}

.participant-link {
  display: inline-flex;
  align-items: center;
  margin-top: 0.4rem;
  font-size: 0.85rem;
  color: #2453a7;
  text-decoration: none;
  &:hover { text-decoration: underline; }
}

.show-more-btn {
  padding: 0.45rem 1.1rem;
}

// Buttons
.btn-primary-custom {
  background: #2453a7;
  color: #fff;
  border: none;
  border-radius: 8px;
  padding: 0.5rem 1.2rem;
  font-weight: 500;
  font-size: 0.875rem;
  transition: background 0.2s;
  &:hover { background: #1a3f8a; color: #fff; }
}

.btn-success-custom {
  background: #18794e;
  color: #fff;
  border: none;
  border-radius: 6px;
  padding: 0.35rem 0.9rem;
  font-weight: 500;
  font-size: 0.8rem;
  &:hover { background: #126b42; color: #fff; }
}

.btn-danger-custom {
  background: #dc2626;
  color: #fff;
  border: none;
  border-radius: 6px;
  padding: 0.35rem 0.9rem;
  font-weight: 500;
  font-size: 0.8rem;
  &:hover { background: #b91c1c; color: #fff; }
}

.btn-outline-custom {
  background: transparent;
  border: 1px solid #e7edf5;
  color: #4b5563;
  border-radius: 6px;
  padding: 0.35rem 0.6rem;
  font-size: 0.8rem;
  &:hover { background: #f6f8fc; border-color: #2453a7; color: #2453a7; }
}

.btn-outline-danger-custom {
  background: transparent;
  border: 1px solid #fecaca;
  color: #dc2626;
  border-radius: 6px;
  padding: 0.35rem 0.6rem;
  font-size: 0.8rem;
  &:hover { background: #fef2f2; }
}

// Stats Strip
.stats-strip {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 1rem;
}

.stat-card {
  background: #fff;
  border: 1px solid #e7edf5;
  border-radius: 12px;
  padding: 1rem 1.2rem;
  display: flex;
  align-items: center;
  gap: 0.9rem;
}

.stat-icon {
  width: 42px;
  height: 42px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 1.2rem;
  flex-shrink: 0;
}

.stat-info {
  display: flex;
  flex-direction: column;
}

.stat-label {
  font-size: 0.78rem;
  color: #6b7280;
  line-height: 1.2;
}

.stat-value {
  font-size: 1.4rem;
  font-weight: 700;
  color: #1a2332;
}

// Filter Tabs
.filter-tabs {
  display: flex;
  gap: 0.5rem;
  border-bottom: 1px solid #e7edf5;
  padding-bottom: 0;
}

.filter-tab {
  background: none;
  border: none;
  white-space: nowrap;
  flex-shrink: 0;
  padding: 0.6rem 1rem;
  font-size: 0.875rem;
  color: #6b7280;
  cursor: pointer;
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
  transition: all 0.2s;
  display: flex;
  align-items: center;
  gap: 0.4rem;

  &:hover { color: #2453a7; }

  &.active {
    color: #2453a7;
    font-weight: 600;
    border-bottom-color: #2453a7;
  }
}

.filter-count {
  background: #e7edf5;
  color: #4b5563;
  font-size: 0.7rem;
  padding: 0.1rem 0.4rem;
  border-radius: 9px;
  font-weight: 600;

  .active & {
    background: rgba(36,83,167,0.12);
    color: #2453a7;
  }
}

// Session Cards
.sessions-list {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  margin-top: 1.25rem;
}

.session-card {
  background: #fff;
  border: 1px solid #e7edf5;
  border-radius: 12px;
  padding: 1.2rem 1.5rem;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 1rem;
  transition: box-shadow 0.2s, border-color 0.2s;

  &:hover {
    box-shadow: 0 2px 12px rgba(36,83,167,0.08);
    border-color: #d0d9e8;
  }
}

.session-card-left {
  display: flex;
  align-items: flex-start;
  gap: 1rem;
  flex: 1;
  min-width: 0;
}

.session-status-indicator {
  width: 4px;
  border-radius: 4px;
  min-height: 50px;
  align-self: stretch;
  flex-shrink: 0;

  &.status-live { background: #18794e; }
  &.status-scheduled { background: #b45309; }
  &.status-ended { background: #9ca3af; }
}

.session-info {
  flex: 1;
  min-width: 0;
}

.session-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
}

.session-title {
  font-size: 1rem;
  font-weight: 600;
  color: #1a2332;
  overflow-wrap: anywhere;
}

.session-desc {
  font-size: 0.85rem;
  color: #6b7280;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  font-size: 0.72rem;
  font-weight: 600;
  padding: 0.2rem 0.55rem;
  border-radius: 6px;
  white-space: nowrap;

  &.badge-live {
    background: rgba(24,121,78,0.1);
    color: #18794e;
  }
  &.badge-scheduled {
    background: rgba(180,83,9,0.1);
    color: #b45309;
  }
  &.badge-ended {
    background: rgba(107,114,128,0.1);
    color: #6b7280;
  }
  &.badge-overdue {
    background: rgba(220,38,38,0.08);
    color: #b42318;
  }
}

.session-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 0.35rem 1rem;
}

.meta-item {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  font-size: 0.8rem;
  color: #6b7280;
  min-width: 0;
  overflow-wrap: anywhere;

  .bi { font-size: 0.85rem; flex-shrink: 0; }
}

.meta-course {
  color: #2453a7;
  font-weight: 500;
  &.is-open { color: #18794e; }
}

.session-card-right {
  flex-shrink: 0;
}

.session-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  align-items: center;
  gap: 0.4rem;
}

// Empty State
.empty-state {
  text-align: center;
  padding: 4rem 2rem;
}

.empty-icon {
  width: 80px;
  height: 80px;
  border-radius: 50%;
  background: rgba(36,83,167,0.08);
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0 auto 1.5rem;

  .bi { font-size: 2rem; color: #2453a7; }
}

.empty-state h3 {
  font-size: 1.2rem;
  font-weight: 600;
  color: #1a2332;
  margin-bottom: 0.5rem;
}

// Toast
.copy-toast {
  position: fixed;
  bottom: 2rem;
  right: 2rem;
  background: #1a2332;
  color: #fff;
  padding: 0.7rem 1.3rem;
  border-radius: 10px;
  font-size: 0.875rem;
  box-shadow: 0 4px 16px rgba(0,0,0,0.15);
  z-index: 9999;
  animation: fadeInUp 0.3s ease;
}

@keyframes fadeInUp {
  from { opacity: 0; transform: translateY(10px); }
  to { opacity: 1; transform: translateY(0); }
}

// Responsive
@media (max-width: 768px) {
  .stats-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.6rem; }
  .stat-card { padding: 0.75rem; gap: 0.6rem; min-width: 0; }
  .stat-icon { width: 36px; height: 36px; font-size: 1rem; }
  .session-card { flex-direction: column; align-items: stretch; padding: 1rem; }
  .session-card-right { width: 100%; }
  .session-actions { justify-content: flex-start; }
  .session-desc { white-space: normal; }
  .filter-tabs { overflow-x: auto; flex-wrap: nowrap; }
  .filter-tab { padding: 0.6rem 0.75rem; }
}

@media (max-width: 576px) {
  // Les quatre onglets restent visibles : deux par ligne.
  .filter-tabs { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.4rem; border-bottom: none; overflow: visible; }
  .filter-tab {
    justify-content: center; margin-bottom: 0; border: 1px solid #e7edf5; border-radius: 8px; background: #fff;
    &.active { border-color: #2453a7; background: rgba(36,83,167,0.06); }
  }
  .page-header-row { flex-direction: column; align-items: stretch; }
  .new-session-btn { align-self: flex-start; }
  .page-title { font-size: 1.45rem; }
  .copy-toast { left: 1rem; right: 1rem; bottom: 1rem; }
}

// Reschedule Modal
.modal-overlay {
  position: fixed;
  top: 0; left: 0; right: 0; bottom: 0;
  padding: 1rem;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 10000;
  animation: fadeIn 0.2s ease;
}

.modal-dialog-custom {
  background: #fff;
  border-radius: 16px;
  width: 100%;
  max-width: 440px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.2);
  overflow: hidden;
  animation: slideUp 0.25s ease;
}

.modal-header-custom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 1.2rem 1.5rem;
  border-bottom: 1px solid #e7edf5;
}

.modal-title-custom {
  font-size: 1.05rem;
  font-weight: 700;
  color: #1a2332;
  margin: 0;
}

.modal-close-btn {
  background: none;
  border: none;
  font-size: 1.5rem;
  color: #6b7280;
  cursor: pointer;
  line-height: 1;
  &:hover { color: #1a2332; }
}

.modal-body-custom {
  padding: 1.5rem;
}

.modal-footer-custom {
  display: flex;
  gap: 0.75rem;
  justify-content: flex-end;
  padding: 1rem 1.5rem;
  border-top: 1px solid #e7edf5;
}

.form-label-custom {
  font-size: 0.85rem;
  font-weight: 600;
  color: #374151;
  margin-bottom: 0.35rem;
  display: block;
}

.form-input-custom {
  width: 100%;
  padding: 0.55rem 0.9rem;
  border: 1px solid #e7edf5;
  border-radius: 8px;
  font-size: 0.875rem;
  color: #1a2332;
  background: #fafbfd;
  &:focus { outline: none; border-color: #2453a7; box-shadow: 0 0 0 3px rgba(36,83,167,0.08); }
}

.field-error-text {
  color: #b42318;
  font-size: 0.82rem;
  font-weight: 500;
  margin-bottom: 0.5rem;
}

@keyframes fadeIn {
  from { opacity: 0; }
  to { opacity: 1; }
}

@keyframes slideUp {
  from { opacity: 0; transform: translateY(20px); }
  to { opacity: 1; transform: translateY(0); }
}
</style>