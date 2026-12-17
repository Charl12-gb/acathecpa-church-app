<script setup lang="ts">
// Bouton flottant en bas à droite quand le panneau de Claude est réduit : pourcentage
// de progression pendant la rédaction, puis « prêt » ou « arrêté ». Un clic rouvre
// le panneau. La fin (ou l'arrêt) est annoncée aux lecteurs d'écran.
import { computed } from 'vue'

const props = withDefaults(defineProps<{
  visible: boolean
  /** 0 à 100. */
  percent: number
  state: 'running' | 'done' | 'warn'
  /** Ex. « Claude rédige les leçons ». */
  label: string
  /** Ex. « Leçon 3 sur 12 ». */
  detail?: string
  /** Remonté au-dessus d'un autre bouton flottant de la page (ex. l'aperçu de l'article). */
  raised?: boolean
}>(), { detail: '', raised: false })

const emit = defineEmits<{ (e: 'open'): void }>()

const RADIUS = 20
const CIRCUMFERENCE = 2 * Math.PI * RADIUS
const value = computed(() => Math.min(100, Math.max(0, Math.round(props.percent))))
const dash = computed(() => `${(value.value / 100) * CIRCUMFERENCE} ${CIRCUMFERENCE}`)
const percentLabel = computed(() => `${value.value} %`)
const ariaLabel = computed(() => {
  const parts = [props.label]
  if (props.state === 'running') parts.push(percentLabel.value)
  if (props.detail) parts.push(props.detail)
  return `${parts.join(' · ')}. Afficher le panneau.`
})
// Annonce aux lecteurs d'écran : seulement la fin ou l'arrêt (pas chaque pourcentage).
const announce = computed(() => (props.visible && props.state !== 'running' ? `${props.label}. ${props.detail}` : ''))
</script>

<template>
  <Teleport to="body">
    <Transition name="ai-float">
      <button
        v-if="visible"
        type="button"
        class="ai-float"
        :class="[`ai-float--${state}`, { 'ai-float--raised': raised }]"
        :aria-label="ariaLabel"
        @click="emit('open')"
      >
        <span class="ai-float-ring" aria-hidden="true">
          <svg viewBox="0 0 48 48" width="48" height="48">
            <circle class="ai-float-track" cx="24" cy="24" :r="RADIUS" />
            <circle class="ai-float-value" cx="24" cy="24" :r="RADIUS" :stroke-dasharray="dash" transform="rotate(-90 24 24)" />
          </svg>
          <span v-if="state === 'running'" class="ai-float-percent">{{ percentLabel }}</span>
          <i v-else-if="state === 'done'" class="bi bi-check-lg ai-float-icon"></i>
          <i v-else class="bi bi-exclamation-lg ai-float-icon"></i>
        </span>
        <span class="ai-float-text" aria-hidden="true">
          <strong>{{ label }}</strong>
          <span v-if="detail">{{ detail }}</span>
        </span>
      </button>
    </Transition>
    <span class="visually-hidden" role="status" aria-live="polite">{{ announce }}</span>
  </Teleport>
</template>

<style scoped lang="scss">
$ai: #6d28d9;
$green: #16a34a;
$amber: #b45309;

.ai-float {
  position: fixed;
  right: 24px;
  bottom: 24px;
  z-index: 1060; // au-dessus de la page, sous les fenêtres
  display: flex;
  align-items: center;
  gap: 10px;
  max-width: min(320px, calc(100vw - 32px));
  padding: 6px 16px 6px 6px;
  border: 1px solid rgba($ai, 0.25);
  border-radius: 999px;
  background: #fff;
  color: #1a2332;
  text-align: left;
  box-shadow: 0 12px 32px -8px rgba(15, 23, 42, 0.35), 0 2px 6px rgba(15, 23, 42, 0.08);
  cursor: pointer;
  transition: transform 0.2s ease, box-shadow 0.2s ease;
  &:hover { transform: translateY(-2px); box-shadow: 0 16px 36px -8px rgba(15, 23, 42, 0.4); }
  &:focus-visible { outline: 3px solid rgba($ai, 0.45); outline-offset: 3px; }
  &--raised { bottom: 92px; }
}
.ai-float-ring {
  position: relative;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  width: 48px;
  height: 48px;
  svg { position: absolute; inset: 0; }
}
.ai-float-track { fill: #f5f3ff; stroke: #ede9fe; stroke-width: 4; }
.ai-float-value {
  fill: none;
  stroke: $ai;
  stroke-width: 4;
  stroke-linecap: round;
  transition: stroke-dasharray 0.5s ease;
}
.ai-float-percent {
  position: relative;
  font-size: 0.72rem;
  font-weight: 800;
  color: $ai;
  white-space: nowrap;
}
.ai-float-icon { position: relative; font-size: 1.3rem; }
.ai-float-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.25;
  strong { font-size: 0.86rem; font-weight: 700; }
  span { font-size: 0.78rem; color: #6b7280; }
  strong, span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
}
.ai-float--done {
  border-color: rgba($green, 0.35);
  .ai-float-track { fill: #ecfdf5; stroke: #d1fae5; }
  .ai-float-value { stroke: $green; }
  .ai-float-icon { color: $green; }
}
.ai-float--warn {
  border-color: rgba($amber, 0.35);
  .ai-float-track { fill: #fffbeb; stroke: #fef3c7; }
  .ai-float-value { stroke: $amber; }
  .ai-float-icon { color: $amber; }
}

.ai-float-enter-active,
.ai-float-leave-active { transition: opacity 0.2s ease, transform 0.2s ease; }
.ai-float-enter-from,
.ai-float-leave-to { opacity: 0; transform: translateY(12px); }

@media (max-width: 575.98px) {
  .ai-float { right: 16px; bottom: 16px; padding-right: 14px; }
  .ai-float--raised { bottom: 72px; }
}
@media (prefers-reduced-motion: reduce) {
  .ai-float, .ai-float-value, .ai-float-enter-active, .ai-float-leave-active { transition: none; }
}
</style>
