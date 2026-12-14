// Lecture des vidéos de cours : YouTube / Vimeo intégrés, fichiers téléversés
// lus avec <video>, tout le reste refusé (jamais d'adresse relative dans une iframe).
import { resolveMediaUrl } from '../api/upload'

export type VideoSource =
  | { kind: 'embed'; src: string }
  | { kind: 'file'; src: string }
  | { kind: 'invalid' }

const FILE_EXTENSIONS = /\.(mp4|webm|ogg|ogv|mov|m4v)(\?.*)?$/i

function youtubeId(url: URL): string | null {
  const host = url.hostname.replace(/^www\.|^m\./, '')
  if (host === 'youtu.be') return url.pathname.slice(1).split('/')[0] || null
  if (host === 'youtube.com' || host === 'youtube-nocookie.com') {
    if (url.pathname === '/watch') return url.searchParams.get('v')
    const match = url.pathname.match(/^\/(?:embed|shorts|live|v)\/([\w-]+)/)
    return match ? match[1] : null
  }
  return null
}

function vimeoId(url: URL): string | null {
  const host = url.hostname.replace(/^www\./, '')
  if (host !== 'vimeo.com' && host !== 'player.vimeo.com') return null
  const match = url.pathname.match(/(?:^|\/)(\d+)(?:\/|$)/)
  return match ? match[1] : null
}

export function videoSource(raw: string | null | undefined): VideoSource {
  const value = (raw || '').trim()
  if (!value) return { kind: 'invalid' }

  // Vidéo téléversée sur la plateforme
  if (value.startsWith('/media/') || (FILE_EXTENSIONS.test(value) && /^(https?:\/\/|\/)/i.test(value))) {
    return { kind: 'file', src: resolveMediaUrl(value) }
  }

  let url: URL
  try {
    url = new URL(value)
  } catch {
    return { kind: 'invalid' }
  }
  if (url.protocol !== 'https:' && url.protocol !== 'http:') return { kind: 'invalid' }

  const yt = youtubeId(url)
  if (yt && /^[\w-]{6,}$/.test(yt)) return { kind: 'embed', src: `https://www.youtube-nocookie.com/embed/${yt}` }
  const vimeo = vimeoId(url)
  if (vimeo) return { kind: 'embed', src: `https://player.vimeo.com/video/${vimeo}` }
  return { kind: 'invalid' }
}
