<script setup lang="ts">
// « Rédiger avec Claude » une leçon de type texte : précisions → aperçu du texte
// et de la durée → « Utiliser ce texte » le met dans l'éditeur (sans enregistrer).
import { ref, watch } from 'vue'
import AiDialog from './AiDialog.vue'
import AiErrorAlert from './AiErrorAlert.vue'
import AiInsufficientNotice from './AiInsufficientNotice.vue'
import AiLanguageField from './AiLanguageField.vue'
import { useAiRequest } from './useAiRequest'
import { useAiStore } from '../../stores/aiAssistant'
import { safeLessonHtml } from '../../services/course/lessonHtml'
import { plural } from '../../services/ui/plural'
import type { AiLanguage, CourseLessonInput, CourseLessonResult } from '../../services/api/ai'

const props = withDefaults(defineProps<{
  open: boolean
  course: CourseLessonInput['course']
  sectionTitle: string
  lessonTitle: string
  otherLessons?: string[]
  /** La leçon a déjà un texte : il sera remplacé. */
  hasContent?: boolean
}>(), { otherLessons: () => [], hasContent: false })

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'apply', value: CourseLessonResult): void
}>()

const ai = useAiStore()
const { running, error, generate, clearError } = useAiRequest()

const step = ref<'form' | 'preview'>('form')
const notes = ref('')
const language = ref<AiLanguage>('fr')
const proposal = ref<CourseLessonResult | null>(null)

watch(() => props.open, (open) => {
  if (!open) return
  clearError()
  step.value = 'form'
  proposal.value = null
})

const send = async () => {
  clearError()
  const result = await generate('course_lesson', {
    course: props.course,
    section_title: props.sectionTitle,
    lesson_title: props.lessonTitle,
    other_lessons: props.otherLessons.slice(0, 60),
    notes: notes.value.trim() || undefined,
    language: language.value,
  })
  if (!result) return
  proposal.value = result
  step.value = 'preview'
}

const use = () => {
  if (!proposal.value) return
  emit('apply', proposal.value)
  emit('close')
}
const close = () => {
  if (!running.value) emit('close')
}
</script>

<template>
  <AiDialog :open="open" title="Rédiger la leçon avec Claude" :busy="running" busy-action="course_lesson" size="xl" @close="close">
    <AiErrorAlert :error="error" />
    <p class="ai-context">
      <strong>Leçon :</strong> « {{ lessonTitle }} »
      <template v-if="sectionTitle"> · <strong>Section :</strong> « {{ sectionTitle }} »</template>
      <template v-if="course.title"> · <strong>Cours :</strong> « {{ course.title }} »</template>
    </p>

    <form v-if="step === 'form'" id="ai-lesson-form" @submit.prevent="send">
      <AiInsufficientNotice v-if="!error" action="course_lesson" />
      <div class="ai-field">
        <label for="ai-lesson-notes">Précisions pour Claude</label>
        <textarea id="ai-lesson-notes" v-model="notes" rows="4" maxlength="4000" :disabled="running"
          placeholder="Ex : Partir de Genèse 12 ; terminer par trois questions de réflexion."></textarea>
        <span class="ai-hint">Facultatif. Claude connaît déjà le titre du cours, de la section et des autres leçons.</span>
      </div>
      <AiLanguageField id="ai-lesson-language" v-model="language" :disabled="running" />
    </form>

    <template v-else-if="proposal">
      <p class="ai-preview-note">
        <i class="bi bi-info-circle" aria-hidden="true"></i>
        <span>
          <template v-if="hasContent">Ce texte remplacera le contenu actuel de la leçon. </template>
          Les étudiants n’en verront rien avant votre clic sur « Enregistrer le cours ».
        </span>
      </p>
      <p v-if="proposal.duration" class="ai-lesson-duration">
        <i class="bi bi-clock" aria-hidden="true"></i> Durée proposée : <strong>{{ proposal.duration }}</strong>
      </p>
      <div class="ai-preview ai-lesson-preview" v-html="safeLessonHtml(proposal.content_body)"></div>
    </template>

    <template #footer>
      <template v-if="step === 'form'">
        <button type="button" class="ai-btn-light" :disabled="running" @click="close">Annuler</button>
        <button type="submit" form="ai-lesson-form" class="ai-btn-main" :disabled="running || !ai.canAfford('course_lesson')">
          <i class="bi bi-send" aria-hidden="true"></i> Rédiger la leçon
          <span class="ai-btn-cost">{{ plural(ai.cost('course_lesson'), 'crédit') }}</span>
        </button>
      </template>
      <template v-else>
        <button type="button" class="ai-btn-light" @click="close">Ignorer</button>
        <button type="button" class="ai-btn-light" @click="step = 'form'">Demander autre chose</button>
        <button type="button" class="ai-btn-main" @click="use">
          <i class="bi bi-check2" aria-hidden="true"></i> Utiliser ce texte
        </button>
      </template>
    </template>
  </AiDialog>
</template>

<style scoped>
.ai-lesson-duration { margin: 0 0 10px; font-size: 0.9rem; color: #374151; }
.ai-lesson-preview { max-height: 52vh; overflow-y: auto; }
</style>
