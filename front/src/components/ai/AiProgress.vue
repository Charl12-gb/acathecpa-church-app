<script setup lang="ts">
// Progression pendant que Claude travaille. Claude ne dit pas où il en est :
// la barre suit la durée habituelle de l'action (elle ralentit sans jamais
// atteindre la fin), les étapes changent avec le temps écoulé, et le temps
// écoulé est affiché tel quel. La fenêtre se ferme dès que la réponse arrive.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = withDefaults(defineProps<{
  /** Action de Claude (durée habituelle et libellés), ou « photo_import ». */
  action?: string
  /** Phrase sous la barre (conseil, ou nom de la leçon en cours). */
  hint?: string
  /** Change à chaque nouvelle demande (ex. leçon suivante) : la barre repart de zéro. */
  runKey?: string | number
}>(), {
  action: '',
  hint: '',
  runKey: 0,
})

/** Durée habituelle, en secondes. */
const EXPECTED: Record<string, number> = {
  course_plan: 45,
  course_lesson: 50,
  course_quiz: 35,
  section_edit: 35,
  article: 50,
  field_edit: 12,
  photo_import: 6,
}

const WRITING: Record<string, string> = {
  course_plan: 'Claude construit le plan : titre, objectifs, sections et leçons…',
  course_lesson: 'Claude rédige la leçon…',
  course_quiz: 'Claude prépare les questions et leurs réponses…',
  section_edit: 'Claude retravaille la section…',
  article: 'Claude rédige l’article…',
  field_edit: 'Claude retouche le texte…',
}

const started = ref(Date.now())
const now = ref(Date.now())
let timer: ReturnType<typeof setInterval> | null = null

const restart = () => {
  started.value = Date.now()
  now.value = started.value
}
onMounted(() => {
  restart()
  timer = setInterval(() => { now.value = Date.now() }, 500)
})
onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})
watch(() => props.runKey, restart)

const elapsed = computed(() => Math.max(0, (now.value - started.value) / 1000))
const expected = computed(() => EXPECTED[props.action] ?? 40)
const ratio = computed(() => elapsed.value / expected.value)

// 0 → 95 % : environ 82 % à la durée habituelle, 90 % à une fois et demie.
const percent = computed(() =>
  Math.max(3, Math.min(95, Math.round(95 * (1 - Math.exp(-elapsed.value / (expected.value / 2)))))))

const phase = computed(() => {
  if (props.action === 'photo_import') return 'Import de la photo sur le site…'
  if (ratio.value < 0.1) return 'Envoi de votre demande à Claude…'
  if (ratio.value < 0.8) return WRITING[props.action] ?? 'Claude rédige…'
  if (ratio.value < 1.4) return 'Claude relit et met en forme sa proposition…'
  return 'C’est un peu plus long que d’habitude : Claude termine, merci de patienter.'
})

const elapsedLabel = computed(() => {
  const total = Math.floor(elapsed.value)
  if (total < 60) return `${total} s`
  const minutes = Math.floor(total / 60)
  const seconds = String(total % 60).padStart(2, '0')
  return `${minutes} min ${seconds} s`
})
</script>

<template>
  <div class="ai-progress" role="status">
    <div class="ai-progress-head">
      <span class="ai-progress-spinner" aria-hidden="true"></span>
      <span class="ai-progress-phase" aria-live="polite">{{ phase }}</span>
      <span class="ai-progress-time" aria-hidden="true">{{ elapsedLabel }}</span>
    </div>
    <div class="ai-progress-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100"
      :aria-valuenow="percent" :aria-valuetext="phase" aria-label="Progression de Claude">
      <div class="ai-progress-fill" :style="{ width: `${percent}%` }"></div>
    </div>
    <p v-if="hint" class="ai-progress-hint">{{ hint }}</p>
  </div>
</template>

<style scoped lang="scss">
$ai: #6d28d9;
$ai-soft: #f3f0ff;
$gray: #6b7280;

.ai-progress {
  margin-bottom: 16px;
  padding: 14px 16px;
  border-radius: 12px;
  background: $ai-soft;
  color: $ai;
}
.ai-progress-head {
  display: flex;
  align-items: center;
  gap: 10px;
  font-weight: 600;
  font-size: 0.9rem;
}
.ai-progress-phase { flex: 1; min-width: 0; }
.ai-progress-time {
  flex-shrink: 0;
  font-variant-numeric: tabular-nums;
  font-size: 0.82rem;
  font-weight: 500;
  color: $gray;
}
.ai-progress-spinner {
  flex-shrink: 0;
  width: 16px;
  height: 16px;
  border: 2px solid rgba($ai, 0.25);
  border-top-color: $ai;
  border-radius: 50%;
  animation: ai-progress-spin 0.8s linear infinite;
}
.ai-progress-bar {
  position: relative;
  height: 8px;
  margin-top: 10px;
  border-radius: 8px;
  background: rgba($ai, 0.15);
  overflow: hidden;
}
.ai-progress-fill {
  position: relative;
  height: 100%;
  border-radius: 8px;
  background: $ai;
  transition: width 0.5s linear;
  overflow: hidden;
  // Reflet qui passe sur la partie remplie : la barre « vit » même quand elle ralentit.
  &::after {
    content: '';
    position: absolute;
    inset: 0;
    background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.45), transparent);
    transform: translateX(-100%);
    animation: ai-progress-shine 1.6s ease-in-out infinite;
  }
}
.ai-progress-hint {
  margin: 8px 0 0;
  font-size: 0.8rem;
  font-weight: 500;
  color: $gray;
}
@keyframes ai-progress-spin { to { transform: rotate(360deg); } }
@keyframes ai-progress-shine { to { transform: translateX(100%); } }

@media (prefers-reduced-motion: reduce) {
  .ai-progress-spinner { animation-duration: 2s; }
  .ai-progress-fill { transition: none; &::after { animation: none; } }
}
</style>
