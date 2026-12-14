// Images par défaut (locales, sans service externe) et libellés des formats de contenu.

export type PlaceholderKind = 'course' | 'article' | 'podcast'

export const PLACEHOLDER_IMAGES: Record<PlaceholderKind, string> = {
  course: '/images/placeholder-course.svg',
  article: '/images/placeholder-article.svg',
  podcast: '/images/placeholder-podcast.svg',
}

/** L'URL de l'image, ou l'image par défaut si elle est vide. */
export function imageOrPlaceholder(url: string | null | undefined, kind: PlaceholderKind): string {
  return url && url.trim() ? url : PLACEHOLDER_IMAGES[kind]
}

/** À brancher sur @error d'une <img> : remplace une image cassée par l'image par défaut. */
export function fallbackImage(kind: PlaceholderKind) {
  return (event: Event) => {
    const img = event.target as HTMLImageElement | null
    if (!img) return
    const placeholder = PLACEHOLDER_IMAGES[kind]
    if (!img.src.endsWith(placeholder)) img.src = placeholder
  }
}

const FORMAT_LABELS: Record<string, string> = {
  text: 'Texte',
  audio: 'Audio',
  video: 'Vidéo',
  pdf: 'PDF',
}

/** « text » → « Texte », « audio » → « Audio »… */
export function formatLabel(format: string | null | undefined): string {
  if (!format) return ''
  return FORMAT_LABELS[format.toLowerCase()] ?? format
}
