<script setup lang="ts">
// « Proposer des questions avec Claude » à partir des leçons de la section ou du
// cours : aperçu des questions, on coche celles à garder, elles s'ajoutent au quiz
// (enregistré ensuite avec le bouton habituel du quiz).
import { computed, ref, watch } from 'vue'
import AiDialog from './AiDialog.vue'
import AiErrorAlert from './AiErrorAlert.vue'
import AiInsufficientNotice from './AiInsufficientNotice.vue'
import AiLanguageField from './AiLanguageField.vue'
import { useAiRequest } from './useAiRequest'
import { useAiStore } from '../../stores/aiAssistant'
import { plural } from '../../services/ui/plural'
import type { AiLanguage, AiQuestionType, AiQuizQuestion } from '../../services/api/ai'

/** 30 000 caractères de leçons au plus (règle de l'API). */
const MAX_LESSONS_TEXT = 30_000

export interface QuizSource {
  key: string
  /** « Cette section (3 textes rédigés) », « Tout le cours (12 textes rédigés) ». */
  label: string
  scopeTitle?: string
  lessons: Array<{ title: string; content: string }>
}

const props = defineProps<{
  open: boolean
  courseTitle: string
  sources: QuizSource[]
  /** Bouton d'enregistrement du quiz : « Enregistrer » ou « Mettre à jour ». */
  saveLabel?: string
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'apply', questions: AiQuizQuestion[]): void
}>()

const ai = useAiStore()
const { running, error, generate, clearError } = useAiRequest()

const step = ref<'form' | 'preview'>('form')
const sourceKey = ref('')
const count = ref(5)
const types = ref<AiQuestionType[]>(['multiple_choice'])
const language = ref<AiLanguage>('fr')
const localError = ref('')
const questions = ref<AiQuizQuestion[]>([])
const kept = ref<boolean[]>([])

watch(() => props.open, (open) => {
  if (!open) return
  clearError()
  localError.value = ''
  step.value = 'form'
  if (!props.sources.some(s => s.key === sourceKey.value)) sourceKey.value = props.sources[0]?.key ?? ''
}, { immediate: true })

const source = computed(() => props.sources.find(s => s.key === sourceKey.value))
const usable = computed(() => (source.value?.lessons ?? []).filter(l => l.content.trim()))

/** Leçons envoyées, coupées pour rester sous la limite de l'API. */
const lessonsPayload = () => {
  let room = MAX_LESSONS_TEXT
  const out: Array<{ title: string; content: string }> = []
  for (const lesson of usable.value) {
    if (room <= 0) break
    const content = lesson.content.slice(0, Math.max(0, room - lesson.title.length))
    room -= lesson.title.length + content.length
    out.push({ title: lesson.title, content })
  }
  return out
}

const send = async () => {
  clearError()
  localError.value = ''
  if (!usable.value.length) {
    localError.value = 'Ces leçons n’ont pas encore de texte : Claude s’en sert pour proposer les questions.'
    return
  }
  if (!types.value.length) {
    localError.value = 'Choisissez au moins un type de question.'
    return
  }
  const result = await generate('course_quiz', {
    course_title: props.courseTitle,
    scope_title: source.value?.scopeTitle || undefined,
    lessons: lessonsPayload(),
    questions_count: Math.min(20, Math.max(1, Math.round(Number(count.value) || 5))),
    question_types: types.value,
    language: language.value,
  })
  if (!result) return
  questions.value = result.questions ?? []
  kept.value = questions.value.map(() => true)
  step.value = 'preview'
}

const keptCount = computed(() => kept.value.filter(Boolean).length)
const add = () => {
  const chosen = questions.value.filter((_, i) => kept.value[i])
  if (!chosen.length) return
  emit('apply', chosen)
  emit('close')
}
const close = () => {
  if (!running.value) emit('close')
}
</script>

<template>
  <AiDialog :open="open" title="Proposer des questions avec Claude" :busy="running" busy-action="course_quiz" size="lg" @close="close">
    <AiErrorAlert :error="error" />

    <form v-if="step === 'form'" id="ai-quiz-form" @submit.prevent="send">
      <AiInsufficientNotice v-if="!error" action="course_quiz" />
      <div class="ai-field">
        <span class="ai-label">À partir de</span>
        <div class="ai-checks">
          <label v-for="s in sources" :key="s.key">
            <input v-model="sourceKey" type="radio" name="ai-quiz-source" :value="s.key" :disabled="running" />
            {{ s.label }}
          </label>
        </div>
      </div>

      <div class="ai-field-row">
        <div class="ai-field">
          <label for="ai-quiz-count">Nombre de questions</label>
          <input id="ai-quiz-count" v-model.number="count" type="number" min="1" max="20" step="1" :disabled="running" />
          <span class="ai-hint">De 1 à 20.</span>
        </div>
        <div class="ai-field">
          <span class="ai-label">Types de questions</span>
          <div class="ai-checks">
            <label><input v-model="types" type="checkbox" value="multiple_choice" :disabled="running" /> Choix multiple</label>
            <label><input v-model="types" type="checkbox" value="essay" :disabled="running" /> Réponse libre</label>
          </div>
        </div>
      </div>
      <AiLanguageField id="ai-quiz-language" v-model="language" :disabled="running" />
      <p v-if="localError" class="ai-alert" role="alert">
        <i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i><span>{{ localError }}</span>
      </p>
    </form>

    <template v-else>
      <p class="ai-preview-note">
        <i class="bi bi-info-circle" aria-hidden="true"></i>
        <span>Cochez les questions à garder : elles s’ajoutent au quiz. Relisez-les, puis cliquez sur « {{ saveLabel || 'Enregistrer' }} » dans la fenêtre du quiz.</span>
      </p>
      <p v-if="!questions.length" class="ai-alert ai-alert--info">
        <i class="bi bi-info-circle" aria-hidden="true"></i><span>Claude n’a proposé aucune question.</span>
      </p>
      <ol class="ai-quiz-list">
        <li v-for="(q, i) in questions" :key="i" class="ai-quiz-item" :class="{ off: !kept[i] }">
          <label class="ai-quiz-keep">
            <input v-model="kept[i]" type="checkbox" :aria-label="`Garder la question ${i + 1}`" />
            <span class="ai-quiz-text">{{ q.question_text }}</span>
          </label>
          <ul v-if="q.question_type === 'multiple_choice' && q.options?.length" class="ai-quiz-options">
            <li v-for="(opt, oi) in q.options" :key="oi" :class="{ correct: opt.is_correct }">
              <i class="bi" :class="opt.is_correct ? 'bi-check-circle-fill' : 'bi-circle'" aria-hidden="true"></i>
              {{ opt.text }}<span v-if="opt.is_correct" class="visually-hidden"> (bonne réponse)</span>
            </li>
          </ul>
          <p class="ai-quiz-meta">
            {{ q.question_type === 'essay' ? 'Réponse libre (non notée)' : `Choix multiple · ${plural(q.points || 1, 'point')}` }}
          </p>
        </li>
      </ol>
    </template>

    <template #footer>
      <template v-if="step === 'form'">
        <button type="button" class="ai-btn-light" :disabled="running" @click="close">Annuler</button>
        <button type="submit" form="ai-quiz-form" class="ai-btn-main" :disabled="running || !ai.canAfford('course_quiz')">
          <i class="bi bi-send" aria-hidden="true"></i> Proposer des questions
          <span class="ai-btn-cost">{{ plural(ai.cost('course_quiz'), 'crédit') }}</span>
        </button>
      </template>
      <template v-else>
        <button type="button" class="ai-btn-light" @click="close">Ignorer</button>
        <button type="button" class="ai-btn-light" @click="step = 'form'">Demander d’autres questions</button>
        <button type="button" class="ai-btn-main" :disabled="!keptCount" @click="add">
          <i class="bi bi-plus-circle" aria-hidden="true"></i>
          Ajouter {{ keptCount > 1 ? `les ${keptCount} questions cochées` : keptCount === 1 ? 'la question cochée' : 'les questions' }}
        </button>
      </template>
    </template>
  </AiDialog>
</template>

<style scoped>
.ai-quiz-list { margin: 0; padding-left: 22px; }
.ai-quiz-item { margin-bottom: 14px; padding: 10px 12px; border: 1px solid #dfe8f6; border-radius: 10px; }
.ai-quiz-item.off { opacity: 0.55; }
.ai-quiz-keep { display: flex; align-items: flex-start; gap: 8px; margin: 0; cursor: pointer; font-weight: 600; color: #1a2332; }
.ai-quiz-keep input { margin-top: 3px; width: 16px; height: 16px; accent-color: #6d28d9; flex-shrink: 0; }
.ai-quiz-options { list-style: none; margin: 8px 0 0; padding-left: 24px; font-size: 0.88rem; color: #374151; }
.ai-quiz-options li { display: flex; gap: 6px; margin-bottom: 3px; }
.ai-quiz-options li.correct { color: #166534; font-weight: 600; }
.ai-quiz-meta { margin: 6px 0 0 24px; font-size: 0.78rem; color: #6b7280; }
</style>
