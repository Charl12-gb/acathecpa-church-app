<script setup lang="ts">
import { ref, computed, onBeforeMount, onMounted } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../../stores/auth'
import AuthShell from './AuthShell.vue'

const PASSWORD_MIN_LENGTH = 8 // same rule as the server
// Règles du serveur (AUTH_PASSWORD_VALIDATORS), expliquées avant la saisie.
const PASSWORD_RULES = `Au moins ${PASSWORD_MIN_LENGTH} caractères, pas uniquement des chiffres, ni un mot de passe courant ou proche de votre nom.`

const authStore = useAuthStore()
const route = useRoute()
const router = useRouter()

// Already signed in: the password is changed from the profile instead.
onBeforeMount(() => {
  if (authStore.isAuthenticated) router.replace('/dashboard')
})

// Link of the invitation email sent when an administrator creates the account.
const isInvitation = computed(() => route.query.invitation === '1')

const token = ref('')
const password = ref('')
const confirmPassword = ref('')
const showPassword = ref(false)
const showConfirm = ref(false)
const message = ref('')
const customError = ref('')
const loading = computed(() => authStore.loading)
const storeError = computed(() => authStore.error)
// Mot de passe refusé par les règles : le lien reste bon, inutile d'en demander un autre.
const passwordRejected = ref(false)

onMounted(() => {
  authStore.error = ''
  const queryToken = route.query.token
  if (queryToken && typeof queryToken === 'string') {
    token.value = queryToken
  } else {
    customError.value = 'Ce lien est incomplet. Ouvrez à nouveau le lien reçu par email, ou demandez-en un nouveau.'
  }
})

const handleSubmit = async () => {
  message.value = ''
  customError.value = ''
  authStore.error = ''
  passwordRejected.value = false

  if (!token.value) {
    customError.value = 'Ce lien est incomplet. Ouvrez à nouveau le lien reçu par email, ou demandez-en un nouveau.'
    return
  }
  if (password.value.length < PASSWORD_MIN_LENGTH) {
    customError.value = `Le mot de passe doit contenir au moins ${PASSWORD_MIN_LENGTH} caractères.`
    return
  }
  if (password.value !== confirmPassword.value) {
    customError.value = 'Les mots de passe ne correspondent pas.'
    return
  }

  const result = await authStore.resetPassword(token.value, password.value)
  if (!result.success) passwordRejected.value = !!result.fieldErrors?.new_password
  if (result.success) {
    message.value = result.message || 'Mot de passe enregistré. Vous pouvez maintenant vous connecter.'
    password.value = ''
    confirmPassword.value = ''
  }
}
</script>

<template>
  <AuthShell
    :headline="isInvitation ? 'Bienvenue !' : 'Une dernière étape'"
    :text="isInvitation
      ? 'Votre compte a été créé par l’équipe. Choisissez votre mot de passe pour y accéder.'
      : 'Choisissez un nouveau mot de passe pour retrouver l’accès à votre espace.'"
    :title="isInvitation ? 'Choisissez votre mot de passe' : 'Nouveau mot de passe'"
    :subtitle="PASSWORD_RULES"
    :points="[
      'Un mot de passe que vous n’utilisez nulle part ailleurs',
      'Plus il est long, plus il est sûr',
      'Vos cours et certificats vous attendent',
    ]"
  >
    <div v-if="storeError || customError" class="pub-alert pub-alert--error auth-alert" role="alert">
      <i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i>
      <span>
        <span class="auth-alert-text">{{ storeError || customError }}</span>
        <span v-if="storeError && !passwordRejected" class="reset-alert-action">
          <RouterLink to="/forgot-password" class="auth-link">Demander un nouveau lien</RouterLink>
        </span>
      </span>
    </div>

    <template v-if="message">
      <div class="pub-alert pub-alert--success auth-alert" role="status">
        <i class="bi bi-check-circle-fill" aria-hidden="true"></i>
        <span class="auth-alert-text">{{ message }}</span>
      </div>
      <RouterLink to="/login" class="pub-btn pub-btn--gold pub-btn--block">
        Se connecter <i class="bi bi-arrow-right" aria-hidden="true"></i>
      </RouterLink>
    </template>

    <form v-else class="auth-form" @submit.prevent="handleSubmit">
      <div class="pub-field">
        <label for="password" class="pub-label">Mot de passe</label>
        <div class="auth-control auth-control--eye">
          <i class="bi bi-lock auth-control-icon" aria-hidden="true"></i>
          <input
            id="password"
            v-model="password"
            :type="showPassword ? 'text' : 'password'"
            class="pub-input"
            placeholder="8 caractères minimum"
            autocomplete="new-password"
            required
          />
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
      </div>

      <div class="pub-field">
        <label for="confirmPassword" class="pub-label">Confirmation</label>
        <div class="auth-control auth-control--eye">
          <i class="bi bi-shield-check auth-control-icon" aria-hidden="true"></i>
          <input
            id="confirmPassword"
            v-model="confirmPassword"
            :type="showConfirm ? 'text' : 'password'"
            class="pub-input"
            placeholder="Mot de passe à nouveau"
            autocomplete="new-password"
            required
          />
          <button
            type="button"
            class="auth-eye"
            aria-label="Afficher la confirmation du mot de passe"
            aria-controls="confirmPassword"
            :aria-pressed="showConfirm"
            @click="showConfirm = !showConfirm"
          >
            <i class="bi" :class="showConfirm ? 'bi-eye-slash' : 'bi-eye'" aria-hidden="true"></i>
          </button>
        </div>
      </div>

      <button type="submit" class="pub-btn pub-btn--gold pub-btn--block auth-submit" :disabled="loading">
        <template v-if="loading">
          <span class="spinner-border auth-spinner" aria-hidden="true"></span>
          Enregistrement…
        </template>
        <template v-else>Enregistrer le mot de passe</template>
      </button>
    </form>

    <p v-if="!message" class="auth-foot">
      <RouterLink to="/login" class="auth-link">Retour à la connexion</RouterLink>
    </p>
  </AuthShell>
</template>

<style scoped lang="scss">
@use '../../styles/brand' as *;

.reset-alert-action {
  display: block;
  margin-top: 8px;
}
</style>
