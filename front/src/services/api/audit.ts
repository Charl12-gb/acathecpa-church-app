import apiClient from './index';

export interface AuditEntry {
  id: number;
  created_at: string;
  actor_email: string;
  action: string;
  action_label: string;
  target_type: string;
  target_id: string;
  target_label: string;
  details: Record<string, any>;
}

/** Libellés des actions enregistrées dans le journal (mêmes codes que le serveur). */
export const AUDIT_ACTION_LABELS: Record<string, string> = {
  'user.created': 'Compte créé par un administrateur',
  'user.updated': 'Profil modifié par un administrateur',
  'user.role_changed': 'Changement de rôle',
  'user.deactivated': 'Compte désactivé',
  'user.reactivated': 'Compte réactivé',
  'user.password_reset': 'Mot de passe modifié par un administrateur',
  'user.deleted': 'Compte supprimé',
  'user.deleted_with_data': 'Compte supprimé définitivement avec ses données',
  'role.permission_granted': 'Permission accordée à un rôle',
  'role.permission_revoked': 'Permission retirée à un rôle',
  'user.permission_override_added': 'Dérogation ajoutée',
  'user.permission_override_removed': 'Dérogation supprimée',
  'content.status_changed': 'Statut d’un contenu modifié',
  'content.deleted': 'Contenu supprimé',
  'course.status_changed': 'Statut d’un cours modifié',
  'course.reassigned': 'Cours confié à un autre formateur',
  'course.deleted': 'Cours supprimé',
  'settings.certificates_updated': 'Signataire des certificats modifié',
  'professor.profile_updated': 'Profil public d’un professeur modifié',
  'team.member_created': 'Membre de l’équipe ajouté',
  'team.member_updated': 'Membre de l’équipe modifié',
  'team.member_deleted': 'Membre de l’équipe supprimé',
  'users.newsletter_exported': 'Export des abonnés aux actualités',
  'category.created': 'Catégorie de cours créée',
  'category.updated': 'Catégorie de cours modifiée',
  'category.deleted': 'Catégorie de cours supprimée',
  'course.quiz_attempt_granted': 'Tentative supplémentaire accordée à un test',
  'ai.plan_created': 'Abonnement IA créé',
  'ai.plan_updated': 'Abonnement IA modifié',
  'ai.plan_deleted': 'Abonnement IA supprimé',
  'ai.costs_updated': 'Coûts de l’assistant IA modifiés',
};

/** Administrateurs et super administrateurs (lecture seule). */
export const getAuditLogs = async (params: { action?: string; q?: string; limit?: number } = {}) =>
  (await apiClient.get<AuditEntry[]>('/audit-logs', { params })).data;
