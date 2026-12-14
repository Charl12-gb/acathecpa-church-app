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
      <p class="text-muted mb-4">Les visioconférences programmées dans les cours que vous suivez.</p>

      <div v-if="loading" class="text-center py-5">
        <div class="spinner-border text-primary" role="status"><span class="visually-hidden">Chargement...</span></div>
      </div>
      <div v-else-if="error" class="alert alert-danger">{{ error }}</div>
      <div v-else-if="!sessions.length" class="alert alert-info">
        Aucune session en direct pour vos cours pour le moment.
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
                class="list-group-item d-flex flex-wrap gap-3 align-items-center"
                :class="{ 'is-highlighted': highlightedId === s.id }"
              >
                <div class="flex-grow-1">
                  <div class="fw-semibold">
                    {{ s.title }}
                    <span v-if="group.key === 'live'" class="badge bg-danger ms-2">En direct</span>
                    <span v-else-if="group.key === 'past'" class="badge bg-secondary-subtle text-secondary-emphasis ms-2">
                      {{ s.status === LiveSessionStatus.SCHEDULED ? 'Non tenue' : 'Terminée' }}
                    </span>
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
      </template>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onBeforeUnmount, ref } from 'vue';
import { useRoute } from 'vue-router';
import axios from 'axios';
import { getAllLiveSessions, liveSessionPhase, type LiveSessionPhase } from '../../../services/api/liveSession';
import { getApiErrorMessage } from '../../../services/api/errors';
import { useVideoConferenceStore } from '../../../stores/videoConference';
import { useAuthStore } from '../../../stores/auth';
import { LiveSessionStatus, type LiveSession } from '../../../types/api/liveSessionTypes';

const videoStore = useVideoConferenceStore();
const authStore = useAuthStore();
const route = useRoute();

const sessions = ref<LiveSession[]>([]);
const loading = ref(true);
const error = ref<string | null>(null);
const joinError = ref<string | null>(null);
const joiningId = ref<number | null>(null);
const activeSession = ref<LiveSession | null>(null);
// A link shared by the trainer (/my-live-sessions?session=12) points at one session.
const highlightedId = ref<number | null>(Number(route?.query?.session) || null);

// Neutral message: the technical setup of the video conference is the staff's business.
const UNAVAILABLE = 'Session indisponible pour le moment, contactez le formateur.';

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
};

let timer: ReturnType<typeof setInterval> | null = null;

onMounted(async () => {
  try {
    sessions.value = await getAllLiveSessions();
  } catch (err) {
    error.value = getApiErrorMessage(err, 'Impossible de charger les sessions.');
  } finally {
    loading.value = false;
  }
  // Sessions move from « À venir » to « En cours » / « Passées » while the page is open.
  timer = setInterval(() => { now.value = Date.now(); }, 60_000);
  if (highlightedId.value) {
    await nextTick();
    document.getElementById(`session-${highlightedId.value}`)?.scrollIntoView?.({ behavior: 'smooth', block: 'center' });
  }
});

onBeforeUnmount(() => {
  if (timer) clearInterval(timer);
  if (videoStore.activeMeetingUrl) videoStore.leaveMeeting();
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
</style>
