/**
 * @file Service methods for interacting with Admin Dashboard related APIs.
 */
import apiClient from './index'; // Assuming this exports the configured Axios instance
import type {
  AdminDashboardStats,
  ProfessorStat,
  RecentActivityItem,
  UserDistribution,
  MonthlyRegistration,
} from '../../types/api/admin_dashboard'; // Corrected path if types are in ../../types/api
import type { Course } from '../../types/api/courseTypes';

const ADMIN_DASHBOARD_BASE_URL = '/admin/dashboard'; // Endpoints are relative to API_V1_STR already in apiClient

/**
 * Fetches overall statistics for the admin dashboard.
 * @returns A promise that resolves to AdminDashboardStats.
 */
export const fetchAdminDashboardStats = async (): Promise<AdminDashboardStats> => {
  try {
    const response = await apiClient.get<AdminDashboardStats>(`${ADMIN_DASHBOARD_BASE_URL}/stats`);
    return response.data;
  } catch (error) {
    console.error('Error fetching admin dashboard stats:', error);
    // In a real app, you might throw a more specific error or return a default/error object
    throw error;
  }
};

/**
 * Fetches a list of statistics for all professors.
 * @returns A promise that resolves to an array of ProfessorStat.
 */
export const fetchAdminProfessors = async (): Promise<ProfessorStat[]> => {
  try {
    const response = await apiClient.get<ProfessorStat[]>(`${ADMIN_DASHBOARD_BASE_URL}/professors`);
    return response.data;
  } catch (error) {
    console.error('Error fetching admin professors stats:', error);
    throw error;
  }
};

export const fetchAdminProfessorCourses = async (
  professorId: number,
  skip: number = 0,
  limit: number = 100,
): Promise<Course[]> => {
  try {
    const response = await apiClient.get<Course[]>(
      `${ADMIN_DASHBOARD_BASE_URL}/professors/${professorId}/courses`,
      { params: { skip, limit } },
    );
    return response.data;
  } catch (error) {
    console.error('Error fetching admin professor courses:', error);
    throw error;
  }
};

/**
 * Fetches a list of recent activities across the platform.
 * @returns A promise that resolves to an array of RecentActivityItem.
 */
export const fetchAdminRecentActivities = async (): Promise<RecentActivityItem[]> => {
  try {
    const response = await apiClient.get<RecentActivityItem[]>(`${ADMIN_DASHBOARD_BASE_URL}/recent-activities`);
    return response.data;
  } catch (error) {
    console.error('Error fetching admin recent activities:', error);
    throw error;
  }
};

/**
 * Fetches the distribution of users by role.
 * @returns A promise that resolves to UserDistribution.
 */
export const fetchAdminUserDistribution = async (): Promise<UserDistribution> => {
  try {
    const response = await apiClient.get<UserDistribution>(`${ADMIN_DASHBOARD_BASE_URL}/user-distribution`);
    return response.data;
  } catch (error) {
    console.error('Error fetching admin user distribution:', error);
    throw error;
  }
};

/**
 * Fetches the number of new user registrations per month.
 * @returns A promise that resolves to an array of MonthlyRegistration.
 */
export const fetchAdminMonthlyRegistrations = async (): Promise<MonthlyRegistration[]> => {
  try {
    const response = await apiClient.get<MonthlyRegistration[]>(`${ADMIN_DASHBOARD_BASE_URL}/monthly-registrations`);
    return response.data;
  } catch (error) {
    console.error('Error fetching admin monthly registrations:', error);
    throw error;
  }
};

/**
 * Libellé (verbe) d'une activité récente, affiché entre son auteur et l'élément visé :
 * « Prof. Kouassi a créé le cours Homilétique ».
 */
const ACTIVITY_LABELS: Record<string, string> = {
  course_created: 'a créé le cours',
  created_course: 'a créé le cours', // ancien code
  user_registered: 'a créé son compte',
  'user.created': 'a créé le compte',
  'user.updated': 'a modifié le profil de',
  'user.role_changed': 'a changé le rôle de',
  'user.deactivated': 'a désactivé le compte',
  'user.reactivated': 'a réactivé le compte',
  'user.password_reset': 'a modifié le mot de passe de',
  'user.deleted': 'a supprimé le compte',
  'user.deleted_with_data': 'a supprimé définitivement le compte',
  'role.permission_granted': 'a accordé une permission au rôle',
  'role.permission_revoked': 'a retiré une permission au rôle',
  'user.permission_override_added': 'a ajouté une dérogation pour',
  'user.permission_override_removed': 'a supprimé une dérogation de',
  'content.status_changed': 'a changé le statut du contenu',
  'content.deleted': 'a supprimé le contenu',
  'course.status_changed': 'a changé le statut du cours',
  'course.reassigned': 'a confié à un autre formateur le cours',
  'course.deleted': 'a supprimé le cours',
  'settings.certificates_updated': 'a modifié le paramètre',
  'professor.profile_updated': 'a modifié le profil public de',
  'team.member_created': "a ajouté à l'équipe",
  'team.member_updated': "a modifié le membre de l'équipe",
  'team.member_deleted': "a retiré de l'équipe",
  'users.newsletter_exported': 'a exporté la liste :',
  'category.created': 'a créé la catégorie',
  'category.updated': 'a modifié la catégorie',
  'category.deleted': 'a supprimé la catégorie',
  'course.quiz_attempt_granted': 'a accordé une tentative supplémentaire :',
  'ai.plan_created': "a créé l'abonnement IA",
  'ai.plan_updated': "a modifié l'abonnement IA",
  'ai.plan_deleted': "a supprimé l'abonnement IA",
  'ai.costs_updated': "a modifié les coûts de l'assistant IA",
};

export const activityLabel = (code: string | null | undefined): string => {
  const value = (code ?? '').trim();
  if (!value) return 'a effectué une action sur';
  if (ACTIVITY_LABELS[value]) return ACTIVITY_LABELS[value];
  // Code inconnu (« lesson_completed »…) : jamais affiché brut.
  if (/^[a-z0-9_.-]+$/i.test(value)) return 'a effectué une action sur';
  return value; // déjà une phrase lisible
};

/** Icône Bootstrap de l'activité. */
export const activityIcon = (code: string | null | undefined): string => {
  const value = code ?? '';
  if (value === 'course_created' || value === 'created_course' || value.startsWith('course.')) return 'bi-journal-text';
  if (value === 'user_registered' || value === 'user.created') return 'bi-person-plus';
  if (value.startsWith('content.')) return 'bi-file-earmark-text';
  if (value.startsWith('role.') || value.includes('permission')) return 'bi-shield-lock';
  if (value.startsWith('user.')) return 'bi-person-gear';
  if (value.startsWith('settings.')) return 'bi-gear';
  if (value.startsWith('ai.')) return 'bi-stars';
  return 'bi-activity';
};

const EN_MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];
const FR_MONTHS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];

/** Libellé français d'un mois du graphique (accepte aussi les anciens libellés anglais « Aug »). */
export const monthLabel = (item: MonthlyRegistration): string => {
  if (item.month_start) {
    const [year, month] = item.month_start.split('-').map(Number);
    if (year && month) return FR_MONTHS[month - 1];
  }
  const index = EN_MONTHS.indexOf((item.month || '').slice(0, 3).toLowerCase());
  return index >= 0 ? FR_MONTHS[index] : item.month;
};
