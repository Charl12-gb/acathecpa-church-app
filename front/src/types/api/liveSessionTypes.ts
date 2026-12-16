import { User } from './userTypes';

export enum LiveSessionStatus {
  SCHEDULED = 'scheduled',
  LIVE = 'live',
  ENDED = 'ended',
}

/** Résultat de l'email aux étudiants (null quand aucun email n'était à envoyer). */
export interface LiveSessionNotification {
  sent: number;
  failed: boolean;
  /** Email « déplacée » non renvoyé : le précédent est parti il y a moins de 10 minutes. */
  throttled?: boolean;
}

export interface LiveSession {
  id: number;
  course_id?: number | null;
  /** Nom de la formation ; null pour une session ouverte à tous. */
  course_title?: string | null;
  /** Session sans formation, ouverte à tous les utilisateurs connectés. */
  open_to_all?: boolean;
  title: string;
  description?: string | null;
  scheduled_for: string;
  duration_minutes?: number | null;
  host_id: number;
  host?: User | null;
  status: LiveSessionStatus;
  actual_started_at?: string | null;
  actual_ended_at?: string | null;
  /** Seulement dans la réponse d'une création, modification, reprogrammation ou suppression. */
  notification?: LiveSessionNotification | null;
}

/** Liste de gestion (sessions animées ; toutes pour un admin), paginée. */
export interface ManagedLiveSessionsPage {
  results: LiveSession[];
  count: number;
  counts: { all: number; scheduled: number; live: number; ended: number };
}

/** Formation proposée dans le formulaire de session. */
export interface LiveSessionCourseOption {
  id: number;
  title: string;
  status: string;
  instructor_name?: string | null;
}

export interface LiveSessionCreatePayload {
  course_id?: number | null;
  /** Aucune formation : session ouverte à tous (choix explicite). */
  open_to_all?: boolean;
  title: string;
  description?: string;
  scheduled_for: string;
  duration_minutes?: number;
}

export interface LiveSessionUpdatePayload {
  title?: string;
  description?: string;
  scheduled_for?: string;
  duration_minutes?: number;
  status?: LiveSessionStatus;
}

export interface LiveSessionReschedulePayload {
  scheduled_for: string;
  duration_minutes?: number;
  title?: string;
  description?: string;
}

export interface LiveSessionAttendanceMember {
  user_id: number;
  user_name?: string | null;
  user_email?: string | null;
  first_joined_at?: string | null;
  last_joined_at?: string | null;
  last_left_at?: string | null;
  total_duration_seconds: number;
  join_count: number;
  is_present: boolean;
}

export interface LiveSessionAttendanceSummary {
  session_id: number;
  title: string;
  status: LiveSessionStatus;
  open_to_all?: boolean;
  scheduled_for: string;
  planned_duration_minutes?: number | null;
  actual_started_at?: string | null;
  actual_ended_at?: string | null;
  actual_duration_seconds: number;
  unique_attendees: number;
  present_count: number;
  /** Inscrits à la formation (sans l'animateur) ; null pour une session ouverte à tous. */
  expected_attendees?: number | null;
  /** Inscrits venus (numérateur du taux). */
  enrolled_attendees?: number | null;
  attendance_rate?: number | null;
  attendees: LiveSessionAttendanceMember[];
}

export interface JitsiJoinResponse {
  app_id: string;
  domain: string;
  room: string;
  url: string;
  jwt: string | null;
  uid: number;
}
