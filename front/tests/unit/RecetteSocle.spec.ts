// Recette du 15/12 (agent 6) : messages d'erreur, menu de l'espace connecté, date à la
// française, compte relu, page Alumni et infobulle de l'équipe.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { defineComponent, h, nextTick, ref } from 'vue'
import { AxiosError } from 'axios'

const nav = vi.hoisted(() => ({
  replace: vi.fn(),
  push: vi.fn(),
  current: { value: { fullPath: '/manage-courses', path: '/manage-courses', meta: { minRole: 'professor' }, matched: [] as any[] } },
}))
vi.mock('../../src/router', () => ({ default: { push: nav.push, replace: nav.replace, currentRoute: nav.current } }))
vi.mock('../../src/services/api/auth', () => ({
  login: vi.fn(), getMe: vi.fn(), register: vi.fn(), updateMe: vi.fn(), requestPasswordReset: vi.fn(),
  resetPassword: vi.fn(), changePassword: vi.fn(), verifyEmail: vi.fn(), resendVerification: vi.fn(),
}))
vi.mock('../../src/services/api/alumni', () => ({ getAlumni: vi.fn() }))

import * as authApi from '../../src/services/api/auth'
import * as alumniApi from '../../src/services/api/alumni'
import { getApiErrorMessage } from '../../src/services/api/errors'
import DateFieldFr from '../../src/components/ui/DateFieldFr.vue'
import BioTooltip from '../../src/components/ui/BioTooltip.vue'
import DashboardSidebar from '../../src/components/layout/DashboardSidebar.vue'
import AlumniPage from '../../src/views/public/AlumniPage.vue'
import { useAuthStore } from '../../src/stores/auth'
import { makeRouter } from './helpers'

const api = vi.mocked(authApi)

const apiError = (status: number, data: unknown) =>
  new AxiosError('x', 'ERR_BAD_REQUEST', undefined, null, { status, statusText: '', data, headers: {}, config: {} as any })

// Écran d'ordinateur par défaut (jsdom n'a pas matchMedia).
const setScreen = (mobile: boolean) => {
  window.matchMedia = ((q: string) => ({
    matches: mobile && q.includes('max-width'), media: q, addEventListener() {}, removeEventListener() {},
    addListener() {}, removeListener() {},
  })) as any
}

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  nav.replace.mockClear()
  setScreen(false)
})

// --------------------------------------------------------------------------- //
// 2. Messages d'erreur sans nom technique de champ
// --------------------------------------------------------------------------- //
describe('getApiErrorMessage', () => {
  it("n'affiche jamais le nom technique d'un champ", () => {
    const msg = getApiErrorMessage(apiError(400, { payment_method: ['Choisissez un moyen de paiement.'] }))
    expect(msg).toBe('Choisissez un moyen de paiement.')
  })

  it('précède un message générique du nom français du champ, s’il est connu', () => {
    expect(getApiErrorMessage(apiError(400, { title: ['Ce champ est obligatoire.'] }))).toBe('Titre : Ce champ est obligatoire.')
    expect(getApiErrorMessage(apiError(400, { channel: ['Ce champ est obligatoire.'] }), 'x', { channel: 'Réseau' }))
      .toBe('Réseau : Ce champ est obligatoire.')
    // Champ inconnu : le message seul.
    expect(getApiErrorMessage(apiError(400, { order_ref: ['Ce champ est obligatoire.'] }))).toBe('Ce champ est obligatoire.')
  })

  it('garde les messages explicites tels quels, un par ligne, sans le code technique', () => {
    const msg = getApiErrorMessage(apiError(400, {
      new_password: ['Ce mot de passe est trop courant : choisissez-en un plus difficile à deviner.',
        'Le mot de passe ne doit pas contenir que des chiffres.'],
      code: 'password_rules',
    }))
    expect(msg).toBe('Ce mot de passe est trop courant : choisissez-en un plus difficile à deviner.\n'
      + 'Le mot de passe ne doit pas contenir que des chiffres.')
  })

  it('erreur serveur (5xx) : affiche une explication française, jamais une page ou une trace technique', () => {
    const fallback = 'Le paiement n’a pas pu démarrer.'
    const unavailable = 'Le service de paiement ne répond pas pour le moment. Réessayez dans quelques minutes.'
    expect(getApiErrorMessage(apiError(503, { detail: unavailable }), fallback)).toBe(unavailable)
    expect(getApiErrorMessage(apiError(502, { detail: `  ${unavailable}  ` }), fallback)).toBe(unavailable)
    // Rien d'utile ou de lisible : le texte de secours.
    for (const data of [
      '<!doctype html><html><body><h1>Server Error (500)</h1></body></html>',
      { detail: '<h1>Bad Gateway</h1>' },
      { detail: 'Internal Server Error' },
      { detail: 'A server error occurred.' },
      { detail: 'Traceback (most recent call last):\n  File "/app/views.py", line 12' },
      { detail: "KeyError: 'amount'" },
      { detail: 'Erreur.' },
      { detail: 'la connexion a échoué' },
      { message: 'Le service ne répond pas pour le moment.' },
      null,
    ]) {
      expect(getApiErrorMessage(apiError(500, data), fallback)).toBe(fallback)
    }
  })
})

// --------------------------------------------------------------------------- //
// 9. Date à la française
// --------------------------------------------------------------------------- //
describe('DateFieldFr', () => {
  const mountDate = (value = '') => {
    const model = ref(value)
    const incomplete = ref(false)
    const wrapper = mount(defineComponent({
      components: { DateFieldFr },
      setup: () => ({ model, incomplete }),
      template: '<DateFieldFr id="d" v-model="model" v-model:incomplete="incomplete" />',
    }))
    return { wrapper, model, incomplete }
  }

  it('affiche jour, mois et année en français, quelle que soit la langue du navigateur', () => {
    const { wrapper } = mountDate('1990-03-07')
    const selects = wrapper.findAll('select')
    expect(selects.map(s => s.attributes('aria-label'))).toEqual(['Jour', 'Mois', 'Année'])
    expect((selects[0].element as HTMLSelectElement).value).toBe('7')
    expect(selects[1].find('option:checked').text()).toBe('mars')
    expect((selects[2].element as HTMLSelectElement).value).toBe('1990')
  })

  it('renvoie AAAA-MM-JJ, et signale une date incomplète ou inexistante', async () => {
    const { wrapper, model, incomplete } = mountDate()
    const [day, month, year] = wrapper.findAll('select')
    await day.setValue('31')
    expect(incomplete.value).toBe(true)
    expect(model.value).toBe('')
    await month.setValue('2')
    await year.setValue('1995')
    expect(model.value).toBe('') // 31 février n'existe pas
    expect(incomplete.value).toBe(true)
    await day.setValue('28')
    expect(model.value).toBe('1995-02-28')
    expect(incomplete.value).toBe(false)
  })
})

// --------------------------------------------------------------------------- //
// 3, 4, 5. Menu de l'espace connecté
// --------------------------------------------------------------------------- //
describe('DashboardSidebar', () => {
  const mountSidebar = async (role: string, { mobile = false } = {}) => {
    setScreen(mobile)
    const store = useAuthStore()
    store.user = { id: 1, name: 'Awa Kossou', email: 'awa@test', role: { name: role } } as any
    const collapsed = ref(false)
    const mobileMenuOpen = ref(mobile)
    const router = await makeRouter(DashboardSidebar, [{ path: '/dashboard' }, { path: '/my-courses' }], '/dashboard')
    const wrapper = mount(DashboardSidebar, {
      global: { plugins: [router], provide: { sidebarCollapsed: collapsed, mobileMenuOpen } },
    })
    await flushPromises()
    return { wrapper, collapsed, mobileMenuOpen, router }
  }

  it('se réduit et se rouvre avec le même bouton', async () => {
    const { wrapper, collapsed } = await mountSidebar('student')
    const button = wrapper.find('.btn-collapse')
    await button.trigger('click')
    expect(collapsed.value).toBe(true)
    expect(wrapper.find('.dashboard-sidebar').classes()).toContain('collapsed')
    expect(wrapper.find('.btn-collapse').attributes('aria-label')).toBe('Agrandir le menu')
    await wrapper.find('.btn-collapse').trigger('click')
    expect(collapsed.value).toBe(false)
  })

  it('sur téléphone, le chevron ferme le menu au lieu de le réduire', async () => {
    const { wrapper, collapsed, mobileMenuOpen } = await mountSidebar('student', { mobile: true })
    expect(wrapper.find('.btn-collapse').attributes('aria-label')).toBe('Fermer le menu')
    await wrapper.find('.btn-collapse').trigger('click')
    expect(mobileMenuOpen.value).toBe(false)
    expect(collapsed.value).toBe(false)
  })

  it('sur téléphone, un lien du menu le ferme (même vers la page ouverte)', async () => {
    const { wrapper, mobileMenuOpen } = await mountSidebar('student', { mobile: true })
    await wrapper.find('a[href="/dashboard"].nav-item').trigger('click')
    expect(mobileMenuOpen.value).toBe(false)
  })

  it('« Sessions en direct » côté étudiant : étudiants et administration, pas les professeurs', async () => {
    const studentLive = (w: any) => w.findAll('a[href="/my-live-sessions"]').length
    expect(studentLive((await mountSidebar('student')).wrapper)).toBe(1)
    expect(studentLive((await mountSidebar('professor')).wrapper)).toBe(0)
    expect(studentLive((await mountSidebar('admin')).wrapper)).toBe(1)
    expect(studentLive((await mountSidebar('super_admin')).wrapper)).toBe(1)
  })
})

// --------------------------------------------------------------------------- //
// 8, 12. Compte relu, nouveaux jetons après changement du mot de passe
// --------------------------------------------------------------------------- //
describe('store auth', () => {
  it('relit le compte au plus une fois par minute, et quitte une page qui n’est plus permise', async () => {
    localStorage.setItem('token', 'a')
    setActivePinia(createPinia())
    const store = useAuthStore()
    store.user = { id: 1, name: 'Awa', email: 'awa@test', role: { name: 'professor' }, email_verified: false } as any
    api.getMe.mockResolvedValue({ id: 1, name: 'Awa', email: 'awa@test', role: { name: 'student' }, email_verified: true } as any)

    await store.syncAccount(true)
    expect(store.user?.email_verified).toBe(true)
    expect(nav.replace).toHaveBeenCalledWith('/dashboard') // rôle professeur retiré
    await store.syncAccount()
    expect(api.getMe).toHaveBeenCalledTimes(1) // moins d'une minute après : pas de nouvel appel
  })

  it('garde l’appareil connecté avec les jetons renvoyés par le changement de mot de passe', async () => {
    localStorage.setItem('token', 'ancien')
    setActivePinia(createPinia())
    api.changePassword.mockResolvedValue({ message: 'ok', access_token: 'nouvel-acces', refresh_token: 'nouveau-refresh' })
    const store = useAuthStore()
    await store.changePassword('Ancien-2025', 'Nouveau-2026')
    expect(localStorage.getItem('token')).toBe('nouvel-acces')
    expect(localStorage.getItem('refreshToken')).toBe('nouveau-refresh')
    expect(store.isAuthenticated).toBe(true)
  })
})

// --------------------------------------------------------------------------- //
// 17. Alumni : erreur de chargement et « Réessayer »
// --------------------------------------------------------------------------- //
describe('AlumniPage', () => {
  it('signale un échec de chargement et permet de réessayer', async () => {
    const getAlumni = vi.mocked(alumniApi.getAlumni)
    getAlumni.mockRejectedValueOnce(new Error('réseau'))
    getAlumni.mockResolvedValueOnce([
      { id: 3, name: 'Awa Kossou', country: 'Bénin', avatar_url: '/media/uploads/image/awa.png', certificates_count: 1, formations: ['Missiologie'] },
    ])
    const router = await makeRouter(AlumniPage, [{ path: '/alumni' }], '/alumni')
    const wrapper = mount(AlumniPage, { global: { plugins: [router], directives: { reveal: {} } } })
    await flushPromises()
    expect(wrapper.text()).toContain("La liste des alumni n'a pas pu être chargée.")
    expect(wrapper.text()).not.toContain('Aucun alumni à afficher')

    await wrapper.find('button.pub-btn').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Awa Kossou')
    expect(wrapper.find('.alu-avatar img').attributes('src')).toContain('/media/uploads/image/awa.png')
  })
})

// --------------------------------------------------------------------------- //
// 22. Infobulle de biographie (accueil, équipe)
// --------------------------------------------------------------------------- //
describe('BioTooltip', () => {
  const mountTip = (text: string) => mount(BioTooltip, {
    props: { text, title: 'Pr Lucien Dossa', tag: 'article' },
    slots: { default: '<h3>Pr Lucien Dossa</h3><a href="#linkedin">LinkedIn</a>' },
    attachTo: document.body,
  })
  const tooltip = () => document.body.querySelector('.bio-tooltip')

  it('laisse les styles de la page s’appliquer à la carte (un seul élément racine)', () => {
    // Page d'accueil : styles « scoped » (.team-card : centrage, fond, marges). Ils ne
    // s'appliquent que si la carte reçoit l'attribut de portée de la page.
    const Page = {
      __scopeId: 'data-v-page',
      render: () => h(BioTooltip, { tag: 'article', class: 'team-card', text: 'Docteur en théologie.' }, { default: () => h('h3', 'Pr Lucien Dossa') }),
    }
    const wrapper = mount(Page)
    const card = wrapper.find('article.team-card')
    expect(card.exists()).toBe(true)
    expect(card.attributes()).toHaveProperty('data-v-page')
    wrapper.unmount()
  })

  it("n'existe pas pour un membre sans biographie", async () => {
    const wrapper = mountTip('  ')
    await wrapper.find('article').trigger('pointerenter', { pointerType: 'mouse' })
    await nextTick()
    expect(tooltip()).toBeNull()
    expect(wrapper.find('article').attributes('tabindex')).toBeUndefined()
    wrapper.unmount()
  })

  it('s’ouvre au survol de la souris avec la biographie complète, et se ferme en sortant', async () => {
    vi.useFakeTimers()
    const wrapper = mountTip('Docteur en théologie.\nIl coordonne les programmes.')
    const card = wrapper.find('article')
    await card.trigger('pointerenter', { pointerType: 'mouse' })
    await nextTick()
    expect(tooltip()?.textContent).toContain('Il coordonne les programmes.')
    expect(tooltip()?.getAttribute('role')).toBe('tooltip')
    expect(card.attributes('aria-describedby')).toBe(tooltip()?.id)
    await card.trigger('pointerleave', { pointerType: 'mouse' })
    vi.advanceTimersByTime(200)
    await nextTick()
    expect(tooltip()).toBeNull()
    vi.useRealTimers()
    wrapper.unmount()
  })

  it('au toucher : un toucher ouvre, un second ferme ; un lien de la carte reste un lien', async () => {
    const wrapper = mountTip('Docteur en théologie.')
    const card = wrapper.find('article')
    await card.trigger('pointerdown', { pointerType: 'touch' })
    await card.find('a').trigger('click')
    expect(tooltip()).toBeNull()
    await card.trigger('pointerdown', { pointerType: 'touch' })
    await card.find('h3').trigger('click')
    await nextTick()
    expect(tooltip()).not.toBeNull()
    await card.trigger('pointerdown', { pointerType: 'touch' })
    await card.find('h3').trigger('click')
    await nextTick()
    expect(tooltip()).toBeNull()
    wrapper.unmount()
  })

  it('se ferme avec Échap', async () => {
    const wrapper = mountTip('Docteur en théologie.')
    await wrapper.find('article').trigger('pointerenter', { pointerType: 'mouse' })
    await nextTick(); await nextTick()
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await nextTick()
    expect(tooltip()).toBeNull()
    wrapper.unmount()
  })
})
