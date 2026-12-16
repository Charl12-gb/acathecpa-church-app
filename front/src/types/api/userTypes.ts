export enum UserRole {
  STUDENT = 'student',
  PROFESSOR = 'professor',
  ADMIN = 'admin',
  SUPER_ADMIN = 'super_admin',
}

export interface User {
  id: number;
  email: string;
  name: string;
  phone?: string | null;
  role: UserRole;
  country?: string | null;
  birthdate?: string | null;
  is_active: boolean;
  is_visible?: boolean;
  /** False until the link sent at sign-up is opened. */
  email_verified?: boolean;
  /** Photo du compte (adresse renvoyée par /uploads/) ; vide : initiales. */
  avatar_url?: string | null;
  created_at: string;
  updated_at: string;
}

export interface MeUpdatePayload {
  name?: string;
  phone?: string | null;
  country?: string | null;
  birthdate?: string | null;
  is_visible?: boolean;
  /** Chaîne vide : retire la photo. */
  avatar_url?: string;
}

export interface UserCreatePayload {
  email: string;
  name: string;
  /** Absent quand un administrateur crée le compte : la personne reçoit une invitation. */
  password?: string;
  phone?: string;
  country?: string;
  birthdate?: string;
  role?: UserRole;
}

export interface UserUpdatePayload {
  email?: string;
  name?: string;
  phone?: string | null;
  country?: string | null;
  birthdate?: string | null;
  role?: UserRole;
  is_active?: boolean;
  password?: string;
}

/** Libellés français des rôles (affichage dans toute l'administration). */
export const ROLE_LABELS: Record<string, string> = {
  student: 'Étudiant',
  professor: 'Professeur',
  admin: 'Administrateur',
  super_admin: 'Super administrateur',
};

/** « student » ou { name: 'student' } → « Étudiant » ; rôle inconnu : affiché tel quel. */
export const roleLabel = (role: string | { name?: string | null } | null | undefined): string => {
  const name = typeof role === 'string' ? role : role?.name;
  if (!name) return 'Aucun rôle';
  return ROLE_LABELS[name] ?? name;
};
