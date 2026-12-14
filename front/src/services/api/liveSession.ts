import apiClient from './index';
import {
  JitsiJoinResponse,
  LiveSession,
  LiveSessionAttendanceSummary,
  LiveSessionCreatePayload,
  LiveSessionReschedulePayload,
  LiveSessionUpdatePayload,
} from '../../types/api';

export const createLiveSession = async (data: LiveSessionCreatePayload): Promise<LiveSession> => {
  const response = await apiClient.post<LiveSession>('/live-sessions/', data);
  return response.data;
};

export const getAllLiveSessions = async (params?: { skip?: number; limit?: number }): Promise<LiveSession[]> => {
  const response = await apiClient.get<LiveSession[]>('/live-sessions/', { params });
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

export const deleteLiveSession = async (sessionId: number): Promise<any> => {
  const response = await apiClient.delete(`/live-sessions/${sessionId}`);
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
