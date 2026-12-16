<script setup lang="ts">
import { updateUser } from '../../../services/api/user';
import { ref, onMounted, computed, watch, defineAsyncComponent } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { useProfessorStore } from '../../../stores/professor';
import { storeToRefs } from 'pinia';
import { specializations } from '../../../services/utils';
import SearchableSelect from '../../../components/ui/SearchableSelect.vue';
import { UserRole } from '../../../types/api/userTypes';
import {
  Professor,
  ProfessorProfile,
  EducationEntry,
  ExperienceEntry,
} from '../../../types/api/professorTypes';
import { getApiErrorMessage, getApiFieldErrors } from '../../../services/api/errors';
import { notifyError, notifySuccess } from '../../../services/ui/feedback';
import axios from 'axios';
import AdminNotFound from './AdminNotFound.vue';
import UserAvatar from './UserAvatar.vue';
const FileUploader = defineAsyncComponent(() => import('../../../components/FileUploader.vue'));

/** Expected site of each social link (same rule as the server). */
const SOCIAL_DOMAINS: Record<string, { domains: string[]; label: string }> = {
  linkedin: { domains: ['linkedin.com'], label: 'LinkedIn' },
  twitter: { domains: ['twitter.com', 'x.com'], label: 'Twitter / X' },
  github: { domains: ['github.com'], label: 'GitHub' },
  orcid: { domains: ['orcid.org'], label: 'ORCID' },
};

/** Error message for one social link, or '' when it is empty or valid. */
const socialLinkError = (key: string, value?: string | null): string => {
  const text = (value || '').trim();
  if (!text) return '';
  let url: URL;
  try {
    url = new URL(text);
  } catch {
    return 'Lien invalide : saisissez une adresse complète commençant par https://.';
  }
  if (!['http:', 'https:'].includes(url.protocol) || !url.hostname.includes('.')) {
    return 'Lien invalide : saisissez une adresse complète commençant par https://.';
  }
  const host = url.hostname.toLowerCase();
  const rule = SOCIAL_DOMAINS[key];
  if (rule && !rule.domains.some(d => host === d || host.endsWith(`.${d}`))) {
    return `Ce lien doit être une adresse ${rule.label} (${rule.domains[0]}).`;
  }
  if (key === 'google_scholar' && !host.includes('scholar.google.')) {
    return 'Ce lien doit être une adresse Google Scholar (scholar.google.com).';
  }
  return '';
};

const FIELD_LABELS: Record<string, string> = {
  social_links: 'Réseaux sociaux',
  bio: 'Biographie',
  education: 'Formation',
  experience: 'Expérience',
  skills: 'Compétences',
  avatar_url: 'Photo',
};

const route = useRoute();
const router = useRouter();
const professorStore = useProfessorStore();

const {
  currentProfessor,
  isLoadingItem,
  errorItem
} = storeToRefs(professorStore);

const {
  fetchProfessor,
  updateProfile,
  actionCreateProfessorUserAndProfile,
  clearCurrentProfessor,
} = professorStore;

const professorData = ref<Partial<Professor> & { password?: string; avatar_url?: string | null }>({
  id: undefined,
  name: '',
  email: '',
  password: '', 
  phone: '',
  avatar_url: null,
  is_active: true,
  role: UserRole.PROFESSOR,
  professor_profile: null 
});

// A fresh object each time (lists and links must not be shared between forms).
const emptyProfile = (userId = 0): ProfessorProfile => ({
  id: 0,
  user_id: userId,
  specialization: '',
  bio: '',
  education: [],
  experience: [],
  skills: [],
  social_links: { linkedin: '', twitter: '', github: '', website: '', orcid: '', google_scholar: '' }
});

const localProfessorId = ref<number | null>(null);
const isEditMode = computed(() => !!localProfessorId.value);

const saving = ref(false);
const localErrors = ref<Record<string, string>>({});

watch(currentProfessor, (newVal) => {
  if (newVal && isEditMode.value) { 
    professorData.value = {
      ...JSON.parse(JSON.stringify(newVal)),
      password: '', 
    };
    if (!professorData.value.professor_profile) {
      professorData.value.professor_profile = emptyProfile(newVal.id || 0);
    } else if (!professorData.value.professor_profile.social_links) {
      professorData.value.professor_profile.social_links = {};
    }
  } else if (!isEditMode.value) {
    professorData.value = {
      id: undefined, name: '', email: '', password: '', phone: '', avatar_url: null,
      is_active: true, role: UserRole.PROFESSOR,
      professor_profile: emptyProfile()
    };
  }
}, { deep: true, immediate: true });

/** Rôle du compte chargé (objet { name } ou texte selon l'API). */
const loadedRoleName = computed(() => {
  const role = (currentProfessor.value as any)?.role;
  return typeof role === 'object' && role !== null ? role.name : role;
});
/**
 * Adresse d'un compte qui n'existe pas (404) ou qui n'est pas un professeur :
 * écran « introuvable », sans formulaire.
 */
const loadNotFound = ref(false);
const notFound = computed(() => {
  if (!isEditMode.value || isLoadingItem.value) return false;
  if (loadNotFound.value) return true;
  return !!currentProfessor.value && loadedRoleName.value !== UserRole.PROFESSOR;
});


onMounted(async () => {
  const idFromRoute = route.params.id;
  clearCurrentProfessor(); 

  if (idFromRoute) {
    localProfessorId.value = Number(idFromRoute);
    await fetchProfessor(localProfessorId.value);
    // Seulement au chargement : une erreur d'enregistrement ne doit pas masquer le formulaire.
    loadNotFound.value = axios.isAxiosError(errorItem.value) && errorItem.value.response?.status === 404;
  } else { // Creation mode
    localProfessorId.value = null;
    professorData.value = { 
      id: undefined, name: '', email: '', password: '', phone: '', avatar_url: null,
      is_active: true, role: UserRole.PROFESSOR,
      professor_profile: emptyProfile()
    };
  }
});

const defaultNewEducationEntry: EducationEntry = { institution: '', degree: '', field_of_study: '', start_year: null, end_year: null, description: '' };
const defaultNewExperienceEntry: ExperienceEntry = { company: '', role: '', start_date: '', end_date: '', description: '' };
const addEducation = () => { if (professorData.value.professor_profile) { if (!professorData.value.professor_profile.education) { (professorData.value.professor_profile as any).education = []; } (professorData.value.professor_profile as any).education.push({ ...defaultNewEducationEntry }); } };
const removeEducation = (index: number) => { (professorData.value.professor_profile as any)?.education?.splice(index, 1); };
const addExperience = () => { if (professorData.value.professor_profile) { if (!professorData.value.professor_profile.experience) { (professorData.value.professor_profile as any).experience = []; } (professorData.value.professor_profile as any).experience.push({ ...defaultNewExperienceEntry }); } };
const removeExperience = (index: number) => { (professorData.value.professor_profile as any)?.experience?.splice(index, 1); };
const addSkill = () => { if (professorData.value.professor_profile) { if (!professorData.value.professor_profile.skills) { (professorData.value.professor_profile as any).skills = []; } (professorData.value.professor_profile as any).skills.push(''); } };
const removeSkill = (index: number) => { (professorData.value.professor_profile as any)?.skills?.splice(index, 1); };
const setSkillFromEvent = (index: number, event: Event) => {
  const target = event.target as HTMLInputElement | null;
  if (!target || !professorData.value.professor_profile?.skills) return;
  professorData.value.professor_profile.skills[index] = target.value;
};

const validate = (): boolean => {
  const data = professorData.value;
  if (!data.name?.trim()) localErrors.value.name = 'Le nom du professeur est requis.';
  if (!data.email?.trim()) localErrors.value.email = 'L’adresse email est requise.';
  // Mot de passe facultatif : vide, le professeur le choisit via l'email d'invitation.
  if (!isEditMode.value && data.password && data.password.length < 8) {
    localErrors.value.password = 'Le mot de passe doit contenir au moins 8 caractères.';
  }
  if (!data.professor_profile?.specialization) {
    localErrors.value.specialization = 'La spécialisation est requise.';
  }
  const links = (data.professor_profile?.social_links || {}) as Record<string, string | null | undefined>;
  for (const [key, value] of Object.entries(links)) {
    const message = socialLinkError(key, value);
    if (message) localErrors.value[`social_${key}`] = message;
  }
  return Object.keys(localErrors.value).length === 0;
};

/** Server errors: under each field when possible, plus a readable summary. */
const showServerErrors = (error: unknown) => {
  const fields = getApiFieldErrors(error);
  for (const [field, message] of Object.entries(fields)) {
    if (field !== 'social_links') localErrors.value[field] = message;
  }
  // Social links come back per network: { social_links: { linkedin: ["…"] } }.
  if (axios.isAxiosError(error)) {
    const social = (error.response?.data as any)?.social_links;
    if (social && typeof social === 'object' && !Array.isArray(social)) {
      for (const [key, messages] of Object.entries(social)) {
        localErrors.value[`social_${key}`] = ([] as string[]).concat(messages as any).join(' ');
      }
    }
  }
  localErrors.value.general = getApiErrorMessage(error, 'Le professeur n’a pas pu être enregistré.', FIELD_LABELS);
};

const saveProfessor = async () => {
  localErrors.value = {};
  if (professorStore.errorItem) professorStore.errorItem = null;

  if (!validate()) {
    localErrors.value.general = 'Corrigez les champs indiqués.';
    return;
  }
  saving.value = true;

  try {
    if (isEditMode.value && localProfessorId.value) {
      if (!professorData.value.professor_profile) {
        localErrors.value.general = "Données de profil manquantes pour la mise à jour.";
        return;
      }
      const profileUpdatePayload: any = {
        specialization: professorData.value.professor_profile.specialization,
        bio: professorData.value.professor_profile.bio,
        education: professorData.value.professor_profile.education?.filter(e => e.institution?.trim() && e.degree?.trim()),
        experience: professorData.value.professor_profile.experience?.filter(e => e.company?.trim() && e.role?.trim()),
        skills: professorData.value.professor_profile.skills?.filter(s => s && s.trim() !== ''),
        social_links: professorData.value.professor_profile.social_links,
      };
      // Account fields (name, email, phone…) live on the user, not the profile.
      await updateUser(localProfessorId.value, {
        name: professorData.value.name?.trim(),
        email: professorData.value.email,
        phone: professorData.value.phone || null,
        country: professorData.value.country || null,
        birthdate: professorData.value.birthdate || null,
        avatar_url: professorData.value.avatar_url || null,
      } as any);
      await updateProfile(localProfessorId.value, profileUpdatePayload);
      notifySuccess('Profil du professeur enregistré.');
    } else {
      if (!professorData.value.professor_profile) {
        localErrors.value.general = "Structure de profil manquante.";
        return;
      }
      const createPayload: any = {
        name: professorData.value.name?.trim(),
        email: professorData.value.email,
        password: professorData.value.password || undefined,
        phone: professorData.value.phone,
        country: professorData.value.country,
        birthdate: professorData.value.birthdate,
        is_active: professorData.value.is_active,
        avatar_url: professorData.value.avatar_url || undefined,

        specialization: professorData.value.professor_profile.specialization,
        bio: professorData.value.professor_profile.bio,
        education: professorData.value.professor_profile.education?.filter(e => e.institution?.trim() && e.degree?.trim()),
        experience: professorData.value.professor_profile.experience?.filter(e => e.company?.trim() && e.role?.trim()),
        skills: professorData.value.professor_profile.skills?.filter(s => s && s.trim() !== ''),
        social_links: professorData.value.professor_profile.social_links,
      };
      const created = await actionCreateProfessorUserAndProfile(createPayload);
      // Avec un mot de passe saisi, aucun email : l'admin le communique lui-même.
      if (created?.invitation_sent) {
        notifySuccess('Professeur créé : une invitation lui a été envoyée par email pour choisir son mot de passe.');
      } else if (createPayload.password) {
        notifySuccess('Professeur créé. Communiquez-lui son mot de passe.');
      } else {
        // Sans mot de passe saisi, l'invitation était le seul moyen d'accès : son échec doit se voir.
        notifyError("Professeur créé, mais l'email d'invitation n'a pas pu être envoyé. Fixez-lui un mot de passe depuis la page Utilisateurs, puis communiquez-le-lui.");
      }
    }
    router.push({ name: 'manage-professors' }); // Navigate after successful save
  } catch (error) {
    console.error('Error saving professor from component:', error);
    showServerErrors(error);
  } finally {
    saving.value = false;
  }
};

const SOCIAL_FIELDS = [
  { key: 'linkedin', label: 'LinkedIn', icon: 'bi bi-linkedin', placeholder: 'https://www.linkedin.com/in/nom' },
  { key: 'twitter', label: 'Twitter / X', icon: 'bi bi-twitter-x', placeholder: 'https://x.com/nom' },
  { key: 'github', label: 'GitHub', icon: 'bi bi-github', placeholder: 'https://github.com/nom' },
  { key: 'website', label: 'Site web (personnel, église, ministère)', icon: 'bi bi-globe', placeholder: 'https://exemple.org' },
  { key: 'orcid', label: 'ORCID', icon: 'bi bi-person-badge', placeholder: 'https://orcid.org/xxxx-xxxx-xxxx-xxxx' },
  { key: 'google_scholar', label: 'Google Scholar', icon: 'bi bi-mortarboard-fill', placeholder: 'https://scholar.google.com/…' },
];

/** The profile's social links, edited field by field. */
const socialLinks = computed(() =>
  (professorData.value.professor_profile?.social_links ?? {}) as Record<string, string | null | undefined>);

/** The list, plus the professor's current specialization if it is an older one. */
const specializationOptions = computed(() => {
  const current = professorData.value.professor_profile?.specialization;
  return current && !specializations.includes(current) ? [current, ...specializations] : specializations;
});

const getError = (field: string): string | undefined => localErrors.value[field];
const clearError = (field: string) => { if (localErrors.value[field]) { localErrors.value[field] = ''; }};

const pageTitle = computed(() => {
  return isEditMode.value
    ? 'Modifier le profil du professeur'
    : 'Créer un profil de professeur';
});
// ... (pageSubtitle, hasSocialLinks computed properties remain similar)
const pageSubtitle = computed(() => {
  if (isEditMode.value) return 'Modifiez les informations du profil.';
    return 'Créez un nouvel utilisateur professeur et son profil associé.';
 });
const hasSocialLinks = computed(() => {
  const sl = professorData.value.professor_profile?.social_links;
  return sl && Object.values(sl).some(link => !!link);
});

</script>

<template>
  <div class="container-fluid">
    <AdminNotFound
      v-if="notFound"
      title="Professeur introuvable"
      text="Ce professeur n’existe pas, a été supprimé, ou ce compte n’est pas un compte professeur."
      :back-to="{ name: 'manage-professors' }"
      back-label="Retour aux professeurs"
    />
    <template v-else>
    <!-- Header Section (Title, Subtitle, Buttons) -->
    <div class="row mb-4">
      <div class="col-12">
        <div class="d-flex flex-wrap justify-content-between align-items-center gap-2">
          <div>
            <h1 class="mb-1">{{ pageTitle }}</h1>
            <p class="text-muted mb-0">{{ pageSubtitle }}</p>
          </div>
          <div class="d-flex align-items-center">
            <button class="btn btn-primary" @click="saveProfessor" :disabled="isLoadingItem || saving">
              <span v-if="saving" class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
              <i v-else class="bi bi-check-circle me-2"></i>
              {{ saving ? 'Enregistrement…' : (isEditMode ? 'Enregistrer le profil' : 'Créer le professeur') }}
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Loading Indicator -->
    <div v-if="isLoadingItem && isEditMode" class="text-center py-5"> <!-- Show loading only for edit mode fetch -->
      <div class="spinner-border text-primary" role="status"><span class="visually-hidden">Chargement…</span></div>
      <p class="mt-2">Chargement des données du professeur...</p>
    </div>

    <!-- Error Display -->
    <div v-if="localErrors.general" class="alert alert-danger mt-3 small error-summary" role="alert">
        {{ localErrors.general }}
    </div>
    <div v-if="errorItem && !localErrors.general && isEditMode && !currentProfessor" class="alert alert-danger">
        {{ getApiErrorMessage(errorItem, 'Impossible de charger ce professeur.') }}
    </div>

    <!-- Form Area -->
    <div class="row" v-if="(!isEditMode || (isEditMode && currentProfessor)) && professorData.professor_profile">
      <div class="col-lg-8">
        <form @submit.prevent="saveProfessor">
          <!-- User Information Card -->
          <div class="card border-0 shadow-sm mb-4">
            <div class="card-header bg-white py-3"><h5 class="mb-0">Informations du compte</h5></div>
            <div class="card-body">
              <div class="row g-3">
                <div class="col-md-6">
                  <label class="form-label" for="prof-name">Nom complet <span class="text-danger">*</span></label>
                  <input id="prof-name" type="text" class="form-control" v-model="professorData.name"
                         placeholder="Ex : Pasteur Jean Kouadio" required
                         :class="{'is-invalid': getError('name')}" @input="clearError('name')">
                  <div v-if="getError('name')" class="invalid-feedback">{{ getError('name') }}</div>
                </div>
                <div class="col-md-6">
                  <label class="form-label" for="prof-email">Email <span class="text-danger">*</span></label>
                  <input id="prof-email" type="email" class="form-control" v-model="professorData.email"
                         placeholder="Email du professeur" required
                         :class="{'is-invalid': getError('email')}" @input="clearError('email')">
                  <div v-if="getError('email')" class="invalid-feedback">{{ getError('email') }}</div>
                </div>
                <!-- Password Field - Only for new user creation -->
                <div class="col-md-6" v-if="!isEditMode">
                  <label class="form-label" for="prof-password">Mot de passe provisoire <span class="text-muted fw-normal">(facultatif)</span></label>
                  <input id="prof-password" type="password" class="form-control" v-model="professorData.password"
                         placeholder="Au moins 8 caractères" autocomplete="new-password"
                         :class="{'is-invalid': getError('password')}" @input="clearError('password')">
                  <div v-if="getError('password')" class="invalid-feedback">{{ getError('password') }}</div>
                  <div class="form-text">Laissez vide pour envoyer une invitation par email : le professeur choisira lui-même son mot de passe. Si vous le saisissez, aucun email n’est envoyé : communiquez-le-lui vous-même (au moins 8 caractères, pas uniquement des chiffres, ni un mot de passe trop courant).</div>
                </div>
                <div class="col-md-6">
                  <label class="form-label" for="prof-phone">Téléphone</label>
                  <input id="prof-phone" type="tel" class="form-control" v-model="professorData.phone"
                         placeholder="Téléphone du professeur"
                         :class="{'is-invalid': getError('phone')}" @input="clearError('phone')">
                  <div v-if="getError('phone')" class="invalid-feedback">{{ getError('phone') }}</div>
                </div>
                 <div class="col-md-6" v-if="isEditMode"> <!-- Status only relevant/editable for existing users via user mgmt -->
                    <label class="form-label">Statut</label>
                    <SearchableSelect
                      v-model="professorData.is_active"
                      :options="[
                        { value: true, label: 'Actif' },
                        { value: false, label: 'Inactif' },
                      ]"
                      :searchable="false"
                      disabled
                    />
                </div>
              </div>
              <div class="mt-3">
                <label class="form-label">Photo <span class="text-muted fw-normal">(facultative)</span></label>
                <div class="photo-field">
                  <FileUploader v-model="professorData.avatar_url" category="image" @update:modelValue="clearError('avatar_url')" />
                </div>
                <div v-if="getError('avatar_url')" class="text-danger small mt-1">{{ getError('avatar_url') }}</div>
                <div class="form-text">Elle remplace les initiales dans l’administration et s’affiche sur ses cours.</div>
              </div>
               <p v-if="isEditMode" class="mt-3 mb-0 small text-muted">
                 Le statut du compte et le mot de passe se gèrent depuis la page « Utilisateurs ».
               </p>
            </div>
          </div>

          <!-- Professor Profile Card (Specialization, Bio) -->
          <div class="card border-0 shadow-sm mb-4">
            <div class="card-header bg-white py-3"><h5 class="mb-0">Profil du professeur</h5></div>
            <div class="card-body">
              <div class="row g-3">
                <div class="col-md-12">
                  <label class="form-label">Spécialisation <span class="text-danger">*</span></label>
                  <SearchableSelect
                    v-model="professorData.professor_profile.specialization"
                    :options="specializationOptions"
                    :invalid="!!getError('specialization')"
                    placeholder="Sélectionner une spécialisation"
                    @update:modelValue="clearError('specialization')"
                  />
                  <div v-if="getError('specialization')" class="text-danger small mt-1">{{ getError('specialization') }}</div>
                </div>
                <div class="col-12">
                  <label class="form-label">Biographie</label>
                  <textarea class="form-control" v-model="professorData.professor_profile.bio" rows="4"
                            placeholder="Décrivez l'expérience et l'expertise du professeur"></textarea>
                </div>
              </div>
            </div>
          </div>

          <!-- Education Card -->
          <div class="card border-0 shadow-sm mb-4">
            <div class="card-header bg-white py-3 d-flex justify-content-between align-items-center">
              <h5 class="mb-0">Formation</h5>
              <button type="button" class="btn btn-sm btn-outline-primary" @click="addEducation"><i class="bi bi-plus-circle me-1"></i>Ajouter</button>
            </div>
            <div class="card-body">
              <div v-for="(edu, index) in professorData.professor_profile.education" :key="index" class="mb-3 p-3 border rounded">
                <div class="row g-2">
                  <div class="col-md-6"><label class="form-label-sm">Institution <span class="text-danger">*</span></label><input type="text" class="form-control form-control-sm" v-model="edu.institution" placeholder="Nom de l'institution"></div>
                  <div class="col-md-6"><label class="form-label-sm">Diplôme <span class="text-danger">*</span></label><input type="text" class="form-control form-control-sm" v-model="edu.degree" placeholder="Ex : Licence, Master, Doctorat"></div>
                  <div class="col-md-6"><label class="form-label-sm">Domaine d'études</label><input type="text" class="form-control form-control-sm" v-model="edu.field_of_study" placeholder="Ex : Théologie pastorale"></div>
                  <div class="col-md-3"><label class="form-label-sm">Année de début</label><input type="number" class="form-control form-control-sm" v-model.number="edu.start_year" placeholder="AAAA"></div>
                  <div class="col-md-3"><label class="form-label-sm">Année de fin</label><input type="number" class="form-control form-control-sm" v-model.number="edu.end_year" placeholder="AAAA"></div>
                  <div class="col-12"><label class="form-label-sm">Description</label><textarea class="form-control form-control-sm" v-model="edu.description" rows="2" placeholder="Description (optionnel)"></textarea></div>
                </div>
                <button class="btn btn-outline-danger btn-sm mt-2" type="button" @click="removeEducation(index)"><i class="bi bi-trash"></i> Supprimer</button>
              </div>
              <div v-if="!professorData.professor_profile.education || professorData.professor_profile.education.length === 0" class="text-muted text-center py-3">Aucune formation ajoutée.</div>
            </div>
          </div>

          <!-- Experience Card -->
           <div class="card border-0 shadow-sm mb-4">
            <div class="card-header bg-white py-3 d-flex justify-content-between align-items-center">
              <h5 class="mb-0">Expérience professionnelle</h5>
              <button type="button" class="btn btn-sm btn-outline-primary" @click="addExperience"><i class="bi bi-plus-circle me-1"></i>Ajouter</button>
            </div>
            <div class="card-body">
              <div v-for="(exp, index) in professorData.professor_profile.experience" :key="index" class="mb-3 p-3 border rounded">
                 <div class="row g-2">
                  <div class="col-md-6"><label class="form-label-sm">Église / organisation <span class="text-danger">*</span></label><input type="text" class="form-control form-control-sm" v-model="exp.company" placeholder="Ex : Église évangélique de Cocody"></div>
                  <div class="col-md-6"><label class="form-label-sm">Fonction <span class="text-danger">*</span></label><input type="text" class="form-control form-control-sm" v-model="exp.role" placeholder="Ex : Pasteur principal"></div>
                  <div class="col-md-6"><label class="form-label-sm">Date de début</label><input type="text" class="form-control form-control-sm" v-model="exp.start_date" placeholder="Ex : 01/2020"></div>
                  <div class="col-md-6"><label class="form-label-sm">Date de fin</label><input type="text" class="form-control form-control-sm" v-model="exp.end_date" placeholder="Ex : 06/2024 ou aujourd’hui"></div>
                  <div class="col-12"><label class="form-label-sm">Description</label><textarea class="form-control form-control-sm" v-model="exp.description" rows="2" placeholder="Responsabilités, projets (optionnel)"></textarea></div>
                </div>
                <button class="btn btn-outline-danger btn-sm mt-2" type="button" @click="removeExperience(index)"><i class="bi bi-trash"></i> Supprimer</button>
              </div>
               <div v-if="!professorData.professor_profile.experience || professorData.professor_profile.experience.length === 0" class="text-muted text-center py-3">Aucune expérience ajoutée.</div>
            </div>
          </div>

          <!-- Skills Card -->
          <div class="card border-0 shadow-sm mb-4">
            <div class="card-header bg-white py-3 d-flex justify-content-between align-items-center">
              <h5 class="mb-0">Compétences</h5>
              <button type="button" class="btn btn-sm btn-outline-primary" @click="addSkill"><i class="bi bi-plus-circle me-1"></i>Ajouter</button>
            </div>
            <div class="card-body">
              <div v-for="(_, index) in professorData.professor_profile.skills" :key="index" class="mb-2">
                <div class="input-group input-group-sm">
                  <input type="text" class="form-control form-control-sm" :value="professorData.professor_profile.skills?.[index] || ''" @input="setSkillFromEvent(index, $event)" placeholder="Ex : Exégèse du Nouveau Testament">
                  <button class="btn btn-outline-danger" type="button" @click="removeSkill(index)"><i class="bi bi-trash"></i></button>
                </div>
              </div>
              <div v-if="!professorData.professor_profile.skills || professorData.professor_profile.skills.length === 0" class="text-muted text-center py-3">Aucune compétence ajoutée.</div>
            </div>
          </div>

          <!-- Social Links Card -->
          <div class="card border-0 shadow-sm">
            <div class="card-header bg-white py-3"><h5 class="mb-0">Réseaux sociaux</h5></div>
            <div class="card-body">
              <div class="row g-3" v-if="professorData.professor_profile.social_links">
                <div v-for="field in SOCIAL_FIELDS" :key="field.key" class="col-md-6">
                  <label class="form-label" :for="`social-${field.key}`">{{ field.label }}</label>
                  <div class="input-group has-validation">
                    <span class="input-group-text"><i :class="field.icon"></i></span>
                    <input :id="`social-${field.key}`" type="url" class="form-control"
                           v-model="socialLinks[field.key]"
                           :placeholder="field.placeholder"
                           :class="{ 'is-invalid': getError(`social_${field.key}`) }"
                           @input="clearError(`social_${field.key}`)">
                    <div v-if="getError(`social_${field.key}`)" class="invalid-feedback">{{ getError(`social_${field.key}`) }}</div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </form>
      </div>

      <!-- Right Panel: Profile Preview -->
      <div class="col-lg-4">
        <div class="card border-0 shadow-sm sticky-top" style="top: 2rem;">
          <div class="card-header bg-white py-3 d-flex justify-content-between align-items-center">
            <h5 class="mb-0">Aperçu du profil</h5>
            <i class="bi bi-person-video3 fs-5 text-primary"></i>
          </div>
          <div class="card-body" v-if="professorData.professor_profile">
            <div class="text-center mb-4">
              <div class="mb-3">
                <UserAvatar :url="professorData.avatar_url" :name="professorData.name || 'P'" :size="100" />
              </div>
              <h5 class="mb-1">{{ professorData.name || 'Nom du professeur' }}</h5>
              <p class="text-muted mb-0">{{ professorData.professor_profile.specialization || 'Spécialisation non définie' }}</p>
            </div>
            <hr>
            <div class="mb-3"><small class="text-muted d-block mb-1"><i class="bi bi-envelope-fill me-2"></i>Email</small><span class="text-body-secondary">{{ professorData.email || 'Non défini' }}</span></div>
            <div class="mb-3"><small class="text-muted d-block mb-1"><i class="bi bi-telephone-fill me-2"></i>Téléphone</small><span class="text-body-secondary">{{ professorData.phone || 'Non défini' }}</span></div>
            <div v-if="professorData.professor_profile.bio" class="mb-3"><small class="text-muted d-block mb-1"><i class="bi bi-file-person-fill me-2"></i>Biographie</small><p class="text-body-secondary small" style="white-space: pre-wrap;">{{ professorData.professor_profile.bio }}</p></div>
            <div class="mb-3" v-if="professorData.professor_profile.skills && professorData.professor_profile.skills.filter(s => s && s.trim() !== '').length > 0">
              <small class="text-muted d-block mb-1"><i class="bi bi-tools me-2"></i>Compétences clés</small>
              <div class="d-flex flex-wrap gap-1 mt-1">
                  <span v-for="skill in professorData.professor_profile.skills.filter(s => s && s.trim() !== '').slice(0, 7)" :key="skill" class="badge bg-secondary bg-opacity-25 text-dark-emphasis">{{ skill }}</span>
                  <span v-if="professorData.professor_profile.skills.filter(s => s && s.trim() !== '').length > 7" class="badge bg-light text-muted">+{{ professorData.professor_profile.skills.filter(s => s && s.trim() !== '').length - 7 }}</span>
              </div>
            </div>
            <div class="mb-3" v-if="professorData.professor_profile.education && professorData.professor_profile.education.length > 0">
                <small class="text-muted d-block mb-1"><i class="bi bi-mortarboard-fill me-2"></i>Formation</small>
                <ul class="list-unstyled mt-1 small">
                    <li v-for="(edu, index) in professorData.professor_profile.education.slice(0, 3)" :key="'edu-preview-' + index" class="mb-2 p-2 border-start border-2"><strong >{{ edu.degree }}</strong> <span v-if="edu.field_of_study">en {{ edu.field_of_study }}</span><br><span class="text-body-secondary">{{ edu.institution }}</span><br><small v-if="edu.start_year || edu.end_year" class="text-muted">{{ edu.start_year }}{{ edu.end_year && edu.start_year ? ' - ' : '' }}{{ edu.end_year }}</small></li>
                    <li v-if="professorData.professor_profile.education.length > 3" class="text-muted mt-1"><small>+{{ professorData.professor_profile.education.length - 3 }} autre(s)</small></li>
                </ul>
            </div>
            <div class="mb-3" v-if="professorData.professor_profile.experience && professorData.professor_profile.experience.length > 0">
                <small class="text-muted d-block mb-1"><i class="bi bi-briefcase-fill me-2"></i>Expérience</small>
                <ul class="list-unstyled mt-1 small">
                    <li v-for="(exp, index) in professorData.professor_profile.experience.slice(0, 3)" :key="'exp-preview-' + index" class="mb-2 p-2 border-start border-2"><strong>{{ exp.role }}</strong><br><span class="text-body-secondary">{{ exp.company }}</span><br><small v-if="exp.start_date || exp.end_date" class="text-muted">{{ exp.start_date }}{{ exp.end_date && exp.start_date ? ' - ' : '' }}{{ exp.end_date }}</small></li>
                    <li v-if="professorData.professor_profile.experience.length > 3" class="text-muted mt-1"><small>+{{ professorData.professor_profile.experience.length - 3 }} autre(s)</small></li>
                </ul>
            </div>
            <div class="mb-3" v-if="hasSocialLinks && professorData.professor_profile.social_links">
                <small class="text-muted d-block mb-1"><i class="bi bi-share-fill me-2"></i>Réseaux sociaux</small>
                <div class="mt-2 d-flex flex-wrap gap-2">
                  <a v-if="professorData.professor_profile.social_links.linkedin" :href="professorData.professor_profile.social_links.linkedin" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-outline-primary" aria-label="LinkedIn"><i class="bi bi-linkedin"></i></a>
                  <a v-if="professorData.professor_profile.social_links.twitter" :href="professorData.professor_profile.social_links.twitter" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-outline-info" aria-label="Twitter X"><i class="bi bi-twitter-x"></i></a>
                  <a v-if="professorData.professor_profile.social_links.github" :href="professorData.professor_profile.social_links.github" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-outline-dark" aria-label="GitHub"><i class="bi bi-github"></i></a>
                  <a v-if="professorData.professor_profile.social_links.website" :href="professorData.professor_profile.social_links.website" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-outline-secondary" aria-label="Site Web"><i class="bi bi-globe"></i></a>
                  <a v-if="professorData.professor_profile.social_links.orcid" :href="professorData.professor_profile.social_links.orcid" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-outline-success" aria-label="ORCID"><i class="bi bi-person-badge"></i></a>
                  <a v-if="professorData.professor_profile.social_links.google_scholar" :href="professorData.professor_profile.social_links.google_scholar" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-outline-danger" aria-label="Google Scholar"><i class="bi bi-mortarboard"></i></a>
                </div>
            </div>
          </div>
           <div v-else class="card-body text-muted text-center py-5">
              <i class="bi bi-person-bounding-box fs-1"></i>
              <p class="mt-2">Les informations du profil sont en cours de chargement ou non disponibles.</p>
          </div>
        </div>
      </div>
    </div>
    <div v-if="isLoadingItem && !isEditMode" class="text-center py-5"> <!-- For creation loading, if any, separate from edit mode fetch -->
        <p>Préparation du formulaire de création...</p>
    </div>
    </template>
  </div>
</template>

<style scoped>
.photo-field { max-width: 420px; }
.sticky-top { z-index: 1000; }
.form-label-sm { font-size: 0.875em; margin-bottom: 0.25rem; }
.invalid-feedback { display: block; }
.error-summary { white-space: pre-line; }
.form-control:read-only { background-color: #e9ecef; opacity: 0.8; cursor: not-allowed; }
.border-start.border-2 { border-left-width: 2px !important; border-color: var(--bs-primary-border-subtle) !important; padding-left: 0.75rem !important; }
</style>