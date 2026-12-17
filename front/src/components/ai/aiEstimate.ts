// Avancement estimé d'une demande à Claude. Claude ne dit pas où il en est : la
// progression suit la durée habituelle de l'action (elle ralentit sans jamais
// atteindre la fin). Partagé par la barre de la fenêtre (AiProgress) et par le
// bouton flottant affiché quand la fenêtre est réduite (AiFloatingProgress).
import { onBeforeUnmount, ref, watch } from 'vue'

/** Durée habituelle, en secondes. */
const EXPECTED_SECONDS: Record<string, number> = {
  course_plan: 45,
  course_lesson: 50,
  course_quiz: 35,
  section_edit: 35,
  article: 50,
  field_edit: 12,
  photo_import: 6,
}

export const expectedSeconds = (action: string): number => EXPECTED_SECONDS[action] ?? 40

/** 0 → 95 % : environ 82 % à la durée habituelle, 90 % à une fois et demie. */
export const estimatePercent = (elapsedSeconds: number, action: string): number => {
  const expected = expectedSeconds(action)
  return Math.max(3, Math.min(95, Math.round(95 * (1 - Math.exp(-Math.max(0, elapsedSeconds) / (expected / 2))))))
}

/** Heure courante, mise à jour toutes les 0,5 s tant que `active()` est vrai. */
export function useTicker(active: () => boolean = () => true) {
  const now = ref(Date.now())
  let timer: ReturnType<typeof setInterval> | null = null
  const stop = () => {
    if (timer) clearInterval(timer)
    timer = null
  }
  watch(active, (on) => {
    if (!on) return stop()
    now.value = Date.now()
    if (!timer) timer = setInterval(() => { now.value = Date.now() }, 500)
  }, { immediate: true })
  onBeforeUnmount(stop)
  return now
}
