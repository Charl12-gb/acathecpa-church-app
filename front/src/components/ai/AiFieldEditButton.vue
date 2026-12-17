<script setup lang="ts">
// « Modifier avec Claude » sur un champ : consigne → aperçu Avant / Après →
// « Remplacer », « Garder l'ancien » ou « Demander autre chose ».
// Rien n'est enregistré ici : le texte remplacé l'est au clic habituel « Enregistrer ».
import { computed, ref } from 'vue'
import AiButton from './AiButton.vue'
import AiDialog from './AiDialog.vue'
import AiErrorAlert from './AiErrorAlert.vue'
import AiInsufficientNotice from './AiInsufficientNotice.vue'
import AiLanguageField from './AiLanguageField.vue'
import { useAiRequest } from './useAiRequest'
import { useAiStore } from '../../stores/aiAssistant'
import { safeLessonHtml } from '../../services/course/lessonHtml'
import { plural } from '../../services/ui/plural'
import type { AiLanguage, FieldEditInput, FieldFormat, FieldValue } from '../../services/api/ai'

const MAX_VALUE = 60_000
const MAX_INSTRUCTION = 2000

const props = defineProps<{
  /** Nom du champ, envoyé à Claude et affiché (« Description du cours »). */
  label: string
  format: FieldFormat
  value: string | string[] | null | undefined
  context: FieldEditInput['context']
}>()
const emit = defineEmits<{ (e: 'apply', value: FieldValue): void }>()

const ai = useAiStore()
const { running, error, generate, clearError } = useAiRequest()

const open = ref(false)
const step = ref<'ask' | 'preview'>('ask')
const instruction = ref('')
const language = ref<AiLanguage>('fr')
const proposal = ref<FieldValue | null>(null)
const localError = ref('')
const uid = Math.random().toString(36).slice(2, 8)

/** Valeur actuelle, sans les lignes vides d'une liste. */
const current = computed<FieldValue>(() => {
  if (props.format === 'list') {
    const list = Array.isArray(props.value) ? props.value : String(props.value ?? '').split('\n')
    return list.map(item => item.trim()).filter(Boolean)
  }
  return typeof props.value === 'string' ? props.value : ''
})
const isEmpty = computed(() => {
  const value = current.value
  if (Array.isArray(value)) return value.length === 0
  return props.format === 'html' ? !value.replace(/<[^>]*>/g, '').trim() : !value.trim()
})
const length = (value: FieldValue) => (Array.isArray(value) ? value.join('\n').length : value.length)

const start = () => {
  clearError()
  localError.value = ''
  proposal.value = null
  step.value = 'ask'
  open.value = true
}
const close = () => {
  if (!running.value) open.value = false
}

const send = async () => {
  localError.value = ''
  clearError()
  const text = instruction.value.trim()
  if (!text) {
    localError.value = 'Dites à Claude ce qu’il faut changer.'
    return
  }
  if (length(current.value) > MAX_VALUE) {
    localError.value = 'Ce texte est trop long pour être modifié en une fois (60 000 caractères au plus).'
    return
  }
  const result = await generate('field_edit', {
    field: { label: props.label.slice(0, 100), format: props.format, value: current.value },
    instruction: text,
    context: props.context,
    language: language.value,
  })
  if (!result) return
  let value = result.value
  if (props.format === 'list' && !Array.isArray(value)) value = String(value ?? '').split('\n').map(v => v.trim()).filter(Boolean)
  if (props.format !== 'list' && Array.isArray(value)) value = value.join('\n')
  proposal.value = value
  step.value = 'preview'
}

const replace = () => {
  if (proposal.value === null) return
  emit('apply', proposal.value)
  open.value = false
}
const askAgain = () => {
  clearError()
  step.value = 'ask'
}

const asList = (value: FieldValue | null) => (Array.isArray(value) ? value : [])
const asHtml = (value: FieldValue | null) => safeLessonHtml(typeof value === 'string' ? value : '')
const asText = (value: FieldValue | null) => (typeof value === 'string' ? value : '')
</script>

<template>
  <AiButton
    v-if="!isEmpty"
    action="field_edit"
    label="Modifier avec Claude"
    icon="bi-magic"
    size="sm"
    :explain="false"
    @click="start"
  />

  <AiDialog
    :open="open"
    :title="`Modifier avec Claude : ${label}`"
    :busy="running"
    busy-action="field_edit"
    size="lg"
    @close="close"
  >
    <AiErrorAlert :error="error" />

    <template v-if="step === 'ask'">
      <AiInsufficientNotice v-if="!error" action="field_edit" />
      <div class="ai-field">
        <span class="ai-label">Texte actuel</span>
        <ul v-if="format === 'list'" class="ai-preview ai-preview-scroll">
          <li v-for="(item, i) in asList(current)" :key="i">{{ item }}</li>
        </ul>
        <div v-else-if="format === 'html'" class="ai-preview ai-preview-scroll" v-html="asHtml(current)"></div>
        <div v-else class="ai-preview ai-preview-scroll is-text">{{ asText(current) }}</div>
      </div>
      <div class="ai-field">
        <label :for="`ai-instruction-${uid}`">Que faut-il changer ? <span class="ai-req">*</span></label>
        <textarea
          :id="`ai-instruction-${uid}`"
          v-model="instruction"
          rows="3"
          :maxlength="MAX_INSTRUCTION"
          :disabled="running"
          placeholder="Ex : Plus simple, avec un exemple tiré de la vie d’Abraham"
        ></textarea>
        <span v-if="localError" class="ai-field-error" role="alert">{{ localError }}</span>
      </div>
      <AiLanguageField :id="`ai-language-${uid}`" v-model="language" :disabled="running" />
    </template>

    <template v-else>
      <p class="ai-preview-note">
        <i class="bi bi-info-circle" aria-hidden="true"></i>
        <span>« Remplacer » met ce texte dans le champ. Il ne sera enregistré qu’au clic sur le bouton habituel d’enregistrement.</span>
      </p>
      <div class="ai-compare">
        <div class="ai-compare-col">
          <h3>Avant</h3>
          <ul v-if="format === 'list'" class="ai-preview ai-preview-scroll">
            <li v-for="(item, i) in asList(current)" :key="i">{{ item }}</li>
          </ul>
          <div v-else-if="format === 'html'" class="ai-preview ai-preview-scroll" v-html="asHtml(current)"></div>
          <div v-else class="ai-preview ai-preview-scroll is-text">{{ asText(current) }}</div>
        </div>
        <div class="ai-compare-col is-after">
          <h3>Après</h3>
          <ul v-if="format === 'list'" class="ai-preview ai-preview-scroll">
            <li v-for="(item, i) in asList(proposal)" :key="i">{{ item }}</li>
          </ul>
          <div v-else-if="format === 'html'" class="ai-preview ai-preview-scroll" v-html="asHtml(proposal)"></div>
          <div v-else class="ai-preview ai-preview-scroll is-text">{{ asText(proposal) }}</div>
        </div>
      </div>
    </template>

    <template #footer>
      <template v-if="step === 'ask'">
        <button type="button" class="ai-btn-light" :disabled="running" @click="close">Annuler</button>
        <button
          type="button"
          class="ai-btn-main"
          :disabled="running || !ai.canAfford('field_edit')"
          @click="send"
        >
          <i class="bi bi-send" aria-hidden="true"></i> Envoyer à Claude
          <span class="ai-btn-cost">{{ plural(ai.cost('field_edit'), 'crédit') }}</span>
        </button>
      </template>
      <template v-else>
        <button type="button" class="ai-btn-light" @click="close">Garder l’ancien</button>
        <button type="button" class="ai-btn-light" @click="askAgain">Demander autre chose</button>
        <button type="button" class="ai-btn-main" @click="replace">
          <i class="bi bi-check2" aria-hidden="true"></i> Remplacer
        </button>
      </template>
    </template>
  </AiDialog>
</template>
