<script setup lang="ts">
import { ref, computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useAuthStore } from '../../stores/auth'
import { countries } from '../../services/utils'
import SearchableSelect from '../../components/ui/SearchableSelect.vue'
import DateFieldFr from '../../components/ui/DateFieldFr.vue'
import AuthShell from './AuthShell.vue'

const PASSWORD_MIN_LENGTH = 8 // same rule as the server (Django validators)
// Règles du serveur (AUTH_PASSWORD_VALIDATORS), expliquées avant la saisie.
const PASSWORD_RULES = `Au moins ${PASSWORD_MIN_LENGTH} caractères, pas uniquement des chiffres, ni un mot de passe courant ou proche de votre nom.`

const authStore = useAuthStore()
const route = useRoute()
const loading = computed(() => authStore.loading)

// Pas d'ancien message d'erreur (d'une autre page) à l'arrivée.
authStore.error = ''

const form = ref({
  name: '',
  email: '',
  phone: '',
  country: '',
  birthdate: '',
  password: '',
  confirm_password: '',
  terms: false,
})

const showPassword = ref(false)
const showConfirm = ref(false)

const errors = ref<Record<string, string>>({})
const formError = ref('')
const today = new Date().toISOString().slice(0, 10)
// Date de naissance commencée mais incomplète (ou impossible : 31 février…).
const birthdateIncomplete = ref(false)

/** International number: optional +, then digits (spaces, dots, dashes allowed), 8 to 15 digits. */
const phoneIsValid = (value: string) => {
  const raw = value.trim()
  if (!/^\+?[\d\s.\-()]+$/.test(raw)) return false
  const digits = raw.replace(/\D/g, '').replace(/^00/, '')
  return /^[1-9]\d{7,14}$/.test(digits)
}

const validate = (): boolean => {
  const e: Record<string, string> = {}
  if (!form.value.name.trim()) e.name = 'Indiquez votre nom et vos prénoms.'
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.value.email.trim())) e.email = 'Adresse email invalide.'
  if (form.value.phone.trim() && !phoneIsValid(form.value.phone)) {
    e.phone = 'Numéro invalide : indicatif du pays puis numéro, par exemple +229 01 90 00 00 00.'
  }
  if (!form.value.country) e.country = 'Indiquez votre pays.'
  if (birthdateIncomplete.value) e.birthdate = 'Date de naissance incomplète ou inexistante : vérifiez le jour, le mois et l’année (ou laissez les trois vides).'
  else if (form.value.birthdate && form.value.birthdate >= today) e.birthdate = 'Date de naissance invalide.'
  if (form.value.password.length < PASSWORD_MIN_LENGTH) {
    e.password = `Le mot de passe doit contenir au moins ${PASSWORD_MIN_LENGTH} caractères.`
  }
  if (form.value.password !== form.value.confirm_password) {
    e.confirm_password = 'Les mots de passe ne correspondent pas.'
  }
  if (!form.value.terms) e.terms = "Vous devez accepter les conditions d'utilisation."
  errors.value = e
  return Object.keys(e).length === 0
}

const register = async () => {
  formError.value = ''
  if (!validate()) {
    formError.value = 'Corrigez les champs signalés ci-dessous.'
    return
  }

  const result = await authStore.register({
    name: form.value.name.trim(),
    email: form.value.email.trim(),
    phone: form.value.phone.trim(),
    country: form.value.country,
    birthdate: form.value.birthdate || null,
    password: form.value.password,
  }, route.query.redirect)

  if (!result.success) {
    errors.value = result.fieldErrors
    formError.value = authStore.error
  }
}
</script>

<template>
  <AuthShell
    headline="Commencez votre parcours de formation"
    text="Rejoignez la communauté d'ACATHECPA et suivez des formations en théologie et en missiologie ancrées dans le contexte africain."
    title="Inscription"
    subtitle="Créez votre compte étudiant pour commencer vos cours."
    :points="[
      'Des formations ancrées dans le contexte africain',
      'Des sessions en direct avec les formateurs',
      'Des certificats vérifiables par QR code',
    ]"
    wide
  >
    <div v-if="formError" class="pub-alert pub-alert--error auth-alert anim-shake" role="alert">
      <i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i>
      <span class="auth-alert-text">{{ formError }}</span>
    </div>

    <form class="auth-form" novalidate @submit.prevent="register">
      <div class="register-grid">
        <!-- Nom -->
        <div class="pub-field register-full">
          <label for="name" class="pub-label">Nom et prénoms</label>
          <div class="auth-control">
            <i class="bi bi-person auth-control-icon" aria-hidden="true"></i>
            <input
              id="name"
              v-model="form.name"
              type="text"
              class="pub-input"
              :class="{ 'is-invalid': errors.name }"
              placeholder="Nom et prénoms"
              autocomplete="name"
              required
              :aria-invalid="!!errors.name"
              :aria-describedby="errors.name ? 'name-error' : undefined"
            >
          </div>
          <p v-if="errors.name" id="name-error" class="pub-field-error auth-field-error">{{ errors.name }}</p>
        </div>

        <!-- Email -->
        <div class="pub-field">
          <label for="email" class="pub-label">Email</label>
          <div class="auth-control">
            <i class="bi bi-envelope auth-control-icon" aria-hidden="true"></i>
            <input
              id="email"
              v-model="form.email"
              type="email"
              class="pub-input"
              :class="{ 'is-invalid': errors.email }"
              placeholder="vous@exemple.com"
              autocomplete="email"
              required
              :aria-invalid="!!errors.email"
              :aria-describedby="errors.email ? 'email-error' : undefined"
            >
          </div>
          <p v-if="errors.email" id="email-error" class="pub-field-error auth-field-error">{{ errors.email }}</p>
        </div>

        <!-- Téléphone -->
        <div class="pub-field">
          <label for="phone" class="pub-label">Téléphone <span class="auth-optional">(facultatif)</span></label>
          <div class="auth-control">
            <i class="bi bi-telephone auth-control-icon" aria-hidden="true"></i>
            <input
              id="phone"
              v-model="form.phone"
              type="tel"
              class="pub-input"
              :class="{ 'is-invalid': errors.phone }"
              placeholder="+229 01 90 00 00 00"
              autocomplete="tel"
              inputmode="tel"
              :aria-invalid="!!errors.phone"
              aria-describedby="phone-help"
            >
          </div>
          <p v-if="errors.phone" id="phone-help" class="pub-field-error auth-field-error">{{ errors.phone }}</p>
          <p v-else id="phone-help" class="auth-hint">Avec l'indicatif du pays.</p>
        </div>

        <!-- Pays -->
        <div class="pub-field register-country register-full">
          <label for="country" class="pub-label">Pays</label>
          <SearchableSelect
            id="country"
            v-model="form.country"
            :options="countries"
            :invalid="!!errors.country"
            placeholder="Choisir votre pays"
            size="lg"
          />
          <p v-if="errors.country" class="pub-field-error auth-field-error">{{ errors.country }}</p>
        </div>

        <!-- Date de naissance (jour / mois / année, quelle que soit la langue du navigateur) -->
        <div class="pub-field register-full">
          <label for="birthdate" class="pub-label">Date de naissance <span class="auth-optional">(facultatif)</span></label>
          <DateFieldFr
            id="birthdate"
            v-model="form.birthdate"
            v-model:incomplete="birthdateIncomplete"
            select-class="pub-input"
            :invalid="!!errors.birthdate"
            :describedby="errors.birthdate ? 'birthdate-error' : undefined"
          />
          <p v-if="errors.birthdate" id="birthdate-error" class="pub-field-error auth-field-error">{{ errors.birthdate }}</p>
        </div>

        <!-- Mot de passe -->
        <div class="pub-field">
          <label for="password" class="pub-label">Mot de passe</label>
          <div class="auth-control auth-control--eye">
            <i class="bi bi-lock auth-control-icon" aria-hidden="true"></i>
            <input
              id="password"
              v-model="form.password"
              :type="showPassword ? 'text' : 'password'"
              class="pub-input"
              :class="{ 'is-invalid': errors.password }"
              placeholder="8 caractères minimum"
              autocomplete="new-password"
              required
              :aria-invalid="!!errors.password"
              aria-describedby="password-help"
            >
            <button
              type="button"
              class="auth-eye"
              aria-label="Afficher le mot de passe"
              aria-controls="password"
              :aria-pressed="showPassword"
              @click="showPassword = !showPassword"
            >
              <i class="bi" :class="showPassword ? 'bi-eye-slash' : 'bi-eye'" aria-hidden="true"></i>
            </button>
          </div>
          <p v-if="errors.password" id="password-help" class="pub-field-error auth-field-error">{{ errors.password }}</p>
          <p v-else id="password-help" class="auth-hint">{{ PASSWORD_RULES }}</p>
        </div>

        <!-- Confirmation -->
        <div class="pub-field">
          <label for="confirm_password" class="pub-label">Confirmation</label>
          <div class="auth-control auth-control--eye">
            <i class="bi bi-shield-check auth-control-icon" aria-hidden="true"></i>
            <input
              id="confirm_password"
              v-model="form.confirm_password"
              :type="showConfirm ? 'text' : 'password'"
              class="pub-input"
              :class="{ 'is-invalid': errors.confirm_password }"
              placeholder="Mot de passe à nouveau"
              autocomplete="new-password"
              required
              :aria-invalid="!!errors.confirm_password"
              :aria-describedby="errors.confirm_password ? 'confirm-error' : undefined"
            >
            <button
              type="button"
              class="auth-eye"
              aria-label="Afficher la confirmation du mot de passe"
              aria-controls="confirm_password"
              :aria-pressed="showConfirm"
              @click="showConfirm = !showConfirm"
            >
              <i class="bi" :class="showConfirm ? 'bi-eye-slash' : 'bi-eye'" aria-hidden="true"></i>
            </button>
          </div>
          <p v-if="errors.confirm_password" id="confirm-error" class="pub-field-error auth-field-error">
            {{ errors.confirm_password }}
          </p>
        </div>

        <!-- Conditions -->
        <div class="pub-field register-full">
          <div class="auth-check">
            <input
              id="terms"
              v-model="form.terms"
              type="checkbox"
              class="auth-checkbox"
              :class="{ 'is-invalid': errors.terms }"
              required
              :aria-invalid="!!errors.terms"
              :aria-describedby="errors.terms ? 'terms-error' : undefined"
            >
            <label for="terms">
              J'accepte les <RouterLink to="/conditions-utilisation" target="_blank" class="auth-link">conditions d'utilisation</RouterLink>
              et la <RouterLink to="/confidentialite" target="_blank" class="auth-link">politique de confidentialité</RouterLink>
            </label>
          </div>
          <p v-if="errors.terms" id="terms-error" class="pub-field-error auth-field-error">{{ errors.terms }}</p>
        </div>
      </div>

      <button type="submit" class="pub-btn pub-btn--gold pub-btn--block auth-submit" :disabled="loading">
        <template v-if="loading">
          <span class="spinner-border auth-spinner" aria-hidden="true"></span>
          Inscription en cours…
        </template>
        <template v-else>S'inscrire <i class="bi bi-arrow-right" aria-hidden="true"></i></template>
      </button>
    </form>

    <p class="auth-foot">
      Déjà un compte ?
      <RouterLink to="/login" class="auth-link">Se connecter</RouterLink>
    </p>
  </AuthShell>
</template>

<style scoped lang="scss">
@use '../../styles/brand' as *;

// Deux colonnes quand la carte est assez large, une seule sur téléphone.
.register-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 20px 16px;
}
.register-full {
  grid-column: 1 / -1;
}

// Sélecteur de pays (composant partagé) aux couleurs des champs .pub-input.
// « .ss-root » en tête : plus précis que les styles du composant, quel que soit
// l'ordre de chargement des feuilles.
.register-country {
  :deep(.ss-root) {
    font-size: 16px;
  }
  :deep(.ss-root .ss-control) {
    min-height: 48px;
    padding: 12px 16px;
    border: 1px solid $field;
    border-radius: 14px;
    background: #fff;
    color: $ink;
    font-size: 16px;
  }
  :deep(.ss-root .ss-control:focus),
  :deep(.ss-root.ss-open .ss-control) {
    border-color: $teal;
    box-shadow: 0 0 0 4px rgba($teal, 0.16);
  }
  :deep(.ss-root.ss-invalid .ss-control) {
    border-color: $brick;
  }
  :deep(.ss-root.ss-invalid .ss-control:focus),
  :deep(.ss-root.ss-invalid.ss-open .ss-control) {
    box-shadow: 0 0 0 4px rgba($brick, 0.16);
  }
  :deep(.ss-root .ss-placeholder) {
    color: rgba($muted, 0.78);
  }
  :deep(.ss-root .ss-caret) {
    font-size: 14px;
    color: $ink;
  }
  :deep(.ss-root .ss-menu) {
    border: 1px solid $line;
    border-radius: 14px;
    box-shadow: 0 24px 48px -24px rgba($night, 0.45);
  }
  :deep(.ss-root .ss-search) {
    padding: 10px 14px;
    border-bottom-color: $line;
    color: $muted;
  }
  :deep(.ss-root .ss-search-input) {
    font-size: 16px;
    color: $ink;
  }
  :deep(.ss-root .ss-option) {
    padding: 10px 12px;
    border-radius: 10px;
    color: $ink;
  }
  :deep(.ss-root .ss-option.ss-active) {
    background: $teal-soft;
    color: $teal-ink;
  }
  :deep(.ss-root .ss-check) {
    color: $teal;
  }
}
</style>
