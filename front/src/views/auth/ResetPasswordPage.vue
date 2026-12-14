<script setup lang="ts">
import { ref, computed, onBeforeMount, onMounted } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../../stores/auth'
import AuthShell from './AuthShell.vue'

const PASSWORD_MIN_LENGTH = 8 // same rule as the server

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
const message = ref('')
const customError = ref('')
const loading = computed(() => authStore.loading)
const storeError = computed(() => authStore.error)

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
  if (result.success) {
    message.value = result.message || 'Mot de passe enregistré. Vous pouvez maintenant vous connecter.'
    password.value = ''
    confirmPassword.value = ''
  }
}
</script>

<template>
  <AuthShell
    :headline="isInvitation ? 'Bienvenue !' : 'Nouveau mot de passe'"
    :text="isInvitation
      ? 'Votre compte a été créé par l’équipe. Choisissez votre mot de passe pour y accéder.'
      : 'Choisissez un nouveau mot de passe pour retrouver l’accès à votre espace.'"
  >
    <div class="mb-4">
      <h2 class="fw-bold mb-2 text-dark-blue">{{ isInvitation ? 'Choisissez votre mot de passe' : 'Nouveau mot de passe' }}</h2>
      <p class="text-muted mb-0">Au moins {{ PASSWORD_MIN_LENGTH }} caractères.</p>
    </div>

    <div v-if="storeError || customError" class="alert alert-danger custom-alert" role="alert">
      <i class="bi bi-exclamation-triangle-fill me-2"></i>{{ storeError || customError }}
      <div v-if="storeError" class="mt-2">
        <RouterLink to="/forgot-password" class="auth-link fw-semibold">Demander un nouveau lien</RouterLink>
      </div>
    </div>

    <div v-if="message" class="alert alert-success custom-alert" role="status">
      <i class="bi bi-check-circle-fill me-2"></i>{{ message }}
      <div class="mt-3 d-grid">
        <RouterLink to="/login" class="btn btn-primary custom-btn">Se connecter</RouterLink>
      </div>
    </div>

    <form v-else @submit.prevent="handleSubmit">
      <div class="mb-3">
        <label for="password" class="form-label fw-semibold">Mot de passe</label>
        <div class="input-group custom-input-group">
          <span class="input-group-text"><i class="bi bi-lock"></i></span>
          <input
            type="password"
            class="form-control"
            id="password"
            v-model="password"
            placeholder="8 caractères minimum"
            autocomplete="new-password"
            required
          />
        </div>
      </div>

      <div class="mb-4">
        <label for="confirmPassword" class="form-label fw-semibold">Confirmation</label>
        <div class="input-group custom-input-group">
          <span class="input-group-text"><i class="bi bi-shield-check"></i></span>
          <input
            type="password"
            class="form-control"
            id="confirmPassword"
            v-model="confirmPassword"
            placeholder="Mot de passe à nouveau"
            autocomplete="new-password"
            required
          />
        </div>
      </div>

      <div class="d-grid mb-4">
        <button type="submit" class="btn btn-primary btn-lg custom-btn" :disabled="loading">
          <span v-if="loading" class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
          <span v-if="loading">Enregistrement…</span>
          <span v-else>Enregistrer le mot de passe</span>
        </button>
      </div>
    </form>

    <div v-if="!message" class="text-center">
      <RouterLink to="/login" class="auth-link fw-bold text-decoration-none">Retour à la connexion</RouterLink>
    </div>
  </AuthShell>
</template>
