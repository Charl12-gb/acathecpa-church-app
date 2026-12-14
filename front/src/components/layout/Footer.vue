<script setup lang="ts">
import { APP_NAME, ORGANISATION } from '../../config'
import logoMark from '../../assets/logo-mark.png'

const phoneHref = (phone: string) => `tel:${phone.replace(/[^\d+]/g, '')}`
const year = new Date().getFullYear()
</script>

<script lang="ts">
export default {
  name: 'Footer',
}
</script>

<template>
  <footer class="site-footer">
    <div class="footer-wrap">
      <div class="footer-grid">
        <div class="footer-about">
          <RouterLink to="/" class="footer-brand">
            <img :src="logoMark" alt="" width="72" height="48" />
            <span>{{ APP_NAME }}</span>
          </RouterLink>
          <p>
            Académie de formation théologico-missionnaire : des programmes en théologie et en missiologie, ancrés
            dans le contexte africain, pour former des leaders au service de l'Église et de la société.
          </p>
        </div>

        <nav class="footer-col" aria-label="Plateforme">
          <h2 class="footer-heading">Plateforme</h2>
          <RouterLink to="/browse-courses">Formations</RouterLink>
          <RouterLink to="/articles">Articles</RouterLink>
          <RouterLink to="/podcasts">Podcasts</RouterLink>
          <RouterLink to="/alumni">Alumni</RouterLink>
        </nav>

        <nav class="footer-col" aria-label="Aide">
          <h2 class="footer-heading">Aide</h2>
          <RouterLink to="/contact">Formulaire de contact</RouterLink>
          <RouterLink to="/certificates/verify">Vérifier un certificat</RouterLink>
        </nav>

        <div class="footer-col">
          <h2 class="footer-heading">Contact</h2>
          <span v-if="ORGANISATION.address" class="footer-line">
            <i class="bi bi-geo-alt" aria-hidden="true"></i>{{ ORGANISATION.address }}
          </span>
          <a v-if="ORGANISATION.phone" class="footer-line" :href="phoneHref(ORGANISATION.phone)">
            <i class="bi bi-telephone" aria-hidden="true"></i>{{ ORGANISATION.phone }}
          </a>
          <a v-if="ORGANISATION.email" class="footer-line footer-break" :href="`mailto:${ORGANISATION.email}`">
            <i class="bi bi-envelope" aria-hidden="true"></i>{{ ORGANISATION.email }}
          </a>
          <div v-if="ORGANISATION.socialLinks.length" class="footer-socials">
            <a
              v-for="link in ORGANISATION.socialLinks"
              :key="link.url"
              :href="link.url"
              target="_blank"
              rel="noopener"
              :aria-label="link.label"
              :title="link.label"
            >
              <i class="bi" :class="link.icon" aria-hidden="true"></i>
            </a>
          </div>
        </div>
      </div>

      <div class="footer-bottom">
        <span>&copy; {{ year }} {{ APP_NAME }}. Tous droits réservés.</span>
        <span class="footer-legal">
          <RouterLink to="/conditions-utilisation">Conditions d'utilisation</RouterLink>
          <RouterLink to="/confidentialite">Confidentialité</RouterLink>
        </span>
      </div>
    </div>
  </footer>
</template>

<style scoped lang="scss">
$cream: #fff8ee;
$gold: #f4c542;

.site-footer {
  margin-top: 3rem;
  padding: 72px 0 32px;
  background: #071a15;
  color: rgba($cream, 0.75);
  font-size: 15px;
}

.footer-wrap {
  max-width: 1200px;
  margin: 0 auto;
  padding: 0 24px;
}

.footer-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 40px 56px;
}

.footer-about {
  flex: 2 1 300px;
  min-width: 0;

  p {
    margin: 18px 0 0;
    max-width: 380px;
    line-height: 1.7;
  }
}

.footer-brand {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  color: $cream;
  text-decoration: none;
  font-family: 'Bricolage Grotesque Variable', 'Bricolage Grotesque', Inter, system-ui, sans-serif;
  font-size: 22px;
  font-weight: 800;
  letter-spacing: 0.06em;

  img {
    width: 72px;
    height: 48px;
    object-fit: contain;
  }

  &:hover {
    color: $gold;
  }
}

.footer-col {
  flex: 1 1 170px;
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 12px;

  a {
    color: rgba($cream, 0.75);
    text-decoration: none;
    transition: color 0.2s;

    &:hover {
      color: $gold;
    }
  }
}

.footer-heading {
  margin: 0 0 4px;
  font-family: inherit;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: $gold;
}

.footer-line {
  display: inline-flex;
  align-items: flex-start;
  gap: 10px;

  i {
    color: #5fb8a8;
  }
}

.footer-break {
  word-break: break-word;
}

.footer-socials {
  display: flex;
  gap: 6px;

  a {
    display: grid;
    place-items: center;
    width: 40px;
    height: 40px;
    border-radius: 50%;
    background: rgba($cream, 0.06);
    font-size: 17px;

    &:hover {
      background: rgba($gold, 0.14);
    }
  }
}

.footer-bottom {
  margin-top: 48px;
  padding-top: 24px;
  border-top: 1px solid rgba($cream, 0.1);
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 12px;
  font-size: 14px;
}

.footer-legal {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;

  a {
    color: rgba($cream, 0.75);
    text-decoration: none;

    &:hover {
      color: $gold;
    }
  }
}
</style>
