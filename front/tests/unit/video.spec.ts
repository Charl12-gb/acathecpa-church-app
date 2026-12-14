import { describe, it, expect } from 'vitest'
import { videoSource } from '../../src/services/ui/video'

describe('videoSource', () => {
  it('embeds YouTube links in every usual form', () => {
    const embed = { kind: 'embed', src: 'https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ' }
    expect(videoSource('https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10')).toEqual(embed)
    expect(videoSource('https://youtu.be/dQw4w9WgXcQ')).toEqual(embed)
    expect(videoSource('https://youtube.com/shorts/dQw4w9WgXcQ')).toEqual(embed)
    expect(videoSource('https://www.youtube.com/live/dQw4w9WgXcQ')).toEqual(embed)
  })

  it('embeds Vimeo links', () => {
    expect(videoSource('https://vimeo.com/76979871')).toEqual({ kind: 'embed', src: 'https://player.vimeo.com/video/76979871' })
  })

  it('plays uploaded files directly', () => {
    expect(videoSource('/media/uploads/cours.mp4').kind).toBe('file')
    expect(videoSource('https://cdn.example.org/video.webm').kind).toBe('file')
  })

  it('refuses anything else (no relative page in an iframe)', () => {
    for (const url of ['pas-une-url', '/dashboard', 'javascript:alert(1)', 'https://example.org/page', '', null]) {
      expect(videoSource(url).kind).toBe('invalid')
    }
  })
})
