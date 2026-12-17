<script setup lang="ts">
// « Rédiger l'article avec Claude » : sujet, public, ton, longueur… → aperçu →
// « Utiliser cet article » remplit le titre, la description, le texte et les
// mots-clés (enregistrés ensuite avec le bouton habituel).
import { ref, watch } from 'vue'
import AiDialog from './AiDialog.vue'
import AiErrorAlert from './AiErrorAlert.vue'
import AiInsufficientNotice from './AiInsufficientNotice.vue'
import AiLanguageField from './AiLanguageField.vue'
import { useAiRequest } from './useAiRequest'
import { useAiStore } from '../../stores/aiAssistant'
import { safeContentHtml } from '../../services/ui/safeHtml'
import { plural } from '../../services/ui/plural'
import type { AiLanguage, ArticleLength, ArticleResult, ArticleTone } from '../../services/api/ai'

const props = withDefaults(defineProps<{
  open: boolean
  initialTopic?: string
  /** L'article a déjà un texte : il sera remplacé. */
  hasContent?: boolean
}>(), { initialTopic: '', hasContent: false })

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'apply', value: ArticleResult): void
}>()

const ai = useAiStore()
const { running, error, generate, clearError } = useAiRequest()

const TONES: Array<{ value: ArticleTone; label: string }> = [
  { value: 'pedagogique', label: 'Pédagogique' },
  { value: 'inspirant', label: 'Inspirant' },
  { value: 'formel', label: 'Formel' },
  { value: 'convivial', label: 'Convivial' },
]
const LENGTHS: Array<{ value: ArticleLength; label: string }> = [
  { value: 'court', label: 'Court (environ 600 mots)' },
  { value: 'moyen', label: 'Moyen (environ 1 200 mots)' },
  { value: 'long', label: 'Long (environ 2 000 mots)' },
]

const step = ref<'form' | 'preview'>('form')
const form = ref({
  topic: '',
  audience: '',
  tone: 'pedagogique' as ArticleTone,
  length: 'moyen' as ArticleLength,
  notes: '',
  language: 'fr' as AiLanguage,
})
const fieldError = ref('')
const proposal = ref<ArticleResult | null>(null)

watch(() => props.open, (open) => {
  if (!open) return
  clearError()
  fieldError.value = ''
  if (!proposal.value) step.value = 'form'
  if (!form.value.topic.trim()) form.value.topic = props.initialTopic.trim().slice(0, 500)
}, { immediate: true })

const send = async () => {
  clearError()
  fieldError.value = ''
  if (!form.value.topic.trim()) {
    fieldError.value = 'Indiquez le sujet de l’article.'
    return
  }
  const result = await generate('article', {
    topic: form.value.topic.trim(),
    audience: form.value.audience.trim() || undefined,
    tone: form.value.tone,
    length: form.value.length,
    notes: form.value.notes.trim() || undefined,
    language: form.value.language,
  })
  if (!result) return
  proposal.value = result
  step.value = 'preview'
}

const use = () => {
  if (!proposal.value) return
  emit('apply', proposal.value)
  proposal.value = null
  step.value = 'form'
  emit('close')
}
const ignore = () => {
  proposal.value = null
  step.value = 'form'
  emit('close')
}
const close = () => {
  if (!running.value) emit('close')
}
</script>

<template>
  <AiDialog :open="open" title="Rédiger l’article avec Claude" :busy="running" busy-action="article" size="xl" @close="close">
    <AiErrorAlert :error="error" />

    <form v-if="step === 'form'" id="ai-article-form" @submit.prevent="send">
      <AiInsufficientNotice v-if="!error" action="article" />
      <div class="ai-field">
        <label for="ai-article-topic">Sujet de l’article <span class="ai-req">*</span></label>
        <textarea id="ai-article-topic" v-model="form.topic" rows="2" maxlength="500" :disabled="running"
          placeholder="Ex : Prier avec les Psaumes au quotidien"></textarea>
        <span v-if="fieldError" class="ai-field-error" role="alert">{{ fieldError }}</span>
      </div>
      <div class="ai-field">
        <label for="ai-article-audience">Public visé</label>
        <input id="ai-article-audience" v-model="form.audience" type="text" maxlength="300" :disabled="running"
          placeholder="Ex : Jeunes chrétiens qui débutent dans la lecture de la Bible" />
      </div>
      <div class="ai-field-row">
        <div class="ai-field">
          <label for="ai-article-tone">Ton</label>
          <select id="ai-article-tone" v-model="form.tone" :disabled="running">
            <option v-for="tone in TONES" :key="tone.value" :value="tone.value">{{ tone.label }}</option>
          </select>
        </div>
        <div class="ai-field">
          <label for="ai-article-length">Longueur</label>
          <select id="ai-article-length" v-model="form.length" :disabled="running">
            <option v-for="length in LENGTHS" :key="length.value" :value="length.value">{{ length.label }}</option>
          </select>
        </div>
      </div>
      <div class="ai-field">
        <label for="ai-article-notes">Précisions pour Claude</label>
        <textarea id="ai-article-notes" v-model="form.notes" rows="3" maxlength="4000" :disabled="running"
          placeholder="Ex : Citer le Psaume 23 ; terminer par une courte prière."></textarea>
      </div>
      <AiLanguageField id="ai-article-language" v-model="form.language" :disabled="running" />
    </form>

    <template v-else-if="proposal">
      <p class="ai-preview-note">
        <i class="bi bi-info-circle" aria-hidden="true"></i>
        <span>
          « Utiliser cet article » remplit le titre, la description, le texte et les mots-clés<template v-if="hasContent"> (le texte actuel est remplacé)</template>.
          Rien n’est enregistré avant votre clic sur « Enregistrer » ou « Publier ».
        </span>
      </p>
      <div class="ai-preview ai-article-preview">
        <h2>{{ proposal.title }}</h2>
        <p v-if="proposal.description" class="ai-article-desc">{{ proposal.description }}</p>
        <p v-if="proposal.tags?.length" class="ai-article-tags">
          <span v-for="tag in proposal.tags" :key="tag">{{ tag }}</span>
        </p>
        <div v-html="safeContentHtml(proposal.content_body)"></div>
      </div>
    </template>

    <template #footer>
      <template v-if="step === 'form'">
        <button type="button" class="ai-btn-light" :disabled="running" @click="close">Annuler</button>
        <button type="submit" form="ai-article-form" class="ai-btn-main" :disabled="running || !ai.canAfford('article')">
          <i class="bi bi-send" aria-hidden="true"></i> Rédiger l’article
          <span class="ai-btn-cost">{{ plural(ai.cost('article'), 'crédit') }}</span>
        </button>
      </template>
      <template v-else>
        <button type="button" class="ai-btn-light" @click="ignore">Ignorer</button>
        <button type="button" class="ai-btn-light" @click="step = 'form'">Demander autre chose</button>
        <button type="button" class="ai-btn-main" @click="use">
          <i class="bi bi-check2" aria-hidden="true"></i> Utiliser cet article
        </button>
      </template>
    </template>
  </AiDialog>
</template>

<style scoped>
.ai-article-preview { max-height: 56vh; overflow-y: auto; }
.ai-article-desc { color: #4b5563; font-style: italic; }
.ai-article-tags { display: flex; flex-wrap: wrap; gap: 6px; }
.ai-article-tags span { padding: 2px 10px; border-radius: 20px; background: #f3f0ff; color: #6d28d9; font-size: 0.78rem; font-weight: 600; }
</style>
