<script setup lang="ts">
// « Rédiger l'article avec Claude » : sujet, public, ton, longueur… → aperçu →
// « Utiliser cet article » remplit le titre, la description, le texte et les
// mots-clés (enregistrés ensuite avec le bouton habituel).
// Panneau à droite qui peut être réduit pendant la rédaction : un bouton flottant
// en bas à droite garde le pourcentage, puis annonce l'article prêt ; un clic
// rouvre le panneau.
import { computed, ref, watch } from 'vue'
import AiDialog from './AiDialog.vue'
import AiFloatingProgress from './AiFloatingProgress.vue'
import { estimatePercent, useTicker } from './aiEstimate'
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
  /** Bouton flottant remonté (un autre bouton flottant occupe le coin de la page). */
  floatRaised?: boolean
}>(), { initialTopic: '', hasContent: false, floatRaised: false })

const emit = defineEmits<{
  /** Fermer, ou réduire pendant la rédaction. */
  (e: 'close'): void
  /** Rouvrir le panneau (bouton flottant). */
  (e: 'reopen'): void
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
/** Début de la demande en cours (temps écoulé et pourcentage). */
const requestStartedAt = ref(0)
/** Réponse (ou erreur) arrivée pendant que le panneau était réduit : elle attend d'être vue. */
const unseen = ref(false)

watch(() => props.open, (open) => {
  if (!open) return
  // Rouvert depuis le bouton flottant : l'article ou l'erreur restent affichés.
  if (unseen.value || running.value) {
    unseen.value = false
    return
  }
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
  unseen.value = false
  requestStartedAt.value = Date.now()
  const result = await generate('article', {
    topic: form.value.topic.trim(),
    audience: form.value.audience.trim() || undefined,
    tone: form.value.tone,
    length: form.value.length,
    notes: form.value.notes.trim() || undefined,
    language: form.value.language,
  })
  requestStartedAt.value = 0
  if (!props.open) unseen.value = true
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
/** Pendant la rédaction, fermer réduit le panneau : Claude continue. */
const close = () => emit('close')

// Bouton flottant (panneau réduit)
const now = useTicker(() => running.value)
const floatVisible = computed(() => !props.open && (running.value || unseen.value))
const floatState = computed(() => (running.value ? 'running' : proposal.value && !error.value ? 'done' : 'warn'))
const floatPercent = computed(() => {
  if (!running.value) return 100
  return requestStartedAt.value ? estimatePercent((now.value - requestStartedAt.value) / 1000, 'article') : 0
})
const floatLabel = computed(() => ({
  running: 'Claude rédige l’article',
  done: 'Article prêt',
  warn: 'Rédaction interrompue',
}[floatState.value]))
const floatDetail = computed(() => ({
  running: 'Afficher la progression',
  done: 'Voir l’article proposé',
  warn: 'Voir pourquoi',
}[floatState.value]))

defineExpose({ running })
</script>

<template>
  <AiDialog
    :open="open"
    title="Rédiger l’article avec Claude"
    :busy="running"
    busy-action="article"
    busy-text="Cela peut prendre jusqu’à une minute. Vous pouvez réduire ce panneau et continuer votre travail : la progression reste affichée en bas à droite de l’écran."
    :busy-started-at="requestStartedAt"
    size="xl"
    placement="right"
    minimizable
    @close="close"
  >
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
      <button v-if="running" type="button" class="ai-btn-main" @click="close">
        <i class="bi bi-arrows-angle-contract" aria-hidden="true"></i> Réduire et continuer
      </button>
      <template v-else-if="step === 'form'">
        <button type="button" class="ai-btn-light" @click="close">Annuler</button>
        <button type="submit" form="ai-article-form" class="ai-btn-main" :disabled="!ai.canAfford('article')">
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

  <AiFloatingProgress
    :visible="floatVisible"
    :percent="floatPercent"
    :state="floatState"
    :label="floatLabel"
    :detail="floatDetail"
    :raised="floatRaised"
    @open="emit('reopen')"
  />
</template>

<style scoped>
.ai-article-preview { max-height: 56vh; overflow-y: auto; }
.ai-article-desc { color: #4b5563; font-style: italic; }
.ai-article-tags { display: flex; flex-wrap: wrap; gap: 6px; }
.ai-article-tags span { padding: 2px 10px; border-radius: 20px; background: #f3f0ff; color: #6d28d9; font-size: 0.78rem; font-weight: 600; }
</style>
