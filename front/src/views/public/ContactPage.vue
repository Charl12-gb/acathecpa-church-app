<script setup lang="ts">
import { ref, computed } from 'vue'
import { RouterLink } from 'vue-router'
import { sendContactMessage } from '../../services/api/contact'
import { getApiErrorMessage } from '../../services/api/errors'
import { ORGANISATION } from '../../config'
import PageHero from '../../components/layout/PageHero.vue'
import { vReveal } from '../../directives/reveal'

// Coordonnées centralisées dans config.ts : seules celles qui sont renseignées s'affichent.
const org = ORGANISATION
const phoneHref = (phone: string) => `tel:${phone.replace(/[^\d+]/g, '')}`
const mapUrl = computed(() =>
  org.address ? `https://www.google.com/maps?q=${encodeURIComponent(org.address)}&output=embed` : ''
)
const hasCoordinates = computed(() => !!(org.address || org.phone || org.email || org.openingHours))

const contactForm = ref({
  name: '',
  email: '',
  subject: '',
  message: '',
  website: '', // honeypot: hidden from people, filled by robots
})

const formSubmitted = ref(false)
const loading = ref(false)
const error = ref('')

// Vérification avant l'envoi : un message clair sous chaque champ à corriger.
type Field = 'name' | 'email' | 'subject' | 'message'
const FIELDS: Field[] = ['name', 'email', 'subject', 'message']
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const fieldErrors = ref<Partial<Record<Field, string>>>({})

const validate = () => {
  const form = contactForm.value
  const errors: Partial<Record<Field, string>> = {}
  if (!form.name.trim()) errors.name = 'Indiquez votre nom.'
  if (!form.email.trim()) errors.email = 'Indiquez votre adresse email.'
  else if (!EMAIL_PATTERN.test(form.email.trim()))
    errors.email = "Cette adresse email n'est pas valide (exemple : jean@exemple.com)."
  if (!form.subject.trim()) errors.subject = "Indiquez l'objet de votre message."
  if (!form.message.trim()) errors.message = 'Écrivez votre message.'
  fieldErrors.value = errors
  const firstInvalid = FIELDS.find(field => errors[field])
  if (firstInvalid) document.getElementById(firstInvalid)?.focus()
  return !firstInvalid
}

const clearFieldError = (field: Field) => {
  if (fieldErrors.value[field]) fieldErrors.value = { ...fieldErrors.value, [field]: undefined }
}

const submitForm = async () => {
  if (!validate()) return
  loading.value = true
  error.value = ''
  try {
    await sendContactMessage({ ...contactForm.value })
    contactForm.value = { name: '', email: '', subject: '', message: '', website: '' }
    formSubmitted.value = true
  } catch (err: any) {
    // 429 : le serveur précise d'attendre une heure.
    error.value = err?.response?.status === 429 && err.response.data?.detail
      ? err.response.data.detail
      : getApiErrorMessage(err, "Votre message n'a pas pu être envoyé. Réessayez dans un instant.", {
        subject: 'Sujet', message: 'Message',
      })
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="pub-page">
    <PageHero
      eyebrow="Contact"
      title="Contactez-nous"
      lead="Une question, un projet ou besoin d'informations ? Notre équipe est là pour vous accompagner."
    >
      <a v-if="org.email" :href="`mailto:${org.email}`" class="pub-btn pub-btn--ghost">
        <i class="bi bi-envelope" aria-hidden="true"></i>{{ org.email }}
      </a>
      <a v-if="org.phone" :href="phoneHref(org.phone)" class="pub-btn pub-btn--ghost">
        <i class="bi bi-telephone" aria-hidden="true"></i>{{ org.phone }}
      </a>
    </PageHero>

    <section class="pub-section">
      <div class="pub-wrap contact-grid">
        <!-- ═════ Formulaire ═════ -->
        <div v-reveal class="pub-card contact-card">
          <div class="pub-eyebrow"><span class="pub-eyebrow-dot"></span>Écrivez-nous</div>
          <h2 class="pub-h2 contact-title">Envoyez-nous un message</h2>
          <p class="contact-intro">
            Remplissez le formulaire ci-dessous et nous vous répondrons dans les plus brefs délais.
          </p>

          <!-- Message envoyé -->
          <div v-if="formSubmitted" class="contact-success" role="status">
            <span class="contact-success-icon" aria-hidden="true"><i class="bi bi-check-lg"></i></span>
            <h3 class="contact-success-title">Message envoyé !</h3>
            <p>Merci pour votre message. Nous vous répondrons très bientôt.</p>
            <button type="button" class="pub-btn pub-btn--outline" @click="formSubmitted = false">
              <i class="bi bi-pencil-square" aria-hidden="true"></i> Envoyer un autre message
            </button>
          </div>

          <!-- Erreur d'envoi -->
          <div v-if="error" class="pub-alert pub-alert--error contact-alert" role="alert">
            <i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i>
            <span>{{ error }}</span>
          </div>

          <form v-if="!formSubmitted" class="contact-form" novalidate @submit.prevent="submitForm">
            <!-- Honeypot: invisible to visitors and screen readers -->
            <div class="hp-field" aria-hidden="true">
              <label for="website">Site web</label>
              <input id="website" v-model="contactForm.website" type="text" name="website" tabindex="-1" autocomplete="off">
            </div>

            <div class="contact-row">
              <div class="pub-field">
                <label for="name" class="pub-label">Nom complet</label>
                <input
                  id="name"
                  v-model="contactForm.name"
                  type="text"
                  class="pub-input"
                  :class="{ 'is-invalid': fieldErrors.name }"
                  placeholder="Jean Dupont"
                  autocomplete="name"
                  maxlength="120"
                  required
                  :aria-invalid="fieldErrors.name ? 'true' : undefined"
                  :aria-describedby="fieldErrors.name ? 'name-error' : undefined"
                  @input="clearFieldError('name')"
                />
                <p v-if="fieldErrors.name" id="name-error" class="pub-field-error">
                  <i class="bi bi-exclamation-circle" aria-hidden="true"></i> {{ fieldErrors.name }}
                </p>
              </div>
              <div class="pub-field">
                <label for="email" class="pub-label">Adresse email</label>
                <input
                  id="email"
                  v-model="contactForm.email"
                  type="email"
                  class="pub-input"
                  :class="{ 'is-invalid': fieldErrors.email }"
                  placeholder="jean@exemple.com"
                  autocomplete="email"
                  required
                  :aria-invalid="fieldErrors.email ? 'true' : undefined"
                  :aria-describedby="fieldErrors.email ? 'email-error' : undefined"
                  @input="clearFieldError('email')"
                />
                <p v-if="fieldErrors.email" id="email-error" class="pub-field-error">
                  <i class="bi bi-exclamation-circle" aria-hidden="true"></i> {{ fieldErrors.email }}
                </p>
              </div>
            </div>

            <div class="pub-field">
              <label for="subject" class="pub-label">Sujet</label>
              <input
                id="subject"
                v-model="contactForm.subject"
                type="text"
                class="pub-input"
                :class="{ 'is-invalid': fieldErrors.subject }"
                placeholder="Objet de votre message"
                maxlength="200"
                required
                :aria-invalid="fieldErrors.subject ? 'true' : undefined"
                :aria-describedby="fieldErrors.subject ? 'subject-error' : undefined"
                @input="clearFieldError('subject')"
              />
              <p v-if="fieldErrors.subject" id="subject-error" class="pub-field-error">
                <i class="bi bi-exclamation-circle" aria-hidden="true"></i> {{ fieldErrors.subject }}
              </p>
            </div>

            <div class="pub-field">
              <label for="message" class="pub-label">Message</label>
              <textarea
                id="message"
                v-model="contactForm.message"
                rows="6"
                class="pub-input"
                :class="{ 'is-invalid': fieldErrors.message }"
                placeholder="Écrivez votre message ici…"
                maxlength="5000"
                required
                :aria-invalid="fieldErrors.message ? 'true' : undefined"
                :aria-describedby="fieldErrors.message ? 'message-error' : undefined"
                @input="clearFieldError('message')"
              ></textarea>
              <p v-if="fieldErrors.message" id="message-error" class="pub-field-error">
                <i class="bi bi-exclamation-circle" aria-hidden="true"></i> {{ fieldErrors.message }}
              </p>
            </div>

            <div class="contact-submit">
              <button type="submit" class="pub-btn pub-btn--gold" :disabled="loading">
                <span v-if="loading" class="spinner-border spinner-border-sm" aria-hidden="true"></span>
                <i v-else class="bi bi-send-fill" aria-hidden="true"></i>
                {{ loading ? 'Envoi en cours…' : 'Envoyer le message' }}
              </button>
              <p class="contact-privacy">
                Vos informations servent uniquement à vous répondre.
                <RouterLink to="/confidentialite">En savoir plus</RouterLink>
              </p>
            </div>
          </form>
        </div>

        <!-- ═════ Colonne latérale ═════ -->
        <aside class="contact-aside">
          <!-- Coordonnées et réseaux (config.ts : ORGANISATION) -->
          <div v-if="hasCoordinates || org.socialLinks.length" v-reveal class="contact-info">
            <div class="contact-info-glow" aria-hidden="true"></div>
            <h2 class="contact-aside-title">Nos coordonnées</h2>
            <ul v-if="hasCoordinates" class="contact-info-list">
              <li v-if="org.address">
                <span class="contact-info-icon" aria-hidden="true"><i class="bi bi-geo-alt-fill"></i></span>
                <span>
                  <span class="contact-info-label">Adresse</span>
                  <span class="contact-info-value">{{ org.address }}</span>
                </span>
              </li>
              <li v-if="org.phone">
                <span class="contact-info-icon" aria-hidden="true"><i class="bi bi-telephone-fill"></i></span>
                <span>
                  <span class="contact-info-label">Téléphone</span>
                  <a :href="phoneHref(org.phone)" class="contact-info-value">{{ org.phone }}</a>
                </span>
              </li>
              <li v-if="org.email">
                <span class="contact-info-icon" aria-hidden="true"><i class="bi bi-envelope-fill"></i></span>
                <span>
                  <span class="contact-info-label">Email</span>
                  <a :href="`mailto:${org.email}`" class="contact-info-value">{{ org.email }}</a>
                </span>
              </li>
              <li v-if="org.openingHours">
                <span class="contact-info-icon" aria-hidden="true"><i class="bi bi-clock-fill"></i></span>
                <span>
                  <span class="contact-info-label">Horaires</span>
                  <span class="contact-info-value">{{ org.openingHours }}</span>
                </span>
              </li>
            </ul>

            <!-- Réseaux sociaux : affichés seulement s'ils sont renseignés -->
            <div v-if="org.socialLinks.length" class="contact-socials">
              <p class="contact-info-label">Suivez-nous</p>
              <div class="contact-social-list">
                <a
                  v-for="link in org.socialLinks"
                  :key="link.url"
                  :href="link.url"
                  target="_blank"
                  rel="noopener"
                  class="contact-social"
                  :aria-label="link.label"
                  :title="link.label"
                >
                  <i class="bi" :class="link.icon" aria-hidden="true"></i>
                </a>
              </div>
            </div>
          </div>

          <!-- Liens utiles (pages existantes de la plateforme) -->
          <div v-reveal class="contact-help">
            <span class="contact-help-icon" aria-hidden="true"><i class="bi bi-question-lg"></i></span>
            <h2 class="contact-aside-title">Besoin d'aide ?</h2>
            <p class="contact-help-intro">Quelques réponses rapides avant de nous écrire :</p>
            <ul class="contact-help-links">
              <li v-if="org.faqUrl">
                <a :href="org.faqUrl" target="_blank" rel="noopener">
                  <i class="bi bi-patch-question" aria-hidden="true"></i> Questions fréquentes
                  <i class="bi bi-arrow-right contact-help-arrow" aria-hidden="true"></i>
                </a>
              </li>
              <li>
                <RouterLink to="/browse-courses">
                  <i class="bi bi-mortarboard" aria-hidden="true"></i> Découvrir les formations
                  <i class="bi bi-arrow-right contact-help-arrow" aria-hidden="true"></i>
                </RouterLink>
              </li>
              <li>
                <RouterLink to="/forgot-password">
                  <i class="bi bi-key" aria-hidden="true"></i> Mot de passe oublié
                  <i class="bi bi-arrow-right contact-help-arrow" aria-hidden="true"></i>
                </RouterLink>
              </li>
              <li>
                <RouterLink to="/certificates/verify">
                  <i class="bi bi-patch-check" aria-hidden="true"></i> Vérifier un certificat
                  <i class="bi bi-arrow-right contact-help-arrow" aria-hidden="true"></i>
                </RouterLink>
              </li>
              <li>
                <RouterLink to="/confidentialite">
                  <i class="bi bi-shield-lock" aria-hidden="true"></i> Vos données personnelles
                  <i class="bi bi-arrow-right contact-help-arrow" aria-hidden="true"></i>
                </RouterLink>
              </li>
            </ul>
          </div>
        </aside>
      </div>

      <!-- Carte : seulement si une adresse est renseignée -->
      <div v-if="mapUrl" v-reveal class="pub-wrap">
        <div class="contact-map">
          <div class="contact-map-head">
            <i class="bi bi-pin-map-fill" aria-hidden="true"></i>
            <h2 class="contact-aside-title">Notre localisation</h2>
          </div>
          <iframe
            :src="mapUrl"
            title="Localisation d'ACATHECPA sur Google Maps"
            loading="lazy"
            referrerpolicy="no-referrer-when-downgrade"
            allowfullscreen
          ></iframe>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped lang="scss">
@use '../../styles/brand' as *;

.hp-field { position: absolute; left: -10000px; width: 1px; height: 1px; overflow: hidden; }

.contact-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 380px;
  align-items: start;
  gap: 32px;
}

/* ═════ Formulaire ═════ */
.contact-card {
  padding: 44px;
  box-shadow: 0 30px 60px -44px rgba($night, 0.4);
}
.contact-title {
  font-size: clamp(26px, 3vw, 36px);
}
.contact-intro {
  margin: 12px 0 32px;
  font-size: 16px;
  line-height: 1.6;
  color: $muted;
}
.contact-alert {
  margin-bottom: 24px;
}
.contact-form {
  display: flex;
  flex-direction: column;
  gap: 22px;
}
.contact-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 22px;
}
.pub-field-error {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin: 0;
  font-weight: 500;
  i {
    margin-top: 2px;
  }
}
.contact-submit {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px 24px;
  margin-top: 6px;
  .pub-btn {
    min-height: 54px;
    padding: 12px 30px;
  }
}
.contact-privacy {
  flex: 1 1 220px;
  margin: 0;
  font-size: 14px;
  line-height: 1.5;
  color: $muted;
  a {
    color: $teal;
    text-decoration: underline;
    text-underline-offset: 3px;
    white-space: nowrap;
    &:hover {
      color: $brick;
    }
  }
}

/* Message envoyé */
.contact-success {
  padding: 36px 24px;
  border-radius: 20px;
  background: $teal-soft;
  text-align: center;
  p {
    margin: 8px 0 24px;
    color: $teal-ink;
  }
}
.contact-success-icon {
  display: inline-grid;
  place-items: center;
  width: 64px;
  height: 64px;
  border-radius: 50%;
  background: $teal;
  color: #fff;
  font-size: 30px;
}
.contact-success-title {
  margin: 18px 0 0;
  font-family: $display;
  font-size: 24px;
  font-weight: 700;
  color: $ink;
}

/* ═════ Colonne latérale ═════ */
.contact-aside {
  display: flex;
  flex-direction: column;
  gap: 24px;
}
.contact-aside-title {
  margin: 0;
  font-family: $display;
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.01em;
  color: inherit;
}
.contact-info {
  position: relative;
  overflow: hidden;
  padding: 32px;
  border-radius: 28px;
  background: $night;
  color: $cream;
  box-shadow: 0 40px 80px -40px rgba($night, 0.6);
  > * {
    position: relative;
  }
}
.contact-info-glow {
  position: absolute;
  top: -160px;
  right: -140px;
  width: 360px;
  height: 360px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba($gold, 0.18), rgba($gold, 0) 65%);
  pointer-events: none;
}
.contact-info-list {
  display: flex;
  flex-direction: column;
  gap: 20px;
  margin: 24px 0 0;
  padding: 0;
  list-style: none;
  li {
    display: flex;
    align-items: flex-start;
    gap: 14px;
    min-width: 0;
    > span:last-child {
      min-width: 0;
    }
  }
}
.contact-info-icon {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 44px;
  height: 44px;
  border-radius: 14px;
  background: rgba($gold, 0.14);
  color: $gold;
  font-size: 18px;
}
.contact-info-label {
  display: block;
  margin: 0;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: $teal-light;
}
.contact-info-value {
  display: block;
  margin-top: 4px;
  font-size: 16px;
  line-height: 1.5;
  color: $cream;
  overflow-wrap: anywhere;
}
a.contact-info-value {
  text-decoration: underline;
  text-decoration-color: rgba($cream, 0.3);
  text-underline-offset: 4px;
  &:hover {
    color: $gold;
    text-decoration-color: $gold;
  }
  &:focus-visible {
    outline: 3px solid $gold;
    outline-offset: 3px;
    border-radius: 4px;
  }
}
.contact-socials {
  margin-top: 28px;
  padding-top: 24px;
  border-top: 1px solid rgba($cream, 0.12);
}
.contact-social-list {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 12px;
}
.contact-social {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border: 1px solid rgba($cream, 0.2);
  border-radius: 50%;
  color: $cream;
  font-size: 18px;
  transition: background 0.2s, color 0.2s, border-color 0.2s, transform 0.2s;
  &:hover {
    background: $gold;
    border-color: $gold;
    color: $ink;
    transform: translateY(-2px);
  }
  &:focus-visible {
    outline: 3px solid $gold;
    outline-offset: 3px;
  }
}

.contact-help {
  padding: 32px;
  border: 1px solid $line;
  border-radius: 28px;
  background: $sand;
  color: $ink;
}
.contact-help-icon {
  display: grid;
  place-items: center;
  width: 48px;
  height: 48px;
  margin-bottom: 18px;
  border-radius: 16px;
  background: $gold;
  color: $ink;
  font-size: 24px;
}
.contact-help-intro {
  margin: 8px 0 16px;
  font-size: 15px;
  line-height: 1.55;
  color: $muted;
}
.contact-help-links {
  margin: 0;
  padding: 0;
  list-style: none;
  li + li {
    border-top: 1px solid $line;
  }
  a {
    display: flex;
    align-items: center;
    gap: 12px;
    min-height: 48px;
    padding: 10px 0;
    font-size: 15px;
    font-weight: 600;
    color: $ink;
    text-decoration: none;
    > i:first-child {
      font-size: 18px;
      color: $teal;
    }
    &:hover {
      color: $teal-ink;
    }
    &:hover .contact-help-arrow {
      transform: translateX(4px);
      color: $brick;
    }
    &:focus-visible {
      outline: 3px solid $teal;
      outline-offset: 2px;
      border-radius: 8px;
    }
  }
}
.contact-help-arrow {
  margin-left: auto;
  font-size: 15px;
  color: $muted;
  transition: transform 0.25s ease, color 0.25s ease;
}

/* ═════ Carte ═════ */
.contact-map {
  overflow: hidden;
  margin-top: 32px;
  border: 1px solid $line;
  border-radius: 28px;
  background: #fff;
  iframe {
    display: block;
    width: 100%;
    height: 360px;
    border: 0;
  }
}
.contact-map-head {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 20px 28px;
  border-bottom: 1px solid $line;
  > i {
    font-size: 20px;
    color: $brick;
  }
}

/* ═════ Écrans moyens et petits ═════ */
@media (max-width: 991.98px) {
  .contact-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (max-width: 640px) {
  .contact-row {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (max-width: 575.98px) {
  .contact-card {
    padding: 28px 22px;
  }
  .contact-info,
  .contact-help {
    padding: 28px 22px;
    border-radius: 24px;
  }
  .contact-submit .pub-btn {
    width: 100%;
  }
  .contact-map iframe {
    height: 240px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .contact-social,
  .contact-help-arrow {
    transition: none !important;
    transform: none !important;
  }
}
</style>
