<script setup lang="ts">
// Fenêtre « Nouvelle catégorie », ouverte par le bouton + de l'éditeur de cours
// (administrateurs seulement : le serveur refuse les autres).
import { nextTick, ref, watch } from 'vue'
import { createCategory } from '../services/api/category'
import { getApiErrorMessage, getApiFieldErrors } from '../services/api/errors'
import type { Category } from '../types/api'

const props = defineProps<{
  open: boolean
  /** Noms déjà connus : « théologie » quand « Théologie » existe choisit l'existante. */
  existing: string[]
}>()

const emit = defineEmits<{
  (e: 'close'): void
  /** Catégorie créée, ou existante si le nom était déjà pris (sans tenir compte des majuscules). */
  (e: 'created', category: Pick<Category, 'name'>, alreadyExisted: boolean): void
}>()

const name = ref('')
const description = ref('')
const saving = ref(false)
const fieldErrors = ref<Record<string, string>>({})
const formError = ref('')
const nameInput = ref<HTMLInputElement | null>(null)

watch(() => props.open, async (open) => {
  if (!open) return
  name.value = ''
  description.value = ''
  fieldErrors.value = {}
  formError.value = ''
  await nextTick()
  nameInput.value?.focus()
})

const close = () => {
  if (!saving.value) emit('close')
}

const save = async () => {
  formError.value = ''
  fieldErrors.value = {}
  const trimmed = name.value.split(/\s+/).filter(Boolean).join(' ')
  if (!trimmed) {
    fieldErrors.value = { name: 'Indiquez le nom de la catégorie.' }
    nameInput.value?.focus()
    return
  }
  const same = props.existing.find((c) => c.toLocaleLowerCase('fr') === trimmed.toLocaleLowerCase('fr'))
  if (same) {
    emit('created', { name: same }, true)
    return
  }
  saving.value = true
  try {
    const created = await createCategory({ name: trimmed, description: description.value.trim() || null })
    emit('created', created, false)
  } catch (err) {
    fieldErrors.value = getApiFieldErrors(err)
    if (!Object.keys(fieldErrors.value).length) {
      formError.value = getApiErrorMessage(err, 'La catégorie n’a pas pu être créée. Réessayez dans un instant.')
    }
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="ncat-backdrop" @click.self="close">
      <div class="ncat-card" role="dialog" aria-modal="true" aria-labelledby="ncat-title" @keydown.esc.stop="close">
        <div class="ncat-head">
          <h2 id="ncat-title">Nouvelle catégorie</h2>
          <button type="button" class="ncat-close" aria-label="Fermer" :disabled="saving" @click="close">
            <i class="bi bi-x-lg" aria-hidden="true"></i>
          </button>
        </div>
        <form class="ncat-body" novalidate @submit.prevent="save">
          <div v-if="formError" class="ncat-alert" role="alert">{{ formError }}</div>
          <div class="ncat-field">
            <label for="ncat-name">Nom <span class="ncat-req">*</span></label>
            <input id="ncat-name" ref="nameInput" v-model="name" type="text" maxlength="128"
              placeholder="Ex : Théologie & Doctrine" :class="{ invalid: fieldErrors.name }"
              :aria-invalid="!!fieldErrors.name" aria-describedby="ncat-name-error"
              @input="fieldErrors.name = ''">
            <span v-if="fieldErrors.name" id="ncat-name-error" class="ncat-error">{{ fieldErrors.name }}</span>
          </div>
          <div class="ncat-field">
            <label for="ncat-description">Description</label>
            <textarea id="ncat-description" v-model="description" rows="2" placeholder="Optionnelle"
              :class="{ invalid: fieldErrors.description }"></textarea>
            <span v-if="fieldErrors.description" class="ncat-error">{{ fieldErrors.description }}</span>
          </div>
          <p class="ncat-hint">
            <i class="bi bi-info-circle" aria-hidden="true"></i>
            La catégorie sera aussitôt proposée pour tous les cours. Vous pourrez la renommer ou la retirer
            depuis la page « Catégories de cours ».
          </p>
          <div class="ncat-foot">
            <button type="button" class="ncat-btn-light" :disabled="saving" @click="close">Annuler</button>
            <button type="submit" class="ncat-btn-main" :disabled="saving">
              <span v-if="saving" class="ncat-spinner" aria-hidden="true"></span>
              {{ saving ? 'Création…' : 'Créer la catégorie' }}
            </button>
          </div>
        </form>
      </div>
    </div>
  </Teleport>
</template>

<style scoped lang="scss">
$primary: #2453a7;
$dark: #1a2332;
$gray: #6b7280;
$border: #dfe8f6;
$red: #dc2626;

.ncat-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1065;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  background: rgba(15, 23, 42, 0.5);
}
.ncat-card {
  width: 100%;
  max-width: 480px;
  max-height: calc(100dvh - 32px);
  overflow-y: auto;
  background: #fff;
  border-radius: 14px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.2);
}
.ncat-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  border-bottom: 1px solid #eef2f7;
  h2 { margin: 0; font-size: 1.05rem; font-weight: 700; color: $dark; }
}
.ncat-close {
  border: 0;
  background: transparent;
  color: $gray;
  font-size: 1rem;
  padding: 4px 6px;
  border-radius: 8px;
  &:hover:not(:disabled) { background: #f4f7fb; color: $dark; }
}
.ncat-body { padding: 20px; }
.ncat-alert {
  margin-bottom: 14px;
  padding: 10px 12px;
  border-radius: 10px;
  background: #fef2f2;
  color: #991b1b;
  font-size: 0.85rem;
}
.ncat-field {
  margin-bottom: 16px;
  label { display: block; margin-bottom: 6px; font-size: 0.82rem; font-weight: 600; color: $dark; }
  input, textarea {
    width: 100%;
    padding: 10px 14px;
    border: 1px solid $border;
    border-radius: 10px;
    font-size: 0.88rem;
    color: $dark;
    &:focus { outline: none; border-color: $primary; box-shadow: 0 0 0 3px rgba($primary, 0.1); }
    &.invalid { border-color: $red; }
  }
  textarea { resize: vertical; }
}
.ncat-req { color: $red; }
.ncat-error { display: block; margin-top: 4px; font-size: 0.78rem; color: $red; }
.ncat-hint {
  display: flex;
  gap: 6px;
  margin: 0 0 18px;
  font-size: 0.78rem;
  color: $gray;
  line-height: 1.4;
  i { flex-shrink: 0; margin-top: 1px; }
}
.ncat-foot { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 8px; }
.ncat-btn-light, .ncat-btn-main {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 9px 16px;
  border-radius: 10px;
  font-size: 0.88rem;
  font-weight: 600;
  &:disabled { opacity: 0.6; cursor: not-allowed; }
}
.ncat-btn-light { border: 1px solid $border; background: #fff; color: $dark; }
.ncat-btn-main { border: 0; background: $primary; color: #fff; }
.ncat-spinner {
  width: 14px;
  height: 14px;
  border: 2px solid rgba(255, 255, 255, 0.4);
  border-top-color: #fff;
  border-radius: 50%;
  animation: ncat-spin 0.8s linear infinite;
}
@keyframes ncat-spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .ncat-spinner { animation-duration: 2s; } }
</style>
