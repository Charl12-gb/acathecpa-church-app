<script setup lang="ts">
// « Rédiger toutes les leçons vides » : une leçon après l'autre, avec la
// progression (« Leçon 3 sur 12 ») et « Arrêter ». S'arrête proprement si le
// solde ne suffit plus : les leçons déjà rédigées restent dans l'éditeur.
// Panneau à droite qui peut être réduit pendant la rédaction : un bouton flottant
// en bas à droite garde le pourcentage et rouvre le panneau. Une leçon remplie ou
// supprimée entre-temps est laissée de côté (son texte n'est jamais écrasé).
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import AiDialog from './AiDialog.vue'
import AiFloatingProgress from './AiFloatingProgress.vue'
import { estimatePercent, useTicker } from './aiEstimate'
import AiErrorAlert from './AiErrorAlert.vue'
import AiBuyLink from './AiBuyLink.vue'
import AiLanguageField from './AiLanguageField.vue'
import { useAiRequest } from './useAiRequest'
import { useAiStore } from '../../stores/aiAssistant'
import { plural } from '../../services/ui/plural'
import type { AiLanguage, CourseLessonInput, CourseLessonResult } from '../../services/api/ai'

export interface BatchLesson {
  key: string
  sectionTitle: string
  lessonTitle: string
  otherLessons: string[]
  /** La leçon du formulaire elle-même : elle reste la bonne si l'ordre change entre-temps. */
  lesson?: unknown
}

const props = defineProps<{
  open: boolean
  course: CourseLessonInput['course']
  lessons: BatchLesson[]
  /** La leçon est-elle toujours à rédiger (encore là, de type texte, sans texte) ? */
  isPending?: (lesson: BatchLesson) => boolean
}>()

const emit = defineEmits<{
  /** Fermer, ou réduire pendant la rédaction. */
  (e: 'close'): void
  /** Rouvrir le panneau (bouton flottant). */
  (e: 'reopen'): void
  (e: 'written', value: { key: string; item: BatchLesson; result: CourseLessonResult }): void
}>()

const ai = useAiStore()
const { error, generate, clearError } = useAiRequest()

const phase = ref<'intro' | 'running' | 'done'>('intro')
const queue = ref<BatchLesson[]>([])
const index = ref(0)
const written = ref(0)
const skipped = ref(0)
const stopRequested = ref(false)
/** Début de la demande en cours (temps écoulé et pourcentage). */
const requestStartedAt = ref(0)
/** Terminé pendant que le panneau était réduit : le résultat attend d'être vu. */
const unseen = ref(false)
const endReason = ref<'finished' | 'stopped' | 'credits' | 'error'>('finished')
const notes = ref('')
const language = ref<AiLanguage>('fr')

watch(() => props.open, (open) => {
  if (!open || phase.value === 'running') return
  // Rouvert depuis le bouton flottant après la fin : on montre le résultat.
  if (unseen.value) {
    unseen.value = false
    return
  }
  phase.value = 'intro'
  clearError()
})

const cost = computed(() => ai.cost('course_lesson'))
const total = computed(() => phase.value === 'intro' ? props.lessons.length : queue.value.length)
const affordable = computed(() => Math.floor(ai.balance / cost.value))
const current = computed(() => queue.value[index.value])
const pending = (lesson: BatchLesson) => (props.isPending ? props.isPending(lesson) : true)

// Avancement : leçons terminées, plus l'estimation de la leçon en cours.
const now = useTicker(() => phase.value === 'running')
const progress = computed(() => {
  if (phase.value === 'done') return 100
  if (phase.value !== 'running' || !total.value) return 0
  const current = requestStartedAt.value ? estimatePercent((now.value - requestStartedAt.value) / 1000, 'course_lesson') / 100 : 0
  return Math.min(99, Math.round(((index.value + current) / total.value) * 100))
})

const start = async () => {
  if (!props.lessons.length || !ai.canAfford('course_lesson')) return
  clearError()
  queue.value = [...props.lessons]
  index.value = 0
  written.value = 0
  skipped.value = 0
  stopRequested.value = false
  unseen.value = false
  phase.value = 'running'
  endReason.value = 'finished'

  for (; index.value < queue.value.length; index.value++) {
    if (stopRequested.value) { endReason.value = 'stopped'; break }
    if (!ai.canAfford('course_lesson')) { endReason.value = 'credits'; break }
    const lesson = queue.value[index.value]
    // Remplie, supprimée ou changée de type pendant la rédaction : aucun crédit dépensé.
    if (!pending(lesson)) { skipped.value++; continue }
    requestStartedAt.value = Date.now()
    const result = await generate('course_lesson', {
      course: props.course,
      section_title: lesson.sectionTitle,
      lesson_title: lesson.lessonTitle,
      other_lessons: lesson.otherLessons.slice(0, 60),
      notes: notes.value.trim() || undefined,
      language: language.value,
    })
    if (!result) {
      endReason.value = error.value?.code === 'INSUFFICIENT_CREDITS' ? 'credits' : 'error'
      break
    }
    // Remplie ou supprimée pendant que Claude rédigeait : le texte saisi est gardé.
    if (!pending(lesson)) { skipped.value++; continue }
    emit('written', { key: lesson.key, item: lesson, result })
    written.value++
  }
  requestStartedAt.value = 0
  phase.value = 'done'
  if (!props.open) unseen.value = true
}

const stop = () => { stopRequested.value = true }
/** Pendant la rédaction, fermer réduit le panneau : Claude continue. */
const close = () => emit('close')

// Page quittée pendant la rédaction : on s'arrête après la leçon en cours.
onBeforeUnmount(() => { stopRequested.value = true })

// Bouton flottant (panneau réduit)
const floatVisible = computed(() => !props.open && (phase.value === 'running' || unseen.value))
const floatState = computed(() => {
  if (phase.value === 'running') return 'running'
  return endReason.value === 'credits' || endReason.value === 'error' ? 'warn' : 'done'
})
const floatLabel = computed(() => {
  if (phase.value === 'running') return 'Claude rédige les leçons'
  if (floatState.value === 'warn') return 'Rédaction arrêtée'
  return written.value ? 'Leçons rédigées' : 'Rédaction terminée'
})
const floatDetail = computed(() => (phase.value === 'running'
  ? `Leçon ${Math.min(index.value + 1, total.value)} sur ${total.value}`
  : `${written.value} sur ${total.value} · Voir le détail`))

defineExpose({ running: computed(() => phase.value === 'running') })
</script>

<template>
  <AiDialog
    :open="open"
    title="Rédiger toutes les leçons vides avec Claude"
    :busy="phase === 'running'"
    :busy-text="current ? `Leçon « ${current.lessonTitle} » : cela peut prendre jusqu’à une minute par leçon.` : undefined"
    busy-action="course_lesson"
    :busy-key="index"
    :busy-started-at="requestStartedAt"
    size="lg"
    placement="right"
    minimizable
    @close="close"
  >
    <template v-if="phase === 'intro'">
      <p v-if="!lessons.length" class="ai-alert ai-alert--info">
        <i class="bi bi-info-circle" aria-hidden="true"></i>
        <span>Aucune leçon de type texte n’est vide (avec un titre). Ajoutez des leçons « Texte » avec leur titre, puis revenez ici.</span>
      </p>
      <template v-else>
        <p>
          {{ plural(lessons.length, 'leçon') }} de type texte {{ lessons.length > 1 ? 'sont' : 'est' }} encore
          {{ lessons.length > 1 ? 'vides' : 'vide' }}. Claude {{ lessons.length > 1 ? 'les rédige l’une après l’autre' : 'la rédige' }} :
          {{ plural(cost, 'crédit') }} par leçon, soit {{ plural(cost * lessons.length, 'crédit') }} au plus.
        </p>
        <p v-if="affordable < lessons.length" class="ai-alert ai-alert--info">
          <i class="bi bi-wallet2" aria-hidden="true"></i>
          <span>
            <template v-if="affordable === 0">
              Solde insuffisant : il faut {{ plural(cost, 'crédit') }} par leçon, il vous en reste {{ ai.balance }}.
            </template>
            <template v-else>
              Votre solde ({{ plural(ai.balance, 'crédit') }}) permet d’en rédiger {{ affordable }} : la rédaction
              s’arrêtera ensuite, les leçons déjà rédigées restent.
            </template>
            <AiBuyLink />
          </span>
        </p>
        <div class="ai-field">
          <label for="ai-batch-notes">Précisions pour Claude (pour toutes les leçons)</label>
          <textarea id="ai-batch-notes" v-model="notes" rows="3" maxlength="4000"
            placeholder="Ex : Un ton simple, des exemples tirés de la vie en Afrique de l’Ouest."></textarea>
        </div>
        <AiLanguageField id="ai-batch-language" v-model="language" />
        <p class="ai-preview-note">
          <i class="bi bi-info-circle" aria-hidden="true"></i>
          <span>Les textes s’ajoutent dans l’éditeur au fur et à mesure : relisez-les. Les étudiants n’en verront rien avant votre clic sur « Enregistrer le cours ».</span>
        </p>
      </template>
    </template>

    <template v-else-if="phase === 'running'">
      <div class="ai-batch-progress">
        <div class="ai-batch-label">
          <strong>Leçon {{ Math.min(index + 1, total) }} sur {{ total }}</strong>
          <span>{{ plural(written, 'leçon rédigée', 'leçons rédigées') }}</span>
        </div>
        <div class="ai-batch-bar" role="progressbar" :aria-valuenow="progress" aria-valuemin="0" aria-valuemax="100"
          :aria-label="`Leçon ${Math.min(index + 1, total)} sur ${total}`">
          <div class="ai-batch-fill" :style="{ width: `${progress}%` }"></div>
        </div>
        <p v-if="stopRequested" class="ai-batch-stop">Arrêt après la leçon en cours…</p>
        <p class="ai-preview-note ai-batch-hint">
          <i class="bi bi-arrows-angle-contract" aria-hidden="true"></i>
          <span>Vous pouvez réduire ce panneau et continuer à travailler sur le cours : les textes s’ajoutent au fur et à mesure, et la progression reste affichée en bas à droite de l’écran.</span>
        </p>
      </div>
    </template>

    <template v-else>
      <AiErrorAlert v-if="endReason === 'error'" :error="error" />
      <p class="ai-alert" :class="written ? 'ai-alert--success' : 'ai-alert--info'" role="status">
        <i class="bi" :class="written ? 'bi-check-circle-fill' : 'bi-info-circle'" aria-hidden="true"></i>
        <span>
          {{ plural(written, 'leçon rédigée', 'leçons rédigées') }} sur {{ total }}.
          <template v-if="endReason === 'stopped'"> Rédaction arrêtée à votre demande.</template>
          <template v-else-if="endReason === 'credits'"> Rédaction arrêtée : votre solde ne suffit plus.</template>
          <template v-else-if="endReason === 'error'"> Rédaction arrêtée.</template>
          <template v-if="skipped">
            {{ plural(skipped, 'leçon laissée', 'leçons laissées') }} de côté : remplie{{ skipped > 1 ? 's' : '' }} ou
            supprimée{{ skipped > 1 ? 's' : '' }} pendant la rédaction.
          </template>
          <template v-if="written">
            {{ written > 1 ? 'Elles sont' : 'Elle est' }} dans l’éditeur : relisez-{{ written > 1 ? 'les' : 'la' }},
            puis cliquez sur « Enregistrer le cours ».
          </template>
          <template v-if="endReason === 'credits'"> <AiBuyLink /></template>
        </span>
      </p>
    </template>

    <template #footer>
      <template v-if="phase === 'intro'">
        <button type="button" class="ai-btn-light" @click="close">Annuler</button>
        <button v-if="lessons.length" type="button" class="ai-btn-main" :disabled="!ai.canAfford('course_lesson')" @click="start">
          <i class="bi bi-send" aria-hidden="true"></i>
          Rédiger {{ lessons.length > 1 ? `les ${lessons.length} leçons` : 'la leçon' }}
          <span class="ai-btn-cost">{{ plural(cost, 'crédit') }} par leçon</span>
        </button>
      </template>
      <template v-else-if="phase === 'running'">
        <button type="button" class="ai-btn-light" :disabled="stopRequested" @click="stop">
          <i class="bi bi-stop-circle" aria-hidden="true"></i> Arrêter
        </button>
        <button type="button" class="ai-btn-main" @click="close">
          <i class="bi bi-arrows-angle-contract" aria-hidden="true"></i> Réduire et continuer
        </button>
      </template>
      <button v-else type="button" class="ai-btn-main" @click="close">Fermer</button>
    </template>
  </AiDialog>

  <AiFloatingProgress
    :visible="floatVisible"
    :percent="progress"
    :state="floatState"
    :label="floatLabel"
    :detail="floatDetail"
    @open="emit('reopen')"
  />
</template>

<style scoped>
.ai-batch-progress { padding: 4px 0; }
.ai-batch-label {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 6px;
  margin-bottom: 8px;
  font-size: 0.92rem;
  color: #1a2332;
}
.ai-batch-label span { color: #6b7280; font-size: 0.85rem; }
.ai-batch-bar { height: 10px; border-radius: 10px; background: #ede9fe; overflow: hidden; }
.ai-batch-fill { height: 100%; border-radius: 10px; background: #6d28d9; transition: width 0.3s ease; }
.ai-batch-stop { margin: 10px 0 0; color: #6b7280; font-size: 0.85rem; }
.ai-batch-hint { margin: 16px 0 0; }
</style>
