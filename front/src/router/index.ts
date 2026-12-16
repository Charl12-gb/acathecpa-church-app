import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'

// Public Pages
import HomePage from '../views/public/HomePage.vue'
import ContactPage from '../views/public/ContactPage.vue'
import LoginPage from '../views/auth/LoginPage.vue'
import RegisterPage from '../views/auth/RegisterPage.vue'
import ForgotPasswordPage from '../views/auth/ForgotPasswordPage.vue' // Added
import ResetPasswordPage from '../views/auth/ResetPasswordPage.vue' // Added
import ArticlesPage from '../views/public/ArticlesPage.vue'
import PodcastsPage from '../views/public/PodcastsPage.vue'
import ArticleDetailPage from '../views/public/ArticleDetailPage.vue'
import PodcastDetailPage from '../views/public/PodcastDetailPage.vue'
import AlumniPage from '../views/public/AlumniPage.vue'
import CertificateVerifyPage from '../views/public/CertificateVerifyPage.vue'
import TermsPage from '../views/public/TermsPage.vue'
import PrivacyPage from '../views/public/PrivacyPage.vue'
import NotFoundPage from '../views/public/NotFoundPage.vue'
import VerifyEmailPage from '../views/auth/VerifyEmailPage.vue'
import PaymentReturnPage from '../views/payment/PaymentReturnPage.vue'

// Private Pages
import DashboardPage from '../views/dashboard/DashboardPage.vue'
import ProfilePage from '../views/dashboard/ProfilePage.vue'
import MyContentPage from '../views/dashboard/content/MyContentPage.vue'
import ContentEditorPage from '../views/dashboard/content/ContentEditorPage.vue'

// Student Pages
import StudentCoursesPage from '../views/dashboard/student/CoursesPage.vue'
import StudentCertificatesPage from '../views/dashboard/student/CertificatesPage.vue'
import BrowseCoursesPage from '../views/dashboard/student/BrowseCoursesPage.vue'
import CourseDetailPage from '../views/dashboard/student/CourseDetailPage.vue'
import LessonViewer from '../views/dashboard/student/LessonViewer.vue'
import StudentLiveSessionsPage from '../views/dashboard/student/LiveSessionsPage.vue'

// Professor Pages
import ProfessorCoursesPage from '../views/dashboard/professor/CoursesPage.vue'
import CourseEditorPage from '../views/dashboard/professor/CourseEditorPage.vue'
import LiveSessionPage from '../views/dashboard/professor/LiveSessionPage.vue'
import LiveListe from '../views/dashboard/professor/LiveListe.vue'
import CourseStudentsPage from '../views/dashboard/professor/CourseStudentsPage.vue'

// Admin Pages
import AdminProfessorsPage from '../views/dashboard/admin/ProfessorsPage.vue'
import ProfessorFormPage from '../views/dashboard/admin/ProfessorFormPage.vue'
import ProfessorDetailPage from '../views/dashboard/admin/ProfessorDetailPage.vue'
import AdminUsersPage from '../views/dashboard/admin/UsersPage.vue'
import UserFormPage from '../views/dashboard/admin/UserFormPage.vue'
import TeamMembersPage from '../views/dashboard/admin/TeamMembersPage.vue'
import TeamMemberFormPage from '../views/dashboard/admin/TeamMemberFormPage.vue'
import CategoriesPage from '../views/dashboard/admin/CategoriesPage.vue'
import RolesPermissionsPage from '../views/dashboard/admin/RolesPermissionsPage.vue'
import AuditLogPage from '../views/dashboard/admin/AuditLogPage.vue'
import ContentsAdminPage from '../views/dashboard/admin/ContentsAdminPage.vue'
import AdminCoursesPage from '../views/dashboard/admin/AdminCoursesPage.vue'
import SettingsPage from '../views/dashboard/admin/SettingsPage.vue'
import AiSettingsPage from '../views/dashboard/admin/AiSettingsPage.vue'
import AiCreditsPage from '../views/dashboard/ai/AiCreditsPage.vue'
import { UserRole } from '../types/api/userTypes'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    // Public routes
    { path: '/', name: 'home', component: HomePage },
    { path: '/contact', name: 'contact', component: ContactPage },
    { path: '/login', name: 'login', component: LoginPage, meta: { requiresAuth: false } },
    { path: '/register', name: 'register', component: RegisterPage, meta: { requiresAuth: false } },
    {
      path: '/forgot-password',
      name: 'ForgotPassword',
      component: ForgotPasswordPage,
      meta: { requiresAuth: false }
    },
    {
      path: '/reset-password',
      name: 'ResetPassword',
      component: ResetPasswordPage,
      meta: { requiresAuth: false }
    },
    { path: '/articles', name: 'articles', component: ArticlesPage },
    { path: '/podcasts', name: 'podcasts', component: PodcastsPage },
    { path: '/articles/:id', name: 'article-detail', component: ArticleDetailPage },
    { path: '/podcasts/:id', name: 'podcast-detail', component: PodcastDetailPage },
    { path: '/alumni', name: 'alumni', component: AlumniPage },
    // Public: anyone can check a certificate code (link printed on certificates)
    { path: '/certificates/verify/:code?', name: 'certificate-verify', component: CertificateVerifyPage },
    // Documentation fonctionnelle, protégée par un code d'accès (vérifié par l'API).
    {
      path: '/documentation/:chapitre?',
      name: 'documentation',
      component: () => import('../views/public/DocumentationPage.vue'),
      meta: { layout: 'none' },
    },
    { path: '/conditions-utilisation', name: 'terms', component: TermsPage },
    { path: '/confidentialite', name: 'privacy', component: PrivacyPage },
    // Link from the sign-up email (works signed in or not)
    { path: '/verify-email', name: 'verify-email', component: VerifyEmailPage },
    // Retour de la page de paiement FeexPay (carte, Wave, Orange)
    {
      path: '/paiement/retour',
      name: 'payment-return',
      component: PaymentReturnPage,
      meta: { requiresAuth: true }
    },
    
    // Protected routes
    { 
      path: '/dashboard', 
      name: 'dashboard', 
      component: DashboardPage,
      meta: { requiresAuth: true, layout: 'dashboard' }
    },
    { 
      path: '/profile', 
      name: 'profile', 
      component: ProfilePage,
      meta: { requiresAuth: true, layout: 'dashboard' }
    },
    { 
      path: '/my-content', 
      name: 'my-content', 
      component: MyContentPage,
      // Seuls les professeurs et l'administration publient des contenus.
      meta: { requiresAuth: true, minRole: 'professor', layout: 'dashboard' }
    },
    { 
      path: '/content/editor/:id?', 
      name: 'content-editor', 
      component: ContentEditorPage,
      meta: { requiresAuth: true, minRole: 'professor', layout: 'dashboard' }
    },
    
    // Catalogue public (accessible sans connexion) : mise en page publique pour un
    // visiteur, mise en page du tableau de bord pour un utilisateur connecté.
    {
      path: '/browse-courses',
      name: 'browse-courses',
      component: BrowseCoursesPage,
      meta: { layout: 'auto' }
    },
    {
      path: '/course/:id',
      name: 'course-detail',
      component: CourseDetailPage,
      meta: { layout: 'auto' }
    },

    // Student routes (accessible par student, professor, admin, super_admin)
    { 
      path: '/my-courses', 
      name: 'student-courses', 
      component: StudentCoursesPage,
      meta: { requiresAuth: true, minRole: 'student', layout: 'dashboard' }
    },
    { 
      path: '/certificates', 
      name: 'certificates', 
      component: StudentCertificatesPage,
      meta: { requiresAuth: true, minRole: 'student', layout: 'dashboard' }
    },
    {
      path: '/lesson/:courseId/:lessonId',
      name: 'lesson-viewer',
      component: LessonViewer,
      meta: { requiresAuth: true, minRole: 'student', layout: 'dashboard' }
    },
    {
      // A section's own content (intro) or its quiz (part = 'quiz')
      path: '/lesson/:courseId/section/:sectionId/:part?',
      name: 'section-viewer',
      component: LessonViewer,
      meta: { requiresAuth: true, minRole: 'student', layout: 'dashboard' }
    },
    {
      path: '/my-live-sessions',
      name: 'student-live-sessions',
      component: StudentLiveSessionsPage,
      meta: { requiresAuth: true, minRole: 'student', layout: 'dashboard' }
    },
    
    // Professor routes (accessible par professor, admin, super_admin)
    { 
      path: '/manage-courses', 
      name: 'professor-courses', 
      component: ProfessorCoursesPage,
      meta: { requiresAuth: true, minRole: 'professor', layout: 'dashboard' }
    },
    {
      path: '/manage-courses/:id/students',
      name: 'course-students',
      component: CourseStudentsPage,
      meta: { requiresAuth: true, minRole: 'professor', layout: 'dashboard' }
    },
    { 
      path: '/course-editor/:id?', 
      name: 'course-editor', 
      component: CourseEditorPage,
      meta: { requiresAuth: true, minRole: 'professor', layout: 'dashboard' }
    },
    {
      path: '/live-sessions',
      name: 'live-sessions',
      component: LiveListe,
      meta: { requiresAuth: true, minRole: 'professor', layout: 'dashboard' }
    },
    {
      path: '/live-session/:id?',
      name: 'live-session',
      component: LiveSessionPage,
      meta: { requiresAuth: true, minRole: 'professor', layout: 'dashboard' }
    },
    // Assistant IA : crédits des professeurs et de l'administration (droit vérifié par l'API).
    {
      path: '/ai-credits',
      name: 'ai-credits',
      component: AiCreditsPage,
      meta: { requiresAuth: true, minRole: 'professor', layout: 'dashboard' }
    },
    
    // Admin routes (accessible par admin, super_admin)
    {
      path: '/all-courses',
      name: 'admin-courses',
      component: AdminCoursesPage,
      meta: { requiresAuth: true, minRole: 'admin', layout: 'dashboard' }
    },
    { 
      path: '/manage-professors', 
      name: 'manage-professors', 
      component: AdminProfessorsPage,
      meta: { requiresAuth: true, minRole: 'admin', layout: 'dashboard' }
    },
    { 
      path: '/professor-form/:id?', 
      name: 'professor-form', 
      component: ProfessorFormPage,
      meta: { requiresAuth: true, minRole: 'admin', layout: 'dashboard' }
    },
    {
      path: '/professors/:id',
      name: 'professor-detail',
      component: ProfessorDetailPage,
      meta: { requiresAuth: true, minRole: 'admin', layout: 'dashboard' }
    },
    { 
      path: '/manage-users', 
      name: 'manage-users', 
      component: AdminUsersPage,
      meta: { requiresAuth: true, minRole: 'admin', layout: 'dashboard' }
    },
    {
      path: '/user-form/:id?',
      name: 'user-form',
      component: UserFormPage,
      meta: { requiresAuth: true, minRole: 'admin', layout: 'dashboard' }
    },
    {
      path: '/manage-team',
      name: 'manage-team',
      component: TeamMembersPage,
      meta: { requiresAuth: true, minRole: 'admin', layout: 'dashboard' }
    },
    {
      path: '/team-form/:id?',
      name: 'team-form',
      component: TeamMemberFormPage,
      meta: { requiresAuth: true, minRole: 'admin', layout: 'dashboard' }
    },
    {
      path: '/manage-contents',
      name: 'manage-contents',
      component: ContentsAdminPage,
      meta: { requiresAuth: true, minRole: 'admin', layout: 'dashboard' }
    },
    {
      path: '/manage-categories',
      name: 'manage-categories',
      component: CategoriesPage,
      meta: { requiresAuth: true, minRole: 'admin', layout: 'dashboard' }
    },

    // Consultables par l'administration ; seules les modifications de rôles
    // restent réservées au super admin (contrôlé par l'API).
    {
      path: '/roles-permissions',
      name: 'roles-permissions',
      component: RolesPermissionsPage,
      meta: { requiresAuth: true, minRole: 'admin', layout: 'dashboard' }
    },
    {
      path: '/audit-log',
      name: 'audit-log',
      component: AuditLogPage,
      meta: { requiresAuth: true, minRole: 'admin', layout: 'dashboard' }
    },
    {
      path: '/settings',
      name: 'settings',
      component: SettingsPage,
      meta: { requiresAuth: true, minRole: 'admin', layout: 'dashboard' }
    },
    {
      path: '/ai-settings',
      name: 'ai-settings',
      component: AiSettingsPage,
      meta: { requiresAuth: true, minRole: 'admin', layout: 'dashboard' }
    },

    // Unknown address: explain instead of silently going home
    { path: '/:pathMatch(.*)*', name: 'not-found', component: NotFoundPage }
  ]
})

router.beforeEach((to, _from, next) => {
  const authStore = useAuthStore()
  const requiresAuth = to.matched.some(record => record.meta.requiresAuth)
  const minRole = to.meta.minRole as UserRole | undefined

  if (requiresAuth && !authStore.isAuthenticated) {
    // Après connexion, retour à la page demandée.
    next({ name: 'login', query: { redirect: to.fullPath } })
  } else if (minRole && !authStore.hasMinRole(minRole)) {
    next('/dashboard')
  } else {
    next()
  }
})

// Une page chargée à la demande (ex. /documentation) peut échouer après une mise en
// ligne : l'onglet ouvert réclame l'ancienne version du fichier. Au lieu d'une page
// blanche, on recharge une fois la page demandée.
const CHUNK_ERROR = /Failed to fetch dynamically imported module|Importing a module script failed|error loading dynamically imported module|Outdated Optimize Dep/i
router.onError((error, to) => {
  if (!CHUNK_ERROR.test(String((error as Error)?.message ?? error))) return
  const key = `reload:${to.fullPath}`
  const last = Number(sessionStorage.getItem(key) || 0)
  if (Date.now() - last < 10_000) return // déjà rechargée à l'instant : pas de boucle
  sessionStorage.setItem(key, String(Date.now()))
  window.location.assign(to.fullPath)
})

export default router
