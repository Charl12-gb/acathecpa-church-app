import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import {
  login as apiLogin,
  register as apiRegister,
  getMe as apiGetMe,
  updateMe as apiUpdateMe,
  requestPasswordReset as apiRequestPasswordReset,
  resetPassword as apiResetPassword,
  changePassword as apiChangePassword,
} from '../services/api/auth'
import type { User as ApiUser, UserRole, MeUpdatePayload } from '../types/api/userTypes'
import { getApiErrorMessage, getApiFieldErrors } from '../services/api/errors'
import router from '../router'

export type User = Omit<ApiUser, 'role'> & {
  role: ApiUser['role'] | { name: ApiUser['role'] }
}

export const useAuthStore = defineStore('auth', () => {
  type RoleName = UserRole

  const user = ref<User | null>(null)
  const token = ref<string | null>(null)
  const loading = ref(false)
  const error = ref('')

  // Load token from localStorage on initialization
  const storedToken = localStorage.getItem('token')
  const storedUser = localStorage.getItem('user')
  
  if (storedToken) {
    token.value = storedToken
    if (storedUser) {
      user.value = JSON.parse(storedUser)
    }
  }

  // Computed
  const isAuthenticated = computed(() => !!token.value)

  const ROLE_HIERARCHY: Record<string, number> = {
    'super_admin': 4,
    'admin': 3,
    'professor': 2,
    'student': 1,
  }

  // A user may have no role (deleted role, createsuperuser account): treat it as none.
  const getRoleName = (role: User['role'] | null | undefined): RoleName => {
    if (!role) return '' as RoleName
    return typeof role === 'string' ? role : role.name
  }

  const getRoleLevel = (role: string): number => {
    return ROLE_HIERARCHY[role] ?? 0
  }
  
  const hasRole = (role: RoleName | RoleName[]) => {
    if (!user.value) return false
    const userRoleName = getRoleName(user.value.role)
    
    if (Array.isArray(role)) {
      return role.includes(userRoleName)
    }
    
    return userRoleName === role
  }

  /**
   * Vérifie si l'utilisateur a au minimum le rôle demandé
   * Hiérarchie : super_admin > admin > professor > student
   */
  const hasMinRole = (minRole: RoleName) => {
    if (!user.value) return false
    const userRoleName = getRoleName(user.value.role)
    return getRoleLevel(userRoleName) >= getRoleLevel(minRole)
  }

  // Only follow redirects inside the app (no "//other-site.com").
  const safeRedirect = (target?: unknown) =>
    typeof target === 'string' && target.startsWith('/') && !target.startsWith('//') ? target : '/dashboard'

  // Actions
  const login = async (identifier: string, password: string, redirect?: unknown) => {
    loading.value = true
    error.value = ''
    
    try {
      const response = await apiLogin({ username: identifier, password })
      
      token.value = response.access_token as string
      localStorage.setItem('token', response.access_token)
      if (response.refresh_token) {
        localStorage.setItem('refreshToken', response.refresh_token)
      }
      
      const userDetails = await apiGetMe()
      user.value = userDetails
      localStorage.setItem('user', JSON.stringify(userDetails))
      lastSync = Date.now()

      // The API client interceptor handles setting the Authorization header
      router.push(safeRedirect(redirect))
    } catch (err: any) {
      // 429: too many attempts, the server says how long to wait.
      // Otherwise its French message (wrong credentials, disabled account…).
      error.value = err?.response?.status === 429 && err.response.data?.detail
        ? err.response.data.detail
        : getApiErrorMessage(err, 'Identifiant ou mot de passe incorrect.')
    } finally {
      loading.value = false
    }
  }

  const register = async (userData: {
    name: string
    email: string
    phone: string
    country: string
    birthdate?: string | null
    password: string
  }, redirect?: unknown): Promise<{ success: boolean; fieldErrors: Record<string, string> }> => {
    loading.value = true
    error.value = ''

    try {
      await apiRegister(userData as any)
      // Login page shows "Compte créé, vérifiez votre email" (keeps where the visitor was going).
      const query: Record<string, string> = { registered: '1' }
      if (redirect) query.redirect = String(redirect)
      router.push({ path: '/login', query })
      return { success: true, fieldErrors: {} }
    } catch (err: unknown) {
      const fieldErrors = getApiFieldErrors(err)
      error.value = getApiErrorMessage(err, "L'inscription n'a pas pu aboutir. Réessayez dans un instant.")
      return { success: false, fieldErrors }
    } finally {
      loading.value = false
    }
  }

  /** Oublie la session (mémoire et navigateur) sans changer de page. */
  const clearSession = () => {
    user.value = null
    token.value = null

    localStorage.removeItem('token')
    localStorage.removeItem('refreshToken')
    localStorage.removeItem('user')
  }

  const logout = () => {
    // Le jeton de renouvellement part aussi : sinon une page publique visitée après
    // la déconnexion tentait encore de rouvrir l'ancienne session (25d).
    clearSession()
    router.push('/login')
  }

  const requestPasswordReset = async (email: string) => {
    loading.value = true
    error.value = ''
    try {
      const response = await apiRequestPasswordReset(email)
      return { success: true, message: response.message }
    } catch (err: unknown) {
      error.value = getApiErrorMessage(err, "La demande n'a pas pu être envoyée. Réessayez dans un instant.")
      return { success: false }
    } finally {
      loading.value = false
    }
  }

  const resetPassword = async (token: string, newPassword: string) => {
    loading.value = true
    error.value = ''
    try {
      const response = await apiResetPassword(token, newPassword)
      return { success: true, message: response.message, fieldErrors: {} as Record<string, string> }
    } catch (err: unknown) {
      error.value = getApiErrorMessage(err, "Le mot de passe n'a pas pu être enregistré. Réessayez dans un instant.")
      // fieldErrors.new_password : mot de passe refusé par les règles (le lien reste bon).
      return { success: false, fieldErrors: getApiFieldErrors(err) }
    } finally {
      loading.value = false
    }
  }

  /**
   * Changement du mot de passe depuis le profil. Le serveur ferme les sessions des
   * autres appareils et renvoie de nouveaux jetons : cet appareil reste connecté.
   */
  const changePassword = async (currentPassword: string, newPassword: string) => {
    const response = await apiChangePassword(currentPassword, newPassword)
    if (response.access_token) {
      token.value = response.access_token
      localStorage.setItem('token', response.access_token)
    }
    if (response.refresh_token) localStorage.setItem('refreshToken', response.refresh_token)
    return response
  }

  // Reload the current user (e.g. after confirming the email address).
  const refreshMe = async () => {
    if (!token.value) return
    const fresh = await apiGetMe()
    // Session fermée pendant l'appel (déconnexion, session expirée) : on n'y revient pas.
    if (!token.value) return
    user.value = fresh
    localStorage.setItem('user', JSON.stringify(fresh))
    lastSync = Date.now()
  }

  // ─── Compte à jour (menus, rôle, adresse confirmée…) ───
  // Les données du compte sont relues au démarrage de l'application et quand la
  // fenêtre revient au premier plan, au plus une fois par minute : un rôle changé
  // par l'administration ou une adresse confirmée sur un autre appareil apparaît
  // sans se reconnecter.
  const SYNC_INTERVAL_MS = 60_000
  let lastSync = 0
  let syncing = false
  const syncAccount = async (force = false) => {
    if (!token.value || syncing) return
    if (!force && Date.now() - lastSync < SYNC_INTERVAL_MS) return
    syncing = true
    lastSync = Date.now()
    try {
      await refreshMe()
      // Rôle retiré entre-temps : la page ouverte n'est plus permise, retour au tableau de bord.
      const minRole = router.currentRoute.value?.meta?.minRole as RoleName | undefined
      if (minRole && user.value && !hasMinRole(minRole)) router.replace('/dashboard')
    } catch {
      // Hors ligne ou session expirée (gérée par le client de l'API) : on garde l'état connu.
    } finally {
      syncing = false
    }
  }
  let syncStarted = false
  const startAccountSync = () => {
    if (syncStarted || typeof window === 'undefined') return
    syncStarted = true
    syncAccount(true)
    window.addEventListener('focus', () => { syncAccount() })
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible') syncAccount()
    })
  }

  const updateProfile = async (payload: MeUpdatePayload) => {
    loading.value = true
    error.value = ''
    try {
      const updated = await apiUpdateMe(payload)
      user.value = updated as User
      localStorage.setItem('user', JSON.stringify(updated))
      return { success: true }
    } catch (err: unknown) {
      error.value = getApiErrorMessage(err, 'Échec de la mise à jour du profil.')
      return { success: false, error: error.value, fieldErrors: getApiFieldErrors(err) }
    } finally {
      loading.value = false
    }
  }

  const checkAuth = async () => {
    if (!token.value) return
    
    loading.value = true
    
    try {
      const userDetails = await apiGetMe()
      user.value = userDetails
    } catch (err) {
      // Assuming a 401 or other error means the token is invalid or session expired
      logout()
    } finally {
      loading.value = false
    }
  }

  return {
    user,
    token,
    loading,
    error,
    isAuthenticated,
    hasRole,
    refreshMe,
    syncAccount,
    startAccountSync,
    changePassword,
    hasMinRole,
    login,
    register,
    logout,
    clearSession,
    checkAuth,
    updateProfile, // Added
    requestPasswordReset, // Added
    resetPassword // Added
  }
})
