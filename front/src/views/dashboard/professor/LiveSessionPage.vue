<template>
  <!-- ======================== MEETING MODE ======================== -->
  <div v-if="inMeeting" class="meeting-container">
    <div class="meeting-topbar">
      <div class="meeting-info">
        <span class="meeting-title">{{ session?.title }}</span>
        <span class="meeting-separator">|</span>
        <span class="meeting-timer">{{ formatDuration(sessionDuration) }}</span>
      </div>
      <div class="meeting-topbar-right">
        <button class="meeting-topbar-btn" @click="copySessionLink">
          <i class="bi bi-link-45deg"></i>
          Copier le lien
        </button>
        <button class="meeting-topbar-btn meeting-topbar-btn-danger" @click="handleLeaveMeeting">
          <i class="bi bi-telephone-x-fill"></i>
          Quitter
        </button>
        <button
          v-if="canManage"
          class="meeting-topbar-btn meeting-topbar-btn-end"
          @click="handleEndMeeting"
        >
          <i class="bi bi-stop-circle-fill"></i>
          Terminer pour tous
        </button>
      </div>
    </div>

    <div class="meeting-body">
      <iframe
        v-if="meetingEmbedUrl"
        :src="meetingEmbedUrl"
        class="meeting-iframe"
        allow="camera; microphone; fullscreen; display-capture; autoplay; clipboard-write"
      ></iframe>
      <div v-else class="meeting-fallback">
        <i class="bi bi-camera-video-off"></i>
        <p>Impossible d'ouvrir la visioconférence.</p>
        <button class="meeting-topbar-btn" @click="handleLeaveMeeting">Retour</button>
      </div>
    </div>
  </div>

  <!-- ======================== MANAGEMENT MODE ======================== -->
  <div v-else class="live-session-page">
    <!-- Loading -->
    <div v-if="pageLoading" class="text-center py-5">
      <div class="spinner-border text-primary" role="status">
        <span class="visually-hidden">Chargement...</span>
      </div>
    </div>

    <template v-else>
      <!-- Back link -->
      <RouterLink to="/live-sessions" class="back-link mb-3 d-inline-flex align-items-center">
        <i class="bi bi-arrow-left me-2"></i>Retour aux sessions
      </RouterLink>

      <!-- Page Header -->
      <div class="page-header mb-4">
        <div class="d-flex justify-content-between align-items-start">
          <div>
            <h1 class="page-title mb-1">{{ isNewSession ? 'Nouvelle session en direct' : (session ? session.title : 'Session') }}</h1>
            <p class="page-subtitle mb-0">{{ isNewSession ? 'Programmez une nouvelle session en direct' : 'Gérez votre session en direct' }}</p>
          </div>
          <div v-if="!isNewSession && session" class="d-flex gap-2">
            <span class="status-badge" :class="'badge-' + session.status">
              <i class="bi" :class="statusIcon(session.status)"></i>
              {{ statusLabel(session.status) }}
            </span>
          </div>
        </div>
      </div>

      <div v-if="videoStore.endedMessage && !isNewSession" class="alert alert-info d-flex align-items-center" role="status">
        <i class="bi bi-info-circle me-2"></i>{{ videoStore.endedMessage }}
      </div>

      <!-- ==================== CREATE / EDIT FORM ==================== -->
      <div v-if="isNewSession || isEditing" class="row g-4">
        <div class="col-lg-8">
          <div class="form-card">
            <div class="form-card-header">
              <i class="bi bi-camera-video me-2"></i>
              {{ isNewSession ? 'Détails de la session' : 'Modifier la session' }}
            </div>
            <div class="form-card-body">
              <!-- novalidate : nos messages en français sous les champs, pas ceux du navigateur -->
              <form novalidate @submit.prevent="isNewSession ? createSession() : saveSession()">
                <div class="form-group mb-3" v-if="isNewSession">
                  <label class="form-label-custom">Type de session</label>
                  <div class="d-flex gap-2">
                    <button type="button" class="btn flex-fill" :class="sessionForm.isInstant ? 'btn-outline-custom' : 'btn-primary-custom'" @click="sessionForm.isInstant = false">
                      <i class="bi bi-calendar-event me-1"></i>Programmée
                    </button>
                    <button type="button" class="btn flex-fill" :class="sessionForm.isInstant ? 'btn-primary-custom' : 'btn-outline-custom'" @click="setInstantMeet()">
                      <i class="bi bi-lightning-fill me-1"></i>Immédiate
                    </button>
                  </div>
                </div>
                <div class="form-group mb-3" v-if="isNewSession">
                  <label class="form-label-custom" for="session-course">Formation <span class="text-danger">*</span></label>
                  <SearchableSelect
                    id="session-course"
                    v-model="sessionForm.course_choice"
                    :options="courseOptions"
                    :invalid="!!courseError"
                    placeholder="Choisir une formation, ou « Aucune formation »"
                  />
                  <div v-if="courseError" class="field-error-text" role="alert"><i class="bi bi-exclamation-circle me-1"></i>{{ courseError }}</div>
                  <small class="text-muted d-block mt-1">{{ courseHelp }}</small>
                </div>
                <div class="form-group mb-3" v-else-if="session">
                  <span class="form-label-custom">Formation</span>
                  <div class="readonly-value">
                    <i class="bi me-1" :class="session.open_to_all ? 'bi-globe2' : 'bi-journal-bookmark'"></i>{{ liveSessionCourseLabel(session) }}
                  </div>
                  <small class="text-muted">La formation d'une session ne peut pas être changée.</small>
                </div>
                <div class="form-group mb-3">
                  <label class="form-label-custom">Titre <span class="text-danger">*</span></label>
                  <input type="text" class="form-input-custom" v-model="sessionForm.title" placeholder="Ex : Lecture commentée de l'Évangile selon Jean" required>
                </div>
                <div class="form-group mb-3">
                  <label class="form-label-custom">Description</label>
                  <textarea class="form-input-custom" v-model="sessionForm.description" rows="3" placeholder="Décrivez le contenu de cette session..."></textarea>
                </div>
                <div class="row g-3" v-if="!sessionForm.isInstant">
                  <div class="col-md-4">
                    <label class="form-label-custom" for="session-date">Date <span class="text-danger">*</span></label>
                    <input id="session-date" type="date" class="form-input-custom" :class="{ 'is-invalid': dateError }" v-model="sessionForm.date" :min="todayLocal" required>
                  </div>
                  <div class="col-md-4">
                    <label class="form-label-custom" for="session-time">Heure <span class="text-danger">*</span></label>
                    <input id="session-time" type="time" class="form-input-custom" :class="{ 'is-invalid': dateError }" v-model="sessionForm.time" required>
                  </div>
                  <div class="col-md-4">
                    <label class="form-label-custom" for="session-duration">Durée (minutes)</label>
                    <input id="session-duration" type="number" class="form-input-custom" :class="{ 'is-invalid': durationFieldError }" v-model.number="sessionForm.duration_minutes" :min="MIN_DURATION_MINUTES" :max="MAX_DURATION_MINUTES" placeholder="60">
                  </div>
                  <div v-if="dateError" class="col-12">
                    <div class="field-error-text" role="alert"><i class="bi bi-exclamation-circle me-1"></i>{{ dateError }}</div>
                  </div>
                  <div v-if="durationFieldError" class="col-12">
                    <div class="field-error-text" role="alert"><i class="bi bi-exclamation-circle me-1"></i>{{ durationFieldError }}</div>
                  </div>
                  <div class="col-12">
                    <small class="text-muted">Heure de votre appareil ({{ timeZoneLabel }}). Les étudiants voient l'heure de leur propre fuseau.</small>
                    <small v-if="isEditing && session?.status === 'scheduled'" class="text-muted d-block">Si vous changez la date ou l'heure, les étudiants sont prévenus par email que la session est déplacée.</small>
                  </div>
                </div>
                <div v-else class="mb-3">
                  <div class="alert alert-info-custom mb-0 d-flex align-items-center">
                    <i class="bi bi-lightning-fill me-2"></i>
                    La session démarrera dès sa création.
                  </div>
                </div>
                <div class="d-flex gap-2 mt-4">
                  <button type="submit" class="btn btn-primary-custom" :disabled="formLoading || !sessionForm.title.trim()">
                    <span v-if="formLoading" class="spinner-border spinner-border-sm me-2"></span>
                    {{ isNewSession ? (sessionForm.isInstant ? 'Démarrer maintenant' : 'Programmer la session') : 'Enregistrer les modifications' }}
                  </button>
                  <button v-if="isEditing" type="button" class="btn btn-outline-custom" @click="isEditing = false">Annuler</button>
                </div>
              </form>
            </div>
          </div>
        </div>
        <div class="col-lg-4">
          <div class="tips-card">
            <div class="tips-header"><i class="bi bi-lightbulb me-2"></i>Conseils</div>
            <ul class="tips-list">
              <li><i class="bi bi-check2 text-success me-2"></i>Testez votre audio et vidéo avant la session</li>
              <li><i class="bi bi-check2 text-success me-2"></i>Préparez votre contenu à l'avance</li>
              <li><i class="bi bi-check2 text-success me-2"></i>Bonne connexion internet recommandée</li>
              <li><i class="bi bi-check2 text-success me-2"></i>Choisissez un environnement calme</li>
            </ul>
          </div>
        </div>
      </div>

      <!-- ==================== PRE-JOIN / SESSION DETAIL ==================== -->
      <div v-else-if="session" class="row g-4">
        <!-- Pre-join screen when session is live -->
        <div v-if="session.status === 'live'" class="col-12">
          <div class="prejoin-card">
            <div class="prejoin-main">
              <div class="prejoin-video-wrapper">
                <div ref="previewVideoEl" class="prejoin-video"></div>
                <div v-if="!previewVideoOn" class="video-off-overlay">
                  <div class="avatar-circle avatar-xl">
                    {{ currentUser?.name?.charAt(0)?.toUpperCase() || 'V' }}
                  </div>
                </div>
                <div class="prejoin-controls">
                  <button class="prejoin-ctrl-btn" :class="{ off: !previewAudioOn }" @click="togglePreviewAudio">
                    <i class="bi" :class="previewAudioOn ? 'bi-mic-fill' : 'bi-mic-mute-fill'"></i>
                  </button>
                  <button class="prejoin-ctrl-btn" :class="{ off: !previewVideoOn }" @click="togglePreviewVideo">
                    <i class="bi" :class="previewVideoOn ? 'bi-camera-video-fill' : 'bi-camera-video-off-fill'"></i>
                  </button>
                </div>
              </div>
              <div class="prejoin-info">
                <h2>{{ session.title }}</h2>
                <p class="text-muted" v-if="session.description">{{ session.description }}</p>
                <div class="prejoin-meta">
                  <span v-if="session.actual_started_at"><i class="bi bi-broadcast me-1"></i>En direct depuis {{ formatTime(session.actual_started_at) }}</span>
                  <span v-else><i class="bi bi-clock me-1"></i>{{ formatDate(session.scheduled_for) }}</span>
                  <span class="d-block mt-1"><i class="bi me-1" :class="session.open_to_all ? 'bi-globe2' : 'bi-journal-bookmark'"></i>{{ liveSessionCourseLabel(session) }}</span>
                </div>
                <div v-if="videoStore.error" class="alert alert-danger mt-3 small">
                  {{ videoStore.error }}
                </div>
                <div class="alert alert-info mt-2 small">
                  La visioconférence s'ouvre directement dans cette page.
                </div>
                <div class="d-flex flex-wrap gap-2 mt-4">
                  <button
                    class="btn btn-primary-custom btn-lg"
                    @click="handleJoinMeeting"
                    :disabled="joiningMeeting"
                  >
                    <span v-if="joiningMeeting" class="spinner-border spinner-border-sm me-2"></span>
                    <i v-else class="bi bi-camera-video-fill me-2"></i>
                    Rejoindre maintenant
                  </button>
                  <button v-if="canManage" class="btn btn-outline-custom" @click="copySessionLink">
                    <i class="bi bi-link-45deg me-1"></i>Copier le lien à partager
                  </button>
                  <button v-if="canManage" class="btn btn-outline-danger" @click="changeStatus('ended')" :disabled="actionLoading">
                    <i class="bi bi-stop-circle me-1"></i>Terminer la session
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Session detail view (scheduled / ended) -->
        <template v-else>
          <div class="col-lg-8">
            <div class="detail-card">
              <div class="detail-card-header d-flex justify-content-between align-items-center">
                <span><i class="bi bi-info-circle me-2"></i>Informations de la session</span>
                <button v-if="session.status !== 'ended' && canManage" class="btn btn-sm btn-outline-custom" @click="startEditing">
                  <i class="bi bi-pencil me-1"></i>Modifier
                </button>
              </div>
              <div class="detail-card-body">
                <div class="detail-row">
                  <span class="detail-label">Titre</span>
                  <span class="detail-value">{{ session.title }}</span>
                </div>
                <div class="detail-row">
                  <span class="detail-label">Formation</span>
                  <span class="detail-value" :class="{ 'text-success': session.open_to_all }">{{ liveSessionCourseLabel(session) }}</span>
                </div>
                <div class="detail-row" v-if="session.description">
                  <span class="detail-label">Description</span>
                  <span class="detail-value">{{ session.description }}</span>
                </div>
                <div class="detail-row">
                  <span class="detail-label">Date & Heure</span>
                  <span class="detail-value">
                    {{ formatDate(session.scheduled_for) }}
                    <span v-if="isOverdue" class="badge bg-warning-subtle text-warning-emphasis ms-1">Date dépassée</span>
                  </span>
                </div>
                <div class="detail-row" v-if="session.duration_minutes">
                  <span class="detail-label">Durée prévue</span>
                  <span class="detail-value">{{ session.duration_minutes }} minutes</span>
                </div>
                <div class="detail-row" v-if="session.actual_started_at">
                  <span class="detail-label">Démarrée à</span>
                  <span class="detail-value">{{ formatDate(session.actual_started_at) }}</span>
                </div>
                <div class="detail-row" v-if="session.actual_ended_at">
                  <span class="detail-label">Terminée à</span>
                  <span class="detail-value">{{ formatDate(session.actual_ended_at) }}</span>
                </div>
                <div class="detail-row">
                  <span class="detail-label">Statut</span>
                  <span class="status-badge" :class="'badge-' + session.status">
                    <i class="bi" :class="statusIcon(session.status)"></i>
                    {{ statusLabel(session.status) }}
                  </span>
                </div>
              </div>
            </div>
          </div>
          <div class="col-lg-4">
            <div v-if="canManage" class="action-card">
              <div class="action-card-header">Actions rapides</div>
              <div class="action-card-body">
                <button v-if="session.status !== 'ended'" class="action-btn" @click="copySessionLink">
                  <i class="bi bi-link-45deg"></i><span>Copier le lien à partager</span>
                </button>
                <button v-if="session.status === 'scheduled'" class="action-btn action-btn-success" @click="changeStatus('live')" :disabled="actionLoading">
                  <i class="bi bi-play-fill"></i><span>Démarrer la session</span>
                </button>
                <button v-if="session.status === 'ended'" class="action-btn action-btn-reschedule" @click="handleReschedule">
                  <i class="bi bi-arrow-repeat"></i><span>Reprogrammer</span>
                </button>
                <button class="action-btn action-btn-danger" @click="deleteCurrentSession">
                  <i class="bi bi-trash3"></i><span>Supprimer la session</span>
                </button>
              </div>
            </div>

            <!-- Quick attendance summary in sidebar for ended sessions -->
            <div v-if="session.status === 'ended' && attendance" class="action-card mt-3">
              <div class="action-card-header"><i class="bi bi-people me-2"></i>Résumé de présence</div>
              <div class="attendance-summary-mini" :class="{ 'two-cols': !hasAttendanceRate }">
                <div class="att-mini-stat">
                  <span class="att-mini-value">{{ attendance.unique_attendees }}</span>
                  <span class="att-mini-label">{{ pluralWord(attendance.unique_attendees, 'Participant') }}</span>
                </div>
                <div v-if="hasAttendanceRate" class="att-mini-stat">
                  <span class="att-mini-value text-success">{{ percent(attendance.attendance_rate) }}</span>
                  <span class="att-mini-label">Taux</span>
                </div>
                <div class="att-mini-stat">
                  <span class="att-mini-value">{{ formatDuration(attendance.actual_duration_seconds) }}</span>
                  <span class="att-mini-label">Durée</span>
                </div>
              </div>
              <p class="att-mini-note">{{ attendanceNote }}</p>
            </div>
          </div>

          <!-- Attendance Panel (ended sessions) -->
          <div v-if="session.status === 'ended'" class="col-12 mt-4">
            <div class="detail-card attendance-card">
              <div class="detail-card-header">
                <i class="bi bi-people-fill me-2"></i>Détails de présence
              </div>
              <div class="attendance-card-body">
                <div v-if="attendanceLoading" class="text-center py-4">
                  <div class="spinner-border spinner-border-sm text-primary"></div>
                  <p class="text-muted mt-2 mb-0 small">Chargement des données...</p>
                </div>
                <template v-else-if="attendance">
                  <div v-if="attendance.attendees.length > 0" class="table-responsive">
                    <table class="attendance-table">
                      <thead>
                        <tr>
                          <th>Participant</th>
                          <th>Première connexion</th>
                          <th>Temps de présence</th>
                          <th>Connexions</th>
                          <th>Statut</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr v-for="att in attendance.attendees" :key="att.user_id">
                          <td>
                            <div class="att-user">
                              <div class="att-avatar">{{ (att.user_name || att.user_email || '#')[0].toUpperCase() }}</div>
                              <div>
                                <div class="att-user-name">{{ att.user_name || `Utilisateur #${att.user_id}` }}</div>
                                <div class="att-user-email" v-if="att.user_email">{{ att.user_email }}</div>
                              </div>
                            </div>
                          </td>
                          <td>{{ att.first_joined_at ? formatDate(att.first_joined_at) : '—' }}</td>
                          <td><span class="att-duration">{{ formatDuration(att.total_duration_seconds) }}</span></td>
                          <td>{{ att.join_count }}</td>
                          <td>
                            <span class="att-status-badge" :class="att.is_present ? 'att-present' : 'att-left'">
                              <i class="bi" :class="att.is_present ? 'bi-circle-fill' : 'bi-dash-circle'"></i>
                              {{ att.is_present ? 'Connecté' : 'Parti' }}
                            </span>
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                  <div v-else class="empty-attendance">
                    <i class="bi bi-person-x"></i>
                    <p>Aucun participant n'a été enregistré pour cette session.</p>
                  </div>
                </template>
                <div v-else class="empty-attendance">
                  <i class="bi bi-exclamation-circle"></i>
                  <p>Données de présence non disponibles.</p>
                </div>
              </div>
            </div>
          </div>
        </template>
      </div>
    </template>

    <!-- Toast -->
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
              <div v-if="rescheduleDurationError" class="field-error-text" role="alert"><i class="bi bi-exclamation-circle me-1"></i>{{ rescheduleDurationError }}</div>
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
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../../../stores/auth'
import { useVideoConferenceStore } from '../../../stores/videoConference'
import {
  createLiveSession as apiCreate,
  getLiveSessionById,
  updateLiveSession as apiUpdate,
  updateLiveSessionStatus,
  deleteLiveSession as apiDelete,
  getLiveSessionAttendance,
  getLiveSessionCourseOptions,
  rescheduleLiveSession,
  localDateTimeToIso,
  isoToLocalDateTime,
  defaultLocalDateTime,
  isPastLocalDateTime,
  liveSessionCourseLabel,
  liveSessionPhase,
  linkCopiedMessage,
  notificationFeedback,
  durationError,
  MIN_DURATION_MINUTES,
  MAX_DURATION_MINUTES,
  OPEN_TO_ALL_CHOICE,
  OPEN_TO_ALL_OPTION_LABEL,
  PAST_DATE_MESSAGE,
  type LiveSessionAction,
} from '../../../services/api/liveSession'
import type {
  LiveSession,
  LiveSessionAttendanceSummary,
  LiveSessionCourseOption,
  LiveSessionCreatePayload,
  LiveSessionNotification,
  LiveSessionReschedulePayload,
} from '../../../types/api/liveSessionTypes'
import { UserRole } from '../../../types/api/userTypes'
import SearchableSelect from '../../../components/ui/SearchableSelect.vue'
import { confirmAction, notifyError, notifySuccess } from '../../../services/ui/feedback'
import { getApiErrorMessage, getApiFieldErrors } from '../../../services/api/errors'
import { percent } from '../../../services/ui/percent'
import { plural, pluralWord } from '../../../services/ui/plural'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const videoStore = useVideoConferenceStore()

const currentUser = computed(() => authStore.user)
const isNewSession = computed(() => !route.params.id)
const meetingEmbedUrl = computed(() => videoStore.activeMeetingUrl)
// The host and the administrators run the session (end it, share it).
const canManage = computed(() =>
  !!session.value && (session.value.host_id === currentUser.value?.id || authStore.hasMinRole(UserRole.ADMIN)))

// Management state
const session = ref<LiveSession | null>(null)
const courses = ref<LiveSessionCourseOption[]>([])
const isAdmin = computed(() => authStore.hasMinRole(UserRole.ADMIN))
// « Aucune formation » en premier, puis les formations (toutes, avec leur formateur, pour un admin).
const courseOptions = computed(() => [
  { value: OPEN_TO_ALL_CHOICE, label: OPEN_TO_ALL_OPTION_LABEL },
  ...courses.value.map(c => ({
    value: c.id,
    label: isAdmin.value && c.instructor_name ? `${c.title} (${c.instructor_name})` : c.title,
  })),
])
const pageLoading = ref(true)
const formLoading = ref(false)
const actionLoading = ref(false)
const isEditing = ref(false)
const toastMessage = ref('')
const dateError = ref('')
const courseError = ref('')
const durationFieldError = ref('')
const COURSE_CHOICE_MESSAGE = 'Choisissez une formation, ou « Aucune formation : session ouverte à tous ».'

const sessionForm = ref({
  // Identifiant de la formation, « open » (aucune formation : ouverte à tous) ou rien.
  course_choice: null as number | string | null,
  title: '',
  description: '',
  date: '',
  time: '',
  duration_minutes: 60 as number | '' | null,
  isInstant: false,
})

const courseHelp = computed(() => {
  const choice = sessionForm.value.course_choice
  if (choice === OPEN_TO_ALL_CHOICE) {
    return 'Toute personne connectée à la plateforme peut rejoindre la session ; tous les étudiants sont prévenus par email (sauf ceux qui ont refusé ces emails).'
  }
  if (choice) return 'Les étudiants inscrits à cette formation sont prévenus par email et peuvent rejoindre la session.'
  return 'Choisissez la formation concernée, ou « Aucune formation » pour une session ouverte à tous.'
})

// Les erreurs disparaissent dès que l'on corrige le champ concerné.
watch(() => [sessionForm.value.date, sessionForm.value.time], () => { dateError.value = '' })
watch(() => sessionForm.value.duration_minutes, () => { durationFieldError.value = '' })
watch(() => sessionForm.value.course_choice, () => { courseError.value = '' })

// The date fields hold the browser's local time (converted to UTC when sent).
const todayLocal = computed(() => defaultLocalDateTime(0).date)
const timeZoneLabel = Intl.DateTimeFormat().resolvedOptions().timeZone || 'heure locale'

// A scheduled session whose time is over but that never started.
const isOverdue = computed(() => {
  if (!session.value || session.value.status !== 'scheduled') return false
  return new Date(session.value.scheduled_for).getTime() < Date.now()
})

// Initialize form defaults for new session: now + 15 minutes
const initFormDefaults = () => {
  const def = defaultLocalDateTime(15)
  sessionForm.value.date = def.date
  sessionForm.value.time = def.time
}

// Meeting state
const inMeeting = ref(false)
const sessionDuration = ref(0)
const durationInterval = ref<ReturnType<typeof setInterval> | null>(null)
const joiningMeeting = ref(false)
let unmounted = false

// Attendance state
const attendance = ref<LiveSessionAttendanceSummary | null>(null)
const attendanceLoading = ref(false)

// Pre-join state
const previewVideoEl = ref<HTMLElement | null>(null)
const previewAudioOn = ref(true)
const previewVideoOn = ref(true)

// Helpers
const statusLabel = (s: string) => ({ live: 'En direct', scheduled: 'Programmée', ended: 'Terminée' }[s] || s)
const statusIcon = (s: string) => ({ live: 'bi-broadcast', scheduled: 'bi-calendar-event', ended: 'bi-check-circle' }[s] || 'bi-circle')
// ISO dates from the API (UTC) are shown in the browser's local time.
const formatDate = (d: string) => new Date(d).toLocaleString('fr-FR', {
  weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit'
})
const formatTime = (d: string) => new Date(d).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
const formatDuration = (seconds: number) => {
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = seconds % 60
  if (h > 0) return `${h}:${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`
  return `${m}:${s.toString().padStart(2, '0')}`
}
const showToast = (message: string) => {
  toastMessage.value = message
  setTimeout(() => { toastMessage.value = '' }, 2500)
}
const dateErrorOf = (err: unknown) => getApiFieldErrors(err).scheduled_for || ''

// Message après une action, selon l'email envoyé aux étudiants (ou son échec).
const showFeedback = (action: LiveSessionAction, notification: LiveSessionNotification | null | undefined) => {
  const feedback = notificationFeedback(action, notification)
  if (feedback.ok) notifySuccess(feedback.message)
  else notifyError(feedback.message)
}

// Présence : pas de taux pour une session ouverte à tous (pas d'inscrits attendus).
const hasAttendanceRate = computed(() =>
  attendance.value?.attendance_rate !== null && attendance.value?.attendance_rate !== undefined)
const attendanceNote = computed(() => {
  const a = attendance.value
  if (!a) return ''
  if (a.open_to_all) return 'Session ouverte à tous : le nombre de participants seulement, sans taux de présence.'
  if (!a.expected_attendees) return 'Aucun étudiant n’est inscrit à la formation : pas de taux de présence.'
  const came = a.enrolled_attendees ?? 0
  return `${plural(came, 'inscrit')} ${pluralWord(came, 'présent')} sur ${a.expected_attendees} (l’animateur n’est pas compté).`
})

// Reload data when the id changes (e.g. after a reschedule, which creates a new session)
watch(() => route.params.id, async (newId, oldId) => {
  if (newId !== oldId) {
    if (inMeeting.value) await handleLeaveMeeting()
    videoStore.endedMessage = ''
    inMeeting.value = false
    isEditing.value = false
    session.value = null
    attendance.value = null
    await loadData()
  }
})

// Load data. The page is shown as soon as the session is loaded: the camera
// preview starts afterwards and never blocks it (the browser may wait for the
// user's permission indefinitely).
const loadData = async () => {
  pageLoading.value = true
  try {
    if (!isNewSession.value) {
      const id = parseInt(route.params.id as string)
      session.value = await getLiveSessionById(id)
      // Session d'un autre animateur (ouverte à tous, ou d'une formation suivie) :
      // on la rejoint depuis la page des participants.
      if (!canManage.value) {
        router.replace(`/my-live-sessions?session=${id}`)
        return
      }
    } else {
      try { courses.value = await getLiveSessionCourseOptions() } catch { courses.value = [] }
      initFormDefaults()
    }
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'Session introuvable.'))
    router.push('/live-sessions')
    return
  } finally {
    pageLoading.value = false
  }
  afterSessionLoaded()
}

const afterSessionLoaded = () => {
  if (!session.value) return
  if (session.value.status === 'ended') void loadAttendance(session.value.id)
  if (session.value.status === 'live') void initPreview()
}

const loadAttendance = async (id: number) => {
  attendanceLoading.value = true
  try { attendance.value = await getLiveSessionAttendance(id) } catch { attendance.value = null }
  attendanceLoading.value = false
}

// Pre-join preview (live sessions only, never awaited by the page)
const initPreview = async () => {
  try {
    await videoStore.createLocalTracks()
    if (unmounted || inMeeting.value) {
      if (!inMeeting.value) videoStore.disposeLocalTracks()
      return
    }
    await nextTick()
    if (videoStore.localVideoTrack && previewVideoEl.value) {
      videoStore.localVideoTrack.play(previewVideoEl.value)
    }
  } catch { /* ignore preview errors */ }
}

const togglePreviewAudio = () => {
  previewAudioOn.value = !previewAudioOn.value
  if (videoStore.localAudioTrack) videoStore.localAudioTrack.setEnabled(previewAudioOn.value)
}

const togglePreviewVideo = () => {
  previewVideoOn.value = !previewVideoOn.value
  if (videoStore.localVideoTrack) videoStore.localVideoTrack.setEnabled(previewVideoOn.value)
}

// Join meeting
const handleJoinMeeting = async () => {
  if (!session.value || !currentUser.value) return
  joiningMeeting.value = true
  try {
    await videoStore.joinMeeting(session.value.id, currentUser.value.name || 'Formateur')
    inMeeting.value = true

    // Start duration timer
    durationInterval.value = setInterval(() => { sessionDuration.value++ }, 1000)
  } catch {
    // The message is displayed via videoStore.error (precise for the staff)
  } finally {
    joiningMeeting.value = false
  }
}

// Leave meeting
const handleLeaveMeeting = async () => {
  await videoStore.leaveMeeting()
  closeMeeting()
  // Reload session data
  if (session.value) {
    try { session.value = await getLiveSessionById(session.value.id) } catch { /* keep the current data */ }
  }
}

const closeMeeting = () => {
  inMeeting.value = false
  if (durationInterval.value) { clearInterval(durationInterval.value); durationInterval.value = null }
  sessionDuration.value = 0
}

// La session a été terminée (par un autre animateur ou un admin) pendant la réunion :
// le magasin a quitté la visioconférence, la page revient au détail de la session.
watch(() => videoStore.endedMessage, async (message) => {
  if (!message || !inMeeting.value) return
  closeMeeting()
  if (session.value) {
    try { session.value = await getLiveSessionById(session.value.id) } catch { /* supprimée */ }
  }
  afterSessionLoaded()
})

// End meeting for all (host / admin). Les pages des participants vérifient l'état
// de la session et ferment la visioconférence (voir le magasin videoConference).
const handleEndMeeting = async () => {
  if (!session.value) return
  const ok = await confirmAction({
    title: 'Terminer la session pour tous ?',
    text: 'Les participants seront déconnectés de la visioconférence dans les secondes qui suivent, et la session ne pourra plus être rejointe.',
    confirmText: 'Terminer',
    danger: true,
  })
  if (!ok) return
  try {
    await updateLiveSessionStatus(session.value.id, 'ended')
    await handleLeaveMeeting()
    notifySuccess('Session terminée.')
    afterSessionLoaded()
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'La session n’a pas pu être terminée.'))
  }
}

// Session form helpers
const setInstantMeet = () => {
  sessionForm.value.isInstant = true
  dateError.value = ''
  if (!sessionForm.value.title.trim()) {
    sessionForm.value.title = `Session du ${new Date().toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}`
  }
}

const focusDateField = async () => {
  await nextTick()
  const el = document.getElementById('session-date')
  el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  el?.focus()
}

const MISSING_DATE_MESSAGE = 'Indiquez la date et l’heure de la session.'
const scheduleDateError = (date: string, time: string) =>
  !date || !time ? MISSING_DATE_MESSAGE : isPastLocalDateTime(date, time) ? PAST_DATE_MESSAGE : ''

const focusField = async (id: string) => {
  await nextTick()
  const el = document.getElementById(id)
  el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  el?.focus()
}

// Erreurs de l'API affichées sous les champs concernés.
const showFieldErrors = (err: unknown) => {
  const fields = getApiFieldErrors(err)
  dateError.value = fields.scheduled_for || ''
  durationFieldError.value = fields.duration_minutes || ''
  courseError.value = fields.course_id || ''
}

const createSession = async () => {
  if (!sessionForm.value.title.trim()) return
  const choice = sessionForm.value.course_choice
  courseError.value = choice ? '' : COURSE_CHOICE_MESSAGE
  dateError.value = sessionForm.value.isInstant ? '' : scheduleDateError(sessionForm.value.date, sessionForm.value.time)
  durationFieldError.value = sessionForm.value.isInstant ? '' : durationError(sessionForm.value.duration_minutes)
  if (courseError.value) return focusField('session-course')
  if (dateError.value) return focusDateField()
  if (durationFieldError.value) return focusField('session-duration')
  formLoading.value = true
  try {
    const scheduled_for = sessionForm.value.isInstant
      ? new Date().toISOString()
      : localDateTimeToIso(sessionForm.value.date, sessionForm.value.time)
    const payload: LiveSessionCreatePayload = {
      ...(choice === OPEN_TO_ALL_CHOICE ? { open_to_all: true } : { course_id: Number(choice) }),
      title: sessionForm.value.title,
      description: sessionForm.value.description || undefined,
      scheduled_for,
      duration_minutes: Number(sessionForm.value.duration_minutes) || undefined,
    }
    const created = await apiCreate(payload)

    if (sessionForm.value.isInstant && created.id) {
      try { await updateLiveSessionStatus(created.id, 'live') } catch { /* the host can start it manually */ }
    }
    showFeedback(sessionForm.value.isInstant ? 'started' : 'scheduled', created.notification)
    router.push(`/live-session/${created.id}`)
  } catch (err) {
    showFieldErrors(err)
    notifyError(getApiErrorMessage(err, 'La session n’a pas pu être créée.'))
  } finally {
    formLoading.value = false
  }
}

const startEditing = () => {
  if (!session.value) return
  const local = isoToLocalDateTime(session.value.scheduled_for)
  sessionForm.value = {
    course_choice: session.value.open_to_all ? OPEN_TO_ALL_CHOICE : (session.value.course_id ?? null),
    title: session.value.title,
    description: session.value.description || '',
    date: local.date,
    time: local.time,
    duration_minutes: session.value.duration_minutes || 60,
    isInstant: false,
  }
  dateError.value = ''
  durationFieldError.value = ''
  isEditing.value = true
}

const saveSession = async () => {
  if (!session.value) return
  const original = isoToLocalDateTime(session.value.scheduled_for)
  const dateChanged = original.date !== sessionForm.value.date || original.time !== sessionForm.value.time
  dateError.value = !sessionForm.value.date || !sessionForm.value.time ? MISSING_DATE_MESSAGE
    : dateChanged && session.value.status === 'scheduled'
      && isPastLocalDateTime(sessionForm.value.date, sessionForm.value.time) ? PAST_DATE_MESSAGE : ''
  durationFieldError.value = durationError(sessionForm.value.duration_minutes)
  if (dateError.value) return focusDateField()
  if (durationFieldError.value) return focusField('session-duration')
  formLoading.value = true
  try {
    const updated = await apiUpdate(session.value.id, {
      title: sessionForm.value.title,
      description: sessionForm.value.description || undefined,
      // Unchanged: send the exact stored date back (no rounding of the seconds).
      scheduled_for: dateChanged
        ? localDateTimeToIso(sessionForm.value.date, sessionForm.value.time)
        : session.value.scheduled_for,
      duration_minutes: Number(sessionForm.value.duration_minutes) || undefined,
    })
    session.value = updated
    isEditing.value = false
    // Date ou heure changée : les étudiants reçoivent l'email « session déplacée ».
    showFeedback(updated.notification ? 'moved' : 'updated', updated.notification)
  } catch (err) {
    showFieldErrors(err)
    notifyError(getApiErrorMessage(err, 'La session n’a pas pu être modifiée.'))
  } finally {
    formLoading.value = false
  }
}

const changeStatus = async (newStatus: string) => {
  if (!session.value) return
  if (newStatus === 'ended') {
    const ok = await confirmAction({
      title: 'Terminer la session ?',
      text: 'Elle ne pourra plus être rejointe ; vous pourrez la reprogrammer.',
      confirmText: 'Terminer',
      danger: true,
    })
    if (!ok) return
  }
  actionLoading.value = true
  try {
    const updated = await updateLiveSessionStatus(session.value.id, newStatus)
    session.value = updated
    if (newStatus === 'ended') videoStore.disposeLocalTracks()
    afterSessionLoaded()
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'Le statut de la session n’a pas pu être modifié.'))
  } finally {
    actionLoading.value = false
  }
}

const deleteCurrentSession = async () => {
  if (!session.value) return
  // Une session à venir est annulée : les étudiants en sont prévenus par email.
  const upcoming = session.value.status === 'scheduled' && liveSessionPhase(session.value) === 'upcoming'
  const ok = await confirmAction({
    title: 'Supprimer cette session ?',
    text: upcoming
      ? 'Elle sera supprimée définitivement et les étudiants seront prévenus de l’annulation par email.'
      : 'Elle sera supprimée définitivement, avec ses données de présence.',
    confirmText: 'Supprimer',
    danger: true,
  })
  if (!ok) return
  try {
    const deleted = await apiDelete(session.value.id)
    showFeedback('deleted', deleted?.notification)
    router.push('/live-sessions')
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'La session n’a pas pu être supprimée.'))
  }
}

// The link shared with the participants opens the students' page, where they
// join the session (this management page is reserved to the trainers).
const studentLink = (sessionId: number) => `${window.location.origin}/my-live-sessions?session=${sessionId}`

const copySessionLink = async () => {
  if (!session.value) return
  try {
    await navigator.clipboard.writeText(studentLink(session.value.id))
    showToast(linkCopiedMessage(session.value))
  } catch {
    notifyError('Le lien n’a pas pu être copié. Copiez-le depuis la barre d’adresse de l’espace étudiant.')
  }
}

// Reschedule modal state
const showRescheduleModal = ref(false)
const rescheduleLoading = ref(false)
const rescheduleError = ref('')
const rescheduleDurationError = ref('')
const rescheduleForm = ref<{ date: string; time: string; duration_minutes: number | '' | null }>({ date: '', time: '', duration_minutes: null })

watch(() => [rescheduleForm.value.date, rescheduleForm.value.time], () => { rescheduleError.value = '' })
watch(() => rescheduleForm.value.duration_minutes, () => { rescheduleDurationError.value = '' })

const handleReschedule = () => {
  if (!session.value) return
  const def = defaultLocalDateTime(60)
  rescheduleForm.value = { date: def.date, time: def.time, duration_minutes: session.value.duration_minutes || null }
  rescheduleError.value = ''
  rescheduleDurationError.value = ''
  showRescheduleModal.value = true
}

const closeRescheduleModal = () => { showRescheduleModal.value = false }

const confirmReschedule = async () => {
  if (!session.value || !rescheduleForm.value.date || !rescheduleForm.value.time) return
  rescheduleError.value = scheduleDateError(rescheduleForm.value.date, rescheduleForm.value.time)
  rescheduleDurationError.value = durationError(rescheduleForm.value.duration_minutes)
  if (rescheduleError.value || rescheduleDurationError.value) return
  rescheduleLoading.value = true
  try {
    const payload: LiveSessionReschedulePayload = {
      scheduled_for: localDateTimeToIso(rescheduleForm.value.date, rescheduleForm.value.time),
    }
    if (rescheduleForm.value.duration_minutes) payload.duration_minutes = Number(rescheduleForm.value.duration_minutes)
    // The API creates a new session: open it.
    const created = await rescheduleLiveSession(session.value.id, payload)
    closeRescheduleModal()
    showFeedback('rescheduled', created.notification)
    router.push(`/live-session/${created.id}`)
  } catch (err) {
    rescheduleDurationError.value = getApiFieldErrors(err).duration_minutes || ''
    rescheduleError.value = dateErrorOf(err)
      || (rescheduleDurationError.value ? '' : getApiErrorMessage(err, 'La session n’a pas pu être reprogrammée.'))
  } finally {
    rescheduleLoading.value = false
  }
}

onMounted(loadData)

onUnmounted(async () => {
  unmounted = true
  videoStore.endedMessage = ''
  if (inMeeting.value) await videoStore.leaveMeeting()
  else videoStore.disposeLocalTracks()
  if (durationInterval.value) clearInterval(durationInterval.value)
})
</script>

<style scoped lang="scss">
/* ============================== MEETING MODE ============================== */
.meeting-container {
  position: fixed; top: 0; left: 0; right: 0; bottom: 0;
  background: #202124; z-index: 9999;
  display: flex; flex-direction: column;
  color: #e8eaed;
}

.meeting-topbar {
  display: flex; justify-content: space-between; align-items: center;
  padding: 0.5rem 1.2rem; background: #2d2e31; border-bottom: 1px solid #3c4043;
  min-height: 48px;
}
.meeting-info { display: flex; align-items: center; gap: 0.5rem; }
.meeting-title { font-weight: 600; font-size: 0.9rem; color: #e8eaed; }
.meeting-separator { color: #5f6368; }
.meeting-timer { font-family: monospace; font-size: 0.85rem; color: #9aa0a6; }

.meeting-topbar-right { display: flex; align-items: center; gap: 0.6rem; }
.meeting-topbar-btn {
  border: 1px solid #4a4b4f;
  background: #3c4043;
  color: #e8eaed;
  border-radius: 999px;
  padding: 0.45rem 0.85rem;
  font-size: 0.8rem;
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
}
.meeting-topbar-btn-danger { background: #ea4335; border-color: #ea4335; color: #fff; }
.meeting-topbar-btn-end { background: #c5221f; border-color: #c5221f; color: #fff; }

.meeting-body { flex: 1; display: flex; overflow: hidden; }
.meeting-iframe {
  width: 100%;
  height: 100%;
  border: none;
  background: #111827;
}
.meeting-fallback {
  width: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 0.75rem;
  color: #e8eaed;
}
.video-off-overlay {
  position: absolute; top: 0; left: 0; right: 0; bottom: 0;
  display: flex; align-items: center; justify-content: center;
  background: #3c4043;
}

/* Avatar circles */
.avatar-circle {
  border-radius: 50%; display: flex; align-items: center; justify-content: center;
  font-weight: 700; color: #fff; flex-shrink: 0;
}
.avatar-lg { width: 80px; height: 80px; font-size: 2rem; background: #5f6368; }
.avatar-xl { width: 100px; height: 100px; font-size: 2.5rem; background: #5f6368; }
.avatar-sm { width: 32px; height: 32px; font-size: 0.85rem; background: #5f6368; }

/* Side panel */
/* ============================== PRE-JOIN ============================== */
.prejoin-card {
  background: #fff; border: 1px solid #e7edf5; border-radius: 16px;
  overflow: hidden; max-width: 900px; margin: 0 auto;
}
.prejoin-main { display: flex; gap: 2rem; padding: 2rem; align-items: center; }
.prejoin-video-wrapper {
  width: 420px; height: 280px; border-radius: 12px; overflow: hidden;
  background: #202124; position: relative; flex-shrink: 0;
}
.prejoin-video {
  width: 100%; height: 100%;
  :deep(video) { width: 100%; height: 100%; object-fit: cover; }
}
.prejoin-controls {
  position: absolute; bottom: 1rem; left: 50%; transform: translateX(-50%);
  display: flex; gap: 0.5rem;
}
.prejoin-ctrl-btn {
  width: 44px; height: 44px; border-radius: 50%; border: none;
  display: flex; align-items: center; justify-content: center;
  font-size: 1.1rem; cursor: pointer; transition: all 0.2s;
  background: rgba(60, 64, 67, 0.8); color: #fff;
  &:hover { background: rgba(60, 64, 67, 1); }
  &.off { background: #ea4335; }
}
.prejoin-info { flex: 1; text-align: left;
  h2 { font-size: 1.5rem; font-weight: 700; color: #1a2332; margin-bottom: 0.5rem; }
}
.prejoin-meta { font-size: 0.85rem; color: #6b7280; margin-top: 0.5rem; }

@media (max-width: 768px) {
  .prejoin-main { flex-direction: column; }
  .prejoin-video-wrapper { width: 100%; height: 220px; }
  .meeting-topbar { flex-direction: column; align-items: flex-start; gap: 0.75rem; }
  .meeting-topbar-right { flex-wrap: wrap; }
}

/* ============================== MANAGEMENT MODE ============================== */
.live-session-page { max-width: 1100px; margin: 0 auto; }
.back-link { color: #6b7280; text-decoration: none; font-size: 0.875rem; &:hover { color: #2453a7; } }
.page-title { font-size: 1.75rem; font-weight: 700; color: #1a2332; }
.page-subtitle { color: #6b7280; font-size: 0.95rem; }

.btn-primary-custom {
  background: #2453a7; color: #fff; border: none; border-radius: 8px;
  padding: 0.5rem 1.2rem; font-weight: 500; font-size: 0.875rem;
  &:hover { background: #1a3f8a; color: #fff; } &:disabled { background: #2453a7; color: #fff; opacity: 0.6; }
}
.btn-outline-custom {
  background: transparent; border: 1px solid #e7edf5; color: #4b5563; border-radius: 6px;
  padding: 0.35rem 0.6rem; font-size: 0.8rem;
  &:hover { background: #f6f8fc; border-color: #2453a7; color: #2453a7; }
}

.status-badge {
  display: inline-flex; align-items: center; gap: 0.3rem;
  font-size: 0.75rem; font-weight: 600; padding: 0.25rem 0.6rem; border-radius: 6px;
  &.badge-live { background: rgba(24,121,78,0.1); color: #18794e; }
  &.badge-scheduled { background: rgba(180,83,9,0.1); color: #b45309; }
  &.badge-ended { background: rgba(107,114,128,0.1); color: #6b7280; }
}

.form-card, .tips-card { background: #fff; border: 1px solid #e7edf5; border-radius: 12px; overflow: hidden; }
.form-card-header, .tips-header { padding: 1rem 1.5rem; font-weight: 600; color: #1a2332; border-bottom: 1px solid #e7edf5; font-size: 0.95rem; }
.form-card-body { padding: 1.5rem; }
.tips-card { background: #fefce8; border-color: #fde68a; }
.tips-header { background: transparent; border-bottom-color: #fde68a; color: #92400e; }
.tips-list { list-style: none; padding: 1rem 1.5rem; margin: 0;
  li { padding: 0.5rem 0; font-size: 0.875rem; color: #4b5563; }
}
.form-label-custom { font-size: 0.85rem; font-weight: 600; color: #374151; margin-bottom: 0.35rem; display: block; }
.form-input-custom, .form-select-custom {
  width: 100%; padding: 0.55rem 0.9rem; border: 1px solid #e7edf5; border-radius: 8px;
  font-size: 0.875rem; color: #1a2332; background: #fafbfd;
  &:focus { outline: none; border-color: #2453a7; box-shadow: 0 0 0 3px rgba(36,83,167,0.08); }
  &.is-invalid { border-color: #dc3545; background: #fff8f8; }
}
.form-select-custom { appearance: auto; }
.field-error-text { color: #b42318; font-size: 0.82rem; font-weight: 500; margin-top: 0.25rem; }
.readonly-value {
  padding: 0.55rem 0.9rem; border: 1px solid #e7edf5; border-radius: 8px;
  font-size: 0.875rem; color: #1a2332; background: #f3f5f9; margin-bottom: 0.25rem;
}

.detail-card, .action-card { background: #fff; border: 1px solid #e7edf5; border-radius: 12px; overflow: hidden; }
.detail-card-header, .action-card-header {
  padding: 0.9rem 1.3rem; font-weight: 600; color: #1a2332;
  border-bottom: 1px solid #e7edf5; font-size: 0.9rem; display: flex; align-items: center;
}
.detail-card-body { padding: 0; }
.detail-row {
  display: flex; justify-content: space-between; align-items: center; gap: 1rem;
  padding: 0.8rem 1.3rem; border-bottom: 1px solid #f3f4f6;
  &:last-child { border-bottom: none; }
}
.detail-label { font-size: 0.82rem; color: #6b7280; font-weight: 500; flex-shrink: 0; }
.detail-value { font-size: 0.875rem; color: #1a2332; text-align: right; min-width: 0; overflow-wrap: anywhere; }

.action-card-body { padding: 0.5rem; }
.action-btn {
  display: flex; align-items: center; gap: 0.6rem; width: 100%;
  padding: 0.7rem 1rem; border: none; background: none; border-radius: 8px;
  font-size: 0.85rem; color: #4b5563; cursor: pointer;
  &:hover { background: #f6f8fc; }
  &.action-btn-success { color: #18794e; &:hover { background: rgba(24,121,78,0.08); } }
  &.action-btn-danger { color: #dc2626; &:hover { background: rgba(220,38,38,0.06); } }
}

.alert-info-custom {
  background: #eff6ff; border: 1px solid #bfdbfe; color: #1e40af;
  border-radius: 8px; padding: 0.7rem 1rem; font-size: 0.85rem;
}

.copy-toast {
  position: fixed; bottom: 2rem; right: 2rem; background: #1a2332; color: #fff;
  padding: 0.7rem 1.3rem; border-radius: 10px; font-size: 0.875rem;
  box-shadow: 0 4px 16px rgba(0,0,0,0.15); z-index: 10000;
  animation: fadeInUp 0.3s ease;
}
@keyframes fadeInUp { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }

/* Reschedule action btn */
.action-btn-reschedule { color: #2453a7; &:hover { background: rgba(36,83,167,0.08); } }

/* Attendance summary mini (sidebar) */
.attendance-summary-mini {
  display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.5rem; padding: 1rem;
}
.attendance-summary-mini.two-cols { grid-template-columns: repeat(2, 1fr); }
.att-mini-stat { text-align: center; }
.att-mini-note { font-size: 0.78rem; color: #6b7280; margin: 0; padding: 0 1rem 1rem; text-align: center; }
.att-mini-value { display: block; font-size: 1.25rem; font-weight: 700; color: #1a2332; }
.att-mini-label { font-size: 0.72rem; color: #6b7280; }

/* Attendance card */
.attendance-card-body { padding: 1.2rem; }
.attendance-table {
  width: 100%; min-width: 640px; border-collapse: separate; border-spacing: 0;
  font-size: 0.85rem;
  th { padding: 0.65rem 0.8rem; background: #f8fafc; color: #6b7280; font-weight: 600;
       font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.02em;
       border-bottom: 1px solid #e7edf5; text-align: left; }
  td { padding: 0.7rem 0.8rem; border-bottom: 1px solid #f3f4f6; color: #374151; vertical-align: middle; white-space: nowrap; }
  tr:last-child td { border-bottom: none; }
  tr:hover td { background: #f8fafc; }
}
.att-user { display: flex; align-items: center; gap: 0.6rem; }
.att-avatar {
  width: 32px; height: 32px; border-radius: 50%; background: #e7edf5;
  display: flex; align-items: center; justify-content: center;
  font-size: 0.8rem; font-weight: 700; color: #2453a7; flex-shrink: 0;
}
.att-user-name { font-weight: 500; color: #1a2332; font-size: 0.85rem; }
.att-user-email { font-size: 0.75rem; color: #9ca3af; }
.att-duration { font-family: monospace; font-size: 0.82rem; color: #374151; }
.att-status-badge {
  display: inline-flex; align-items: center; gap: 0.3rem;
  font-size: 0.75rem; font-weight: 500; padding: 0.2rem 0.55rem; border-radius: 6px;
  &.att-present { background: rgba(24,121,78,0.1); color: #18794e; }
  &.att-left { background: rgba(107,114,128,0.1); color: #6b7280; }
  .bi { font-size: 0.5rem; }
}
.empty-attendance {
  text-align: center; padding: 2rem 1rem; color: #9ca3af;
  .bi { font-size: 2rem; display: block; margin-bottom: 0.5rem; }
  p { margin: 0; font-size: 0.875rem; }
}

/* Reschedule Modal */
.modal-overlay {
  position: fixed; top: 0; left: 0; right: 0; bottom: 0; padding: 1rem;
  background: rgba(0, 0, 0, 0.5); display: flex;
  align-items: center; justify-content: center; z-index: 10001;
  animation: fadeIn 0.2s ease;
}
.modal-dialog-custom {
  background: #fff; border-radius: 16px; width: 100%; max-width: 440px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.2); overflow: hidden;
  animation: slideUp 0.25s ease;
}
.modal-header-custom {
  display: flex; align-items: center; justify-content: space-between;
  padding: 1.2rem 1.5rem; border-bottom: 1px solid #e7edf5;
}
.modal-title-custom { font-size: 1.05rem; font-weight: 700; color: #1a2332; margin: 0; }
.modal-close-btn { background: none; border: none; font-size: 1.5rem; color: #6b7280; cursor: pointer; &:hover { color: #1a2332; } }
.modal-body-custom { padding: 1.5rem; }
.modal-footer-custom { display: flex; gap: 0.75rem; justify-content: flex-end; padding: 1rem 1.5rem; border-top: 1px solid #e7edf5; }

@keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }
@keyframes slideUp { from { opacity: 0; transform: translateY(20px); } to { opacity: 1; transform: translateY(0); } }
</style>