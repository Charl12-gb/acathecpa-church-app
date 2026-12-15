"""French labels of the permissions, shown on the « Rôles et permissions » page.

The codes (``create_course``…) stay in English: only what people read is
translated. ``seed_permissions`` writes these labels; migration 0004 applied
them to the permissions that already existed.
"""

CATEGORY_TITLES = {
    "User Management": "Utilisateurs",
    "Role Management": "Rôles",
    "Permission Definition Management": "Définition des permissions",
    "User Permission Overrides": "Dérogations par utilisateur",
    "Course Management": "Gestion des cours",
    "Course Enrollment": "Inscriptions aux cours",
    "Course Structure": "Structure des cours",
    "Course Content": "Leçons",
    "Course Assessment": "Évaluations",
    "Content Management": "Articles et podcasts",
    "Live Sessions": "Sessions en direct",
}

PERMISSION_TITLES = {
    # Utilisateurs
    "create_user": "Créer un utilisateur",
    "view_any_user": "Voir tous les utilisateurs",
    "edit_any_user": "Modifier n'importe quel utilisateur",
    "delete_any_user": "Supprimer n'importe quel utilisateur",
    "view_any_user_profile_detail": "Voir le profil détaillé de n'importe quel utilisateur",
    "edit_any_user_profile_detail": "Modifier le profil détaillé de n'importe quel utilisateur",
    "view_own_profile": "Voir son profil",
    "edit_own_profile": "Modifier son profil",
    "manage_own_account": "Gérer son compte",
    "manage_professor_profiles": "Gérer les profils des professeurs",
    # Rôles
    "create_role": "Créer un rôle",
    "view_role": "Voir les rôles",
    "edit_role": "Modifier un rôle",
    "delete_role": "Supprimer un rôle",
    "assign_permission_to_role": "Accorder une permission à un rôle",
    "remove_permission_from_role": "Retirer une permission d'un rôle",
    # Définition des permissions
    "create_permission_def": "Créer une permission",
    "view_permission_def": "Voir les permissions",
    "edit_permission_def": "Modifier une permission",
    "delete_permission_def": "Supprimer une permission",
    # Dérogations par utilisateur
    "assign_user_permission_override": "Accorder une dérogation à un utilisateur",
    "view_user_permission_override": "Voir les dérogations",
    "remove_user_permission_override": "Retirer une dérogation",
    # Gestion des cours
    "create_course": "Créer un cours",
    "view_any_course": "Voir tous les cours",
    "edit_any_course": "Modifier n'importe quel cours",
    "delete_any_course": "Supprimer n'importe quel cours",
    "edit_own_course": "Modifier ses cours",
    "delete_own_course": "Supprimer ses cours",
    "publish_course": "Publier ou dépublier ses cours",
    "view_any_course_listing": "Voir le catalogue (cours publiés)",
    "view_course_detail": "Voir la fiche d'un cours (publié ou suivi)",
    "view_own_instructed_courses": "Voir les cours qu'on enseigne",
    # Inscriptions aux cours
    "enroll_in_course": "S'inscrire à un cours",
    "unenroll_from_course": "Se désinscrire d'un cours",
    "view_own_enrolled_courses": "Voir ses cours suivis",
    # Structure des cours
    "manage_course_content": "Gérer le contenu des cours (sections, leçons)",
    "create_course_section": "Créer une section (ses cours)",
    "edit_course_section": "Modifier une section (ses cours)",
    "delete_course_section": "Supprimer une section (ses cours)",
    "view_course_sections": "Voir les sections (cours suivis)",
    "view_course_section_detail": "Voir le détail d'une section (ses cours ou publiés)",
    # Leçons
    "view_course_content": "Voir le contenu des cours",
    "create_course_lesson": "Créer une leçon (ses cours)",
    "edit_course_lesson": "Modifier une leçon (ses cours)",
    "delete_course_lesson": "Supprimer une leçon (ses cours)",
    "view_course_lessons": "Voir les leçons (cours suivis)",
    "view_course_lesson_detail": "Voir le détail d'une leçon (ses cours ou publiés)",
    # Évaluations
    "create_course_test": "Créer un test (ses cours)",
    "edit_course_test": "Modifier un test (ses cours)",
    "delete_course_test": "Supprimer un test (ses cours)",
    "view_course_test": "Voir les tests (cours suivis)",
    "create_test_question": "Créer une question (ses tests)",
    "edit_test_question": "Modifier une question (ses tests)",
    "delete_test_question": "Supprimer une question (ses tests)",
    "view_test_questions": "Voir les questions (tests suivis)",
    # Articles et podcasts
    "create_content": "Créer un article ou un podcast",
    "view_content": "Voir les contenus",
    "edit_content": "Modifier n'importe quel contenu",
    "delete_content": "Supprimer n'importe quel contenu",
    "view_any_content": "Voir les contenus publiés",
    "view_own_content": "Voir ses contenus (brouillons et publiés)",
    "edit_own_content": "Modifier ses contenus",
    "delete_own_content": "Supprimer ses contenus",
    "publish_own_content": "Publier ses contenus",
    # Sessions en direct
    "create_live_session": "Créer une session en direct (ses cours)",
    "edit_live_session": "Modifier une session en direct (ses cours)",
    "delete_live_session": "Supprimer une session en direct (ses cours)",
    "view_live_sessions_for_course": "Voir les sessions d'un cours (suivi ou publié)",
    "view_live_session_detail": "Voir le détail d'une session (cours suivi ou publié)",
}


def permission_title(code: str, fallback: str) -> str:
    return PERMISSION_TITLES.get(code, fallback)


def category_title(category: str) -> str:
    return CATEGORY_TITLES.get(category, category)
