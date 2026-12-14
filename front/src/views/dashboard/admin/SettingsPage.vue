<template>
  <div class="settings-page">
    <div class="page-header mb-4">
      <h1 class="page-title mb-1">Paramètres</h1>
      <p class="page-subtitle mb-0">Réglages généraux de la plateforme.</p>
    </div>

    <section class="card app-card" aria-labelledby="settings-certificates-title">
      <div class="card-body">
        <div class="section-head">
          <span class="section-icon"><i class="bi bi-award-fill" aria-hidden="true"></i></span>
          <div>
            <h2 id="settings-certificates-title" class="section-title">Certificats</h2>
            <p class="section-text mb-0">
              Le signataire est imprimé sous la signature de chaque certificat. Une modification
              s'applique aussi aux certificats déjà délivrés.
            </p>
          </div>
        </div>

        <div v-if="isLoading" class="text-center py-5 text-muted">
          <div class="spinner-border spinner-border-sm me-2" role="status"></div> Chargement…
        </div>

        <div v-else-if="loadError" class="alert alert-danger mb-0" role="alert">
          {{ loadError }}
          <button type="button" class="btn btn-link btn-sm p-0 ms-2 align-baseline" @click="load">Réessayer</button>
        </div>

        <form v-else novalidate @submit.prevent="save">
          <div v-if="error" class="alert alert-danger error-summary" role="alert">{{ error }}</div>

          <div class="row g-4">
            <div class="col-lg-7">
              <div class="mb-3">
                <label class="form-label" for="signatory-name">Nom du signataire</label>
                <input
                  id="signatory-name"
                  v-model="form.signatory_name"
                  type="text"
                  class="form-control"
                  maxlength="120"
                  placeholder="Ex : Pr Jean Dossou"
                  autocomplete="off"
                  :class="{ 'is-invalid': fieldErrors.signatory_name }"
                  :aria-describedby="fieldErrors.signatory_name ? 'signatory-name-error' : 'signatory-name-help'"
                  @input="clearFieldError('signatory_name')"
                />
                <div v-if="fieldErrors.signatory_name" id="signatory-name-error" class="invalid-feedback">
                  {{ fieldErrors.signatory_name }}
                </div>
                <div v-else id="signatory-name-help" class="form-text">
                  Facultatif : sans nom, seule la fonction est imprimée.
                </div>
              </div>
              <div class="mb-0">
                <label class="form-label" for="signatory-title">
                  Fonction <span class="text-danger" aria-hidden="true">*</span>
                </label>
                <input
                  id="signatory-title"
                  v-model="form.signatory_title"
                  type="text"
                  class="form-control"
                  maxlength="120"
                  placeholder="Ex : Directeur académique"
                  autocomplete="off"
                  required
                  :class="{ 'is-invalid': fieldErrors.signatory_title }"
                  :aria-invalid="!!fieldErrors.signatory_title"
                  :aria-describedby="fieldErrors.signatory_title ? 'signatory-title-error' : undefined"
                  @input="clearFieldError('signatory_title')"
                />
                <div v-if="fieldErrors.signatory_title" id="signatory-title-error" class="invalid-feedback">
                  {{ fieldErrors.signatory_title }}
                </div>
              </div>
            </div>

            <div class="col-lg-5">
              <p class="preview-label">Aperçu sur le certificat</p>
              <div class="signature-preview" aria-live="polite">
                <span class="signature-line" aria-hidden="true"></span>
                <strong v-if="form.signatory_name.trim()" class="signature-name">{{ form.signatory_name.trim() }}</strong>
                <span class="signature-title">{{ previewTitle }}</span>
              </div>
            </div>
          </div>

          <div class="form-footer">
            <p v-if="lastUpdate" class="last-update mb-0">
              <i class="bi bi-clock-history me-1" aria-hidden="true"></i>{{ lastUpdate }}
            </p>
            <div class="d-flex gap-2 ms-auto">
              <button type="button" class="btn btn-cancel" :disabled="!isDirty || saving" @click="resetForm">
                Annuler les modifications
              </button>
              <button type="submit" class="btn btn-primary-custom" :disabled="!isDirty || saving">
                <span v-if="saving" class="spinner-border spinner-border-sm me-2" role="status"></span>
                Enregistrer
              </button>
            </div>
          </div>
        </form>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { APP_NAME } from '../../../config'
import {
  getCertificateSettings,
  updateCertificateSettings,
  type CertificateSettings,
} from '../../../services/api/certificates'
import { getApiErrorMessage, getApiFieldErrors } from '../../../services/api/errors'
import { notifySuccess } from '../../../services/ui/feedback'

const isLoading = ref(true)
const loadError = ref('')
const saving = ref(false)
const error = ref('')
const fieldErrors = ref<Record<string, string>>({})

const saved = ref<CertificateSettings | null>(null)
const form = ref({ signatory_name: '', signatory_title: '' })

const clearFieldError = (field: string) => {
  if (fieldErrors.value[field]) delete fieldErrors.value[field]
}

const applySaved = (data: CertificateSettings) => {
  saved.value = data
  form.value = { signatory_name: data.signatory_name || '', signatory_title: data.signatory_title || '' }
}

const resetForm = () => {
  if (saved.value) applySaved(saved.value)
  fieldErrors.value = {}
  error.value = ''
}

const load = async () => {
  isLoading.value = true
  loadError.value = ''
  try {
    applySaved(await getCertificateSettings())
  } catch (err) {
    loadError.value = getApiErrorMessage(err, 'Les paramètres des certificats n’ont pas pu être chargés.')
  } finally {
    isLoading.value = false
  }
}
onMounted(load)

const isDirty = computed(
  () =>
    !!saved.value &&
    (form.value.signatory_name.trim() !== (saved.value.signatory_name || '') ||
      form.value.signatory_title.trim() !== (saved.value.signatory_title || '')),
)

// Même ligne que le PDF : « Fonction, ACATHECPA ».
const previewTitle = computed(() => `${form.value.signatory_title.trim() || 'Fonction'}, ${APP_NAME}`)

const lastUpdate = computed(() => {
  const data = saved.value
  if (!data?.updated_at || !data.updated_by_name) return ''
  const date = new Date(data.updated_at)
  if (Number.isNaN(date.getTime())) return ''
  const when = date.toLocaleString('fr-FR', { dateStyle: 'long', timeStyle: 'short' })
  return `Modifié le ${when} par ${data.updated_by_name}`
})

const save = async () => {
  error.value = ''
  const payload = {
    signatory_name: form.value.signatory_name.trim(),
    signatory_title: form.value.signatory_title.trim(),
  }
  if (!payload.signatory_title) {
    fieldErrors.value = { signatory_title: 'Indiquez la fonction du signataire.' }
    document.getElementById('signatory-title')?.focus()
    return
  }
  saving.value = true
  try {
    applySaved(await updateCertificateSettings(payload))
    fieldErrors.value = {}
    notifySuccess('Signataire des certificats enregistré.')
  } catch (err) {
    fieldErrors.value = getApiFieldErrors(err)
    error.value = getApiErrorMessage(err, 'Les paramètres n’ont pas pu être enregistrés.', {
      signatory_name: 'Nom du signataire',
      signatory_title: 'Fonction',
    })
  } finally {
    saving.value = false
  }
}
</script>

<style scoped lang="scss">
.settings-page { max-width: 960px; margin: 0 auto; }
.page-title { font-size: 1.6rem; font-weight: 700; color: #1a2332; }
.page-subtitle { color: #6b7280; font-size: 0.9rem; }
.app-card { border: 1px solid #e7edf5; border-radius: 12px; box-shadow: none; }
.card-body { padding: 1.5rem; }

.section-head {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  margin-bottom: 1.5rem;
  padding-bottom: 1.25rem;
  border-bottom: 1px solid #eef2f7;
}
.section-icon {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 44px;
  height: 44px;
  border-radius: 12px;
  background: #fff6e0;
  color: #b8860b;
  font-size: 1.25rem;
}
.section-title { margin: 0 0 4px; font-size: 1.1rem; font-weight: 700; color: #1a2332; }
.section-text { color: #6b7280; font-size: 0.9rem; }

/* Aperçu : reprend le pied du certificat PDF (trait, nom, fonction). */
.preview-label {
  margin-bottom: 8px;
  font-size: 0.8rem;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: #6b7280;
}
.signature-preview {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  min-height: 132px;
  padding: 28px 20px 22px;
  border: 1px dashed #d4a843;
  border-radius: 12px;
  background: #fffdf7;
  text-align: center;
}
.signature-line {
  width: min(220px, 100%);
  margin-bottom: 10px;
  border-top: 1px solid #9ca3af;
}
.signature-name { color: #1a2332; font-size: 0.95rem; overflow-wrap: anywhere; }
.signature-title { color: #6b7280; font-size: 0.85rem; overflow-wrap: anywhere; }

.form-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 1.75rem;
  padding-top: 1.25rem;
  border-top: 1px solid #eef2f7;
}
.last-update { color: #6b7280; font-size: 0.85rem; }
/* Le thème global colore tous les .btn et Bootstrap vide le fond des boutons
   désactivés : couleurs explicites ici. */
.btn-primary-custom,
.btn-cancel {
  border-radius: 8px;
  padding: 0.5rem 1.4rem;
  font-weight: 500;
  font-size: 0.875rem;
  &:disabled {
    opacity: 0.5;
    transform: none;
    box-shadow: none;
  }
}
.btn-primary-custom {
  background: #2453a7;
  color: #fff;
  border: 1px solid #2453a7;
  &:hover:not(:disabled) { background: #1a3f8a; border-color: #1a3f8a; color: #fff; }
  &:disabled { background: #2453a7; border-color: #2453a7; color: #fff; }
}
.btn-cancel {
  background: #fff;
  color: #374151;
  border: 1px solid #d1d5db;
  &:hover:not(:disabled) { background: #f3f4f6; color: #111827; }
  &:disabled { background: #fff; border-color: #d1d5db; color: #374151; }
}
.error-summary { white-space: pre-line; }

@media (max-width: 575.98px) {
  .card-body { padding: 1.1rem; }
  .form-footer .d-flex { width: 100%; }
  .form-footer .btn { flex: 1 1 auto; }
}
</style>
