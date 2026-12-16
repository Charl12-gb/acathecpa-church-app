import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ArticleDetailPage from '../../src/views/public/ArticleDetailPage.vue'
import PodcastDetailPage from '../../src/views/public/PodcastDetailPage.vue'
import apiClient from '../../src/services/api'
import { API_URL } from '../../src/services/api/Env'
import { safeContentHtml, uploadedFileUrl, contentVideo, PDF_EXTENSIONS } from '../../src/services/ui/safeHtml'
import { makeRouter } from './helpers'

vi.mock('../../src/services/api', () => ({ default: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() } }))
vi.mock('../../src/services/ui/feedback', () => ({
  confirmAction: vi.fn(async () => true), notifySuccess: vi.fn(), notifyError: vi.fn(), notifyInfo: vi.fn(),
}))

const api = vi.mocked(apiClient)
const UPLOADS = `${API_URL}/media/uploads`
const ATTACK = '<p>Bonjour</p><img src=x onerror="alert(1)"><script>alert(2)</script><a href="javascript:alert(3)">lien</a>'

const content = (extra: Record<string, unknown>) => ({
  id: 7, title: 'Prier avec les Psaumes', description: 'Résumé', type: 'article', format: 'text',
  content_body: '<p>Texte</p>', media_url: null, cover_url: null, is_premium: false, price: null,
  requires_payment: false, status: 'published', tags: [], author: { id: 2, name: 'Koffi Agbo' },
  created_at: '2026-12-15T10:00:00Z', updated_at: '2026-12-15T10:00:00Z', published_at: '2026-12-15T10:00:00Z',
  ...extra,
})

const mountPage = async (page: any, path: string, data: Record<string, unknown>) => {
  api.get.mockResolvedValue({ data: content(data) } as any)
  const router = await makeRouter(page, [{ path: '/articles/:id' }, { path: '/podcasts/:id' }], path)
  const wrapper = mount(page, { global: { plugins: [router], stubs: { PaymentModal: true } } })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  setActivePinia(createPinia())
  api.get.mockReset()
})

describe('safeHtml', () => {
  it('removes scripts, event attributes and javascript: links', () => {
    const html = safeContentHtml(ATTACK)
    expect(html).toContain('<p>Bonjour</p>')
    expect(html).not.toMatch(/onerror|<script|javascript:/i)
  })

  it('accepts only files uploaded on the platform, with the right extension', () => {
    expect(uploadedFileUrl('/media/uploads/document/cours.pdf', PDF_EXTENSIONS)).toBe(`${UPLOADS}/document/cours.pdf`)
    expect(uploadedFileUrl(`${UPLOADS}/document/cours.pdf`, PDF_EXTENSIONS)).toBe(`${UPLOADS}/document/cours.pdf`)
    for (const bad of [
      'javascript:alert(document.domain)//x.pdf', 'data:application/pdf;base64,JVBERi0=',
      'https://pirate.example/media/uploads/document/x.pdf', `${UPLOADS}/document/notes.docx`,
      `${API_URL}/autre/cours.pdf`, '/media/uploads/../../admin/x.pdf',
    ]) {
      expect(uploadedFileUrl(bad, PDF_EXTENSIONS), bad).toBe('')
    }
  })

  it('plays YouTube, Vimeo or an uploaded video, nothing else', () => {
    expect(contentVideo('https://www.youtube.com/watch?v=dQw4w9WgXcQ')).toEqual(
      { kind: 'embed', src: 'https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ' })
    expect(contentVideo('https://vimeo.com/76979871')).toEqual({ kind: 'embed', src: 'https://player.vimeo.com/video/76979871' })
    expect(contentVideo(`${UPLOADS}/video/episode.mp4`)).toEqual({ kind: 'file', src: `${UPLOADS}/video/episode.mp4` })
    expect(contentVideo('javascript:alert(1)').kind).toBe('invalid')
    expect(contentVideo('https://pirate.example/film.mp4').kind).toBe('invalid')
  })
})

describe('Article and podcast pages (relecture de sécurité)', () => {
  it('shows the text of an article without its scripts', async () => {
    const wrapper = await mountPage(ArticleDetailPage, '/articles/7', { content_body: ATTACK })
    const body = wrapper.get('.article-content')
    expect(body.text()).toContain('Bonjour')
    expect(body.html()).not.toMatch(/onerror|<script|javascript:/i)
  })

  it('never puts a javascript: link in the PDF frame or link', async () => {
    const wrapper = await mountPage(ArticleDetailPage, '/articles/7', {
      format: 'pdf', media_url: 'javascript:alert(document.domain)//x.pdf', content_body: null,
    })
    expect(wrapper.find('iframe').exists()).toBe(false)
    expect(wrapper.find('a.media-open').exists()).toBe(false)
    expect(wrapper.text()).toContain('Le document PDF n’est pas disponible pour le moment.')
  })

  it('still shows an uploaded PDF and a YouTube video', async () => {
    let wrapper = await mountPage(ArticleDetailPage, '/articles/7', {
      format: 'pdf', media_url: `${UPLOADS}/document/cours.pdf`, content_body: null,
    })
    expect(wrapper.get('.media-frame--pdf iframe').attributes('src')).toBe(`${UPLOADS}/document/cours.pdf`)
    expect(wrapper.get('a.media-open').attributes('href')).toBe(`${UPLOADS}/document/cours.pdf`)

    wrapper = await mountPage(ArticleDetailPage, '/articles/7', {
      format: 'video', media_url: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ', content_body: null,
    })
    expect(wrapper.get('.media-frame--video iframe').attributes('src')).toBe('https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ')
  })

  it('cleans the notes of a podcast and refuses an outside audio link', async () => {
    const wrapper = await mountPage(PodcastDetailPage, '/podcasts/7', {
      type: 'podcast', format: 'audio', media_url: 'https://pirate.example/episode.mp3', content_body: ATTACK,
    })
    const notes = wrapper.get('.podcast-content')
    expect(notes.text()).toContain('Bonjour')
    expect(notes.html()).not.toMatch(/onerror|<script|javascript:/i)
    expect(wrapper.find('audio').exists()).toBe(false)
    expect(wrapper.text()).toContain('Le fichier audio n’est pas disponible pour le moment.')
  })

  it('plays an uploaded audio file and a Vimeo episode', async () => {
    let wrapper = await mountPage(PodcastDetailPage, '/podcasts/7', {
      type: 'podcast', format: 'audio', media_url: '/media/uploads/audio/episode.mp3',
    })
    expect(wrapper.get('audio').attributes('src')).toBe(`${UPLOADS}/audio/episode.mp3`)

    wrapper = await mountPage(PodcastDetailPage, '/podcasts/7', {
      type: 'podcast', format: 'video', media_url: 'https://vimeo.com/76979871',
    })
    expect(wrapper.get('.media-frame iframe').attributes('src')).toBe('https://player.vimeo.com/video/76979871')
  })
})
