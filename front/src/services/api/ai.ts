// Assistant IA (Claude) : crédits, abonnements, rédaction et photos libres.
// La clé de Claude reste sur le serveur : le navigateur n'envoie que la demande.
import axios from 'axios';
import apiClient from './index';
import { getApiErrorMessage } from './errors';

export type AiActionKey =
  | 'course_plan'
  | 'course_lesson'
  | 'course_quiz'
  | 'section_edit'
  | 'article'
  | 'field_edit'
  | 'cover_photo';

export type AiLanguage = 'fr' | 'en';

/** Libellés de secours (l'API donne les siens dans /ai/account et /ai/admin/costs). */
export const AI_ACTION_LABELS: Record<AiActionKey, string> = {
  course_plan: "Plan d'un cours",
  course_lesson: "Rédaction d'une leçon",
  course_quiz: 'Questions de quiz',
  section_edit: "Modification d'une section",
  article: "Rédaction d'un article",
  field_edit: "Modification d'un champ",
  cover_photo: 'Photo libre importée',
};

export const aiActionLabel = (action: string): string =>
  AI_ACTION_LABELS[action as AiActionKey] ?? 'Autre action';

// ── Compte de l'utilisateur ──────────────────────────────────────────────

export interface AiCreditBatch {
  id: number;
  plan_name: string;
  credits_granted: number;
  credits_remaining: number;
  purchased_at: string;
  expires_at: string;
  expired: boolean;
}

export interface AiActionCost {
  action: AiActionKey;
  label: string;
  credits: number;
}

export interface AiAccount {
  configured: boolean;
  photos_configured: boolean;
  balance: number;
  next_expiry: { credits: number; expires_at: string } | null;
  batches: AiCreditBatch[];
  costs: Partial<Record<AiActionKey, number>>;
  actions: AiActionCost[];
}

export interface AiPlan {
  id: number;
  name: string;
  description: string;
  /** En FCFA, entier. */
  price: number;
  credits: number;
  validity_days: number;
}

export interface AiUsageItem {
  id: number;
  action: AiActionKey;
  action_label: string;
  credits: number;
  status: 'succeeded' | 'refunded';
  status_label: string;
  created_at: string;
  target_label: string;
}

export interface AiUsagePage {
  count: number;
  results: AiUsageItem[];
}

/** 20 lignes par page (règle de l'API). */
export const AI_USAGE_PAGE_SIZE = 20;

export const getAiAccount = async (): Promise<AiAccount> =>
  (await apiClient.get<AiAccount>('/ai/account')).data;

export const getAiPlans = async (): Promise<AiPlan[]> =>
  (await apiClient.get<AiPlan[]>('/ai/plans')).data;

export const getAiUsage = async (page = 1): Promise<AiUsagePage> =>
  (await apiClient.get<AiUsagePage>('/ai/usage', { params: { page } })).data;

// ── Rédaction ────────────────────────────────────────────────────────────

export type CourseLevel = 'beginner' | 'intermediate' | 'advanced';

export interface CoursePlanInput {
  topic: string;
  audience?: string;
  level?: CourseLevel;
  sections_count?: number;
  lessons_per_section?: number;
  categories?: string[];
  notes?: string;
  language?: AiLanguage;
}

export interface CoursePlanResult {
  title: string;
  short_description: string;
  description: string;
  objectives: string[];
  prerequisites: string[];
  level: CourseLevel;
  category: string;
  sections: Array<{ title: string; description: string; lessons: Array<{ title: string; duration: string }> }>;
}

export interface CourseLessonInput {
  course: { title: string; description?: string; level?: string };
  section_title: string;
  lesson_title: string;
  other_lessons?: string[];
  notes?: string;
  language?: AiLanguage;
}

export interface CourseLessonResult {
  content_body: string;
  duration: string;
}

export type AiQuestionType = 'multiple_choice' | 'essay';

export interface CourseQuizInput {
  course_title: string;
  scope_title?: string;
  lessons: Array<{ title: string; content: string }>;
  questions_count?: number;
  question_types?: AiQuestionType[];
  language?: AiLanguage;
}

/** Même format que les questions envoyées par CourseTestEditor. */
export interface AiQuizQuestion {
  question_text: string;
  question_type: AiQuestionType;
  options: Array<{ text: string; is_correct: boolean }> | null;
  correct_answer_data?: unknown;
  points: number;
}

export interface CourseQuizResult {
  questions: AiQuizQuestion[];
}

export interface SectionEditInput {
  course: { title: string; description?: string };
  section: { title: string; text_content?: string; lessons: Array<{ title: string; content_body?: string }> };
  instruction: string;
  language?: AiLanguage;
}

export interface SectionEditResult {
  section: { title: string; text_content: string; lessons: Array<{ title: string; content_body: string }> };
}

export type ArticleTone = 'pedagogique' | 'inspirant' | 'formel' | 'convivial';
export type ArticleLength = 'court' | 'moyen' | 'long';

export interface ArticleInput {
  topic: string;
  audience?: string;
  tone?: ArticleTone;
  length?: ArticleLength;
  notes?: string;
  language?: AiLanguage;
}

export interface ArticleResult {
  title: string;
  description: string;
  content_body: string;
  tags: string[];
}

export type FieldFormat = 'text' | 'html' | 'list';
export type FieldValue = string | string[];

export interface FieldEditInput {
  field: { label: string; format: FieldFormat; value: FieldValue };
  instruction: string;
  context: { kind: 'course' | 'article'; title?: string; description?: string };
  language?: AiLanguage;
}

export interface FieldEditResult {
  value: FieldValue;
}

export interface AiGenerateMap {
  course_plan: [CoursePlanInput, CoursePlanResult];
  course_lesson: [CourseLessonInput, CourseLessonResult];
  course_quiz: [CourseQuizInput, CourseQuizResult];
  section_edit: [SectionEditInput, SectionEditResult];
  article: [ArticleInput, ArticleResult];
  field_edit: [FieldEditInput, FieldEditResult];
}

export type AiGenerateAction = keyof AiGenerateMap;

export interface AiGenerateResponse<A extends AiGenerateAction> {
  action: A;
  result: AiGenerateMap[A][1];
  credits_spent: number;
  balance: number;
}

export const generateWithAi = async <A extends AiGenerateAction>(
  action: A,
  input: AiGenerateMap[A][0],
): Promise<AiGenerateResponse<A>> =>
  (await apiClient.post<AiGenerateResponse<A>>('/ai/generate', { action, input }, { timeout: 180_000 })).data;

// ── Photos libres (Pexels) ───────────────────────────────────────────────

export interface AiPhoto {
  id: number;
  thumb: string;
  preview: string;
  width: number;
  height: number;
  photographer: string;
  photographer_url: string;
  pexels_url: string;
  alt: string;
}

export interface AiPhotoSearch {
  photos: AiPhoto[];
  page: number;
  has_more: boolean;
  cost: number;
}

export interface AiPhotoImport {
  url: string;
  credit: string;
  credits_spent: number;
  balance: number;
}

export const searchAiPhotos = async (q: string, page = 1): Promise<AiPhotoSearch> =>
  (await apiClient.get<AiPhotoSearch>('/ai/photos/search', { params: { q, page } })).data;

export const importAiPhoto = async (photoId: number): Promise<AiPhotoImport> =>
  (await apiClient.post<AiPhotoImport>('/ai/photos/import', { photo_id: photoId }, { timeout: 120_000 })).data;

// ── Administration ───────────────────────────────────────────────────────

export interface AiAdminPlan extends AiPlan {
  is_active: boolean;
  sort_order: number;
  purchases_count: number;
}

export interface AiAdminPlanPayload {
  name: string;
  description: string;
  price: number;
  credits: number;
  validity_days: number;
  is_active: boolean;
  sort_order: number;
}

export interface AiStats {
  revenue: number;
  plans_sold: number;
  credits_sold: number;
  credits_used: number;
  credits_expired: number;
  requests: Partial<Record<AiActionKey, number>>;
  failed_requests: number;
  estimated_cost_usd: number;
  users: Array<{
    user_id: number;
    name: string;
    email: string;
    credits_bought: number;
    credits_used: number;
    balance: number;
  }>;
}

export const getAdminAiPlans = async (): Promise<AiAdminPlan[]> =>
  (await apiClient.get<AiAdminPlan[]>('/ai/admin/plans')).data;

export const createAdminAiPlan = async (payload: AiAdminPlanPayload): Promise<AiAdminPlan> =>
  (await apiClient.post<AiAdminPlan>('/ai/admin/plans', payload)).data;

export const updateAdminAiPlan = async (id: number, payload: Partial<AiAdminPlanPayload>): Promise<AiAdminPlan> =>
  (await apiClient.patch<AiAdminPlan>(`/ai/admin/plans/${id}`, payload)).data;

export const deleteAdminAiPlan = async (id: number): Promise<void> => {
  await apiClient.delete(`/ai/admin/plans/${id}`);
};

export const getAdminAiCosts = async (): Promise<AiActionCost[]> =>
  (await apiClient.get<AiActionCost[]>('/ai/admin/costs')).data;

export const updateAdminAiCosts = async (costs: Partial<Record<AiActionKey, number>>): Promise<AiActionCost[]> =>
  (await apiClient.put<AiActionCost[]>('/ai/admin/costs', { costs })).data;

export const getAdminAiStats = async (from: string, to: string): Promise<AiStats> =>
  (await apiClient.get<AiStats>('/ai/admin/stats', { params: { from, to } })).data;

// ── Erreurs ──────────────────────────────────────────────────────────────

export interface AiErrorInfo {
  message: string;
  /** Code de l'API (INSUFFICIENT_CREDITS, AI_REFUSED…), ou '' s'il n'y en a pas. */
  code: string;
  status: number;
  /** 402 : crédits nécessaires et solde restant. */
  needed?: number;
  balance?: number;
}

const FALLBACKS: Record<string, string> = {
  INSUFFICIENT_CREDITS: 'Votre solde de crédits est insuffisant. Achetez un abonnement IA pour continuer.',
  AI_NOT_CONFIGURED: "L'assistant IA n'est pas encore disponible. Réessayez plus tard.",
  AI_REFUSED: "Claude n'a pas pu traiter cette demande. Aucun crédit n'a été débité.",
  AI_FAILED: "Claude n'a pas répondu correctement. Aucun crédit n'a été débité. Réessayez.",
  AI_UNAVAILABLE:
    'Le service de rédaction ne répond pas pour le moment. Aucun crédit n’a été débité. Réessayez dans quelques minutes.',
  PHOTOS_NOT_CONFIGURED: "La recherche de photos n'est pas encore disponible.",
  PHOTO_FAILED: "La photo n'a pas pu être importée. Aucun crédit n'a été débité. Réessayez.",
};

const INPUT_FIELD_LABELS: Record<string, string> = {
  'input.topic': 'Sujet',
  'input.audience': 'Public',
  'input.instruction': 'Consigne',
  'input.notes': 'Précisions',
  'input.lesson_title': 'Titre de la leçon',
  'input.section_title': 'Titre de la section',
  'input.lessons': 'Leçons',
  q: 'Recherche',
};

/** Message et code d'une erreur de l'assistant (le « detail » français de l'API d'abord). */
export function aiErrorInfo(error: unknown, fallback = 'La demande n’a pas abouti. Réessayez dans un instant.'): AiErrorInfo {
  if (!axios.isAxiosError(error) || !error.response) {
    return { message: getApiErrorMessage(error, fallback), code: '', status: 0 };
  }
  const { status, data } = error.response;
  const body = (data && typeof data === 'object' ? data : {}) as Record<string, unknown>;
  const code = typeof body.code === 'string' ? body.code : '';
  const detail = typeof body.detail === 'string' && body.detail.trim() ? body.detail.trim() : '';
  const info: AiErrorInfo = {
    message: detail || FALLBACKS[code] || getApiErrorMessage(error, fallback, INPUT_FIELD_LABELS),
    code,
    status,
  };
  if (status === 402 || code === 'INSUFFICIENT_CREDITS') {
    info.code = 'INSUFFICIENT_CREDITS';
    if (typeof body.needed === 'number') info.needed = body.needed;
    if (typeof body.balance === 'number') info.balance = body.balance;
  }
  if (status === 403 && !detail) info.message = "Vous n'avez pas accès à l'assistant IA.";
  return info;
}

// ── Affichage ────────────────────────────────────────────────────────────

/** Fuseau de l'académie (Porto-Novo) : les dates sont les mêmes pour tous. */
export const ACADEMY_TIME_ZONE = 'Africa/Porto-Novo';

/** « 12/03/2027 » à l'heure de l'académie. */
export const academyDate = (iso: string | null | undefined): string => {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleDateString('fr-FR', { timeZone: ACADEMY_TIME_ZONE });
};

/** « 12/03/2027 à 14:05 » à l'heure de l'académie. */
export const academyDateTime = (iso: string | null | undefined): string => {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  const day = date.toLocaleDateString('fr-FR', { timeZone: ACADEMY_TIME_ZONE });
  const time = date.toLocaleTimeString('fr-FR', { timeZone: ACADEMY_TIME_ZONE, hour: '2-digit', minute: '2-digit' });
  return `${day} à ${time}`;
};

/** 5000 → « 5 000 FCFA » (espace insécable). */
export const fcfa = (amount: number | null | undefined): string =>
  `${Math.round(Number(amount) || 0).toLocaleString('fr-FR')} FCFA`;

/** 12.4 → « environ 12,40 $ ». */
export const approxUsd = (amount: number | null | undefined): string =>
  `environ ${(Number(amount) || 0).toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} $`;

/** Texte brut d'un HTML (pour envoyer le contenu des leçons au quiz). */
export const htmlToText = (html: string | null | undefined): string => {
  if (!html) return '';
  const doc = new DOMParser().parseFromString(html, 'text/html');
  doc.querySelectorAll('br').forEach((br) => br.replaceWith('\n'));
  doc.querySelectorAll('p, h1, h2, h3, h4, li, blockquote').forEach((el) => el.append('\n'));
  return (doc.body.textContent || '').replace(/\n{3,}/g, '\n\n').trim();
};
