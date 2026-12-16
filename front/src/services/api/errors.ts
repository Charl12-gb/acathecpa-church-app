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

/**
 * Messages génériques de l'API (« Ce champ est obligatoire. »…) : seuls, ils ne disent
 * pas de quel champ il s'agit ; on les fait précéder du nom français du champ, s'il est connu.
 */
const GENERIC_MESSAGES = [
  /^ce champ /i,
  /^assurez-vous /i,
  /^(un|une) (nombre|valeur|entier|date|heure|adresse|liste|dictionnaire)/i,
  /^saisissez /i,
  /^entrez /i,
  /n.est pas un choix valide/i,
  /^type incorrect/i,
  /^(la date|l.heure|la durée) .*format/i,
  /^aucun fichier/i,
  /^le fichier soumis/i,
]

const isGeneric = (message: string) => GENERIC_MESSAGES.some(pattern => pattern.test(message.trim()))

/** Indices d'une trace ou d'une page technique : jamais affichées telles quelles. */
const TECHNICAL_TEXT = /[<>{}[\]]|\bat \w+\.|error|errno|\b(traceback|exception|null|none|undefined)\b|file "|line \d+|https?:\/\//i
/** Mots ou lettres typiques du français. */
const FRENCH_HINT = /[àâçéèêëîïôûùüœ]|\b(le|la|les|de|des|du|un|une|pour|pas|est|vous|votre|vos|nous|plus|dans|avec)\b/i

/**
 * Message d'une erreur serveur (5xx) qu'on peut montrer tel quel : une vraie phrase
 * française (« Le service de paiement ne répond pas pour le moment. Réessayez… »),
 * pas une page HTML, une trace technique ou un message anglais.
 */
export function isDisplayableServerMessage(text: unknown): text is string {
  if (typeof text !== 'string') return false
  const message = text.trim()
  if (message.length < 10 || message.length > 300 || message.includes('\n')) return false
  if (TECHNICAL_TEXT.test(message)) return false
  return /^[A-ZÀÂÇÉÈÊËÎÏÔÛÙÜŒ«]/.test(message) && /[.!?…»]$/.test(message) && FRENCH_HINT.test(message)
}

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
 * - erreurs par champ (DRF) : le message seul (« Un compte existe déjà avec cette adresse
 *   email. »), jamais le nom technique du champ ; un message générique (« Ce champ est
 *   obligatoire. ») est précédé du nom français du champ s'il est connu (« Titre : … »)
 * - `detail` : traduit si c'est un message connu
 * - pas de réponse : problème de connexion ; 429 : trop de tentatives
 * - 5xx : le texte de secours, ou `detail` si c'est une phrase française lisible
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
  if (status >= 500) {
    // Panne ou service indisponible : le texte de secours, sauf si l'API a donné une
    // explication utile en français (ex. 503 « Le service de paiement ne répond pas… »).
    const detail = data && typeof data === 'object' ? (data as { detail?: unknown }).detail : undefined
    return isDisplayableServerMessage(detail) ? detail.trim() : fallback
  }

  if (typeof data === 'string') return fallback
  if (data && typeof data === 'object') {
    const body = data as Record<string, unknown>
    if (typeof body.detail === 'string') return translateApiMessage(body.detail)
    if (typeof body.message === 'string') return translateApiMessage(body.message)

    const labels = { ...DEFAULT_FIELD_LABELS, ...fieldLabels }
    const parts: string[] = []
    for (const [field, value] of Object.entries(body)) {
      if (field === 'code') continue // code technique joint à certains messages
      const messages = flatten(value).map(translateApiMessage)
      if (!messages.length) continue
      const label = field === 'non_field_errors' || field === 'detail' ? undefined : labels[field]
      for (const text of messages) {
        const line = label && isGeneric(text) ? `${label} : ${text}` : text
        if (!parts.includes(line)) parts.push(line)
      }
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
    if (field === 'detail' || field === 'non_field_errors' || field === 'code') continue
    const messages = flatten(value).map(translateApiMessage)
    if (messages.length) result[field] = messages.join(' ')
  }
  return result
}
