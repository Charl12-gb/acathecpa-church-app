<script setup lang="ts">
// « Rédiger le plan avec Claude » : sujet, public, niveau… → aperçu du plan →
// « Utiliser ce plan » remplit l'éditeur (rien n'est enregistré ici).
import { computed, ref, watch } from 'vue'
import AiDialog from './AiDialog.vue'
import AiErrorAlert from './AiErrorAlert.vue'
import AiInsufficientNotice from './AiInsufficientNotice.vue'
import AiLanguageField from './AiLanguageField.vue'
import { useAiRequest } from './useAiRequest'
import { useAiStore } from '../../stores/aiAssistant'
import { plural } from '../../services/ui/plural'
import type { AiLanguage, CourseLevel, CoursePlanResult } from '../../services/api/ai'

const props = withDefaults(defineProps<{
  open: boolean
  categories: string[]
  /** Titre déjà saisi : proposé comme sujet. */
  initialTopic?: string
  initialLevel?: string
  /** Sections déjà commencées dans l'éditeur (le plan s'ajoute à la suite). */
  existingSections?: number
  /** Le cours a déjà un titre : ses informations ne sont remplacées que si on le demande. */
  hasInfo?: boolean
}>(), { initialTopic: '', initialLevel: 'beginner', existingSections: 0, hasInfo: false })

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'apply', value: { plan: CoursePlanResult; replaceInfo: boolean }): void
}>()

const ai = useAiStore()
const { running, error, generate, clearError } = useAiRequest()

const LEVELS: Array<{ value: CourseLevel; label: string }> = [
  { value: 'beginner', label: 'Débutant' },
  { value: 'intermediate', label: 'Intermédiaire' },
  { value: 'advanced', label: 'Avancé' },
]
const levelLabel = (level: string) => LEVELS.find(l => l.value === level)?.label ?? 'Débutant'

const step = ref<'form' | 'preview'>('form')
const form = ref({
  topic: '',
  audience: '',
  level: 'beginner' as CourseLevel,
  sections_count: 4,
  lessons_per_section: 3,
  notes: '',
  language: 'fr' as AiLanguage,
})
const fieldError = ref('')
const plan = ref<CoursePlanResult | null>(null)
const replaceInfo = ref(true)

watch(() => props.open, (open) => {
  if (!open) return
  clearError()
  fieldError.value = ''
  step.value = plan.value ? step.value : 'form'
  if (!form.value.topic.trim()) form.value.topic = props.initialTopic.trim()
  if (LEVELS.some(l => l.value === props.initialLevel)) form.value.level = props.initialLevel as CourseLevel
  replaceInfo.value = !props.hasInfo
}, { immediate: true })

const clamp = (value: unknown, min: number, max: number, fallback: number) => {
  const n = Math.round(Number(value))
  return Number.isFinite(n) ? Math.min(max, Math.max(min, n)) : fallback
}

const send = async () => {
  clearError()
  fieldError.value = ''
  if (!form.value.topic.trim()) {
    fieldError.value = 'Indiquez le sujet du cours.'
    return
  }
  form.value.sections_count = clamp(form.value.sections_count, 1, 12, 4)
  form.value.lessons_per_section = clamp(form.value.lessons_per_section, 1, 8, 3)
  const result = await generate('course_plan', {
    topic: form.value.topic.trim(),
    audience: form.value.audience.trim() || undefined,
    level: form.value.level,
    sections_count: form.value.sections_count,
    lessons_per_section: form.value.lessons_per_section,
    categories: props.categories.slice(0, 100),
    notes: form.value.notes.trim() || undefined,
    language: form.value.language,
  })
  if (!result) return
  plan.value = result
  step.value = 'preview'
}

const lessonsCount = computed(() => (plan.value?.sections ?? []).reduce((n, s) => n + (s.lessons?.length || 0), 0))

const use = () => {
  if (!plan.value) return
  emit('apply', { plan: plan.value, replaceInfo: replaceInfo.value })
  plan.value = null
  step.value = 'form'
}
const ignore = () => {
  plan.value = null
  step.value = 'form'
  emit('close')
}
const askAgain = () => {
  clearError()
  step.value = 'form'
}
const close = () => {
  if (!running.value) emit('close')
}
</script>

<template>
  <AiDialog :open="open" title="Rédiger le plan du cours avec Claude" :busy="running" busy-action="course_plan" size="xl" @close="close">
    <AiErrorAlert :error="error" />

    <form v-if="step === 'form'" id="ai-plan-form" @submit.prevent="send">
      <AiInsufficientNotice v-if="!error" action="course_plan" />
      <div class="ai-field">
        <label for="ai-plan-topic">Sujet du cours <span class="ai-req">*</span></label>
        <textarea id="ai-plan-topic" v-model="form.topic" rows="2" maxlength="500" :disabled="running"
          placeholder="Ex : Introduction à l’Ancien Testament pour les responsables de groupes de prière"></textarea>
        <span v-if="fieldError" class="ai-field-error" role="alert">{{ fieldError }}</span>
      </div>
      <div class="ai-field">
        <label for="ai-plan-audience">Public visé</label>
        <input id="ai-plan-audience" v-model="form.audience" type="text" maxlength="300" :disabled="running"
          placeholder="Ex : Fidèles sans formation théologique" />
      </div>
      <div class="ai-field-row">
        <div class="ai-field">
          <label for="ai-plan-level">Niveau</label>
          <select id="ai-plan-level" v-model="form.level" :disabled="running">
            <option v-for="level in LEVELS" :key="level.value" :value="level.value">{{ level.label }}</option>
          </select>
        </div>
        <div class="ai-field">
          <label for="ai-plan-sections">Nombre de sections</label>
          <input id="ai-plan-sections" v-model.number="form.sections_count" type="number" min="1" max="12" step="1" :disabled="running" />
          <span class="ai-hint">De 1 à 12.</span>
        </div>
        <div class="ai-field">
          <label for="ai-plan-lessons">Leçons par section</label>
          <input id="ai-plan-lessons" v-model.number="form.lessons_per_section" type="number" min="1" max="8" step="1" :disabled="running" />
          <span class="ai-hint">De 1 à 8.</span>
        </div>
      </div>
      <div class="ai-field">
        <label for="ai-plan-notes">Précisions pour Claude</label>
        <textarea id="ai-plan-notes" v-model="form.notes" rows="3" maxlength="4000" :disabled="running"
          placeholder="Ex : Insister sur les prophètes ; prévoir une section sur la prière."></textarea>
      </div>
      <AiLanguageField id="ai-plan-language" v-model="form.language" :disabled="running" />
    </form>

    <div v-else-if="plan" class="ai-plan">
      <p class="ai-preview-note">
        <i class="bi bi-info-circle" aria-hidden="true"></i>
        <span v-if="existingSections > 0">
          Votre cours a déjà {{ plural(existingSections, 'section') }} : les {{ plural(plan.sections.length, 'section') }}
          proposées seront ajoutées à la suite. Rien n’est supprimé.
          Les étudiants n’en verront rien avant votre clic sur « Enregistrer le cours ».
        </span>
        <span v-else>
          « Utiliser ce plan » remplit l’éditeur. Les étudiants n’en verront rien avant votre clic sur « Enregistrer le cours ».
        </span>
      </p>

      <label v-if="hasInfo" class="ai-plan-replace">
        <input v-model="replaceInfo" type="checkbox" />
        <span>Remplacer aussi le titre, les descriptions, les objectifs, les prérequis, le niveau et la catégorie du cours</span>
      </label>

      <div class="ai-preview">
        <h2>{{ plan.title }}</h2>
        <p v-if="plan.short_description"><strong>{{ plan.short_description }}</strong></p>
        <p class="ai-plan-meta">
          Niveau : {{ levelLabel(plan.level) }}
          <template v-if="plan.category"> · Catégorie : {{ plan.category }}</template>
          · {{ plural(plan.sections.length, 'section') }}, {{ plural(lessonsCount, 'leçon') }}
        </p>
        <p v-if="plan.description" class="ai-plan-desc">{{ plan.description }}</p>

        <template v-if="plan.objectives?.length">
          <h3>Objectifs</h3>
          <ul><li v-for="(item, i) in plan.objectives" :key="`o${i}`">{{ item }}</li></ul>
        </template>
        <template v-if="plan.prerequisites?.length">
          <h3>Prérequis</h3>
          <ul><li v-for="(item, i) in plan.prerequisites" :key="`p${i}`">{{ item }}</li></ul>
        </template>

        <h3>Sections et leçons</h3>
        <ol class="ai-plan-sections">
          <li v-for="(section, si) in plan.sections" :key="`s${si}`">
            <strong>{{ section.title }}</strong>
            <span v-if="section.description" class="ai-plan-section-desc">{{ section.description }}</span>
            <ul>
              <li v-for="(lesson, li) in section.lessons" :key="`l${si}-${li}`">
                {{ lesson.title }}<span v-if="lesson.duration" class="ai-plan-duration"> · {{ lesson.duration }}</span>
              </li>
            </ul>
          </li>
        </ol>
      </div>
    </div>

    <template #footer>
      <template v-if="step === 'form'">
        <button type="button" class="ai-btn-light" :disabled="running" @click="close">Annuler</button>
        <button type="submit" form="ai-plan-form" class="ai-btn-main" :disabled="running || !ai.canAfford('course_plan')">
          <i class="bi bi-send" aria-hidden="true"></i> Proposer un plan
          <span class="ai-btn-cost">{{ plural(ai.cost('course_plan'), 'crédit') }}</span>
        </button>
      </template>
      <template v-else>
        <button type="button" class="ai-btn-light" @click="ignore">Ignorer</button>
        <button type="button" class="ai-btn-light" @click="askAgain">Demander un autre plan</button>
        <button type="button" class="ai-btn-main" @click="use">
          <i class="bi bi-check2" aria-hidden="true"></i>
          {{ existingSections > 0 ? 'Ajouter ce plan à la suite' : 'Utiliser ce plan' }}
        </button>
      </template>
    </template>
  </AiDialog>
</template>

<style scoped>
.ai-plan-replace {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0 0 14px;
  font-size: 0.88rem;
  font-weight: 500;
  cursor: pointer;
}
.ai-plan-replace input { margin-top: 3px; width: 16px; height: 16px; accent-color: #6d28d9; flex-shrink: 0; }
.ai-plan-meta { color: #6b7280; font-size: 0.85rem; }
.ai-plan-desc { white-space: pre-wrap; }
.ai-plan-sections > li { margin-bottom: 10px; }
.ai-plan-section-desc { display: block; color: #4b5563; font-size: 0.86rem; }
.ai-plan-duration { color: #6b7280; font-size: 0.85rem; }
</style>
