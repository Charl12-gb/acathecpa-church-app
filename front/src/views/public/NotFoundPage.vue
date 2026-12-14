<template>
  <section class="pub-hero not-found">
    <div class="pub-wrap">
      <p class="not-found-code pub-display pub-rise" aria-hidden="true">404</p>
      <h1 class="pub-title pub-rise" style="animation-delay: 0.08s">Cette page n'existe pas</h1>
      <p class="pub-lead pub-rise" style="animation-delay: 0.16s">
        Le lien est peut-être incomplet, ou la page a été déplacée.
      </p>
      <div class="pub-hero-extra pub-rise" style="animation-delay: 0.24s">
        <RouterLink to="/" class="pub-btn pub-btn--gold">Accueil <i class="bi bi-arrow-right" aria-hidden="true"></i></RouterLink>
        <RouterLink to="/browse-courses" class="pub-btn pub-btn--ghost">Voir les formations</RouterLink>
        <RouterLink to="/contact" class="pub-btn pub-btn--ghost">Nous contacter</RouterLink>
      </div>
    </div>
  </section>
</template>

<style scoped lang="scss">
@use '../../styles/brand' as *;

.not-found {
  min-height: calc(100vh - 64px);
  display: flex;
  align-items: center;
  padding: 72px 0 96px;
  text-align: center;
  .pub-lead {
    margin-left: auto;
    margin-right: auto;
  }
  .pub-hero-extra {
    justify-content: center;
  }
}
.not-found-code {
  margin: 0;
  font-size: clamp(110px, 20vw, 220px);
  font-weight: 800;
  line-height: 0.9;
  color: $gold;
}
</style>
