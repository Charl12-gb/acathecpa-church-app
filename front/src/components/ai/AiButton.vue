<script setup lang="ts">
// Bouton d'une action de Claude, avec son coût (« 2 crédits »). Absent si
// l'assistant n'est pas configuré ou si la personne n'y a pas droit ; désactivé,
// avec l'explication et le lien d'achat, si le solde ne suffit pas.
import { computed } from 'vue'
import { useAiStore } from '../../stores/aiAssistant'
import { plural } from '../../services/ui/plural'
import type { AiActionKey } from '../../services/api/ai'
import AiBuyLink from './AiBuyLink.vue'

const props = withDefaults(defineProps<{
  action: AiActionKey
  label: string
  icon?: string
  /** Autre raison d'attendre (« Donnez d'abord un titre à la leçon. »). */
  disabledReason?: string | null
  busy?: boolean
  size?: 'sm' | 'md'
  /** Explication du solde insuffisant sous le bouton (sinon : infobulle seulement). */
  explain?: boolean
}>(), {
  icon: 'bi-stars',
  disabledReason: null,
  busy: false,
  size: 'md',
  explain: true,
})

const emit = defineEmits<{ (e: 'click'): void }>()

const ai = useAiStore()
const visible = computed(() => (props.action === 'cover_photo' ? ai.photosAvailable : ai.available))
const cost = computed(() => ai.cost(props.action))
const insufficient = computed(() => !ai.canAfford(props.action))
const disabled = computed(() => props.busy || insufficient.value || !!props.disabledReason)

const insufficientText = computed(() =>
  `Solde insuffisant : il faut ${plural(cost.value, 'crédit')}, il vous en reste ${ai.balance}.`)
const tooltip = computed(() => {
  if (insufficient.value) return `${insufficientText.value} Achetez des crédits pour continuer.`
  return props.disabledReason || undefined
})
</script>

<template>
  <span v-if="visible" class="ai-action" :class="`ai-action--${size}`" :title="tooltip">
    <button
      type="button"
      class="ai-action-btn"
      :disabled="disabled"
      @click="emit('click')"
    >
      <span v-if="busy" class="ai-action-spinner" aria-hidden="true"></span>
      <i v-else class="bi" :class="icon" aria-hidden="true"></i>
      <span class="ai-action-label">{{ label }}</span>
      <span class="ai-action-cost">{{ plural(cost, 'crédit') }}</span>
    </button>
    <small v-if="explain && insufficient" class="ai-action-hint">
      {{ insufficientText }} <AiBuyLink />
    </small>
    <small v-else-if="explain && disabledReason" class="ai-action-hint">{{ disabledReason }}</small>
  </span>
</template>

<style scoped lang="scss">
$ai: #6d28d9;
$ai-soft: #f3f0ff;

.ai-action {
  display: inline-flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  max-width: 100%;
}
.ai-action-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  max-width: 100%;
  padding: 8px 14px;
  border: 1px solid rgba($ai, 0.35);
  border-radius: 10px;
  background: $ai-soft;
  color: $ai;
  font-size: 0.84rem;
  font-weight: 600;
  line-height: 1.2;
  text-align: left;
  cursor: pointer;
  transition: background 0.15s, color 0.15s;
  &:hover:not(:disabled) { background: $ai; color: #fff; }
  &:hover:not(:disabled) .ai-action-cost { background: rgba(255, 255, 255, 0.22); color: #fff; }
  &:focus-visible { outline: 3px solid rgba($ai, 0.35); outline-offset: 2px; }
  &:disabled { opacity: 0.55; cursor: not-allowed; }
}
.ai-action-cost {
  flex-shrink: 0;
  padding: 1px 8px;
  border-radius: 20px;
  background: #fff;
  color: $ai;
  font-size: 0.72rem;
  font-weight: 700;
  white-space: nowrap;
}
.ai-action-hint {
  font-size: 0.76rem;
  color: #6b7280;
  line-height: 1.35;
}
.ai-action-spinner {
  width: 14px;
  height: 14px;
  border: 2px solid rgba($ai, 0.25);
  border-top-color: $ai;
  border-radius: 50%;
  animation: ai-action-spin 0.8s linear infinite;
}
@keyframes ai-action-spin { to { transform: rotate(360deg); } }

.ai-action--sm .ai-action-btn {
  gap: 5px;
  padding: 4px 9px;
  border-radius: 8px;
  font-size: 0.76rem;
}
.ai-action--sm .ai-action-cost { padding: 0 6px; font-size: 0.68rem; }
</style>
