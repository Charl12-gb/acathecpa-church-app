<script setup lang="ts">
// Mise en page commune aux pages d'authentification (connexion, inscription,
// mot de passe oublié, nouveau mot de passe) : illustration à gauche sur grand
// écran, carte du formulaire à droite.
import { RouterLink } from 'vue-router'
import { APP_NAME } from '../../config'

withDefaults(defineProps<{
  headline: string
  text: string
  image?: string
  wide?: boolean
}>(), {
  image: '/auth_login_illustration_1783456492135.png',
  wide: false,
})
</script>

<template>
  <div class="auth-page-container min-vh-100 d-flex">
    <div class="row g-0 w-100 min-vh-100">
      <!-- Illustration (grands écrans) -->
      <div class="col-lg-6 d-none d-lg-flex flex-column justify-content-between p-5 text-white position-relative auth-sidebar">
        <div class="auth-sidebar-bg" :style="{ backgroundImage: `url('${image}')` }"></div>
        <div class="auth-sidebar-overlay"></div>

        <div class="position-relative z-index-2">
          <RouterLink to="/" class="d-flex align-items-center gap-2 text-white text-decoration-none">
            <img src="../../assets/logo.png" alt="Logo" class="logo-sidebar">
            <span class="fs-4 fw-bold">{{ APP_NAME }}</span>
          </RouterLink>
        </div>

        <div class="position-relative z-index-2 my-auto max-width-sidebar-text">
          <h1 class="display-5 fw-bold mb-3 anim-fade-in-up">{{ headline }}</h1>
          <p class="fs-5 text-white-80 anim-fade-in-up anim-delay-1">{{ text }}</p>
        </div>

        <div class="position-relative z-index-2 text-white-50 small">
          &copy; {{ new Date().getFullYear() }} {{ APP_NAME }}. Tous droits réservés.
        </div>
      </div>

      <!-- Formulaire -->
      <div class="col-lg-6 d-flex align-items-center justify-content-center py-5 px-3 px-sm-5 bg-auth-form">
        <div class="auth-form-card w-100" :class="{ 'auth-form-card-wide': wide }">
          <div class="text-center d-lg-none mb-4">
            <RouterLink to="/" class="text-decoration-none">
              <img src="../../assets/logo.png" alt="Logo" class="logo-mobile mb-2">
              <h3 class="fw-bold mb-1 text-dark-blue">{{ APP_NAME }}</h3>
            </RouterLink>
          </div>

          <slot />

          <div class="mt-4 text-center">
            <RouterLink to="/" class="back-home-btn">
              <i class="bi bi-arrow-left"></i>
              <span>Retour à l'accueil</span>
            </RouterLink>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style>
/* Non « scoped » : ces styles s'appliquent aussi au contenu des pages (slot). */
.auth-page-container {
  background-color: var(--background-default);
  overflow-x: hidden;
}

.auth-page-container .auth-sidebar {
  overflow: hidden;
  background-color: var(--color-secondary);
}

.auth-page-container .auth-sidebar-bg {
  position: absolute;
  inset: 0;
  background-size: cover;
  background-position: center;
  transition: transform 10s ease;
  z-index: 1;
}

.auth-page-container .auth-sidebar:hover .auth-sidebar-bg {
  transform: scale(1.05);
}

.auth-page-container .auth-sidebar-overlay {
  position: absolute;
  inset: 0;
  background: linear-gradient(135deg, rgba(27, 122, 120, 0.85) 0%, rgba(193, 68, 40, 0.7) 100%);
  z-index: 1;
}

.auth-page-container .logo-sidebar {
  width: 45px;
  height: 45px;
  object-fit: contain;
  background: rgba(255, 255, 255, 0.9);
  padding: 5px;
  border-radius: 50%;
  box-shadow: 0 4px 10px rgba(0, 0, 0, 0.1);
}

.auth-page-container .z-index-2 { z-index: 2; }
.auth-page-container .max-width-sidebar-text { max-width: 500px; }
.auth-page-container .text-white-80 { color: rgba(255, 255, 255, 0.8); }
.auth-page-container .bg-auth-form { background-color: var(--background-default); }

.auth-page-container .auth-form-card {
  max-width: 480px;
  background: var(--background-secondary);
  border: 1px solid rgba(27, 122, 120, 0.15);
  border-radius: 20px;
  padding: 3rem;
  box-shadow: 0 15px 35px rgba(0, 0, 0, 0.05);
}

.auth-page-container .auth-form-card-wide { max-width: 640px; }

.auth-page-container .logo-mobile {
  width: 80px;
  height: 80px;
  object-fit: contain;
}

.auth-page-container .text-dark-blue { color: #2c3e50; }

.auth-page-container .custom-alert {
  border-radius: 12px;
  border: none;
  font-size: 0.95rem;
  white-space: pre-line;
}

/* Champs */
.auth-page-container .custom-input-group {
  border: 1px solid rgba(108, 117, 125, 0.25);
  border-radius: 12px;
  overflow: hidden;
  transition: all 0.3s ease;
  background-color: #fff;
  flex-wrap: nowrap;
}

.auth-page-container .custom-input-group:focus-within {
  border-color: var(--color-secondary);
  box-shadow: 0 0 0 4px rgba(27, 122, 120, 0.15);
}

.auth-page-container .custom-input-group.is-invalid {
  border-color: var(--bs-form-invalid-border-color, #dc3545);
}

.auth-page-container .custom-input-group .input-group-text {
  background-color: transparent;
  border: none;
  color: #6c757d;
  padding-left: 1rem;
  padding-right: 0.6rem;
  font-size: 1.1rem;
}

.auth-page-container .custom-input-group .form-control {
  border: none;
  padding: 0.75rem 0.75rem 0.75rem 0.2rem;
  font-size: 1rem;
  box-shadow: none;
  min-width: 0;
}

.auth-page-container .custom-input-group .form-control:focus { outline: none; }

.auth-page-container .field-error {
  display: block;
  margin-top: 0.3rem;
  font-size: 0.85rem;
  color: var(--bs-form-invalid-color, #dc3545);
}

.auth-page-container .field-hint {
  display: block;
  margin-top: 0.3rem;
  font-size: 0.8rem;
  color: #6c757d;
}

.auth-page-container .auth-link {
  color: var(--color-primary);
  font-weight: 500;
  transition: color 0.2s ease;
}

.auth-page-container .auth-link:hover { color: var(--color-secondary); }

/* Case à cocher */
.auth-page-container .custom-checkbox .form-check-input { border-color: rgba(27, 122, 120, 0.3); }
.auth-page-container .custom-checkbox .form-check-input:checked {
  background-color: var(--color-secondary);
  border-color: var(--color-secondary);
}

/* Bouton principal */
.auth-page-container .custom-btn {
  background-color: var(--color-primary);
  border: none;
  border-radius: 12px;
  padding: 0.8rem 1.5rem;
  font-weight: 600;
  letter-spacing: 0.5px;
  box-shadow: 0 4px 12px rgba(193, 68, 40, 0.2);
  transition: all 0.3s ease;
}

.auth-page-container .custom-btn:hover {
  background-color: var(--color-secondary);
  box-shadow: 0 6px 18px rgba(27, 122, 120, 0.3);
  transform: translateY(-2px);
}

.auth-page-container .custom-btn:active { transform: translateY(0); }

.auth-page-container .custom-btn:disabled {
  background-color: #a5a5a5;
  box-shadow: none;
}

.auth-page-container .back-home-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  font-size: 0.95rem;
  font-weight: 500;
  color: #6c757d;
  transition: all 0.2s ease;
  text-decoration: none;
}

.auth-page-container .back-home-btn:hover {
  color: var(--color-secondary);
  transform: translateX(-3px);
}

@media (max-width: 991.98px) {
  .auth-page-container .auth-form-card {
    padding: 2rem 1rem;
    box-shadow: none;
    background: transparent;
    border: none;
  }
}
</style>
