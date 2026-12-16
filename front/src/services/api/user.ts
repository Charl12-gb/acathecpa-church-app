import apiClient from './index';
import { User, UserUpdatePayload } from '../../types/api'; // Adjust path if necessary
import type { UserRole } from '../../types/api/userTypes';

/** Photo du compte (adresse renvoyée par l'envoi d'image), vide = initiales. */
export type WithAvatar<T> = T & { avatar_url?: string | null };

/** Compte créé depuis la page Utilisateurs (POST /users/). */
export interface AdminUserCreatePayload {
  email: string;
  name: string;
  /** Vide : la personne reçoit une invitation par email pour choisir son mot de passe. */
  password?: string;
  phone?: string;
  country?: string;
  birthdate?: string;
  role?: UserRole;
  avatar_url?: string | null;
}

export type AdminUserCreateResult = WithAvatar<User> & { invitation_sent: boolean };

export const getUsers = async (
  role: string = '',
  skip: number = 0,
  limit: number = 100,
  filters: Record<string, any> = {}
): Promise<User[]> => {
  const params: Record<string, any> = {
    skip,
    limit,
    ...filters,
  };

  if (role) {
    params.role = role;
  }

  const response = await apiClient.get<User[]>('/users/', { params });
  return response.data;
};

export const getUserById = async (userId: number): Promise<User> => {
  const response = await apiClient.get<User>(`/users/${userId}`);
  return response.data;
};

/** Création par l'administration : invitation par email seulement sans mot de passe. */
export const createUser = async (payload: AdminUserCreatePayload): Promise<AdminUserCreateResult> => {
  const response = await apiClient.post<AdminUserCreateResult>('/users/', payload);
  return response.data;
};

export const updateUser = async (
  userId: number,
  userData: UserUpdatePayload & { avatar_url?: string | null },
): Promise<User> => {
  const response = await apiClient.put<User>(`/users/${userId}`, userData);
  return response.data;
};

export const deleteUser = async (userId: number): Promise<User> => {
  // The backend returns the deleted user object.
  // If it returned No Content (204), the Promise type would be void.
  const response = await apiClient.delete<User>(`/users/${userId}`);
  return response.data;
};

/** What deleting a user would remove, and whether the current admin may do it. */
export interface UserDeletionImpact {
  history: {
    enrollments: number; payments: number; certificates: number;
    courses: number; course_enrollments: number; contents: number; live_sessions: number;
  };
  has_history: boolean;
  can_delete: boolean;
  /** Pourquoi la suppression est refusée (message à afficher), sinon null. */
  reason: string | null;
  reason_code: 'self' | 'super_admin' | 'not_allowed' | 'history' | 'teaches_courses' | 'contents_bought' | 'payments' | null;
  /** Désactiver le compte est possible (solution proposée à la place). */
  can_deactivate: boolean;
}

export const getUserDeletionImpact = async (userId: number): Promise<UserDeletionImpact> => {
  const response = await apiClient.get<UserDeletionImpact>(`/users/${userId}/deletion-impact`);
  return response.data;
};

/**
 * Abonnés aux actualités (comptes actifs ayant coché la préférence), en CSV :
 * nom, email, date d'inscription. Réservé à l'administration ; noté dans le journal.
 */
export const downloadNewsletterSubscribers = async (): Promise<{ blob: Blob; filename: string; count: number }> => {
  const response = await apiClient.get('/users/newsletter-export', { responseType: 'blob' });
  const disposition = String(response.headers['content-disposition'] ?? '');
  const filename = /filename="?([^"]+)"?/.exec(disposition)?.[1] ?? 'abonnes-actualites.csv';
  const blob = response.data as Blob;
  const header = response.headers['x-subscribers-count'];
  // Sans l'en-tête : une ligne par abonné, après la ligne des titres.
  const count = header !== undefined
    ? Number(header)
    : Math.max(0, (await blob.text()).trim().split(/\r?\n/).length - 1);
  return { blob, filename, count };
};
