<script setup lang="ts">
// Solde insuffisant pour l'action d'une fenêtre : explication et lien d'achat.
import { computed } from 'vue'
import { useAiStore } from '../../stores/aiAssistant'
import { plural } from '../../services/ui/plural'
import type { AiActionKey } from '../../services/api/ai'
import AiBuyLink from './AiBuyLink.vue'

const props = defineProps<{ action: AiActionKey }>()
const ai = useAiStore()
const cost = computed(() => ai.cost(props.action))
</script>

<template>
  <div v-if="!ai.canAfford(action)" class="ai-alert ai-alert--info" role="status">
    <i class="bi bi-wallet2" aria-hidden="true"></i>
    <span>
      Solde insuffisant : il faut {{ plural(cost, 'crédit') }}, il vous en reste {{ ai.balance }}.
      <AiBuyLink />
    </span>
  </div>
</template>
