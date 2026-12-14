<script setup lang="ts">
// Mise en page commune aux pages d'authentification (connexion, inscription,
// mot de passe oublié, nouveau mot de passe), à la charte de la page
// d'accueil : panneau de marque sombre à gauche sur grand écran, formulaire
// sur une carte claire à droite. Sur téléphone, le panneau devient un en-tête
// compact au-dessus de la carte.
// Les classes « auth- » des formulaires (champ avec icône, bouton
// afficher/masquer, liens, case à cocher) sont définies ici avec :slotted().
import { RouterLink } from 'vue-router'
import { APP_NAME } from '../../config'
import logoMark from '../../assets/logo-mark.png'

withDefaults(
  defineProps<{
    headline: string // accroche du panneau de marque
    text: string
    title: string // titre du formulaire (seul h1 de la page)
    subtitle?: string
    points?: string[] // 2 ou 3 avantages listés dans le panneau
    wide?: boolean
  }>(),
  {
    subtitle: '',
    points: () => ['Certificats vérifiables', 'Sessions en direct', 'Paiement par Mobile Money'],
    wide: false,
  },
)

const year = new Date().getFullYear()
</script>

<template>
  <div class="auth-shell" :class="{ 'auth-shell--wide': wide }">
    <!-- Panneau de marque -->
    <aside class="auth-aside">
      <!-- Halos sur toute la hauteur du panneau (le contenu, lui, reste à l'écran). -->
      <div class="auth-glow auth-glow--gold" aria-hidden="true"></div>
      <div class="auth-glow auth-glow--teal" aria-hidden="true"></div>
      <div class="auth-ring" aria-hidden="true"></div>

      <div class="auth-aside-inner">
        <!-- Animations d'apparition sur les blocs toujours affichés : un élément
             qui passe de display:none à visible rejouerait son animation. -->
        <div class="auth-top pub-rise">
          <RouterLink to="/" class="auth-brand">
            <img :src="logoMark" alt="" class="auth-brand-logo" width="72" height="48" />
            <span>{{ APP_NAME }}</span>
          </RouterLink>
          <RouterLink to="/" class="auth-back">
            <i class="bi bi-arrow-left" aria-hidden="true"></i>
            <span class="auth-back-long">Retour à l'accueil</span>
            <span class="auth-back-short" aria-hidden="true">Accueil</span>
          </RouterLink>
        </div>

        <div class="auth-pitch pub-rise" style="animation-delay: 0.08s">
          <div class="auth-badge">
            <i class="bi bi-lightning-charge-fill" aria-hidden="true"></i>
            Formation théologico-missionnaire
          </div>
          <p class="auth-headline">{{ headline }}</p>
          <p class="auth-text">{{ text }}</p>
          <ul v-if="points.length" class="auth-points">
            <li v-for="point in points" :key="point">
              <span class="auth-point-icon"><i class="bi bi-check-lg" aria-hidden="true"></i></span>
              {{ point }}
            </li>
          </ul>
        </div>

        <p class="auth-legal">&copy; {{ year }} {{ APP_NAME }}. Tous droits réservés.</p>
      </div>
    </aside>

    <!-- Formulaire -->
    <main class="auth-main">
      <div class="auth-card pub-card pub-rise" style="animation-delay: 0.16s">
        <header class="auth-head">
          <h1 class="auth-title">{{ title }}</h1>
          <p v-if="subtitle" class="auth-subtitle">{{ subtitle }}</p>
        </header>

        <slot />
      </div>
    </main>
  </div>
</template>

<style scoped lang="scss">
@use '../../styles/brand' as *;

.auth-shell {
  display: grid;
  grid-template-columns: minmax(0, 11fr) minmax(0, 13fr);
  min-height: 100vh;
  background: $cream;
  color: $ink;
  overflow-x: clip;
}
// Formulaire large (inscription) : un peu plus de place pour la carte.
.auth-shell--wide {
  grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);
}

/* ═════ Panneau de marque ═════ */
.auth-aside {
  position: relative;
  overflow: clip; // « clip » et non « hidden » : le contenu peut rester collé (sticky)
  background: $night;
  color: $cream;
}
.auth-aside-inner {
  position: sticky;
  top: 0;
  z-index: 1;
  display: flex;
  flex-direction: column;
  gap: 40px;
  min-height: 100vh;
  padding: 40px clamp(32px, 5vw, 72px);
}
.auth-glow,
.auth-ring {
  position: absolute;
  border-radius: 50%;
  pointer-events: none;
}
.auth-glow--gold {
  top: -240px;
  right: -220px;
  width: 640px;
  height: 640px;
  background: radial-gradient(circle, rgba($gold, 0.16), rgba($gold, 0) 65%);
  animation: auth-glow 7s ease-in-out infinite;
}
.auth-glow--teal {
  bottom: -300px;
  left: -240px;
  width: 680px;
  height: 680px;
  background: radial-gradient(circle, rgba($teal, 0.4), rgba($teal, 0) 65%);
  animation: auth-glow 8s 1.5s ease-in-out infinite;
}
.auth-ring {
  right: -170px;
  bottom: -170px;
  width: 400px;
  height: 400px;
  border: 1px dashed rgba($gold, 0.3);
  animation: auth-spin 80s linear infinite;
}

.auth-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.auth-brand {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
  font-family: $display;
  font-size: 24px;
  font-weight: 800;
  letter-spacing: 0.04em;
  color: $cream;
  text-decoration: none;
  &:hover {
    color: $gold;
  }
  &:focus-visible {
    outline: 3px solid $gold;
    outline-offset: 4px;
    border-radius: 8px;
  }
}
.auth-brand-logo {
  flex-shrink: 0;
  width: 72px;
  height: 48px;
  object-fit: contain;
  filter: drop-shadow(0 0 14px rgba($teal-light, 0.35));
}
.auth-back {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  flex-shrink: 0;
  min-height: 40px;
  padding: 8px 16px;
  border: 1px solid rgba($cream, 0.28);
  border-radius: 999px;
  font-size: 14px;
  font-weight: 600;
  color: $cream;
  text-decoration: none;
  transition: color 0.2s ease, border-color 0.2s ease;
  i {
    transition: transform 0.25s ease;
  }
  &:hover {
    color: $gold;
    border-color: $gold;
    i {
      transform: translateX(-3px);
    }
  }
  &:focus-visible {
    outline: 3px solid $gold;
    outline-offset: 3px;
  }
}
.auth-back-short {
  display: none;
}

.auth-pitch {
  margin: auto 0;
  max-width: 500px;
}
.auth-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  border-radius: 999px;
  background: rgba($gold, 0.12);
  color: $gold;
  font-size: 14px;
  font-weight: 600;
}
.auth-headline {
  margin: 24px 0 0;
  font-family: $display;
  font-size: clamp(38px, 3.8vw, 58px);
  line-height: 1.04;
  font-weight: 800;
  letter-spacing: -0.02em;
  color: $cream;
}
.auth-text {
  margin: 20px 0 0;
  font-size: 18px;
  line-height: 1.6;
  color: rgba($cream, 0.78);
}
.auth-points {
  display: grid;
  gap: 14px;
  margin: 32px 0 0;
  padding: 0;
  list-style: none;
  font-size: 16px;
  color: rgba($cream, 0.9);
  li {
    display: flex;
    align-items: center;
    gap: 14px;
  }
}
.auth-point-icon {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  border-radius: 10px;
  background: rgba($teal-light, 0.14);
  color: $teal-light;
  font-size: 17px;
}
.auth-legal {
  margin: 0;
  font-size: 13px;
  color: rgba($cream, 0.55);
}

/* ═════ Formulaire ═════ */
.auth-main {
  display: flex;
  align-items: center;
  justify-content: center;
  min-width: 0;
  min-height: 0; // annule le min-height global de « main » (App.vue)
  padding: 40px clamp(24px, 4vw, 64px);
}
.auth-card {
  width: 100%;
  max-width: 480px;
  padding: 40px;
  box-shadow: 0 40px 80px -48px rgba($night, 0.45);
}
.auth-shell--wide .auth-card {
  max-width: 660px;
}
.auth-head {
  margin-bottom: 28px;
}
.auth-title {
  margin: 0;
  font-family: $display;
  font-size: 34px;
  line-height: 1.1;
  font-weight: 800;
  letter-spacing: -0.02em;
  color: $ink;
}
.auth-subtitle {
  margin: 10px 0 0;
  font-size: 16px;
  line-height: 1.55;
  color: $muted;
}

/* ═════ Éléments des formulaires (contenu des pages) ═════ */
:slotted(.auth-form) {
  display: grid;
  gap: 20px;
}
:slotted(.auth-alert) {
  margin-bottom: 20px;
}
:slotted(.auth-alert-text) {
  white-space: pre-line;
}
:slotted(.auth-label-row) {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 4px 12px;
}
:slotted(.auth-optional) {
  font-weight: 400;
  color: $muted;
}
// Champ avec icône à gauche (et bouton afficher/masquer à droite).
:slotted(.auth-control) {
  position: relative;
}
:slotted(.auth-control-icon) {
  position: absolute;
  top: 50%;
  left: 16px;
  transform: translateY(-50%);
  font-size: 18px;
  line-height: 1;
  color: $muted;
  pointer-events: none;
}
:slotted(.auth-control .pub-input) {
  padding-left: 46px;
}
:slotted(.auth-control--eye .pub-input) {
  padding-right: 52px;
}
:slotted(.auth-eye) {
  position: absolute;
  top: 50%;
  right: 4px;
  display: grid;
  place-items: center;
  width: 44px;
  height: 40px;
  padding: 0;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: $muted;
  font-size: 18px;
  transform: translateY(-50%);
  cursor: pointer;
  transition: color 0.2s ease, background 0.2s ease;
}
:slotted(.auth-eye:hover) {
  color: $teal-ink;
  background: $teal-soft;
}
:slotted(.auth-eye:focus-visible) {
  outline: 3px solid $teal;
  outline-offset: 0;
}
:slotted(.auth-hint) {
  margin: 0;
  font-size: 13px;
  color: $muted;
}
:slotted(.auth-field-error) {
  margin: 0;
}
// Liens secondaires discrets
:slotted(.auth-link) {
  font-weight: 600;
  color: $teal-ink;
  text-decoration: underline;
  text-decoration-color: rgba($teal, 0.35);
  text-underline-offset: 3px;
  transition: color 0.2s ease, text-decoration-color 0.2s ease;
}
:slotted(.auth-link:hover) {
  color: $teal;
  text-decoration-color: currentColor;
}
:slotted(.auth-link:focus-visible) {
  outline: 3px solid $teal;
  outline-offset: 2px;
  border-radius: 4px;
}
:slotted(.auth-link--sm) {
  font-size: 14px;
}
// Case à cocher
:slotted(.auth-check) {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  font-size: 15px;
  line-height: 1.5;
  color: $muted;
}
:slotted(.auth-checkbox) {
  flex-shrink: 0;
  width: 20px;
  height: 20px;
  margin: 2px 0 0;
  accent-color: $teal;
  cursor: pointer;
}
:slotted(.auth-checkbox:focus-visible) {
  outline: 3px solid $teal;
  outline-offset: 2px;
}
:slotted(.auth-checkbox.is-invalid) {
  outline: 2px solid $brick;
  outline-offset: 2px;
}
:slotted(.auth-submit) {
  margin-top: 4px;
}
:slotted(.auth-spinner) {
  width: 18px;
  height: 18px;
  border-width: 2px;
}
// Lien de bas de carte (« Nouveau sur la plateforme ? Créer un compte »)
:slotted(.auth-foot) {
  margin: 28px 0 0;
  padding-top: 24px;
  border-top: 1px solid $line;
  text-align: center;
  font-size: 15px;
  color: $muted;
}

@keyframes auth-glow {
  0%,
  100% {
    opacity: 0.7;
    transform: scale(1);
  }
  50% {
    opacity: 1;
    transform: scale(1.08);
  }
}
@keyframes auth-spin {
  to {
    transform: rotate(360deg);
  }
}

/* ═════ Tablette et téléphone : en-tête compact ═════ */
@media (max-width: 991.98px) {
  .auth-shell,
  .auth-shell--wide {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: auto 1fr;
  }
  .auth-aside-inner {
    position: relative;
    min-height: 0;
    gap: 28px;
    padding: 20px 24px 84px;
  }
  .auth-ring,
  .auth-badge,
  .auth-text,
  .auth-points,
  .auth-legal {
    display: none;
  }
  .auth-glow--gold {
    top: -320px;
    right: -260px;
  }
  .auth-glow--teal {
    bottom: -460px;
  }
  .auth-pitch {
    margin: 0;
  }
  .auth-headline {
    margin: 0;
    font-size: clamp(26px, 5vw, 36px);
  }
  .auth-main {
    align-items: flex-start;
    padding: 0 16px 40px;
  }
  .auth-card {
    position: relative;
    z-index: 1;
    margin-top: -56px;
  }
}
// Panneau étroit (petit ordinateur, téléphone) : logo réduit et lien « Accueil »
// court ; le libellé complet reste lu par les lecteurs d'écran.
@media (min-width: 992px) and (max-width: 1279.98px), (max-width: 575.98px) {
  .auth-brand {
    gap: 10px;
    font-size: 20px;
  }
  .auth-brand-logo {
    width: 54px;
    height: 36px;
  }
  .auth-back {
    padding: 8px 14px;
  }
  .auth-back-long {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0 0 0 0);
    white-space: nowrap;
  }
  .auth-back-short {
    display: inline;
  }
}
@media (max-width: 575.98px) {
  .auth-card {
    padding: 28px 20px;
    border-radius: 20px;
  }
  .auth-title {
    font-size: 28px;
  }
}
// Très petit écran : flèche seule.
@media (max-width: 379.98px) {
  .auth-back {
    width: 40px;
    padding: 0;
  }
  .auth-back-short {
    display: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .auth-glow,
  .auth-ring {
    animation: none;
  }
  .auth-back,
  .auth-back i {
    transition: none;
  }
  :slotted(.auth-eye),
  :slotted(.auth-link) {
    transition: none;
  }
}
</style>
