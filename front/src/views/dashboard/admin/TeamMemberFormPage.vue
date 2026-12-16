<template>
  <div class="team-form-page">
    <!-- Adresse d'un membre qui n'existe pas (ou plus) : pas de formulaire. -->
    <AdminNotFound
      v-if="notFound"
      title="Membre introuvable"
      text="Ce membre de l’équipe n’existe pas ou a été supprimé."
      back-to="/manage-team"
      back-label="Retour à l’équipe"
    />
    <template v-else>
    <div class="page-header mb-4 d-flex align-items-center gap-3">
      <button type="button" class="btn-back" @click="router.push('/manage-team')" title="Retour" aria-label="Retour à l’équipe">
        <i class="bi bi-arrow-left"></i>
      </button>
      <div>
        <h1 class="page-title mb-1">{{ isEdit ? 'Modifier le membre' : 'Nouveau membre' }}</h1>
        <p class="page-subtitle mb-0">Informations affichées dans « Notre équipe »</p>
      </div>
    </div>

    <div v-if="isLoading" class="text-center py-5 text-muted">
      <div class="spinner-border spinner-border-sm me-2"></div> Chargement…
    </div>

    <div v-else class="card app-card">
      <div class="card-body">
        <div v-if="error" class="alert alert-danger error-summary" role="alert">{{ error }}</div>

        <div class="row g-3">
          <div class="col-md-8">
            <div class="mb-3">
              <label class="form-label" for="member-name">Nom complet <span class="text-danger">*</span></label>
              <input id="member-name" type="text" class="form-control" v-model="form.name" placeholder="Ex : Dr. Jean Dupont"
                :class="{ 'is-invalid': fieldErrors.name }" @input="clearFieldError('name')">
              <div v-if="fieldErrors.name" class="invalid-feedback">{{ fieldErrors.name }}</div>
            </div>
            <div class="mb-3">
              <label class="form-label" for="member-title">Fonction / rôle <span class="text-danger">*</span></label>
              <input id="member-title" type="text" class="form-control" v-model="form.title" placeholder="Ex : Directeur académique"
                :class="{ 'is-invalid': fieldErrors.title }" @input="clearFieldError('title')">
              <div v-if="fieldErrors.title" class="invalid-feedback">{{ fieldErrors.title }}</div>
            </div>
            <div class="mb-3">
              <label class="form-label" for="member-bio">Biographie</label>
              <textarea id="member-bio" class="form-control" rows="3" v-model="form.bio" placeholder="Courte présentation (optionnelle)"></textarea>
            </div>
          </div>

          <div class="col-md-4">
            <label class="form-label">Photo</label>
            <FileUploader
              v-model="form.photo_url"
              category="image"
              @update:modelValue="clearFieldError('photo_url')"
            />
            <div v-if="fieldErrors.photo_url" class="text-danger small mt-1">{{ fieldErrors.photo_url }}</div>
          </div>
        </div>

        <hr class="my-4">
        <h6 class="section-label mb-3"><i class="bi bi-share me-2"></i>Réseaux sociaux</h6>
        <div class="row g-3">
          <div v-for="field in SOCIAL_FIELDS" :key="field.key" class="col-md-6">
            <label class="form-label" :for="`member-${field.key}`"><i :class="[field.icon, 'me-1']"></i>{{ field.label }}</label>
            <input :id="`member-${field.key}`" :type="field.key === 'email' ? 'email' : 'url'" class="form-control"
              v-model.trim="form.social_links[field.key]" :placeholder="field.placeholder"
              :class="{ 'is-invalid': fieldErrors[`social_${field.key}`] }"
              @input="clearFieldError(`social_${field.key}`)">
            <div v-if="fieldErrors[`social_${field.key}`]" class="invalid-feedback">{{ fieldErrors[`social_${field.key}`] }}</div>
          </div>
        </div>

        <hr class="my-4">
        <div class="row g-3 align-items-end">
          <div class="col-md-4">
            <label class="form-label" for="member-order">Ordre d'affichage</label>
            <input id="member-order" type="number" class="form-control" v-model.number="form.order" min="0">
          </div>
          <div class="col-md-8">
            <div class="form-check form-switch">
              <input class="form-check-input" type="checkbox" id="member_active" v-model="form.is_active">
              <label class="form-check-label" for="member_active">Afficher sur la page d'accueil</label>
            </div>
          </div>
        </div>

        <div class="d-flex justify-content-end gap-2 mt-4">
          <button type="button" class="btn btn-cancel" @click="router.push('/manage-team')">Annuler</button>
          <button type="button" class="btn btn-main" @click="save" :disabled="saving || !!loadError">
            <span v-if="saving" class="spinner-border spinner-border-sm me-2"></span>
            {{ isEdit ? 'Enregistrer' : 'Créer le membre' }}
          </button>
        </div>
      </div>
    </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, defineAsyncComponent } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getTeamMember, createTeamMember, updateTeamMember } from '../../../services/api/team'
import type { TeamMemberSocialLinks } from '../../../types/api'
import { getApiErrorMessage, getApiFieldErrors } from '../../../services/api/errors'
import { notifySuccess } from '../../../services/ui/feedback'
import axios from 'axios'
import AdminNotFound from './AdminNotFound.vue'
const FileUploader = defineAsyncComponent(() => import('../../../components/FileUploader.vue'))

const route = useRoute()
const router = useRouter()
const isEdit = computed(() => !!route.params.id)

const isLoading = ref(false)
const saving = ref(false)
const error = ref('')
const notFound = ref(false)
/** Le membre n'a pas pu être chargé (autre raison qu'introuvable) : pas d'enregistrement. */
const loadError = ref(false)
const fieldErrors = ref<Record<string, string>>({})
const clearFieldError = (field: string) => {
  if (fieldErrors.value[field]) delete fieldErrors.value[field]
}

type SocialKey = keyof TeamMemberSocialLinks
const SOCIAL_FIELDS: Array<{ key: SocialKey; label: string; icon: string; placeholder: string; domains?: string[] }> = [
  { key: 'linkedin', label: 'LinkedIn', icon: 'bi bi-linkedin text-primary', placeholder: 'https://www.linkedin.com/in/…', domains: ['linkedin.com'] },
  { key: 'twitter', label: 'Twitter / X', icon: 'bi bi-twitter-x', placeholder: 'https://x.com/…', domains: ['twitter.com', 'x.com'] },
  { key: 'facebook', label: 'Facebook', icon: 'bi bi-facebook text-primary', placeholder: 'https://www.facebook.com/…', domains: ['facebook.com', 'fb.com'] },
  { key: 'email', label: 'Email', icon: 'bi bi-envelope', placeholder: 'prenom@exemple.com' },
]

/** Same rules as the server: full http(s) address on the right site, valid email. */
const socialLinkError = (field: (typeof SOCIAL_FIELDS)[number], value?: string): string => {
  const text = (value || '').trim()
  if (!text) return ''
  if (field.key === 'email') {
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(text) ? '' : 'Adresse email invalide.'
  }
  let url: URL
  try {
    url = new URL(text)
  } catch {
    return 'Lien invalide : saisissez une adresse complète commençant par https://.'
  }
  if (!['http:', 'https:'].includes(url.protocol) || !url.hostname.includes('.')) {
    return 'Lien invalide : saisissez une adresse complète commençant par https://.'
  }
  const host = url.hostname.toLowerCase()
  if (field.domains && !field.domains.some(d => host === d || host.endsWith(`.${d}`))) {
    return `Ce lien doit être une adresse ${field.label} (${field.domains[0]}).`
  }
  return ''
}

const form = ref<{
  name: string; title: string; photo_url: string | null; bio: string;
  social_links: TeamMemberSocialLinks; order: number; is_active: boolean;
}>({
  name: '', title: '', photo_url: null, bio: '',
  social_links: {}, order: 0, is_active: true,
})

onMounted(async () => {
  if (!isEdit.value) return
  isLoading.value = true
  try {
    const m = await getTeamMember(Number(route.params.id))
    form.value = {
      name: m.name, title: m.title, photo_url: m.photo_url || null, bio: m.bio || '',
      social_links: m.social_links || {}, order: m.order, is_active: m.is_active,
    }
  } catch (err) {
    if (axios.isAxiosError(err) && err.response?.status === 404) {
      notFound.value = true
    } else {
      loadError.value = true
      error.value = getApiErrorMessage(err, 'Ce membre n’a pas pu être chargé.')
    }
  } finally {
    isLoading.value = false
  }
})

const validate = (): boolean => {
  const errors: Record<string, string> = {}
  if (!form.value.name.trim()) errors.name = 'Le nom est requis.'
  if (!form.value.title.trim()) errors.title = 'La fonction est requise.'
  for (const field of SOCIAL_FIELDS) {
    const message = socialLinkError(field, form.value.social_links[field.key])
    if (message) errors[`social_${field.key}`] = message
  }
  fieldErrors.value = errors
  return Object.keys(errors).length === 0
}

const save = async () => {
  if (loadError.value) return
  error.value = ''
  if (!validate()) {
    error.value = 'Corrigez les champs indiqués.'
    return
  }
  saving.value = true
  try {
    const payload = { ...form.value, name: form.value.name.trim(), title: form.value.title.trim() }
    if (isEdit.value) {
      await updateTeamMember(Number(route.params.id), payload)
      notifySuccess('Membre enregistré.')
    } else {
      await createTeamMember(payload)
      notifySuccess('Membre ajouté à l’équipe.')
    }
    router.push('/manage-team')
  } catch (err) {
    const fields = getApiFieldErrors(err)
    delete fields.social_links
    // Social links come back per network: { social_links: { linkedin: ["…"] } }.
    const social = axios.isAxiosError(err) ? (err.response?.data as any)?.social_links : null
    if (social && typeof social === 'object' && !Array.isArray(social)) {
      for (const [key, messages] of Object.entries(social)) {
        fields[`social_${key}`] = ([] as string[]).concat(messages as any).join(' ')
      }
    }
    fieldErrors.value = fields
    error.value = getApiErrorMessage(err, 'Le membre n’a pas pu être enregistré.', {
      title: 'Fonction', social_links: 'Réseaux sociaux', photo_url: 'Photo', order: 'Ordre d’affichage',
    })
  } finally {
    saving.value = false
  }
}
</script>

<style scoped lang="scss">
@use './admin-buttons';

.team-form-page { max-width: 860px; margin: 0 auto; }
.page-title { font-size: 1.6rem; font-weight: 700; color: #1a2332; }
.page-subtitle { color: #6b7280; font-size: 0.9rem; }
.btn-back {
  width: 40px; height: 40px; border-radius: 10px; border: 1px solid #e7edf5;
  background: #f6f8fc; color: #1a2332; display: grid; place-items: center; cursor: pointer;
  &:hover { background: #eaf2ff; color: #2453a7; border-color: #2453a7; }
}
.app-card { border: 1px solid #e7edf5; border-radius: 12px; box-shadow: none; }
.section-label { font-weight: 700; color: #1a2332; font-size: 0.95rem; }
.form-check-input:checked { background-color: #2453a7; border-color: #2453a7; }
.error-summary { white-space: pre-line; }
</style>
