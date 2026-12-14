import type { Directive } from 'vue'

// Fait apparaître un bloc quand il entre à l'écran (classes .reveal et
// .is-visible, définies dans styles/public.scss). Rien n'est masqué si le
// navigateur limite les animations ou ne connaît pas IntersectionObserver.
let observer: IntersectionObserver | null = null

const reduceMotion = () =>
  typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

const getObserver = () => {
  observer ??= new IntersectionObserver(
    entries => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible')
          observer?.unobserve(entry.target)
        }
      }
    },
    { threshold: 0.12, rootMargin: '0px 0px -40px 0px' },
  )
  return observer
}

export const vReveal: Directive<HTMLElement> = {
  mounted(el) {
    if (reduceMotion() || typeof IntersectionObserver === 'undefined') return
    el.classList.add('reveal')
    getObserver().observe(el)
  },
  unmounted(el) {
    observer?.unobserve(el)
  },
}
