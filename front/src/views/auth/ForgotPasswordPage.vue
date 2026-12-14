<script setup lang="ts">
import { ref, computed, onBeforeMount } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { useAuthStore } from '../../stores/auth'
import AuthShell from './AuthShell.vue'

const authStore = useAuthStore()
const router = useRouter()

// Already signed in: nothing to recover, go to the personal space.
onBeforeMount(() => {
  if (authStore.isAuthenticated) router.replace('/dashboard')
})

const email = ref('')
const message = ref('')
const loading = computed(() => authStore.loading)
const error = computed(() => authStore.error)
authStore.error = ''

const handleSubmit = async () => {
  message.value = ''
  authStore.error = ''
  const result = await authStore.requestPasswordReset(email.value.trim())
  if (result.success) {
    // Same message whether the address is known or not (no account disclosure).
    message.value = result.message || 'Si un compte existe avec cette adresse, un lien vient de lui être envoyé.'
    email.value = ''
  }
}
</script>

<template>
  <AuthShell
    headline="Mot de passe oublié ?"
    text="Indiquez l'adresse email de votre compte : nous vous envoyons un lien pour choisir un nouveau mot de passe."
  >
    <div class="mb-4">
      <h2 class="fw-bold mb-2 text-dark-blue">Mot de passe oublié</h2>
      <p class="text-muted mb-0">Vous recevrez un lien valable quelques minutes.</p>
    </div>

    <div v-if="error" class="alert alert-danger custom-alert" role="alert">
      <i class="bi bi-exclamation-triangle-fill me-2"></i>{{ error }}
    </div>
    <div v-if="message" class="alert alert-success custom-alert" role="status">
      <i class="bi bi-envelope-check-fill me-2"></i>{{ message }}
    </div>

    <form @submit.prevent="handleSubmit">
      <div class="mb-4">
        <label for="email" class="form-label fw-semibold">Adresse email</label>
        <div class="input-group custom-input-group">
          <span class="input-group-text"><i class="bi bi-envelope"></i></span>
          <input
            type="email"
            class="form-control"
            id="email"
            v-model="email"
            placeholder="vous@exemple.com"
            autocomplete="email"
            required
          />
        </div>
      </div>
      <div class="d-grid mb-4">
        <button type="submit" class="btn btn-primary btn-lg custom-btn" :disabled="loading">
          <span v-if="loading" class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
          <span v-if="loading">Envoi en cours…</span>
          <span v-else>Recevoir le lien <i class="bi bi-arrow-right ms-1"></i></span>
        </button>
      </div>
    </form>

    <div class="text-center">
      <RouterLink to="/login" class="auth-link fw-bold text-decoration-none">Retour à la connexion</RouterLink>
    </div>
  </AuthShell>
</template>
