// Une demande à Claude : attente (pas de double clic), solde mis à jour, erreurs
// de l'API expliquées (402 solde insuffisant, 422 refus, 502 / 503…).
import { ref } from 'vue'
import { useAiStore } from '../../stores/aiAssistant'
import {
  aiErrorInfo,
  generateWithAi,
  type AiErrorInfo,
  type AiGenerateAction,
  type AiGenerateMap,
} from '../../services/api/ai'

export function useAiRequest() {
  const ai = useAiStore()
  const running = ref(false)
  const error = ref<AiErrorInfo | null>(null)

  /** Erreur d'une demande : solde et disponibilité de l'assistant mis à jour. */
  const handleError = (err: unknown, fallback?: string): AiErrorInfo => {
    const info = aiErrorInfo(err, fallback)
    if (info.code === 'INSUFFICIENT_CREDITS') {
      if (typeof info.balance === 'number') ai.setBalance(info.balance)
      else void ai.refresh()
    }
    if (info.code === 'AI_NOT_CONFIGURED') ai.markUnavailable()
    error.value = info
    return info
  }

  /** Résultat de Claude, ou null (l'erreur est dans `error`). */
  const generate = async <A extends AiGenerateAction>(
    action: A,
    input: AiGenerateMap[A][0],
  ): Promise<AiGenerateMap[A][1] | null> => {
    if (running.value) return null
    running.value = true
    error.value = null
    try {
      const response = await generateWithAi(action, input)
      ai.setBalance(response.balance)
      return response.result
    } catch (err) {
      handleError(err)
      return null
    } finally {
      running.value = false
    }
  }

  const clearError = () => { error.value = null }

  return { running, error, generate, handleError, clearError }
}
