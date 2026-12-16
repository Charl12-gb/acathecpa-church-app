// Solde de crédits et coûts de l'assistant IA, partagés par les éditeurs et la
// page « Mes crédits IA ». Relu après chaque action et après un achat.
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import axios from 'axios'
import { useAuthStore } from './auth'
import { getAiAccount, type AiAccount, type AiActionKey } from '../services/api/ai'

export type AiAccountState = 'idle' | 'loading' | 'ready' | 'forbidden' | 'error'

export const useAiStore = defineStore('aiAssistant', () => {
  const account = ref<AiAccount | null>(null)
  const state = ref<AiAccountState>('idle')
  // Compte pour lequel le solde a été lu (une autre personne peut se connecter).
  const loadedFor = ref<number | null>(null)
  let request: Promise<void> | null = null

  const currentUserId = () => useAuthStore().user?.id ?? null

  const load = async (force = false): Promise<void> => {
    const userId = currentUserId()
    if (!userId) {
      account.value = null
      state.value = 'idle'
      return
    }
    if (!force && loadedFor.value === userId && state.value === 'ready') return
    if (request) return request
    // Simple relecture du solde de la même personne : les boutons et les fenêtres
    // de Claude restent affichés pendant ce temps (une fenêtre ouverte, avec sa
    // consigne ou sa proposition déjà payée, ne doit jamais disparaître).
    const rereading = loadedFor.value === userId && state.value === 'ready' && account.value !== null
    if (!rereading) {
      if (loadedFor.value !== userId) account.value = null
      state.value = 'loading'
    }
    request = (async () => {
      try {
        account.value = await getAiAccount()
        state.value = 'ready'
      } catch (error) {
        // 403 : pas le droit d'utiliser l'assistant (aucun bouton IA).
        if (axios.isAxiosError(error) && error.response?.status === 403) {
          account.value = null
          state.value = 'forbidden'
        } else if (!rereading) {
          account.value = null
          state.value = 'error'
        }
        // Relecture en échec : on garde le dernier solde connu.
      } finally {
        loadedFor.value = userId
        request = null
      }
    })()
    return request
  }

  /** Relit le solde (après un achat, ou une erreur 402). */
  const refresh = () => load(true)

  /** Boutons IA visibles : droit accordé et assistant configuré sur le serveur. */
  const available = computed(() => state.value === 'ready' && !!account.value?.configured)
  const photosAvailable = computed(() => available.value && !!account.value?.photos_configured)
  const balance = computed(() => account.value?.balance ?? 0)

  /** Coût d'une action (au moins 1 crédit : rien n'est gratuit). */
  const cost = (action: AiActionKey): number => Math.max(1, account.value?.costs?.[action] ?? 1)
  const canAfford = (action: AiActionKey, times = 1): boolean => balance.value >= cost(action) * times

  /** Solde renvoyé par l'API après une action. */
  const setBalance = (value: number | null | undefined) => {
    if (account.value && typeof value === 'number' && Number.isFinite(value)) account.value.balance = value
  }

  /** L'API dit que l'assistant n'est plus configuré (503) : les boutons disparaissent. */
  const markUnavailable = () => {
    if (account.value) account.value.configured = false
  }

  const reset = () => {
    account.value = null
    state.value = 'idle'
    loadedFor.value = null
  }

  return {
    account, state, available, photosAvailable, balance,
    load, refresh, cost, canAfford, setBalance, markUnavailable, reset,
  }
})
