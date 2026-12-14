<template>
  <div class="container-fluid">
    <!-- Header -->
    <div class="row mb-4">
      <div class="col-12">
        <div class="d-flex flex-wrap justify-content-between align-items-center gap-2">
          <div>
            <h1 class="mb-1">{{ isEditing ? 'Modifier l\'utilisateur' : 'Ajouter un utilisateur' }}</h1>
            <p class="text-muted mb-0">
              {{ isEditing ? 'Modifiez les informations de l\'utilisateur' : 'Créez un nouvel utilisateur' }}
            </p>
          </div>
          <button class="btn btn-primary" @click="saveUser" :disabled="isSaving || isProtectedAccount">
            <span v-if="isSaving" class="spinner-border spinner-border-sm me-2"></span>
            <i v-else class="bi bi-check-circle me-2"></i>
            {{ isSaving ? 'Enregistrement...' : 'Enregistrer' }}
          </button>
        </div>
      </div>
    </div>

    <div class="row">
      <div class="col-lg-8">
        <!-- Error message -->
        <div v-if="errorMsg" class="alert alert-danger mb-3 error-summary" role="alert">{{ errorMsg }}</div>
        <div v-if="isProtectedAccount" class="alert alert-warning mb-3">
          Ce compte est un super administrateur : seul un super administrateur peut le modifier.
        </div>
        <!-- User Form -->
        <div class="card border-0 shadow-sm">
          <div class="card-body">
            <form @submit.prevent="saveUser">
              <!-- Basic Information -->
              <h5 class="mb-4">Informations de base</h5>
              <div class="row g-3 mb-4">
                <div class="col-md-6">
                  <label class="form-label" for="user-name">Nom <span class="text-danger">*</span></label>
                  <input id="user-name"
                    type="text"
                    class="form-control"
                    :class="{ 'is-invalid': fieldErrors.name }"
                    v-model="userForm.name"
                    required
                    @input="clearFieldError('name')"
                  >
                  <div v-if="fieldErrors.name" class="invalid-feedback">{{ fieldErrors.name }}</div>
                </div>

                <div class="col-md-6">
                  <label class="form-label" for="user-email">Email <span class="text-danger">*</span></label>
                  <input id="user-email"
                    type="email"
                    class="form-control"
                    :class="{ 'is-invalid': fieldErrors.email }"
                    v-model="userForm.email"
                    required
                    @input="clearFieldError('email')"
                  >
                  <div v-if="fieldErrors.email" class="invalid-feedback">{{ fieldErrors.email }}</div>
                </div>

                <div class="col-md-6">
                  <label class="form-label" for="user-phone">Téléphone</label>
                  <input id="user-phone"
                    type="tel"
                    class="form-control"
                    :class="{ 'is-invalid': fieldErrors.phone }"
                    v-model="userForm.phone"
                    @input="clearFieldError('phone')"
                  >
                  <div v-if="fieldErrors.phone" class="invalid-feedback">{{ fieldErrors.phone }}</div>
                </div>

                <div class="col-md-6">
                  <label class="form-label" for="user-country">Pays</label>
                  <SearchableSelect
                    id="user-country"
                    v-model="userForm.country"
                    :options="countries"
                    placeholder="Sélectionner un pays"
                    :invalid="!!fieldErrors.country"
                    clearable
                  />
                  <div v-if="fieldErrors.country" class="text-danger small mt-1">{{ fieldErrors.country }}</div>
                </div>

                <div class="col-md-6">
                  <label class="form-label" for="user-birthdate">Date de naissance</label>
                  <input id="user-birthdate"
                    type="date"
                    class="form-control"
                    :class="{ 'is-invalid': fieldErrors.birthdate }"
                    v-model="userForm.birthdate"
                    @input="clearFieldError('birthdate')"
                  >
                  <div v-if="fieldErrors.birthdate" class="invalid-feedback">{{ fieldErrors.birthdate }}</div>
                </div>
              </div>

              <!-- Role and Status -->
              <h5 class="mb-4">Rôle et statut</h5>
              <div class="row g-3 mb-4">
                <div class="col-md-6">
                  <label class="form-label" for="user-role">Rôle</label>
                  <SearchableSelect
                    id="user-role"
                    v-model="userForm.role"
                    :options="roleOptions"
                    :searchable="false"
                    :disabled="isProtectedAccount"
                    :invalid="!!fieldErrors.role"
                  />
                  <div v-if="fieldErrors.role" class="text-danger small mt-1">{{ fieldErrors.role }}</div>
                </div>

                <div class="col-md-6">
                  <label class="form-label" for="user-status">Statut</label>
                  <SearchableSelect
                    id="user-status"
                    v-model="userForm.status"
                    :options="[
                      { value: 'active', label: 'Actif' },
                      { value: 'inactive', label: 'Inactif' },
                    ]"
                    :searchable="false"
                  />
                </div>
              </div>

              <!-- Password -->
              <h5 class="mb-4">Sécurité</h5>
              <div class="row g-3">
                <div class="col-md-6">
                  <label class="form-label" for="user-password">Mot de passe</label>
                  <input id="user-password"
                    type="password"
                    class="form-control"
                    :class="{ 'is-invalid': fieldErrors.password }"
                    v-model="userForm.password"
                    autocomplete="new-password"
                    @input="clearFieldError('password')"
                  >
                  <div v-if="fieldErrors.password" class="invalid-feedback">{{ fieldErrors.password }}</div>
                  <div class="form-text">
                    {{ isEditing
                      ? 'Laissez vide pour conserver le mot de passe actuel.'
                      : 'Laissez vide pour envoyer une invitation par email : la personne choisira elle-même son mot de passe. Sinon, au moins 8 caractères.' }}
                  </div>
                </div>

                <div class="col-md-6">
                  <label class="form-label" for="user-confirm-password">Confirmer le mot de passe</label>
                  <input id="user-confirm-password"
                    type="password"
                    class="form-control"
                    :class="{ 'is-invalid': fieldErrors.confirm_password }"
                    v-model="userForm.confirm_password"
                    :disabled="!userForm.password"
                    autocomplete="new-password"
                    @input="clearFieldError('confirm_password')"
                  >
                  <div v-if="fieldErrors.confirm_password" class="invalid-feedback">{{ fieldErrors.confirm_password }}</div>
                </div>
              </div>
            </form>
          </div>
        </div>
      </div>

      <!-- Preview Panel -->
      <div class="col-lg-4">
        <div class="card border-0 shadow-sm sticky-top" style="top: 2rem;">
          <div class="card-header bg-white py-3">
            <h5 class="mb-0">Aperçu du profil</h5>
          </div>
          <div class="card-body">
            <div class="text-center mb-4">
              <div class="avatar-placeholder rounded-circle mx-auto mb-3">
                <span class="display-4">{{ (userForm.name || userForm.email || '?').charAt(0).toUpperCase() }}</span>
              </div>
              <h5 class="mb-1">{{ userForm.name || 'Nom de l\'utilisateur' }}</h5>
              <span
                class="badge"
                :class="['admin', 'super_admin'].includes(userForm.role) ? 'bg-danger' :
                       userForm.role === 'professor' ? 'bg-primary' : 'bg-success'"
              >
                {{ roleLabel(userForm.role) }}
              </span>
            </div>

            <div class="mb-4">
              <div class="d-flex align-items-center mb-2">
                <i class="bi bi-envelope me-2 text-muted"></i>
                <span class="text-break">{{ userForm.email || '—' }}</span>
              </div>
              <div class="d-flex align-items-center mb-2">
                <i class="bi bi-telephone me-2 text-muted"></i>
                <span>{{ userForm.phone || '—' }}</span>
              </div>
              <div class="d-flex align-items-center mb-2">
                <i class="bi bi-geo-alt me-2 text-muted"></i>
                <span>{{ userForm.country || '—' }}</span>
              </div>
              <div class="d-flex align-items-center">
                <i class="bi bi-calendar me-2 text-muted"></i>
                <span>{{ userForm.birthdate ? new Date(userForm.birthdate).toLocaleDateString('fr-FR') : '—' }}</span>
              </div>
            </div>

            <div class="alert" :class="userForm.status === 'active' ? 'alert-success' : 'alert-danger'">
              <i :class="['bi me-2', userForm.status === 'active' ? 'bi-check-circle' : 'bi-x-circle']"></i>
              {{ userForm.status === 'active' ? 'Utilisateur actif' : 'Utilisateur inactif' }}
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getUserById, updateUser } from '../../../services/api/user'
import { register } from '../../../services/api/auth'
import { UserRole, roleLabel } from '../../../types/api/userTypes'
import { countries } from '../../../services/utils'
import SearchableSelect from '../../../components/ui/SearchableSelect.vue'
import { useAuthStore } from '../../../stores/auth'
import { getApiErrorMessage, getApiFieldErrors } from '../../../services/api/errors'
import { notifySuccess } from '../../../services/ui/feedback'

const route = useRoute()
const authStore = useAuthStore()
// Only a super admin may manage super admin accounts or hand out that role.
const isSuperAdmin = computed(() => authStore.hasRole(UserRole.SUPER_ADMIN))
const roleOptions = computed(() => [
  { value: 'student', label: 'Étudiant' },
  { value: 'professor', label: 'Professeur' },
  { value: 'admin', label: 'Administrateur' },
  ...(isSuperAdmin.value ? [{ value: 'super_admin', label: 'Super administrateur' }] : []),
])
const isProtectedAccount = computed(() => userForm.value.role === 'super_admin' && !isSuperAdmin.value)
const router = useRouter()

const isEditing = computed(() => !!route.params.id)
const isSaving = ref(false)
const errorMsg = ref('')
/** Server and local errors shown under each field. */
const fieldErrors = ref<Record<string, string>>({})
const clearFieldError = (field: string) => {
  if (fieldErrors.value[field]) delete fieldErrors.value[field]
}
const FIELD_LABELS: Record<string, string> = { confirm_password: 'Confirmation du mot de passe' }

const userForm = ref({
  name: '',
  email: '',
  phone: '',
  country: '',
  birthdate: '',
  role: 'student' as string,
  status: 'active',
  password: '',
  confirm_password: ''
})

onMounted(async () => {
  if (isEditing.value) {
    try {
      const userId = Number(route.params.id)
      const user = await getUserById(userId) as any
      const roleName = typeof user.role === 'object' && user.role !== null
        ? (user.role as any).name
        : user.role as string
      userForm.value = {
        name: user.name || '',
        email: user.email,
        phone: user.phone || '',
        country: user.country || '',
        birthdate: user.birthdate || '',
        role: roleName,
        status: user.is_active ? 'active' : 'inactive',
        password: '',
        confirm_password: ''
      }
    } catch (err) {
      errorMsg.value = getApiErrorMessage(err, 'Impossible de charger cet utilisateur.')
    }
  }
})

const validate = (): boolean => {
  const errors: Record<string, string> = {}
  if (!userForm.value.name.trim()) errors.name = 'Le nom est requis.'
  if (!userForm.value.email.trim()) errors.email = 'L’adresse email est requise.'
  if (userForm.value.password && userForm.value.password.length < 8) {
    errors.password = 'Le mot de passe doit contenir au moins 8 caractères.'
  }
  if (userForm.value.password && userForm.value.password !== userForm.value.confirm_password) {
    errors.confirm_password = 'Les mots de passe ne correspondent pas.'
  }
  fieldErrors.value = errors
  if (Object.keys(errors).length) {
    errorMsg.value = 'Corrigez les champs indiqués.'
    return false
  }
  return true
}

const saveUser = async () => {
  errorMsg.value = ''
  fieldErrors.value = {}
  if (!validate()) return

  isSaving.value = true
  try {
    if (isEditing.value) {
      const userId = Number(route.params.id)
      const payload: any = {
        name: userForm.value.name,
        email: userForm.value.email,
        phone: userForm.value.phone || null,
        country: userForm.value.country || null,
        birthdate: userForm.value.birthdate || null,
        role: userForm.value.role,
        is_active: userForm.value.status === 'active',
      }
      if (userForm.value.password) {
        payload.password = userForm.value.password
      }
      await updateUser(userId, payload)
      notifySuccess('Utilisateur enregistré.')
    } else {
      // Sans mot de passe, le serveur envoie une invitation par email.
      await register({
        name: userForm.value.name,
        email: userForm.value.email,
        password: userForm.value.password || undefined,
        phone: userForm.value.phone || undefined,
        country: userForm.value.country || undefined,
        birthdate: userForm.value.birthdate || undefined,
        role: userForm.value.role as UserRole,
      })
      notifySuccess(userForm.value.password
        ? 'Utilisateur créé.'
        : 'Utilisateur créé : une invitation lui a été envoyée par email pour choisir son mot de passe.')
    }
    router.push('/manage-users')
  } catch (err) {
    // Under each field, and a summary that names the fields ("Email : Un compte existe déjà…").
    fieldErrors.value = getApiFieldErrors(err)
    errorMsg.value = getApiErrorMessage(err, 'L’utilisateur n’a pas pu être enregistré.', FIELD_LABELS)
  } finally {
    isSaving.value = false
  }
}
</script>

<style scoped>
.avatar-placeholder {
  width: 100px;
  height: 100px;
  background-color: var(--bs-primary);
  color: white;
  display: flex;
  align-items: center;
  justify-content: center;
}

.sticky-top {
  z-index: 1000;
}

.badge {
  padding: 0.5rem 1rem;
}

.error-summary {
  white-space: pre-line;
}
</style>