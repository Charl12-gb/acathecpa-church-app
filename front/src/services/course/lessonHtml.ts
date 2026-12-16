// Contenu des sections et des leçons (HTML écrit par le formateur) nettoyé avant
// affichage : la mise en forme reste (titres, listes, liens, images, tableaux,
// vidéos YouTube / Vimeo de l'éditeur), les scripts et les « onerror= » partent.
import createDOMPurify from 'dompurify'

// Instance à part : les réglages ci-dessous ne touchent pas les autres pages.
const purifier = createDOMPurify(window)

// Seules les vidéos YouTube et Vimeo peuvent être intégrées (même règle que LessonVideo).
const VIDEO_HOSTS = [
  'www.youtube.com', 'youtube.com', 'www.youtube-nocookie.com', 'youtube-nocookie.com', 'player.vimeo.com',
]

const isAllowedVideo = (src: string | null): boolean => {
  if (!src) return false
  try {
    const url = new URL(src, window.location.origin)
    return url.protocol === 'https:' && VIDEO_HOSTS.includes(url.hostname)
  } catch {
    return false
  }
}

purifier.addHook('uponSanitizeElement', (node, data) => {
  if (data.tagName === 'iframe' && !isAllowedVideo((node as Element).getAttribute('src'))) {
    node.parentNode?.removeChild(node)
  }
})

purifier.addHook('afterSanitizeAttributes', (node) => {
  // Un lien qui ouvre un nouvel onglet ne donne pas la main sur la page.
  if (node.tagName === 'A' && node.getAttribute('target') === '_blank') {
    node.setAttribute('rel', 'noopener noreferrer')
  }
})

/** HTML du formateur prêt pour v-html. */
export function safeLessonHtml(html: string | null | undefined): string {
  if (!html) return ''
  return purifier.sanitize(html, {
    ADD_TAGS: ['iframe'],
    ADD_ATTR: ['allow', 'allowfullscreen', 'frameborder', 'target', 'loading', 'data-youtube-video'],
    FORBID_TAGS: ['style', 'form', 'input', 'button', 'textarea', 'select'],
  }) as string
}
