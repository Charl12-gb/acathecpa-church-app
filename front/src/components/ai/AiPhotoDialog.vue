<script setup lang="ts">
// « Chercher une photo libre » (Pexels) : recherche préremplie, grille de photos
// avec le nom du photographe, choix → « Utiliser cette photo (1 crédit) ».
// La photo est importée dans les médias de la plateforme ; seule l'image du
// formulaire change (enregistrée au clic habituel).
import { ref, watch } from 'vue'
import AiDialog from './AiDialog.vue'
import AiErrorAlert from './AiErrorAlert.vue'
import AiInsufficientNotice from './AiInsufficientNotice.vue'
import { useAiRequest } from './useAiRequest'
import { useAiStore } from '../../stores/aiAssistant'
import { plural } from '../../services/ui/plural'
import { resolveMediaUrl } from '../../services/api/upload'
import { importAiPhoto, searchAiPhotos, type AiPhoto } from '../../services/api/ai'

const props = withDefaults(defineProps<{ open: boolean; query?: string }>(), { query: '' })
const emit = defineEmits<{
  (e: 'close'): void
  (e: 'apply', value: { url: string; credit: string }): void
}>()

const ai = useAiStore()
const { error, handleError, clearError } = useAiRequest()

const q = ref('')
const searched = ref('')
const photos = ref<AiPhoto[]>([])
const page = ref(1)
const hasMore = ref(false)
const searching = ref(false)
const importing = ref(false)
const selected = ref<AiPhoto | null>(null)

const search = async (more = false) => {
  const text = q.value.trim()
  if (!text || searching.value) return
  clearError()
  searching.value = true
  try {
    const next = more ? page.value + 1 : 1
    const result = await searchAiPhotos(text, next)
    photos.value = more ? [...photos.value, ...result.photos] : result.photos
    page.value = result.page || next
    hasMore.value = !!result.has_more
    searched.value = text
    if (!more) selected.value = null
  } catch (err) {
    handleError(err, 'La recherche de photos n’a pas abouti. Réessayez dans un instant.')
  } finally {
    searching.value = false
  }
}

watch(() => props.open, (open) => {
  if (!open) return
  clearError()
  if (!q.value.trim()) q.value = props.query.trim().slice(0, 100)
  if (q.value.trim() && searched.value !== q.value.trim()) void search()
}, { immediate: true })

const use = async () => {
  if (!selected.value || importing.value) return
  clearError()
  importing.value = true
  try {
    const result = await importAiPhoto(selected.value.id)
    ai.setBalance(result.balance)
    emit('apply', { url: result.url, credit: result.credit })
    emit('close')
  } catch (err) {
    handleError(err, 'La photo n’a pas pu être importée. Réessayez.')
  } finally {
    importing.value = false
  }
}

const close = () => {
  if (!importing.value) emit('close')
}
</script>

<template>
  <AiDialog
    :open="open"
    title="Chercher une photo libre"
    :busy="importing"
    busy-text="Quelques secondes suffisent en général."
    busy-action="photo_import"
    size="xl"
    notices="photo"
    @close="close"
  >
    <AiErrorAlert :error="error" />
    <AiInsufficientNotice v-if="!error" action="cover_photo" />

    <form class="ai-photo-search" role="search" @submit.prevent="search()">
      <label for="ai-photo-q" class="visually-hidden">Rechercher des photos</label>
      <input id="ai-photo-q" v-model="q" type="search" maxlength="100" placeholder="Ex : Bible ouverte, prière, désert"
        :disabled="importing" />
      <button type="submit" class="ai-btn-main" :disabled="searching || importing || !q.trim()">
        <span v-if="searching" class="ai-spinner ai-spinner--sm" aria-hidden="true"></span>
        <i v-else class="bi bi-search" aria-hidden="true"></i> Chercher
      </button>
    </form>
    <p class="ai-photo-source">
      <a href="https://www.pexels.com" target="_blank" rel="noopener noreferrer">Photos fournies par Pexels</a>
      · La recherche est gratuite ; seule la photo choisie coûte {{ plural(ai.cost('cover_photo'), 'crédit') }}.
    </p>

    <p v-if="searched && !photos.length && !searching" class="ai-alert ai-alert--info">
      <i class="bi bi-info-circle" aria-hidden="true"></i>
      <span>Aucune photo pour « {{ searched }} ». Essayez d’autres mots, par exemple en anglais.</span>
    </p>

    <ul v-if="photos.length" class="ai-photo-grid">
      <li v-for="photo in photos" :key="photo.id">
        <button
          type="button"
          class="ai-photo"
          :class="{ selected: selected?.id === photo.id }"
          :aria-pressed="selected?.id === photo.id"
          :disabled="importing"
          @click="selected = photo"
        >
          <img :src="resolveMediaUrl(photo.thumb)" :alt="photo.alt || 'Photo'" loading="lazy" />
          <span v-if="selected?.id === photo.id" class="ai-photo-check" aria-hidden="true"><i class="bi bi-check-lg"></i></span>
        </button>
        <span class="ai-photo-credit">
          Photo :
          <a v-if="photo.photographer_url" :href="photo.photographer_url" target="_blank" rel="noopener noreferrer">{{ photo.photographer }}</a>
          <template v-else>{{ photo.photographer }}</template>
        </span>
      </li>
    </ul>
    <div v-if="hasMore" class="ai-photo-more">
      <button type="button" class="ai-btn-light" :disabled="searching || importing" @click="search(true)">
        Voir plus de photos
      </button>
    </div>

    <template #footer>
      <button type="button" class="ai-btn-light" :disabled="importing" @click="close">Annuler</button>
      <button type="button" class="ai-btn-main" :disabled="!selected || importing || !ai.canAfford('cover_photo')" @click="use">
        <i class="bi bi-check2" aria-hidden="true"></i> Utiliser cette photo
        <span class="ai-btn-cost">{{ plural(ai.cost('cover_photo'), 'crédit') }}</span>
      </button>
    </template>
  </AiDialog>
</template>

<style scoped>
.ai-photo-search { display: flex; gap: 8px; }
.ai-photo-search input {
  flex: 1;
  min-width: 0;
  padding: 9px 12px;
  border: 1px solid #d1d9e6;
  border-radius: 10px;
  font-size: 0.9rem;
}
.ai-photo-search input:focus { outline: none; border-color: #6d28d9; box-shadow: 0 0 0 3px rgba(109, 40, 217, 0.12); }
.ai-photo-source { margin: 8px 0 16px; font-size: 0.8rem; color: #6b7280; }
.ai-photo-source a { color: #6d28d9; font-weight: 600; }
.ai-photo-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(170px, 1fr));
  gap: 14px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.ai-photo {
  position: relative;
  display: block;
  width: 100%;
  aspect-ratio: 4 / 3;
  padding: 0;
  border: 3px solid transparent;
  border-radius: 12px;
  overflow: hidden;
  background: #f3f4f6;
  cursor: pointer;
}
.ai-photo img { width: 100%; height: 100%; object-fit: cover; display: block; }
.ai-photo:hover { border-color: rgba(109, 40, 217, 0.35); }
.ai-photo:focus-visible { outline: 3px solid rgba(109, 40, 217, 0.45); outline-offset: 2px; }
.ai-photo.selected { border-color: #6d28d9; }
.ai-photo-check {
  position: absolute;
  top: 8px;
  right: 8px;
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: #6d28d9;
  color: #fff;
}
.ai-photo-credit { display: block; margin-top: 4px; font-size: 0.76rem; color: #6b7280; overflow-wrap: anywhere; }
.ai-photo-credit a { color: #374151; }
.ai-photo-more { display: flex; justify-content: center; margin-top: 16px; }
@media (max-width: 575.98px) {
  .ai-photo-grid { grid-template-columns: repeat(2, 1fr); gap: 10px; }
}
</style>
