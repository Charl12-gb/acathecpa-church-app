<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { useAuthStore } from '../../stores/auth'
import { countries } from '../../services/utils'
import SearchableSelect from '../../components/ui/SearchableSelect.vue'
import DateFieldFr from '../../components/ui/DateFieldFr.vue'
import UserAvatar from '../../components/layout/UserAvatar.vue'
import { getMyProfessorProfile, updateMyProfessorProfile } from '../../services/api/professor'
import { getInstructorCourses } from '../../services/api/course'
import { getUploadRules, uploadFile, uploadProblem, acceptOf, helpOf, type UploadRule } from '../../services/api/upload'
import { UserRole } from '../../types/api/userTypes'
import {
  getNotificationPreferences,
  updateNotificationPreferences,
} from '../../services/api/auth'
import type { NotificationPreferences } from '../../types/api/authTypes'
import { getApiErrorMessage } from '../../services/api/errors'
import { notifySuccess, notifyError } from '../../services/ui/feedback'

const authStore = useAuthStore()
const currentUser = computed(() => authStore.user)

const form = ref({
  name: '',
  email: '',
  phone: '',
  country: '',
  birthdate: '',
  is_visible: true,
  current_password: '',
  new_password: '',
  confirm_password: ''
})

const formSubmitted = ref(false)
const loading = ref(false)
const error = ref('')
const fieldErrors = ref<Record<string, string>>({})
const activeTab = ref<'personal' | 'security' | 'notifications'>('personal')
const birthdateIncomplete = ref(false)

// Changer d'onglet efface les messages de l'onglet précédent.
watch(activeTab, () => {
  error.value = ''
  fieldErrors.value = {}
  formSubmitted.value = false
  passwordSaved.value = false
  teacherSaved.value = false
  teacherError.value = ''
})

// ─── Photo du compte (menu, profil, annuaire des Alumni) ───
const PHOTO_HELP_DEFAULT = 'Une photo carrée de votre visage, au format PNG, JPG ou WebP.'
const photoInput = ref<HTMLInputElement | null>(null)
const photoRule = ref<UploadRule | null>(null)
const photoBusy = ref(false)
const photoProgress = ref(0)
const photoError = ref('')
const photoAccept = computed(() => (photoRule.value ? acceptOf(photoRule.value) : 'image/*'))
const photoHelp = computed(() => (photoRule.value ? `${helpOf(photoRule.value)}.` : PHOTO_HELP_DEFAULT))

const choosePhoto = () => {
  photoError.value = ''
  photoInput.value?.click()
}

const savePhoto = async (url: string, success: string) => {
  const result = await authStore.updateProfile({ avatar_url: url })
  if (result.success) notifySuccess(success)
  else photoError.value = result.error || 'La photo n’a pas pu être enregistrée.'
}

const onPhotoSelected = async (event: Event) => {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  photoError.value = ''
  // Même vérification que le serveur, avant l'envoi.
  const problem = photoRule.value ? uploadProblem(file, photoRule.value) : null
  if (problem) {
    photoError.value = problem
    return
  }
  photoBusy.value = true
  photoProgress.value = 0
  try {
    const uploaded = await uploadFile(file, 'image', p => (photoProgress.value = p))
    await savePhoto(uploaded.url, 'Photo de profil enregistrée.')
  } catch (err) {
    photoError.value = getApiErrorMessage(err, 'La photo n’a pas pu être envoyée. Réessayez dans un instant.')
  } finally {
    photoBusy.value = false
  }
}

const removePhoto = async () => {
  photoError.value = ''
  photoBusy.value = true
  try {
    await savePhoto('', 'Photo retirée : vos initiales s’affichent à la place.')
  } finally {
    photoBusy.value = false
  }
}

// Email preferences (saved on the server).
const prefs = ref<NotificationPreferences>({ notify_live_sessions: true, notify_newsletter: false })
const prefsLoaded = ref(false)
const prefsLoading = ref(false)
const prefsSaving = ref(false)
const prefsError = ref('')

const loadPreferences = async () => {
  if (prefsLoaded.value || prefsLoading.value) return
  prefsLoading.value = true
  prefsError.value = ''
  try {
    prefs.value = await getNotificationPreferences()
    prefsLoaded.value = true
  } catch (err) {
    prefsError.value = getApiErrorMessage(err, 'Vos préférences n’ont pas pu être chargées.')
  } finally {
    prefsLoading.value = false
  }
}

const openNotifications = () => {
  activeTab.value = 'notifications'
  loadPreferences()
}

const savePreferences = async () => {
  prefsSaving.value = true
  try {
    prefs.value = await updateNotificationPreferences(prefs.value)
    notifySuccess('Préférences de notification enregistrées.')
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'Vos préférences n’ont pas pu être enregistrées.'))
  } finally {
    prefsSaving.value = false
  }
}

// Profil formateur (spécialité, biographie, compétences) : les professeurs, et les
// administrateurs qui enseignent (un profil formateur ou au moins un cours à leur nom).
const isProfessor = computed(() => authStore.hasRole(UserRole.PROFESSOR))
const isAdmin = computed(() => authStore.hasMinRole(UserRole.ADMIN))
// Préférence « Sessions en direct » : les sessions ouvertes à tous ne sont annoncées
// qu'aux étudiants (live_sessions/services.py, session_recipients).
const liveSessionsHelp = computed(() => authStore.hasRole(UserRole.STUDENT)
  ? 'Recevoir un email quand une session en direct est programmée, déplacée ou annulée (sessions de vos formations et sessions ouvertes à tous).'
  : 'Recevoir un email quand une session en direct d\'une formation à laquelle vous êtes inscrit est programmée, déplacée ou annulée.')
const adminTeaches = ref(false)
const showTeacherCard = computed(() => isProfessor.value || (isAdmin.value && adminTeaches.value))
const teacher = ref({ specialization: '', bio: '', skills: '' })
const teacherSaved = ref(false)
const teacherError = ref('')
const teacherLoading = ref(false)

const loadTeacherProfile = async () => {
  try {
    const p = await getMyProfessorProfile()
    teacher.value = { specialization: p.specialization || '', bio: p.bio || '', skills: (p.skills || []).join(', ') }
    adminTeaches.value = true
  } catch {
    // No profile yet: the form starts empty and saving creates it.
  }
}

// Administrateur : la carte apparaît s'il a déjà un profil formateur ou des cours.
const checkAdminTeaches = async () => {
  const profile = (currentUser.value as { professor_profile?: unknown } | null)?.professor_profile
  if (profile) {
    adminTeaches.value = true
  } else {
    try {
      adminTeaches.value = (await getInstructorCourses({ limit: 1 })).length > 0
    } catch {
      adminTeaches.value = false
    }
  }
  if (adminTeaches.value) loadTeacherProfile()
}

const saveTeacherProfile = async () => {
  teacherLoading.value = true
  teacherSaved.value = false
  teacherError.value = ''
  try {
    await updateMyProfessorProfile({
      specialization: teacher.value.specialization,
      bio: teacher.value.bio,
      skills: teacher.value.skills.split(',').map(s => s.trim()).filter(Boolean),
    })
    teacherSaved.value = true
  } catch (err: unknown) {
    teacherError.value = getApiErrorMessage(err, 'Le profil formateur n’a pas pu être enregistré.', {
      specialization: 'Spécialité', bio: 'Biographie', skills: 'Compétences',
    })
  } finally {
    teacherLoading.value = false
  }
}

// Fill form with current user data
onMounted(() => {
  if (isProfessor.value) loadTeacherProfile()
  else if (isAdmin.value) checkAdminTeaches()
  getUploadRules().then(rules => { photoRule.value = rules.image }).catch(() => undefined)
  if (currentUser.value) {
    form.value.name = currentUser.value.name || ''
    form.value.email = currentUser.value.email || ''
    form.value.phone = currentUser.value.phone || ''
    form.value.country = currentUser.value.country || ''
    form.value.birthdate = currentUser.value.birthdate || ''
    form.value.is_visible = currentUser.value.is_visible ?? true
  }
})

// Update profile
const updateProfile = async () => {
  loading.value = true
  error.value = ''
  fieldErrors.value = {}
  formSubmitted.value = false

  if (birthdateIncomplete.value) {
    fieldErrors.value = { birthdate: 'Date de naissance incomplète ou inexistante : vérifiez le jour, le mois et l’année (ou laissez les trois vides).' }
    error.value = 'Corrigez la date de naissance avant d’enregistrer.'
    loading.value = false
    return
  }

  const result = await authStore.updateProfile({
    name: form.value.name,
    phone: form.value.phone,
    country: form.value.country,
    birthdate: form.value.birthdate,
    is_visible: form.value.is_visible,
  })

  if (result.success) {
    formSubmitted.value = true
  } else {
    error.value = result.error || 'Une erreur est survenue. Veuillez réessayer.'
    fieldErrors.value = ('fieldErrors' in result && result.fieldErrors) || {}
  }
  loading.value = false
}

// Update password
const passwordSaved = ref(false)
const updatePassword = async () => {
  error.value = ''
  passwordSaved.value = false
  if (form.value.new_password.length < 8) {
    error.value = 'Le nouveau mot de passe doit contenir au moins 8 caractères.'
    return
  }
  if (form.value.new_password !== form.value.confirm_password) {
    error.value = 'Les nouveaux mots de passe ne correspondent pas.'
    return
  }
  loading.value = true
  try {
    // Les autres appareils sont déconnectés ; celui-ci reçoit de nouveaux jetons.
    await authStore.changePassword(form.value.current_password, form.value.new_password)
    passwordSaved.value = true
    form.value.current_password = ''
    form.value.new_password = ''
    form.value.confirm_password = ''
  } catch (err: unknown) {
    error.value = getApiErrorMessage(err, 'Le mot de passe n’a pas pu être modifié.')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="container-fluid">
    <div class="row mb-4">
      <div class="col-12">
        <h1 class="mb-0">Mon profil</h1>
        <p class="text-muted">Gérez vos informations personnelles et vos préférences</p>
      </div>
    </div>

    <div class="row">
      <div class="col-xl-3 mb-4 mb-xl-0">
        <!-- Profile Sidebar -->
        <div class="card border-0 shadow-sm mb-4">
          <div class="card-body text-center">
            <div class="profile-photo mx-auto mb-3" :class="{ 'is-busy': photoBusy }">
              <UserAvatar :name="currentUser?.name" :avatar-url="currentUser?.avatar_url" :size="104" />
              <div v-if="photoBusy" class="profile-photo-busy" role="status">
                <span class="spinner-border spinner-border-sm" aria-hidden="true"></span>
                <span class="visually-hidden">Envoi de la photo…</span>
              </div>
            </div>
            <h5 class="mb-1 profile-identity">{{ currentUser?.name }}</h5>
            <p class="text-muted mb-3 profile-identity profile-email">{{ currentUser?.email }}</p>

            <input
              ref="photoInput"
              type="file"
              class="d-none"
              :accept="photoAccept"
              aria-label="Choisir une photo"
              @change="onPhotoSelected"
            >
            <div class="photo-actions">
              <button type="button" class="btn photo-btn" :disabled="photoBusy" @click="choosePhoto">
                <i class="bi bi-camera me-1" aria-hidden="true"></i>
                {{ currentUser?.avatar_url ? 'Changer la photo' : 'Ajouter une photo' }}
              </button>
              <button
                v-if="currentUser?.avatar_url"
                type="button"
                class="btn photo-btn photo-btn--ghost"
                :disabled="photoBusy"
                @click="removePhoto"
              >
                <i class="bi bi-trash3 me-1" aria-hidden="true"></i>Retirer la photo
              </button>
            </div>
            <p v-if="photoBusy && photoProgress > 0 && photoProgress < 100" class="small text-muted mt-2 mb-0">
              Envoi : {{ photoProgress }} %
            </p>
            <p v-if="photoError" class="small text-danger mt-2 mb-0" role="alert">{{ photoError }}</p>
            <p v-else class="photo-help mt-2 mb-0">{{ photoHelp }}</p>
          </div>
        </div>

      </div>

      <div class="col-xl-9">
        <div class="card border-0 shadow-sm mb-4 tabs-shell">
          <div class="card-body py-2 px-2">
            <div class="nav nav-pills profile-tabs" role="tablist" aria-label="Sections profil">
              <button
                type="button"
                class="nav-link"
                :class="{ active: activeTab === 'personal' }"
                @click="activeTab = 'personal'"
              >
                <i class="bi bi-person me-2"></i>Informations personnelles
              </button>
              <button
                type="button"
                class="nav-link"
                :class="{ active: activeTab === 'security' }"
                @click="activeTab = 'security'"
              >
                <i class="bi bi-shield-lock me-2"></i>Sécurité
              </button>
              <button
                type="button"
                class="nav-link"
                :class="{ active: activeTab === 'notifications' }"
                @click="openNotifications"
              >
                <i class="bi bi-bell me-2"></i>Notifications
              </button>
            </div>
          </div>
        </div>

        <!-- Success Message -->
        <div v-if="formSubmitted" class="alert alert-success alert-dismissible fade show" role="alert">
          Votre profil a été mis à jour avec succès.
          <button type="button" class="btn-close" aria-label="Fermer" @click="formSubmitted = false"></button>
        </div>

        <!-- Error Message -->
        <div v-if="error" class="alert alert-danger alert-dismissible fade show profile-error" role="alert">
          {{ error }}
          <button type="button" class="btn-close" aria-label="Fermer" @click="error = ''"></button>
        </div>

        <!-- Personal Information -->
        <div v-if="activeTab === 'personal'" class="card border-0 shadow-sm mb-4">
          <div class="card-header bg-white py-3">
            <h5 class="mb-0">Informations personnelles</h5>
          </div>
          <div class="card-body">
            <form @submit.prevent="updateProfile">
              <div class="row g-3">
                <!-- Name -->
                <div class="col-md-6">
                  <label for="name" class="form-label">Nom complet</label>
                  <input 
                    type="text" 
                    class="form-control" 
                    id="name" 
                    v-model="form.name"
                    required
                  >
                </div>

                <!-- Email -->
                <div class="col-md-6">
                  <label for="email" class="form-label">Email</label>
                  <input
                    type="email"
                    class="form-control bg-light"
                    id="email"
                    v-model="form.email"
                    readonly
                    aria-describedby="email-help"
                  >
                  <div id="email-help" class="form-text">L'adresse email sert d'identifiant : elle ne se modifie pas ici.</div>
                </div>

                <!-- Phone -->
                <div class="col-md-6">
                  <label for="phone" class="form-label">Téléphone</label>
                  <input
                    type="tel"
                    class="form-control"
                    :class="{ 'is-invalid': fieldErrors.phone }"
                    id="phone"
                    v-model="form.phone"
                    placeholder="+229 01 90 00 00 00"
                    inputmode="tel"
                  >
                  <div v-if="fieldErrors.phone" class="invalid-feedback">{{ fieldErrors.phone }}</div>
                  <div v-else class="form-text">Avec l'indicatif du pays.</div>
                </div>

                <!-- Country -->
                <div class="col-md-6">
                  <label for="country" class="form-label">Pays</label>
                  <SearchableSelect
                    id="country"
                    v-model="form.country"
                    :options="countries"
                    placeholder="Sélectionner votre pays"
                    clearable
                  />
                </div>

                <!-- Birthdate (jour / mois / année, quelle que soit la langue du navigateur) -->
                <div class="col-md-6">
                  <label for="birthdate" class="form-label">Date de naissance</label>
                  <DateFieldFr
                    id="birthdate"
                    v-model="form.birthdate"
                    v-model:incomplete="birthdateIncomplete"
                    :invalid="!!fieldErrors.birthdate"
                    :describedby="fieldErrors.birthdate ? 'birthdate-error' : undefined"
                  />
                  <div v-if="fieldErrors.birthdate" id="birthdate-error" class="invalid-feedback d-block">{{ fieldErrors.birthdate }}</div>
                </div>

                <!-- Visibility (Alumni directory) -->
                <div class="col-12">
                  <div class="visibility-box">
                    <div class="form-check form-switch mb-0">
                      <input class="form-check-input" type="checkbox" id="is_visible" v-model="form.is_visible">
                      <label class="form-check-label fw-semibold" for="is_visible">
                        Afficher mon profil dans l'annuaire des Alumni
                      </label>
                    </div>
                    <p class="visibility-hint">
                      <i class="bi bi-info-circle me-1"></i>
                      Activé par défaut. Une fois certifié, votre profil (nom, photo, pays, formations) apparaît sur la page publique « Alumni ». Désactivez pour rester masqué.
                    </p>
                  </div>
                </div>

                <div class="col-12 mt-4">
                  <button 
                    type="submit" 
                    class="btn btn-primary"
                    :disabled="loading"
                  >
                    <span v-if="loading" class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
                    <span v-if="loading">Mise à jour en cours...</span>
                    <span v-else>Mettre à jour le profil</span>
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>

        <!-- Profil formateur -->
        <div v-if="activeTab === 'personal' && showTeacherCard" class="card border-0 shadow-sm mb-4">
          <div class="card-header bg-white py-3">
            <h5 class="mb-0">Profil formateur</h5>
            <small class="text-muted">Affiché aux étudiants sur la page de vos cours.</small>
          </div>
          <div class="card-body">
            <div v-if="teacherSaved" class="alert alert-success">Profil formateur enregistré.</div>
            <div v-if="teacherError" class="alert alert-danger">{{ teacherError }}</div>
            <form @submit.prevent="saveTeacherProfile">
              <div class="mb-3">
                <label for="teacher-specialization" class="form-label fw-semibold">Spécialité</label>
                <input id="teacher-specialization" v-model="teacher.specialization" class="form-control" placeholder="Ex : Missiologie, Herméneutique biblique">
              </div>
              <div class="mb-3">
                <label for="teacher-bio" class="form-label fw-semibold">Biographie</label>
                <textarea id="teacher-bio" v-model="teacher.bio" class="form-control" rows="4" placeholder="Votre parcours, votre ministère, votre expérience d’enseignement…"></textarea>
              </div>
              <div class="mb-3">
                <label for="teacher-skills" class="form-label fw-semibold">Compétences</label>
                <input id="teacher-skills" v-model="teacher.skills" class="form-control" placeholder="Séparées par des virgules : Théologie biblique, Histoire de l’Église, Homilétique">
              </div>
              <button type="submit" class="btn btn-primary" :disabled="teacherLoading">
                <span v-if="teacherLoading" class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
                Enregistrer le profil formateur
              </button>
            </form>
          </div>
        </div>

        <div v-if="activeTab === 'security'" class="card border-0 shadow-sm mb-4">
          <div class="card-header bg-white py-3">
            <h5 class="mb-0">Sécurité</h5>
          </div>
          <div class="card-body">
            <div v-if="passwordSaved" class="alert alert-success">
              Mot de passe modifié. Un email de confirmation vous a été envoyé et vos autres appareils ont été
              déconnectés : reconnectez-vous sur ceux-ci avec le nouveau mot de passe.
            </div>
            <form @submit.prevent="updatePassword">
              <div class="row g-3">
                <!-- Current Password -->
                <div class="col-md-6">
                  <label for="current_password" class="form-label">Mot de passe actuel</label>
                  <input 
                    type="password" 
                    class="form-control" 
                    id="current_password" 
                    v-model="form.current_password"
                    required
                  >
                </div>

                <div class="col-md-6"></div>

                <!-- New Password -->
                <div class="col-md-6">
                  <label for="new_password" class="form-label">Nouveau mot de passe</label>
                  <input 
                    type="password" 
                    class="form-control" 
                    id="new_password" 
                    v-model="form.new_password"
                    required
                  >
                  <div class="form-text">
                    Au moins 8 caractères, pas uniquement des chiffres, ni un mot de passe courant ou proche de votre nom.
                  </div>
                </div>

                <!-- Confirm Password -->
                <div class="col-md-6">
                  <label for="confirm_password" class="form-label">Confirmer le mot de passe</label>
                  <input 
                    type="password" 
                    class="form-control" 
                    id="confirm_password" 
                    v-model="form.confirm_password"
                    required
                  >
                </div>

                <div class="col-12 mt-4">
                  <button type="submit" class="btn btn-primary" :disabled="loading">
                    Changer le mot de passe
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>

        <!-- Notification Settings -->
        <div v-if="activeTab === 'notifications'" class="card border-0 shadow-sm">
          <div class="card-header bg-white py-3">
            <h5 class="mb-0">Préférences de notification</h5>
            <small class="text-muted">
              Les emails liés à votre compte (confirmation d'adresse, mot de passe) vous sont toujours envoyés.
            </small>
          </div>
          <div class="card-body">
            <div v-if="prefsLoading" class="text-center py-3">
              <div class="spinner-border spinner-border-sm text-primary" role="status">
                <span class="visually-hidden">Chargement…</span>
              </div>
            </div>
            <div v-else-if="prefsError" class="alert alert-danger d-flex justify-content-between align-items-center gap-2 flex-wrap">
              <span>{{ prefsError }}</span>
              <button type="button" class="btn btn-sm btn-outline-danger" @click="loadPreferences">Réessayer</button>
            </div>
            <form v-else @submit.prevent="savePreferences">
              <div class="mb-3">
                <div class="form-check form-switch">
                  <input class="form-check-input" type="checkbox" id="notify_live_sessions" v-model="prefs.notify_live_sessions">
                  <label class="form-check-label" for="notify_live_sessions">
                    Sessions en direct
                  </label>
                </div>
                <div class="form-text ms-4 ps-1">
                  {{ liveSessionsHelp }}
                </div>
              </div>

              <div class="mb-3">
                <div class="form-check form-switch">
                  <input class="form-check-input" type="checkbox" id="notify_newsletter" v-model="prefs.notify_newsletter">
                  <label class="form-check-label" for="notify_newsletter">
                    Actualités de l'académie
                  </label>
                </div>
                <div class="form-text ms-4 ps-1">
                  J'accepte que l'équipe d'ACATHECPA m'écrive de temps en temps pour annoncer ses nouvelles formations
                  et ses événements.
                </div>
              </div>

              <button type="submit" class="btn btn-primary" :disabled="prefsSaving">
                <span v-if="prefsSaving" class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
                Enregistrer les préférences
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.profile-photo {
  position: relative;
  width: 104px;
  height: 104px;
}
.profile-photo.is-busy :deep(.user-avatar-img) {
  opacity: 0.45;
}
.profile-photo-busy {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #2453a7;
}
.photo-actions {
  display: grid;
  gap: 8px;
  max-width: 240px;
  margin: 0 auto;
}
.photo-btn {
  padding: 7px 12px;
  font-size: 0.875rem;
}
.photo-btn--ghost {
  background: #fff;
  border: 1px solid #d0d7e3;
  color: #4b5563;
}
.photo-btn--ghost:hover {
  background: #fdf1ee;
  border-color: #e8b4a6;
  color: #b03a20;
}
.photo-help {
  font-size: 0.78rem;
  color: #6b7280;
}

.tabs-shell {
  background: #f8fbff;
  border: 1px solid #e8eef7;
}

.profile-tabs {
  display: flex;
  gap: 0.4rem;
  flex-wrap: wrap;
}

.profile-tabs .nav-link {
  border-radius: 10px;
  color: #4f617e;
  font-weight: 600;
  padding: 0.6rem 0.9rem;
}

.profile-tabs .nav-link.active {
  background-color: var(--bs-primary);
  color: #fff;
}

.form-check-input:checked {
  background-color: var(--bs-primary);
  border-color: var(--bs-primary);
}

/* Nom et email en entier : ils passent à la ligne plutôt que d'être coupés. */
.profile-identity {
  max-width: 100%;
  overflow-wrap: anywhere;
}

.profile-error {
  white-space: pre-line;
}

.visibility-box {
  background: #f8fbff;
  border: 1px solid #e8eef7;
  border-radius: 12px;
  padding: 1rem 1.1rem;
}

.visibility-hint {
  font-size: 0.8rem;
  color: #6b7280;
  margin: 0.5rem 0 0;
  line-height: 1.5;
}
</style>