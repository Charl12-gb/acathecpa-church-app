<template>
  <div class="pub-page verify-page">
    <section class="pub-section">
      <div class="pub-wrap">
        <div class="verify-card pub-card pub-rise" aria-live="polite">
          <template v-if="state === 'loading'">
            <span class="verify-icon verify-icon--pending">
              <span class="verify-spinner" role="status"><span class="visually-hidden">Vérification…</span></span>
            </span>
            <h1 class="verify-title pub-display">Confirmation de votre adresse…</h1>
            <p class="verify-text">Un instant, nous vérifions le lien reçu par email.</p>
          </template>

          <template v-else-if="state === 'ok'">
            <span class="verify-icon verify-icon--success"><i class="bi bi-envelope-check" aria-hidden="true"></i></span>
            <h1 class="verify-title pub-display">Adresse email confirmée</h1>
            <p class="verify-text">Merci ! Votre compte est entièrement activé.</p>
            <RouterLink :to="authStore.isAuthenticated ? '/dashboard' : '/login'" class="pub-btn pub-btn--gold">
              {{ authStore.isAuthenticated ? 'Aller à mon espace' : 'Se connecter' }}
              <i class="bi bi-arrow-right" aria-hidden="true"></i>
            </RouterLink>
          </template>

          <template v-else>
            <span class="verify-icon verify-icon--error"><i class="bi bi-x-lg" aria-hidden="true"></i></span>
            <h1 class="verify-title pub-display">Lien invalide ou expiré</h1>
            <p class="verify-text">{{ message }}</p>
            <RouterLink :to="authStore.isAuthenticated ? '/dashboard' : '/login'" class="pub-btn pub-btn--outline">
              {{ authStore.isAuthenticated ? 'Renvoyer un lien depuis mon espace' : 'Se connecter pour recevoir un nouveau lien' }}
            </RouterLink>
          </template>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { useRoute } from 'vue-router';
import { verifyEmail } from '../../services/api/auth';
import { useAuthStore } from '../../stores/auth';

const route = useRoute();
const authStore = useAuthStore();
const state = ref<'loading' | 'ok' | 'error'>('loading');
const message = ref('');

onMounted(async () => {
  try {
    await verifyEmail(String(route.query.token || ''));
    state.value = 'ok';
    // Hide the reminder banner right away for a signed-in user.
    if (authStore.isAuthenticated) await authStore.refreshMe().catch(() => undefined);
  } catch (err: any) {
    message.value = err.response?.data?.detail || 'Ce lien ne peut pas être utilisé.';
    state.value = 'error';
  }
});
</script>

<style scoped lang="scss">
@use '../../styles/brand' as *;

// Même présentation que le retour de paiement : carte centrée et pastille d'état.
.verify-page {
  min-height: calc(100vh - 64px);
}
.verify-card {
  max-width: 560px;
  margin: 0 auto;
  padding: 48px 32px;
  text-align: center;
  box-shadow: 0 40px 80px -48px rgba($night, 0.45);
}
.verify-icon {
  display: inline-grid;
  place-items: center;
  width: 72px;
  height: 72px;
  border-radius: 50%;
  font-size: 32px;
}
.verify-icon--success {
  background: $teal;
  color: #fff;
}
.verify-icon--error {
  background: $brick-soft;
  color: $brick;
}
.verify-icon--pending {
  background: $gold-soft;
}
.verify-spinner {
  width: 32px;
  height: 32px;
  border: 3px solid rgba($ink, 0.15);
  border-top-color: $ink;
  border-radius: 50%;
  animation: verify-spin 0.9s linear infinite;
}
@keyframes verify-spin {
  to {
    transform: rotate(360deg);
  }
}
.verify-title {
  margin: 20px 0 0;
  font-size: 28px;
  font-weight: 700;
  color: $ink;
}
.verify-text {
  margin: 12px 0 28px;
  font-size: 16px;
  line-height: 1.6;
  color: $muted;
}
@media (max-width: 575.98px) {
  .verify-card {
    padding: 40px 20px;
  }
  .verify-title {
    font-size: 24px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .verify-spinner {
    animation-duration: 2.5s;
  }
}
</style>
