<script setup lang="ts">
import { ref, computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useAuthStore } from '../../stores/auth'
import { countries } from '../../services/utils'
import SearchableSelect from '../../components/ui/SearchableSelect.vue'
import AuthShell from './AuthShell.vue'

const PASSWORD_MIN_LENGTH = 8 // same rule as the server (Django validators)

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

const errors = ref<Record<string, string>>({})
const formError = ref('')
const today = new Date().toISOString().slice(0, 10)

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
  if (form.value.birthdate && form.value.birthdate >= today) e.birthdate = 'Date de naissance invalide.'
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
    image="/auth_register_illustration_1783456506134.png"
    wide
  >
    <div class="mb-4">
      <h2 class="fw-bold mb-2 text-dark-blue">Inscription</h2>
      <p class="text-muted mb-0">Créez votre compte étudiant pour commencer vos cours.</p>
    </div>

    <div v-if="formError" class="alert alert-danger custom-alert anim-shake" role="alert">
      <i class="bi bi-exclamation-triangle-fill me-2"></i>
      {{ formError }}
    </div>

    <form @submit.prevent="register" novalidate>
      <div class="row g-3">
        <!-- Name -->
        <div class="col-12">
          <label for="name" class="form-label fw-semibold">Nom et prénoms</label>
          <div class="input-group custom-input-group" :class="{ 'is-invalid': errors.name }">
            <span class="input-group-text"><i class="bi bi-person"></i></span>
            <input type="text" class="form-control" id="name" v-model="form.name"
              placeholder="Nom et prénoms" autocomplete="name" required>
          </div>
          <small v-if="errors.name" class="field-error">{{ errors.name }}</small>
        </div>

        <!-- Email -->
        <div class="col-sm-6 col-lg-12 col-xxl-6">
          <label for="email" class="form-label fw-semibold">Email</label>
          <div class="input-group custom-input-group" :class="{ 'is-invalid': errors.email }">
            <span class="input-group-text"><i class="bi bi-envelope"></i></span>
            <input type="email" class="form-control" id="email" v-model="form.email"
              placeholder="vous@exemple.com" autocomplete="email" required>
          </div>
          <small v-if="errors.email" class="field-error">{{ errors.email }}</small>
        </div>

        <!-- Phone -->
        <div class="col-sm-6 col-lg-12 col-xxl-6">
          <label for="phone" class="form-label fw-semibold">Téléphone <span class="text-muted fw-normal">(facultatif)</span></label>
          <div class="input-group custom-input-group" :class="{ 'is-invalid': errors.phone }">
            <span class="input-group-text"><i class="bi bi-telephone"></i></span>
            <input type="tel" class="form-control" id="phone" v-model="form.phone"
              placeholder="+229 01 90 00 00 00" autocomplete="tel" inputmode="tel">
          </div>
          <small v-if="errors.phone" class="field-error">{{ errors.phone }}</small>
          <small v-else class="field-hint">Avec l'indicatif du pays.</small>
        </div>

        <!-- Country -->
        <div class="col-sm-6 col-lg-12 col-xxl-6">
          <label for="country" class="form-label fw-semibold">Pays</label>
          <SearchableSelect
            id="country"
            v-model="form.country"
            :options="countries"
            :invalid="!!errors.country"
            placeholder="Choisir votre pays"
            size="lg"
          />
          <small v-if="errors.country" class="field-error">{{ errors.country }}</small>
        </div>

        <!-- Birthdate -->
        <div class="col-sm-6 col-lg-12 col-xxl-6">
          <label for="birthdate" class="form-label fw-semibold">Date de naissance <span class="text-muted fw-normal">(facultatif)</span></label>
          <div class="input-group custom-input-group" :class="{ 'is-invalid': errors.birthdate }">
            <span class="input-group-text"><i class="bi bi-calendar"></i></span>
            <input type="date" class="form-control" id="birthdate" v-model="form.birthdate" :max="today">
          </div>
          <small v-if="errors.birthdate" class="field-error">{{ errors.birthdate }}</small>
        </div>

        <!-- Password -->
        <div class="col-sm-6 col-lg-12 col-xxl-6">
          <label for="password" class="form-label fw-semibold">Mot de passe</label>
          <div class="input-group custom-input-group" :class="{ 'is-invalid': errors.password }">
            <span class="input-group-text"><i class="bi bi-lock"></i></span>
            <input type="password" class="form-control" id="password" v-model="form.password"
              placeholder="8 caractères minimum" autocomplete="new-password" required>
          </div>
          <small v-if="errors.password" class="field-error">{{ errors.password }}</small>
          <small v-else class="field-hint">Au moins {{ PASSWORD_MIN_LENGTH }} caractères.</small>
        </div>

        <!-- Confirm Password -->
        <div class="col-sm-6 col-lg-12 col-xxl-6">
          <label for="confirm_password" class="form-label fw-semibold">Confirmation</label>
          <div class="input-group custom-input-group" :class="{ 'is-invalid': errors.confirm_password }">
            <span class="input-group-text"><i class="bi bi-shield-check"></i></span>
            <input type="password" class="form-control" id="confirm_password" v-model="form.confirm_password"
              placeholder="Mot de passe à nouveau" autocomplete="new-password" required>
          </div>
          <small v-if="errors.confirm_password" class="field-error">{{ errors.confirm_password }}</small>
        </div>

        <!-- Terms -->
        <div class="col-12 mt-3">
          <div class="form-check custom-checkbox">
            <input class="form-check-input" type="checkbox" id="terms" v-model="form.terms" required>
            <label class="form-check-label text-muted small" for="terms">
              J'accepte les <RouterLink to="/conditions-utilisation" target="_blank" class="auth-link text-decoration-none">conditions d'utilisation</RouterLink>
              et la <RouterLink to="/confidentialite" target="_blank" class="auth-link text-decoration-none">politique de confidentialité</RouterLink>
            </label>
          </div>
          <small v-if="errors.terms" class="field-error">{{ errors.terms }}</small>
        </div>

        <div class="col-12 mt-4">
          <button type="submit" class="btn btn-primary btn-lg w-100 custom-btn" :disabled="loading">
            <span v-if="loading" class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
            <span v-if="loading">Inscription en cours…</span>
            <span v-else>S'inscrire <i class="bi bi-arrow-right ms-1"></i></span>
          </button>
        </div>
      </div>
    </form>

    <div class="text-center mt-4">
      <p class="text-muted mb-0">
        Déjà un compte ?
        <RouterLink to="/login" class="auth-link fw-bold text-decoration-none">Se connecter</RouterLink>
      </p>
    </div>
  </AuthShell>
</template>
