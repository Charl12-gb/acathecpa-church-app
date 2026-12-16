import apiClient from './index';
import {
  JitsiJoinResponse,
  LiveSession,
  LiveSessionAttendanceSummary,
  LiveSessionCourseOption,
  LiveSessionCreatePayload,
  LiveSessionNotification,
  LiveSessionReschedulePayload,
  LiveSessionUpdatePayload,
  ManagedLiveSessionsPage,
} from '../../types/api';
import { plural, pluralWord } from '../ui/plural';

export const createLiveSession = async (data: LiveSessionCreatePayload): Promise<LiveSession> => {
  const response = await apiClient.post<LiveSession>('/live-sessions/', data);
  return response.data;
};

/** Sessions où l'on est invité : formations suivies ou enseignées, sessions ouvertes à tous. */
export const getAllLiveSessions = async (params?: { skip?: number; limit?: number }): Promise<LiveSession[]> => {
  const response = await apiClient.get<LiveSession[]>('/live-sessions/', { params });
  return response.data;
};

/** Sessions que l'on gère (celles que l'on anime ; toutes pour un admin), page par page. */
export const getManagedLiveSessions = async (
  params: { status?: string; skip?: number; limit?: number } = {},
): Promise<ManagedLiveSessionsPage> => {
  const response = await apiClient.get<ManagedLiveSessionsPage>('/live-sessions/', {
    params: { ...params, scope: 'manage' },
  });
  return response.data;
};

/** Formations auxquelles on peut rattacher une session (toutes pour un admin). */
export const getLiveSessionCourseOptions = async (): Promise<LiveSessionCourseOption[]> => {
  const response = await apiClient.get<LiveSessionCourseOption[]>('/live-sessions/courses');
  return response.data;
};

export const getLiveSessionsForCourse = async (courseId: number, params?: { skip?: number; limit?: number }): Promise<LiveSession[]> => {
  const response = await apiClient.get<LiveSession[]>(`/live-sessions/course/${courseId}`, { params });
  return response.data;
};

export const getLiveSessionById = async (sessionId: number): Promise<LiveSession> => {
  const response = await apiClient.get<LiveSession>(`/live-sessions/${sessionId}`);
  return response.data;
};

export const getLiveSessionAttendance = async (sessionId: number): Promise<LiveSessionAttendanceSummary> => {
  const response = await apiClient.get<LiveSessionAttendanceSummary>(`/live-sessions/${sessionId}/attendance`);
  return response.data;
};

export const updateLiveSession = async (sessionId: number, data: LiveSessionUpdatePayload): Promise<LiveSession> => {
  const response = await apiClient.put<LiveSession>(`/live-sessions/${sessionId}`, data);
  return response.data;
};

export const updateLiveSessionStatus = async (sessionId: number, status: string): Promise<LiveSession> => {
  const response = await apiClient.patch<LiveSession>(`/live-sessions/${sessionId}/status`, { status });
  return response.data;
};

export const rescheduleLiveSession = async (sessionId: number, data: LiveSessionReschedulePayload): Promise<LiveSession> => {
  const response = await apiClient.post<LiveSession>(`/live-sessions/${sessionId}/reschedule`, data);
  return response.data;
};

export const deleteLiveSession = async (sessionId: number): Promise<LiveSession> => {
  const response = await apiClient.delete<LiveSession>(`/live-sessions/${sessionId}`);
  return response.data;
};

export const joinLiveSession = async (sessionId: number): Promise<JitsiJoinResponse> => {
  const response = await apiClient.post<JitsiJoinResponse>(`/live-sessions/${sessionId}/join`);
  return response.data;
};

export const leaveLiveSession = async (sessionId: number): Promise<void> => {
  await apiClient.post(`/live-sessions/${sessionId}/leave`);
};

// === Dates of the sessions ===
// The <input type="date"> and <input type="time"> fields hold the browser's local
// time: it is sent to the API as an ISO date with its offset (UTC), and every date
// received from the API is displayed in the browser's local time.
const pad = (n: number) => String(n).padStart(2, '0');

/** « 2026-12-14 » + « 16:03 » (heure locale) → « 2026-12-14T15:03:00.000Z » à Paris en hiver. */
export const localDateTimeToIso = (date: string, time: string): string =>
  new Date(`${date}T${time}:00`).toISOString();

/** Date ISO reçue de l'API → valeurs des champs date / heure, en heure locale. */
export const isoToLocalDateTime = (iso: string | Date): { date: string; time: string } => {
  const d = new Date(iso);
  return {
    date: `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`,
    time: `${pad(d.getHours())}:${pad(d.getMinutes())}`,
  };
};

/** Valeurs par défaut des champs : maintenant + `minutesFromNow`, en heure locale. */
export const defaultLocalDateTime = (minutesFromNow = 15) =>
  isoToLocalDateTime(new Date(Date.now() + minutesFromNow * 60 * 1000));

/** Même tolérance que l'API pour une session programmée « maintenant ». */
export const PAST_TOLERANCE_MS = 5 * 60 * 1000;

/** Vrai si la date / heure locale saisie est déjà passée. */
export const isPastLocalDateTime = (date: string, time: string): boolean =>
  new Date(`${date}T${time}:00`).getTime() < Date.now() - PAST_TOLERANCE_MS;

export const PAST_DATE_MESSAGE = 'La date et l’heure de la session sont déjà passées : choisissez un moment à venir.';

/** En cours, à venir ou passée, d'après le statut ET l'heure (une session oubliée « en direct » finit par passer). */
export type LiveSessionPhase = 'live' | 'upcoming' | 'past';

const DEFAULT_DURATION_MIN = 60;
const LIVE_GRACE_MIN = 60;

export const liveSessionPhase = (
  session: Pick<LiveSession, 'status' | 'scheduled_for' | 'duration_minutes' | 'actual_started_at'>,
  now: number = Date.now(),
): LiveSessionPhase => {
  if (session.status === 'ended') return 'past';
  const durationMs = (session.duration_minutes || DEFAULT_DURATION_MIN) * 60 * 1000;
  if (session.status === 'live') {
    const start = new Date(session.actual_started_at || session.scheduled_for).getTime();
    return now > start + durationMs + LIVE_GRACE_MIN * 60 * 1000 ? 'past' : 'live';
  }
  return now > new Date(session.scheduled_for).getTime() + durationMs ? 'past' : 'upcoming';
};

// === Formation d'une session ===
export const OPEN_TO_ALL_LABEL = 'Ouverte à tous';
/** Choix du formulaire pour une session sans formation. */
export const OPEN_TO_ALL_CHOICE = 'open';
export const OPEN_TO_ALL_OPTION_LABEL = 'Aucune formation : session ouverte à tous';

/** Nom de la formation, « Ouverte à tous », ou « Sans formation » (formation supprimée). */
export const liveSessionCourseLabel = (session: Pick<LiveSession, 'open_to_all' | 'course_title'>): string =>
  session.open_to_all ? OPEN_TO_ALL_LABEL : (session.course_title || 'Sans formation');

/** Texte du lien copié, selon les personnes qui peuvent rejoindre la session. */
export const linkCopiedMessage = (session: Pick<LiveSession, 'open_to_all'>): string =>
  session.open_to_all
    ? 'Lien copié : toute personne connectée à la plateforme peut rejoindre la session.'
    : 'Lien copié : à partager avec les étudiants inscrits à la formation.';

// === Durée ===
export const MIN_DURATION_MINUTES = 15;
export const MAX_DURATION_MINUTES = 480;
export const DURATION_MESSAGE = `La durée doit être comprise entre ${MIN_DURATION_MINUTES} et ${MAX_DURATION_MINUTES} minutes.`;

/** Message d'erreur si la durée saisie est hors bornes (vide : durée non précisée, acceptée). */
export const durationError = (minutes: number | string | null | undefined): string => {
  if (minutes === null || minutes === undefined || minutes === '') return '';
  const n = Number(minutes);
  return Number.isInteger(n) && n >= MIN_DURATION_MINUTES && n <= MAX_DURATION_MINUTES ? '' : DURATION_MESSAGE;
};

// === Emails aux étudiants ===
/** Date changée deux fois en moins de 10 minutes : la session est enregistrée, sans nouvel email. */
export const MOVED_EMAIL_THROTTLED_MESSAGE =
  'Session mise à jour. Les étudiants ont déjà été prévenus il y a moins de 10 minutes : pas de nouvel email.';

export type LiveSessionAction = 'scheduled' | 'started' | 'moved' | 'updated' | 'rescheduled' | 'deleted';

const ACTION_TEXTS: Record<LiveSessionAction, { done: string; sentence: string }> = {
  scheduled: { done: 'Session programmée', sentence: 'La session est programmée' },
  started: { done: 'Session démarrée', sentence: 'La session est démarrée' },
  moved: { done: 'Session déplacée', sentence: 'La session est déplacée' },
  updated: { done: 'Session mise à jour', sentence: 'La session est mise à jour' },
  rescheduled: { done: 'Session reprogrammée', sentence: 'La session est reprogrammée' },
  deleted: { done: 'Session supprimée', sentence: 'La session est supprimée' },
};

/**
 * Message à montrer après une action, d'après l'email envoyé par l'API :
 * « Session programmée : 3 étudiants prévenus par email. », ou l'échec de l'envoi.
 */
export const notificationFeedback = (
  action: LiveSessionAction,
  notification: LiveSessionNotification | null | undefined,
): { ok: boolean; message: string } => {
  const texts = ACTION_TEXTS[action];
  if (notification?.throttled) return { ok: true, message: MOVED_EMAIL_THROTTLED_MESSAGE };
  if (notification?.failed) {
    return { ok: false, message: `${texts.sentence}, mais les étudiants n’ont pas pu être prévenus par email.` };
  }
  if (notification && notification.sent > 0) {
    const n = notification.sent;
    return { ok: true, message: `${texts.done} : ${plural(n, 'étudiant')} ${pluralWord(n, 'prévenu')} par email.` };
  }
  return { ok: true, message: `${texts.done}.` };
};

/** Message affiché aux participants quand l'animateur termine la session. */
export const SESSION_ENDED_MESSAGE = 'La session est terminée.';
