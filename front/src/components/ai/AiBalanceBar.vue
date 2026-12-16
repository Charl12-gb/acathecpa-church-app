<script setup lang="ts">
// Rappel du solde dans un éditeur : « Solde : 18 crédits · Acheter des crédits ».
// Relu quand la fenêtre revient au premier plan (achat fait dans un autre onglet).
import { onBeforeUnmount, onMounted } from 'vue'
import { useAiStore } from '../../stores/aiAssistant'
import { plural } from '../../services/ui/plural'
import AiBuyLink from './AiBuyLink.vue'

const ai = useAiStore()

let lastRefresh = Date.now()
const onFocus = () => {
  if (document.visibilityState !== 'visible' || Date.now() - lastRefresh < 15_000) return
  lastRefresh = Date.now()
  void ai.refresh()
}
onMounted(() => {
  void ai.load()
  window.addEventListener('focus', onFocus)
  document.addEventListener('visibilitychange', onFocus)
})
onBeforeUnmount(() => {
  window.removeEventListener('focus', onFocus)
  document.removeEventListener('visibilitychange', onFocus)
})
</script>

<template>
  <div v-if="ai.available" class="ai-balance" role="status">
    <span class="ai-balance-icon" aria-hidden="true"><i class="bi bi-stars"></i></span>
    <span class="ai-balance-text">
      <strong>Rédaction avec Claude</strong>
      <span class="ai-balance-sep" aria-hidden="true">·</span>
      <span>Solde : <strong class="ai-balance-value">{{ plural(ai.balance, 'crédit') }}</strong></span>
      <span class="ai-balance-sep" aria-hidden="true">·</span>
      <AiBuyLink />
    </span>
    <span v-if="ai.balance === 0" class="ai-balance-empty">
      Les boutons de Claude restent inactifs tant que vous n’avez pas de crédits.
    </span>
  </div>
</template>

<style scoped lang="scss">
$ai: #6d28d9;
$ai-soft: #f3f0ff;

.ai-balance {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 12px;
  margin-bottom: 20px;
  padding: 10px 16px;
  border: 1px solid rgba($ai, 0.22);
  border-radius: 12px;
  background: $ai-soft;
  color: #3b2a63;
  font-size: 0.86rem;
}
.ai-balance-icon {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 8px;
  background: #fff;
  color: $ai;
}
.ai-balance-text {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 8px;
}
.ai-balance-sep { color: rgba($ai, 0.5); }
.ai-balance-value { color: $ai; }
.ai-balance-empty {
  flex-basis: 100%;
  font-size: 0.78rem;
  color: #6b7280;
}
</style>
