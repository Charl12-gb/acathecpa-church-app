// Articles et podcasts écrits par les auteurs, avant affichage :
// - le texte (v-html) est nettoyé avec les mêmes règles que les leçons
//   (mise en forme gardée ; scripts, « onerror= » et liens « javascript: » retirés) ;
// - l'adresse du média ne va dans un lecteur, un cadre ou un lien que si elle est sûre :
//   un fichier téléversé sur la plateforme (/media/uploads/…), ou une vidéo YouTube ou Vimeo.
import { safeLessonHtml } from '../course/lessonHtml'
import { API_URL } from '../api/Env'
import { resolveMediaUrl } from '../api/upload'
import { videoSource, type VideoSource } from './video'

const UPLOADS_PREFIX = '/media/uploads/'

export const PDF_EXTENSIONS = ['pdf']
export const AUDIO_EXTENSIONS = ['mp3', 'wav', 'ogg', 'm4a', 'aac', 'flac']
export const VIDEO_EXTENSIONS = ['mp4', 'webm', 'mov', 'm4v', 'ogg', 'avi']

/** Texte d'un article ou des notes d'un podcast, prêt pour v-html. */
export const safeContentHtml = (html: string | null | undefined): string => safeLessonHtml(html)

// Adresses d'où viennent nos fichiers : l'API (qui les sert) et le site lui-même.
const trustedOrigins = (): string[] => {
  const origins = [window.location.origin]
  try {
    origins.push(new URL(API_URL).origin)
  } catch {
    /* adresse d'API mal écrite : seul le site compte */
  }
  return origins
}

/**
 * Adresse absolue d'un fichier téléversé sur la plateforme, avec l'une des extensions
 * données ; '' pour toute autre adresse (autre site, « javascript: », « data: »…).
 */
export function uploadedFileUrl(raw: string | null | undefined, extensions: string[]): string {
  const value = (raw || '').trim()
  if (!value) return ''
  let url: URL
  try {
    url = new URL(resolveMediaUrl(value))
  } catch {
    return ''
  }
  if (url.protocol !== 'https:' && url.protocol !== 'http:') return ''
  if (!trustedOrigins().includes(url.origin)) return ''
  if (!url.pathname.startsWith(UPLOADS_PREFIX)) return ''
  const extension = url.pathname.split('.').pop()?.toLowerCase() || ''
  return extensions.includes(extension) ? url.href : ''
}

/** Vidéo d'un contenu : YouTube ou Vimeo intégrés, ou fichier vidéo téléversé ; sinon « invalid ». */
export function contentVideo(raw: string | null | undefined): VideoSource {
  const source = videoSource(raw)
  if (source.kind !== 'file') return source
  const src = uploadedFileUrl(raw, VIDEO_EXTENSIONS)
  return src ? { kind: 'file', src } : { kind: 'invalid' }
}
