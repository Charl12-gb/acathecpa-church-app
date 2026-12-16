<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { getAlumni } from '../../services/api/alumni'
import { resolveMediaUrl } from '../../services/api/upload'
import type { Alumnus } from '../../types/api'
import PageHero from '../../components/layout/PageHero.vue'
import { vReveal } from '../../directives/reveal'

const alumni = ref<Alumnus[]>([])
const isLoading = ref(true)
const loadError = ref(false)
const search = ref('')
// Photo qui ne se charge pas : retour aux initiales.
const brokenPhotos = ref(new Set<number>())
const photoOf = (a: Alumnus) => (a.avatar_url && !brokenPhotos.value.has(a.id) ? resolveMediaUrl(a.avatar_url) : '')
const onPhotoError = (id: number) => {
  brokenPhotos.value = new Set([...brokenPhotos.value, id])
}

const initials = (name: string) =>
  (name || '').split(' ').filter(Boolean).slice(0, 2).map(w => w[0]?.toUpperCase()).join('')

const filtered = computed(() => {
  const q = search.value.trim().toLowerCase()
  if (!q) return alumni.value
  return alumni.value.filter(a =>
    (a.name || '').toLowerCase().includes(q) ||
    (a.country || '').toLowerCase().includes(q) ||
    a.formations.some(f => f.toLowerCase().includes(q))
  )
})

const load = async () => {
  isLoading.value = true
  loadError.value = false
  try {
    alumni.value = await getAlumni()
  } catch {
    // Pas « aucun alumni » : on dit que la liste n'a pas pu être chargée.
    alumni.value = []
    loadError.value = true
  } finally {
    isLoading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="pub-page">
    <PageHero
      eyebrow="Communauté"
      lead="Découvrez les étudiants diplômés et certifiés qui ont suivi leur formation à ACATHECPA."
    >
      <template #title>
        Nos <span class="hero-accent">alumni<svg aria-hidden="true" viewBox="0 0 400 24" preserveAspectRatio="none"><path d="M4 16 C 100 4, 300 4, 396 14" /></svg></span>
      </template>

      <div class="pub-search hero-search" role="search">
        <label for="alumni-search" class="visually-hidden">Rechercher un alumni</label>
        <i class="bi bi-search" aria-hidden="true"></i>
        <input
          id="alumni-search"
          v-model="search"
          type="text"
          class="pub-input"
          placeholder="Nom, pays ou formation…"
          autocomplete="off"
        />
        <button v-if="search" type="button" class="search-clear" aria-label="Effacer la recherche" @click="search = ''">
          <i class="bi bi-x-lg" aria-hidden="true"></i>
        </button>
      </div>
    </PageHero>

    <section class="pub-section list-section">
      <div class="pub-wrap">
        <p v-if="!isLoading && alumni.length" class="list-count" aria-live="polite">
          <strong>{{ filtered.length }}</strong>
          profil{{ filtered.length > 1 ? 's' : '' }}
          <template v-if="search.trim()"> pour « {{ search.trim() }} »</template>
        </p>

        <!-- ═════ Chargement ═════ -->
        <div v-if="isLoading" class="alu-grid" role="status">
          <span class="visually-hidden">Chargement des alumni…</span>
          <div v-for="n in 4" :key="n" class="pub-card alu-card skel-card" aria-hidden="true">
            <div class="skel alu-avatar"></div>
            <div class="alu-info">
              <div class="skel skel-line skel-line--title"></div>
              <div class="skel skel-line skel-line--short"></div>
              <div class="skel skel-line skel-line--pill"></div>
            </div>
          </div>
        </div>

        <!-- ═════ Profils ═════ -->
        <ul v-else-if="filtered.length" class="alu-grid" role="list">
          <li
            v-for="(a, i) in filtered"
            :key="a.id"
            v-reveal
            class="alu-cell"
            :style="{ transitionDelay: `${(i % 4) * 80}ms` }"
          >
            <article class="pub-card pub-lift alu-card">
              <span class="alu-bar" aria-hidden="true"></span>
              <span class="alu-avatar pub-display" :class="`alu-avatar--${a.id % 3}`" aria-hidden="true">
                <img v-if="photoOf(a)" :src="photoOf(a)" alt="" loading="lazy" @error="onPhotoError(a.id)" />
                <template v-else>{{ initials(a.name) }}</template>
              </span>
              <div class="alu-info">
                <h2 class="alu-name pub-display">{{ a.name }}</h2>
                <p v-if="a.country" class="alu-country">
                  <i class="bi bi-geo-alt-fill" aria-hidden="true"></i> {{ a.country }}
                </p>
                <span class="pub-badge alu-certs">
                  <i class="bi bi-award-fill" aria-hidden="true"></i>
                  {{ a.certificates_count }} certification{{ a.certificates_count > 1 ? 's' : '' }}
                </span>
                <ul v-if="a.formations.length" class="alu-formations" aria-label="Formations suivies">
                  <li v-for="(f, j) in a.formations.slice(0, 3)" :key="j" class="alu-formation">{{ f }}</li>
                  <li v-if="a.formations.length > 3" class="alu-formation alu-formation--more">
                    +{{ a.formations.length - 3 }}
                  </li>
                </ul>
              </div>
            </article>
          </li>
        </ul>

        <!-- ═════ Erreur de chargement ═════ -->
        <div v-else-if="loadError" class="list-state" role="alert">
          <i class="bi bi-wifi-off" aria-hidden="true"></i>
          <p class="list-state-title pub-display">La liste des alumni n'a pas pu être chargée.</p>
          <p class="list-state-text">Vérifiez votre connexion internet, puis réessayez.</p>
          <button type="button" class="pub-btn pub-btn--ink" @click="load">
            <i class="bi bi-arrow-clockwise" aria-hidden="true"></i> Réessayer
          </button>
        </div>

        <!-- ═════ Aucun résultat ═════ -->
        <div v-else class="list-state">
          <i class="bi bi-people" aria-hidden="true"></i>
          <p class="list-state-title pub-display">
            {{ search ? 'Aucun alumni ne correspond à votre recherche.' : 'Aucun alumni à afficher pour le moment.' }}
          </p>
          <button v-if="search" type="button" class="pub-btn pub-btn--ink" @click="search = ''">
            <i class="bi bi-arrow-counterclockwise" aria-hidden="true"></i> Effacer la recherche
          </button>
        </div>
      </div>
    </section>

    <!-- ═════ Appel à l'action ═════ -->
    <section class="pub-section pub-section--sand alu-cta-section">
      <div class="pub-wrap">
        <div v-reveal class="alu-cta">
          <div class="alu-cta-text">
            <div class="pub-eyebrow"><span class="pub-eyebrow-dot"></span>Rejoignez-les</div>
            <h2 class="pub-h2">Votre nom pourrait figurer ici</h2>
            <p class="pub-lead">
              Suivez une formation jusqu'au bout et recevez un certificat officiel, vérifiable en ligne grâce à son
              QR code.
            </p>
          </div>
          <div class="alu-cta-actions">
            <RouterLink to="/browse-courses" class="pub-btn pub-btn--ink">
              Découvrir les formations <i class="bi bi-arrow-right" aria-hidden="true"></i>
            </RouterLink>
            <RouterLink to="/certificates/verify" class="pub-btn pub-btn--outline">Vérifier un certificat</RouterLink>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped lang="scss">
@use '../../styles/brand' as *;

/* ═════ En-tête : mot souligné (comme l'accueil) et recherche ═════ */
.hero-accent {
  position: relative;
  display: inline-block;
  color: $gold;
  svg {
    position: absolute;
    left: 0;
    bottom: -10px;
    width: 100%;
    height: 14px;
    overflow: visible;
  }
  path {
    fill: none;
    stroke: $gold;
    stroke-width: 5;
    stroke-linecap: round;
    stroke-dasharray: 420;
    animation: hero-draw 1.2s 0.6s ease-out both;
  }
}
@keyframes hero-draw {
  from {
    stroke-dashoffset: 420;
  }
  to {
    stroke-dashoffset: 0;
  }
}
.hero-search {
  .pub-input {
    padding-right: 20px;
    box-shadow: 0 18px 40px -24px rgba($deep, 0.9);
    // Place pour le bouton « Effacer » dès qu'un texte est saisi.
    &:not(:placeholder-shown) {
      padding-right: 56px;
    }
  }
}
.search-clear {
  position: absolute;
  top: 50%;
  right: 8px;
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: $muted;
  cursor: pointer;
  transform: translateY(-50%);
  transition: background 0.2s, color 0.2s;
  &:hover {
    background: $sand;
    color: $ink;
  }
  &:focus-visible {
    outline: 3px solid $gold;
    outline-offset: 2px;
  }
}

/* ═════ Liste ═════ */
.list-section {
  padding-top: 48px;
}
.list-count {
  margin: 0 0 28px;
  font-size: 15px;
  color: $muted;
  strong {
    font-family: $display;
    font-size: 20px;
    font-weight: 800;
    color: $ink;
  }
}
.alu-grid {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
  gap: 24px;
}
.alu-cell {
  display: flex;
  min-width: 0;
  > .alu-card {
    flex: 1;
    min-width: 0;
  }
}

/* ═════ Carte d'un alumni ═════ */
.alu-card {
  position: relative;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 36px 24px 28px;
  text-align: center;
}
.alu-bar {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 5px;
  background: $gold;
  transform: scaleX(0);
  transform-origin: left;
  transition: transform 0.45s ease;
}
.alu-card:hover .alu-bar {
  transform: scaleX(1);
}
.alu-avatar {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 96px;
  height: 96px;
  border-radius: 50%;
  background: $teal-soft;
  color: $teal-ink;
  font-size: 32px;
  font-weight: 800;
  // Anneau décalé, rappel des orbites de l'accueil.
  box-shadow: 0 0 0 6px #fff, 0 0 0 7px $line;
  overflow: hidden;
  img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
}
.alu-avatar--1 {
  background: $gold-soft;
  color: $ink;
}
.alu-avatar--2 {
  background: $brick-soft;
  color: $brick;
}
.alu-info {
  display: flex;
  flex-direction: column;
  align-items: center;
  min-width: 0;
  width: 100%;
}
.alu-name {
  margin: 22px 0 0;
  font-size: 20px;
  font-weight: 700;
  line-height: 1.25;
  color: $ink;
  overflow-wrap: anywhere;
}
.alu-country {
  margin: 6px 0 0;
  font-size: 15px;
  color: $muted;
  i {
    color: $brick;
  }
}
.alu-certs {
  margin-top: 16px;
  background: $gold-soft;
  color: $ink;
  font-weight: 700;
  i {
    color: $brick;
  }
}
.alu-formations {
  margin: 18px 0 0;
  padding: 16px 0 0;
  width: 100%;
  border-top: 1px solid $line;
  list-style: none;
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 6px;
}
.alu-formation {
  max-width: 100%;
  padding: 4px 10px;
  border: 1px solid $line;
  border-radius: 999px;
  background: $cream;
  color: $teal-ink;
  font-size: 13px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.alu-formation--more {
  border-color: transparent;
  background: transparent;
  color: $muted;
}

/* ═════ Chargement ═════ */
.skel {
  border-radius: 10px;
  background: $sand;
  animation: skel-pulse 1.4s ease-in-out infinite;
}
.skel.alu-avatar {
  border-radius: 50%;
  box-shadow: none;
}
.skel-card .alu-info {
  gap: 12px;
  margin-top: 22px;
}
.skel-line {
  height: 14px;
  width: 70%;
}
.skel-line--title {
  height: 20px;
}
.skel-line--short {
  width: 40%;
}
.skel-line--pill {
  height: 28px;
  width: 55%;
  border-radius: 999px;
}
@keyframes skel-pulse {
  50% {
    opacity: 0.5;
  }
}

/* ═════ Liste vide ═════ */
.list-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 64px 24px;
  border: 1px dashed $field;
  border-radius: 24px;
  background: #fff;
  text-align: center;
  color: $muted;
  > i {
    display: grid;
    place-items: center;
    width: 72px;
    height: 72px;
    margin-bottom: 12px;
    border-radius: 50%;
    background: $teal-soft;
    color: $teal-ink;
    font-size: 30px;
  }
  .pub-btn {
    margin-top: 20px;
  }
}
.list-state-title {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  color: $ink;
}
.list-state-text {
  margin: 6px 0 0;
  font-size: 15px;
}

/* ═════ Appel à l'action ═════ */
.alu-cta {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 28px 48px;
}
.alu-cta-text {
  flex: 1 1 460px;
  max-width: 640px;
}
.alu-cta-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}

/* ═════ Téléphone : cartes en ligne (photo à gauche) ═════ */
@media (max-width: 575.98px) {
  .alu-grid {
    grid-template-columns: minmax(0, 1fr);
    gap: 16px;
  }
  .alu-card {
    flex-direction: row;
    align-items: flex-start;
    gap: 18px;
    padding: 24px 20px;
    text-align: left;
  }
  .alu-avatar {
    width: 64px;
    height: 64px;
    font-size: 22px;
    box-shadow: 0 0 0 4px #fff, 0 0 0 5px $line;
  }
  .alu-info {
    align-items: flex-start;
  }
  .alu-name {
    margin-top: 2px;
    font-size: 19px;
  }
  .alu-certs {
    margin-top: 12px;
  }
  .alu-formations {
    justify-content: flex-start;
    margin-top: 14px;
    padding-top: 12px;
  }
  .skel-card .alu-info {
    margin-top: 0;
  }
  .alu-cta-actions {
    width: 100%;
    .pub-btn {
      flex: 1 1 100%;
    }
  }
}

@media (prefers-reduced-motion: reduce) {
  .hero-accent path,
  .skel {
    animation: none;
  }
  .alu-bar {
    transition: none;
  }
}
</style>
