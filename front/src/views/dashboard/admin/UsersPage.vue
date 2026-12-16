<template>
  <div class="users-page">
    <!-- Page Header -->
    <div class="page-header mb-4">
      <div class="d-flex flex-wrap justify-content-between align-items-start gap-2">
        <div>
          <h1 class="page-title mb-1">Gestion des utilisateurs</h1>
          <p class="page-subtitle mb-0">Gérez les utilisateurs de la plateforme</p>
        </div>
        <div class="d-flex flex-wrap gap-2">
          <button type="button" class="btn btn-outline-export" :disabled="exporting" @click="exportSubscribers"
            title="Fichier à ouvrir dans un tableur : nom, email et date d’inscription des comptes actifs abonnés">
            <span v-if="exporting" class="spinner-border spinner-border-sm me-2"></span>
            <i v-else class="bi bi-download me-2"></i>Exporter les abonnés aux actualités
          </button>
          <RouterLink to="/user-form" class="btn btn-primary-custom">
            <i class="bi bi-plus-lg me-2"></i>Ajouter un utilisateur
          </RouterLink>
        </div>
      </div>
    </div>

    <!-- Stats Strip -->
    <div v-if="error" class="alert alert-danger d-flex justify-content-between align-items-center" role="alert">
      <span>{{ error }}</span>
      <button type="button" class="btn-close" aria-label="Fermer" @click="error = ''"></button>
    </div>

    <div class="stats-strip mb-4">
      <div class="stat-card">
        <div class="stat-icon" style="background: rgba(36,83,167,0.1);">
          <i class="bi bi-people" style="color: #2453a7;"></i>
        </div>
        <div class="stat-info">
          <span class="stat-label">Total utilisateurs</span>
          <span v-if="isLoading" class="stat-value stat-loading" role="status">
            <span class="spinner-border spinner-border-sm"></span><span class="visually-hidden">Chargement</span>
          </span>
          <span v-else class="stat-value">{{ users.length }}</span>
        </div>
      </div>
      <div class="stat-card">
        <div class="stat-icon" style="background: rgba(24,121,78,0.1);">
          <i class="bi bi-person-check" style="color: #18794e;"></i>
        </div>
        <div class="stat-info">
          <span class="stat-label">Actifs</span>
          <span v-if="isLoading" class="stat-value stat-loading" role="status">
            <span class="spinner-border spinner-border-sm"></span><span class="visually-hidden">Chargement</span>
          </span>
          <span v-else class="stat-value">{{ activeUsers }}</span>
        </div>
      </div>
      <div class="stat-card">
        <div class="stat-icon" style="background: rgba(180,83,9,0.1);">
          <i class="bi bi-person-dash" style="color: #b45309;"></i>
        </div>
        <div class="stat-info">
          <span class="stat-label">Inactifs</span>
          <span v-if="isLoading" class="stat-value stat-loading" role="status">
            <span class="spinner-border spinner-border-sm"></span><span class="visually-hidden">Chargement</span>
          </span>
          <span v-else class="stat-value">{{ inactiveUsers }}</span>
        </div>
      </div>
      <div class="stat-card">
        <div class="stat-icon" style="background: rgba(107,114,128,0.1);">
          <i class="bi bi-calendar" style="color: #6b7280;"></i>
        </div>
        <div class="stat-info">
          <span class="stat-label">Nouveaux (30 jours)</span>
          <span v-if="isLoading" class="stat-value stat-loading" role="status">
            <span class="spinner-border spinner-border-sm"></span><span class="visually-hidden">Chargement</span>
          </span>
          <span v-else class="stat-value">{{ newUsers }}</span>
        </div>
      </div>
    </div>

    <!-- Filters -->
    <div class="row mb-4">
      <div class="col-12">
        <div class="card app-card filter-card">
          <div class="card-body">
            <div class="row g-3">
              <div class="col-md-4">
                <div class="input-group">
                  <span class="input-group-text bg-transparent">
                    <i class="bi bi-search"></i>
                  </span>
                  <input 
                    type="text" 
                    class="form-control" 
                    v-model="filters.search"
                    placeholder="Rechercher un utilisateur..."
                  >
                </div>
              </div>
              <div class="col-md-4">
                <SearchableSelect
                  v-model="filters.role"
                  :searchable="false"
                  :options="[
                    { value: 'all', label: 'Tous les rôles' },
                    { value: 'student', label: 'Étudiants' },
                    { value: 'professor', label: 'Professeurs' },
                    { value: 'admin', label: 'Administrateurs' },
                    { value: 'super_admin', label: 'Super administrateurs' },
                  ]"
                />
              </div>
              <div class="col-md-4">
                <SearchableSelect
                  v-model="filters.status"
                  :searchable="false"
                  :options="[
                    { value: 'all', label: 'Tous les statuts' },
                    { value: 'active', label: 'Actifs' },
                    { value: 'inactive', label: 'Inactifs' },
                  ]"
                />
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Users Table -->
    <div v-if="isLoading" class="text-center py-5 text-muted">
      <div class="spinner-border spinner-border-sm me-2" role="status"></div> Chargement des utilisateurs…
    </div>
    <div v-else-if="filteredUsers.length" class="card app-card table-card">
      <div class="card-body p-0 p-md-3">
        <div class="table-responsive">
          <table class="table table-hover align-middle users-table">
            <thead>
              <tr>
                <th scope="col">Utilisateur</th>
                <th scope="col">Rôle</th>
                <th scope="col">Statut</th>
                <th scope="col" class="d-none d-xl-table-cell">Inscription</th>
                <th scope="col" class="text-end">Actions</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="user in filteredUsers" :key="user.id">
                <td data-label="Utilisateur" class="user-cell">
                  <div class="d-flex align-items-center gap-2">
                    <UserAvatar :url="user.avatar_url" :name="user.name || user.email" :size="40" />
                    <div class="min-w-0">
                      <div class="fw-bold text-break">{{ user.name || user.email }}</div>
                      <small class="text-muted d-block text-break">{{ user.email }}</small>
                      <small v-if="user.phone" class="text-muted d-block">{{ user.phone }}</small>
                      <small class="text-muted d-block d-xl-none">Inscrit le {{ formatDate(user.created_at) }}</small>
                    </div>
                  </div>
                </td>
                <td data-label="Rôle">
                  <span
                    class="badge"
                    :class="['admin','super_admin'].includes(user.role) ? 'bg-danger' :
                           user.role === 'professor' ? 'bg-primary' : 'bg-success'"
                  >
                    {{ roleLabel(user.role) }}
                  </span>
                </td>
                <td data-label="Statut">
                  <span
                    class="badge"
                    :class="user.status === 'active' ? 'bg-success' : 'bg-danger'"
                  >
                    {{ user.status === 'active' ? 'Actif' : 'Inactif' }}
                  </span>
                </td>
                <td data-label="Inscription" class="text-nowrap d-none d-xl-table-cell">{{ formatDate(user.created_at) }}</td>
                <td data-label="Actions" class="text-end text-nowrap">
                  <span v-if="!canManage(user)" class="text-muted small" title="Réservé aux super administrateurs">
                    <i class="bi bi-shield-lock"></i> Protégé
                  </span>
                  <div v-else class="action-group">
                    <RouterLink
                      :to="`/user-form/${user.id}`"
                      class="btn btn-sm btn-outline-custom"
                      title="Modifier"
                      :aria-label="`Modifier ${user.name || user.email}`"
                    >
                      <i class="bi bi-pencil"></i>
                    </RouterLink>
                    <button
                      type="button"
                      class="btn btn-sm btn-outline-custom"
                      :title="user.status === 'active' ? 'Désactiver' : 'Réactiver'"
                      :aria-label="`${user.status === 'active' ? 'Désactiver' : 'Réactiver'} ${user.name || user.email}`"
                      @click="askToggleStatus(user)"
                    >
                      <i :class="['bi', user.status === 'active' ? 'bi-pause-fill' : 'bi-play-fill']"></i>
                    </button>
                    <button
                      v-if="canDelete(user)"
                      type="button"
                      class="btn btn-sm btn-outline-danger-custom"
                      title="Supprimer"
                      :aria-label="`Supprimer ${user.name || user.email}`"
                      @click="askDelete(user)"
                    >
                      <i class="bi bi-trash"></i>
                    </button>
                    <span v-else-if="user.role === 'super_admin'" class="undeletable" tabindex="0"
                      :title="SUPER_ADMIN_UNDELETABLE" :aria-label="SUPER_ADMIN_UNDELETABLE">
                      <i class="bi bi-shield-lock"></i>
                    </span>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- Deletion dialog (same as the Professors page) -->
    <UserDeletionDialog
      v-if="deletionTarget"
      :user="deletionTarget"
      @close="deletionTarget = null"
      @load-error="error = $event"
      @deleted="onDeleted"
      @deactivated="onDeactivated"
    />

    <!-- Empty State -->
    <div v-if="!isLoading && filteredUsers.length === 0" class="empty-state">
      <div class="empty-icon">
        <i class="bi bi-people"></i>
      </div>
      <h3>Aucun utilisateur trouvé</h3>
      <p class="text-muted">Ajoutez un nouvel utilisateur ou modifiez vos filtres</p>
      <RouterLink to="/user-form" class="btn btn-primary-custom">
        <i class="bi bi-plus-lg me-2"></i>Ajouter un utilisateur
      </RouterLink>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { getUsers, updateUser as apiUpdateUser, downloadNewsletterSubscribers } from '../../../services/api/user'
import { useAuthStore } from '../../../stores/auth'
import { UserRole, roleLabel } from '../../../types/api/userTypes'
import { getApiErrorMessage } from '../../../services/api/errors'
import { confirmAction, notifyInfo, notifySuccess } from '../../../services/ui/feedback'
import { plural } from '../../../services/ui/plural'
import SearchableSelect from '../../../components/ui/SearchableSelect.vue'
import UserAvatar from './UserAvatar.vue'
import UserDeletionDialog from './UserDeletionDialog.vue'

const SUPER_ADMIN_UNDELETABLE = 'Le compte super administrateur ne peut pas être supprimé.'

const formatDate = (iso: string) => (iso ? new Date(iso).toLocaleDateString('fr-FR', { dateStyle: 'medium' }) : '—')

const users = ref<any[]>([])
const isLoading = ref(true)
const error = ref('')

const fetchUsers = async () => {
  isLoading.value = true
  try {
    const data = await getUsers()
    // Map status from is_active
    users.value = data.map((u: any) => ({
        ...u,
        status: u.is_active ? 'active' : 'inactive',
        role: typeof u.role === 'object' && u.role !== null ? u.role.name : u.role
    }))
  } catch (err) {
    error.value = getApiErrorMessage(err, 'Impossible de charger les utilisateurs.')
  } finally {
    isLoading.value = false
  }
}

onMounted(fetchUsers)

// Filters
const filters = ref({
  search: '',
  role: 'all',
  status: 'all'
})

// Computed properties
const filteredUsers = computed(() => {
  return users.value.filter(user => {
    // Search filter
    if (filters.value.search) {
      const search = filters.value.search.toLowerCase()
      if (!(user.name || '').toLowerCase().includes(search) &&
          !(user.email || '').toLowerCase().includes(search) &&
          !(user.phone || '').includes(search)) {
        return false
      }
    }
    
    // Role filter
    if (filters.value.role !== 'all' && user.role !== filters.value.role) {
      return false
    }
    
    // Status filter
    if (filters.value.status !== 'all' && user.status !== filters.value.status) {
      return false
    }
    
    return true
  })
})

const activeUsers = computed(() => 
  users.value.filter(user => user.status === 'active').length
)

const inactiveUsers = computed(() => 
  users.value.filter(user => user.status === 'inactive').length
)

const newUsers = computed(() => {
  const thirtyDaysAgo = new Date()
  thirtyDaysAgo.setDate(thirtyDaysAgo.getDate() - 30)
  return users.value.filter(user => 
    new Date(user.created_at) >= thirtyDaysAgo
  ).length
})

// Actions
const toggleUserStatus = async (user: any) => {
  try {
    const newStatus = user.status === 'active' ? false : true
    await apiUpdateUser(user.id, { is_active: newStatus })
    user.status = newStatus ? 'active' : 'inactive'
    notifySuccess(newStatus ? 'Compte réactivé.' : 'Compte désactivé : la personne ne peut plus se connecter.')
  } catch (err) {
    error.value = getApiErrorMessage(err, 'Le statut n’a pas pu être modifié.')
  }
}

const askToggleStatus = async (user: any) => {
  const deactivating = user.status === 'active'
  const confirmed = await confirmAction({
    title: deactivating ? `Désactiver ${user.name || user.email} ?` : `Réactiver ${user.name || user.email} ?`,
    text: deactivating
      ? 'La personne ne pourra plus se connecter. Son historique est conservé.'
      : 'La personne pourra de nouveau se connecter.',
    confirmText: deactivating ? 'Désactiver' : 'Réactiver',
    danger: deactivating,
  })
  if (confirmed) await toggleUserStatus(user)
}

// Super admin accounts can only be managed by a super admin, and never deleted.
const authStore = useAuthStore()
const canManage = (user: any) =>
  authStore.hasRole(UserRole.SUPER_ADMIN) || user.role !== 'super_admin'
const currentUserId = computed(() => (authStore as any).user?.id ?? null)
const canDelete = (user: any) => user.role !== 'super_admin' && user.id !== currentUserId.value

const deletionTarget = ref<any | null>(null)
const askDelete = (user: any) => { deletionTarget.value = user }

const onDeleted = (id: number) => {
  users.value = users.value.filter(u => u.id !== id)
  deletionTarget.value = null
}

const onDeactivated = (id: number) => {
  const user = users.value.find(u => u.id === id)
  if (user) user.status = 'inactive'
  deletionTarget.value = null
}

// Abonnés aux actualités : fichier CSV que l'académie ouvre dans son tableur
// ou importe dans son outil d'envoi d'emails.
const exporting = ref(false)
const exportSubscribers = async () => {
  exporting.value = true
  error.value = ''
  try {
    const { blob, filename, count } = await downloadNewsletterSubscribers()
    if (!count) {
      notifyInfo('Aucun compte actif n’est abonné aux actualités pour le moment.')
      return
    }
    const link = document.createElement('a')
    link.href = URL.createObjectURL(blob)
    link.download = filename
    document.body.appendChild(link)
    link.click()
    link.remove()
    setTimeout(() => URL.revokeObjectURL(link.href), 1000)
    notifySuccess(`Fichier téléchargé : ${plural(count, 'abonné')}.`)
  } catch (err) {
    error.value = getApiErrorMessage(err, 'L’export des abonnés n’a pas pu être fait.')
  } finally {
    exporting.value = false
  }
}
</script>

<style scoped lang="scss">
.users-page {
  max-width: 1100px;
  margin: 0 auto;
}

.page-title {
  font-size: 1.75rem;
  font-weight: 700;
  color: #1a2332;
}

.page-subtitle {
  color: #6b7280;
  font-size: 0.95rem;
}

.btn-primary-custom {
  background: #2453a7;
  color: #fff;
  border: none;
  border-radius: 8px;
  padding: 0.5rem 1.2rem;
  font-weight: 500;
  font-size: 0.875rem;
  &:hover { background: #1a3f8a; color: #fff; }
}

.btn-outline-export {
  background: #fff;
  color: #2453a7;
  border: 1px solid #c9d7f0;
  border-radius: 8px;
  padding: 0.5rem 1rem;
  font-weight: 500;
  font-size: 0.875rem;
  &:hover:not(:disabled) { background: #eff5ff; color: #1a3f8a; border-color: #2453a7; }
  &:disabled { background: #fff; color: #2453a7; opacity: 0.6; }
}

.action-group { display: inline-flex; gap: 4px; align-items: center; }

.undeletable {
  width: 32px;
  height: 32px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #9ca3af;
  cursor: help;
}

.stat-loading { display: inline-flex; align-items: center; min-height: 2.1rem; color: #9ca3af; }

/* Compact icon buttons (the global .btn style is too large for a table). */
.btn.btn-outline-custom,
.btn.btn-outline-danger-custom {
  width: 32px;
  height: 32px;
  padding: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 6px;
  font-size: 0.85rem;
  box-shadow: none;
  transform: none;
}

.btn-outline-custom {
  background: #fff;
  border: 1px solid #e7edf5;
  color: #4b5563;
  &:hover { background: #f6f8fc; border-color: #2453a7; color: #2453a7; }
}

.btn-outline-danger-custom {
  background: #fff;
  border: 1px solid #fecaca;
  color: #dc2626;
  &:hover { background: #fef2f2; color: #dc2626; }
}

.app-card {
  border: 1px solid #e7edf5;
  border-radius: 12px;
  box-shadow: none;
  transition: border-color 0.2s;
  // Pas de déplacement au survol : un transform ouvre un nouveau contexte
  // d'empilement et les listes des filtres passaient derrière la carte suivante.
  &:hover {
    transform: none;
    box-shadow: none !important;
    border-color: #d7e3f4;
  }
}

// La carte des filtres reste au-dessus du tableau (listes déroulantes ouvertes).
.filter-card {
  position: relative;
  z-index: 5;
}

// Stats Strip
.stats-strip {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 1rem;
}

.stat-card {
  background: #fff;
  border: 1px solid #e7edf5;
  border-radius: 12px;
  padding: 1rem 1.2rem;
  display: flex;
  align-items: center;
  gap: 0.9rem;
}

.stat-icon {
  width: 42px;
  height: 42px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 1.2rem;
  flex-shrink: 0;
}

.stat-info {
  display: flex;
  flex-direction: column;
}

.stat-label {
  font-size: 0.78rem;
  color: #6b7280;
  line-height: 1.2;
}

.stat-value {
  font-size: 1.4rem;
  font-weight: 700;
  color: #1a2332;
}

.table-card {
  overflow: hidden;
}

.table {
  margin-bottom: 0;
}

.table thead th {
  background: #f8fafc;
  color: #4b5563;
  font-size: 0.8rem;
  font-weight: 600;
  border-bottom: 1px solid #e7edf5;
}

.min-w-0 { min-width: 0; }

.user-cell { min-width: 220px; }

.rounded-circle {
  width: 40px;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
}

// Empty State
.empty-state {
  text-align: center;
  padding: 4rem 2rem;
}

.empty-icon {
  width: 80px;
  height: 80px;
  border-radius: 50%;
  background: rgba(36,83,167,0.08);
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0 auto 1.5rem;

  .bi { font-size: 2rem; color: #2453a7; }
}

.empty-state h3 {
  font-size: 1.2rem;
  font-weight: 600;
  color: #1a2332;
  margin-bottom: 0.5rem;
}

.badge {
  padding: 0.4rem 0.75rem;
}

// Responsive
@media (max-width: 1199.98px) {
  .stats-strip { grid-template-columns: repeat(2, 1fr); }
}

// Small screens: one card per user instead of a wide table.
@media (max-width: 767.98px) {
  .users-table thead { display: none; }
  .users-table tr {
    display: block;
    padding: 0.75rem 1rem;
    border-bottom: 1px solid #e7edf5;
  }
  .users-table td {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
    padding: 0.3rem 0;
    border: 0;
    text-align: right !important;
  }
  .users-table td::before {
    content: attr(data-label);
    font-weight: 600;
    color: #6b7280;
    font-size: 0.8rem;
  }
  .users-table td.user-cell { display: block; text-align: left !important; min-width: 0; }
  .users-table td.user-cell::before { display: none; }
}

@media (max-width: 575.98px) {
  .stats-strip { grid-template-columns: 1fr; }
}
</style>