<template>
  <div class="container-fluid py-4">
    <!-- Active meeting -->
    <div v-if="videoStore.activeMeetingUrl" class="meeting-wrap">
      <div class="d-flex justify-content-between align-items-center mb-2">
        <strong>{{ activeSession?.title }}</strong>
        <button class="btn btn-outline-danger btn-sm" @click="leave">
          <i class="bi bi-box-arrow-left me-1"></i>Quitter la session
        </button>
      </div>
      <iframe
        :src="videoStore.activeMeetingUrl"
        class="meeting-iframe"
        allow="camera; microphone; fullscreen; display-capture; autoplay; clipboard-write"
      ></iframe>
    </div>

    <template v-else>
      <h2 class="mb-1">Sessions en direct</h2>
      <p class="text-muted mb-4">Les visioconférences des formations que vous suivez, et celles ouvertes à tous.</p>

      <div v-if="videoStore.endedMessage" class="alert alert-info d-flex align-items-center" role="status">
        <i class="bi bi-info-circle me-2"></i>{{ videoStore.endedMessage }}
      </div>
      <div v-if="loading" class="text-center py-5">
        <div class="spinner-border text-primary" role="status"><span class="visually-hidden">Chargement...</span></div>
      </div>
      <div v-else-if="error" class="alert alert-danger">{{ error }}</div>
      <template v-else>
        <div v-if="linkError" class="alert alert-warning" role="alert">{{ linkError }}</div>
        <div v-if="!sessions.length" class="alert alert-info">
          Aucune session en direct pour le moment.
        </div>

        <template v-else>
          <div v-if="joinError" class="alert alert-warning" role="alert">{{ joinError }}</div>
          <section v-for="group in groups" :key="group.key" class="mb-4" :class="`group-${group.key}`">
            <template v-if="group.items.length">
              <h5 class="mb-3">{{ group.label }}</h5>
              <div class="list-group">
                <div
                  v-for="s in group.items"
                  :id="`session-${s.id}`"
                  :key="s.id"
                  class="list-group-item session-item d-flex flex-wrap gap-3 align-items-center"
                  :class="{ 'is-highlighted': highlightedId === s.id }"
                >
                  <div class="flex-grow-1 session-main">
                    <div class="fw-semibold">
                      {{ s.title }}
                      <span v-if="group.key === 'live'" class="badge bg-danger ms-2">En direct</span>
                      <span v-else-if="group.key === 'past'" class="badge bg-secondary-subtle text-secondary-emphasis ms-2">
                        {{ s.status === LiveSessionStatus.SCHEDULED ? 'Non tenue' : 'Terminée' }}
                      </span>
                    </div>
                    <div class="session-course small" :class="{ 'is-open': s.open_to_all }">
                      <i class="bi me-1" :class="s.open_to_all ? 'bi-globe2' : 'bi-journal-bookmark'" aria-hidden="true"></i>{{ liveSessionCourseLabel(s) }}
                    </div>
                    <small class="text-muted">
                      <template v-if="group.key === 'live' && s.actual_started_at">Commencée à {{ formatTime(s.actual_started_at) }}</template>
                      <template v-else>{{ formatDate(s.scheduled_for) }}</template>
                      <template v-if="s.duration_minutes"> · {{ s.duration_minutes }} min</template>
                      <template v-if="s.host?.name"> · {{ s.host.name }}</template>
                    </small>
                    <p v-if="s.description" class="small mb-0 mt-1">{{ s.description }}</p>
                  </div>
                  <button v-if="group.key === 'live'" class="btn btn-primary btn-sm"
                    :disabled="joiningId === s.id" @click="join(s)">
                    <span v-if="joiningId === s.id" class="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>
                    Rejoindre
                  </button>
                  <small v-else-if="group.key === 'upcoming'" class="text-muted waiting-hint">
                    <i class="bi bi-hourglass-split me-1"></i>Le bouton « Rejoindre » apparaîtra quand le formateur aura démarré la session.
                  </small>
                </div>
              </div>
            </template>
          </section>
          <div v-if="hasMore" class="text-center">
            <button class="btn btn-outline-secondary btn-sm" :disabled="loadingMore" @click="loadMore">
              <span v-if="loadingMore" class="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>
              Afficher les sessions plus anciennes
            </button>
          </div>
        </template>
      </template>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onBeforeUnmount, ref, watch } from 'vue';
import { useRoute } from 'vue-router';
import axios from 'axios';
import {
  getAllLiveSessions,
  getLiveSessionById,
  liveSessionCourseLabel,
  liveSessionPhase,
  type LiveSessionPhase,
} from '../../../services/api/liveSession';
import { getApiErrorMessage } from '../../../services/api/errors';
import { useVideoConferenceStore } from '../../../stores/videoConference';
import { useAuthStore } from '../../../stores/auth';
import { LiveSessionStatus, type LiveSession } from '../../../types/api/liveSessionTypes';

const videoStore = useVideoConferenceStore();
const authStore = useAuthStore();
const route = useRoute();

const PAGE_SIZE = 50;
// Mise à jour automatique de la liste (statuts « En direct », « Rejoindre »).
const REFRESH_MS = 60_000;

const sessions = ref<LiveSession[]>([]);
const loading = ref(true);
const loadingMore = ref(false);
const hasMore = ref(false);
const error = ref<string | null>(null);
const joinError = ref<string | null>(null);
const linkError = ref<string | null>(null);
const joiningId = ref<number | null>(null);
const activeSession = ref<LiveSession | null>(null);
// A link shared by the trainer (/my-live-sessions?session=12) points at one session.
const highlightedId = ref<number | null>(Number(route?.query?.session) || null);

// Neutral message: the technical setup of the video conference is the staff's business.
const UNAVAILABLE = 'Session indisponible pour le moment, contactez le formateur.';
const LINK_UNAVAILABLE = 'Cette session n’existe plus, ou elle est réservée aux étudiants inscrits à sa formation.';

// Classified by status AND time: a session forgotten « live » or never started ends up in the past.
const now = ref(Date.now());
const byTime = (a: LiveSession, b: LiveSession) => a.scheduled_for.localeCompare(b.scheduled_for);
const groups = computed(() => {
  const phaseOf = (s: LiveSession): LiveSessionPhase => liveSessionPhase(s, now.value);
  const of = (phase: LiveSessionPhase) => sessions.value.filter(s => phaseOf(s) === phase);
  return [
    { key: 'live', label: 'En cours', items: of('live').sort(byTime) },
    { key: 'upcoming', label: 'À venir', items: of('upcoming').sort(byTime) },
    { key: 'past', label: 'Passées', items: of('past').sort((a, b) => byTime(b, a)) },
  ];
});

// API dates are in UTC: displayed in the browser's local time.
const formatDate = (iso: string) =>
  new Date(iso).toLocaleString('fr-FR', { dateStyle: 'full', timeStyle: 'short' });
const formatTime = (iso: string) =>
  new Date(iso).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });

// Recharge les pages déjà affichées (une seule en général).
const fetchPages = async (count: number): Promise<LiveSession[]> => {
  const rows: LiveSession[] = [];
  for (let skip = 0; skip < Math.max(count, PAGE_SIZE); skip += PAGE_SIZE) {
    const page = await getAllLiveSessions({ skip, limit: PAGE_SIZE });
    rows.push(...page);
    if (page.length < PAGE_SIZE) {
      hasMore.value = false;
      return rows;
    }
  }
  hasMore.value = true;
  return rows;
};

// La session du lien partagé n'est pas dans la liste (session qu'on anime, ou plus
// ancienne) : elle est chargée à part.
const ensureHighlighted = async () => {
  const id = highlightedId.value;
  if (!id || sessions.value.some(s => s.id === id) || linkError.value) return;
  try {
    const linked = await getLiveSessionById(id);
    sessions.value = [...sessions.value, linked];
  } catch {
    linkError.value = LINK_UNAVAILABLE;
  }
};

const load = async () => {
  try {
    sessions.value = await fetchPages(sessions.value.length);
    error.value = null;
    await ensureHighlighted();
  } catch (err) {
    // Une mise à jour automatique qui échoue garde la liste affichée.
    if (!sessions.value.length) error.value = getApiErrorMessage(err, 'Impossible de charger les sessions.');
  } finally {
    now.value = Date.now();
    scheduleNextStart();
  }
};

const loadMore = async () => {
  loadingMore.value = true;
  try {
    const page = await getAllLiveSessions({ skip: sessions.value.length, limit: PAGE_SIZE });
    const known = new Set(sessions.value.map(s => s.id));
    sessions.value = [...sessions.value, ...page.filter(s => !known.has(s.id))];
    hasMore.value = page.length === PAGE_SIZE;
  } catch (err) {
    joinError.value = getApiErrorMessage(err, 'Impossible de charger les sessions plus anciennes.');
  } finally {
    loadingMore.value = false;
  }
};

const join = async (session: LiveSession) => {
  joinError.value = null;
  joiningId.value = session.id;
  try {
    await videoStore.joinMeeting(session.id, authStore.user?.name || authStore.user?.email || 'Étudiant');
    activeSession.value = session;
  } catch (err) {
    joinError.value = axios.isAxiosError(err) && err.response?.status === 503
      ? UNAVAILABLE
      : getApiErrorMessage(err, UNAVAILABLE);
  } finally {
    joiningId.value = null;
  }
};

const leave = async () => {
  await videoStore.leaveMeeting();
  activeSession.value = null;
  void load();
};

// L'animateur a terminé la session pendant la réunion : retour à la liste, à jour.
watch(() => videoStore.endedMessage, (message) => {
  if (!message) return;
  activeSession.value = null;
  void load();
});

// --- Mises à jour automatiques : toutes les 60 s quand la page est visible, au
// retour sur la page, et à l'heure prévue de la prochaine session.
let refreshTimer: ReturnType<typeof setInterval> | null = null;
let startTimer: ReturnType<typeof setTimeout> | null = null;
const MAX_TIMEOUT_MS = 2_147_000_000;

const isVisible = () => typeof document === 'undefined' || document.visibilityState !== 'hidden';
const autoRefresh = () => {
  now.value = Date.now();
  if (!isVisible() || videoStore.activeMeetingUrl || loading.value) return;
  void load();
};

function scheduleNextStart() {
  if (startTimer) clearTimeout(startTimer);
  startTimer = null;
  const nowMs = Date.now();
  const next = sessions.value
    .filter(s => s.status === LiveSessionStatus.SCHEDULED)
    .map(s => new Date(s.scheduled_for).getTime())
    .filter(t => t > nowMs)
    .sort((a, b) => a - b)[0];
  if (next) startTimer = setTimeout(autoRefresh, Math.min(next - nowMs + 5_000, MAX_TIMEOUT_MS));
}

const onVisibilityChange = () => { if (isVisible()) autoRefresh(); };

onMounted(async () => {
  await load();
  loading.value = false;
  refreshTimer = setInterval(autoRefresh, REFRESH_MS);
  document.addEventListener('visibilitychange', onVisibilityChange);
  if (highlightedId.value) {
    await nextTick();
    document.getElementById(`session-${highlightedId.value}`)?.scrollIntoView?.({ behavior: 'smooth', block: 'center' });
  }
});

onBeforeUnmount(() => {
  if (refreshTimer) clearInterval(refreshTimer);
  if (startTimer) clearTimeout(startTimer);
  document.removeEventListener('visibilitychange', onVisibilityChange);
  if (videoStore.activeMeetingUrl) videoStore.leaveMeeting();
  videoStore.endedMessage = '';
});
</script>

<style scoped>
.meeting-iframe {
  width: 100%;
  height: 75vh;
  border: 0;
  border-radius: 8px;
  background: #000;
}
.is-highlighted {
  border-left: 4px solid #2453a7;
  background: #f4f8ff;
}
.waiting-hint {
  max-width: 320px;
}
.session-main {
  min-width: 0;
}
.session-course {
  color: #2453a7;
  font-weight: 500;
  margin: 0.15rem 0;
}
.session-course.is-open {
  color: #18794e;
}
@media (max-width: 576px) {
  .waiting-hint {
    max-width: none;
  }
}
</style>
