// Transforme une erreur d'appel à l'API en message lisible, en français.
// Ne jamais afficher error.message d'axios (« Request failed with status code 400 »).
import axios from 'axios'

/** Libellés français des champs les plus courants ; chaque page peut compléter. */
const DEFAULT_FIELD_LABELS: Record<string, string> = {
  email: 'Email',
  password: 'Mot de passe',
  new_password: 'Nouveau mot de passe',
  current_password: 'Mot de passe actuel',
  name: 'Nom',
  phone: 'Téléphone',
  country: 'Pays',
  birthdate: 'Date de naissance',
  title: 'Titre',
  description: 'Description',
  price: 'Prix',
  role: 'Rôle',
  role_id: 'Rôle',
  url: 'Lien',
  video_url: 'Lien de la vidéo',
  linkedin: 'LinkedIn',
  scheduled_at: 'Date de la session',
  specialization: 'Spécialisation',
}

/** Messages bruts (anglais ou génériques de Django) remplacés par un texte clair. */
const KNOWN_MESSAGES: Array<[RegExp, string]> = [
  [/inactive user/i, 'Ce compte est désactivé. Contactez l’administration.'],
  [/user avec ce champ email existe déjà/i, 'Un compte existe déjà avec cette adresse email.'],
  [/user avec ce champ phone existe déjà/i, 'Un compte existe déjà avec ce numéro de téléphone.'],
  [/category avec ce champ name existe déjà/i, 'Cette catégorie existe déjà.'],
  [/avec ce champ .* existe déjà/i, 'Cette valeur est déjà utilisée.'],
  [/not authorized to modify this course/i, 'Vous n’êtes pas autorisé à modifier ce cours.'],
  [/not authorized/i, 'Vous n’êtes pas autorisé à effectuer cette action.'],
  [/authentication credentials were not provided/i, 'Votre session a expiré. Reconnectez-vous.'],
  [/you do not have permission/i, 'Vous n’avez pas les droits nécessaires pour cette action.'],
  [/request was throttled/i, 'Trop de tentatives. Réessayez dans quelques minutes.'],
  [/not found/i, 'Élément introuvable.'],
]

export function translateApiMessage(message: string): string {
  for (const [pattern, replacement] of KNOWN_MESSAGES) {
    if (pattern.test(message)) return replacement
  }
  return message
}

function flatten(value: unknown): string[] {
  if (value == null) return []
  if (typeof value === 'string') return [value]
  if (Array.isArray(value)) return value.flatMap(flatten)
  if (typeof value === 'object') return Object.values(value as Record<string, unknown>).flatMap(flatten)
  return [String(value)]
}

/**
 * Message à afficher pour une erreur d'API.
 * - erreurs par champ (DRF) : « Email : Un compte existe déjà avec cette adresse email. »
 * - `detail` : traduit si c'est un message connu
 * - pas de réponse : problème de connexion ; 429 : trop de tentatives
 */
export function getApiErrorMessage(
  error: unknown,
  fallback = 'Une erreur est survenue. Réessayez dans un instant.',
  fieldLabels: Record<string, string> = {},
): string {
  if (!axios.isAxiosError(error)) return fallback
  if (!error.response) return 'Impossible de joindre le serveur. Vérifiez votre connexion internet.'

  const { status, data } = error.response
  if (status === 429) {
    // Le serveur indique souvent le temps d'attente : on le garde.
    const detail = (data as { detail?: unknown } | null)?.detail
    return typeof detail === 'string' ? translateApiMessage(detail) : 'Trop de tentatives. Réessayez dans quelques minutes.'
  }
  if (status >= 500) return fallback

  if (typeof data === 'string') return fallback
  if (data && typeof data === 'object') {
    const body = data as Record<string, unknown>
    if (typeof body.detail === 'string') return translateApiMessage(body.detail)
    if (typeof body.message === 'string') return translateApiMessage(body.message)

    const labels = { ...DEFAULT_FIELD_LABELS, ...fieldLabels }
    const parts: string[] = []
    for (const [field, value] of Object.entries(body)) {
      const messages = flatten(value).map(translateApiMessage)
      if (!messages.length) continue
      const text = messages.join(' ')
      if (field === 'non_field_errors' || field === 'detail') parts.push(text)
      else parts.push(`${labels[field] ?? field} : ${text}`)
    }
    if (parts.length) return parts.join('\n')
  }
  if (status === 403) return 'Vous n’avez pas les droits nécessaires pour cette action.'
  if (status === 404) return 'Élément introuvable.'
  return fallback
}

/** Erreurs par champ, pour les afficher sous chaque champ d'un formulaire. */
export function getApiFieldErrors(error: unknown): Record<string, string> {
  if (!axios.isAxiosError(error) || !error.response) return {}
  const data = error.response.data
  if (!data || typeof data !== 'object' || Array.isArray(data)) return {}
  const result: Record<string, string> = {}
  for (const [field, value] of Object.entries(data as Record<string, unknown>)) {
    if (field === 'detail' || field === 'non_field_errors') continue
    const messages = flatten(value).map(translateApiMessage)
    if (messages.length) result[field] = messages.join(' ')
  }
  return result
}
