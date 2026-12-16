// Assistant IA : page « Mes crédits IA », administration « Assistant IA » et achat d'un abonnement.
// Aucun appel réseau : le client HTTP et l'API de paiement sont simulés.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { defineComponent } from 'vue'
import apiClient from '../../src/services/api/index'
import * as paymentApi from '../../src/services/api/payment'
import * as feedback from '../../src/services/ui/feedback'
import AiCreditsPage from '../../src/views/dashboard/ai/AiCreditsPage.vue'
import AiSettingsPage from '../../src/views/dashboard/admin/AiSettingsPage.vue'
import PaymentModal from '../../src/components/payment/PaymentModal.vue'
import PaymentReturnPage from '../../src/views/payment/PaymentReturnPage.vue'
import type { AiAccount } from '../../src/services/api/ai'

vi.mock('../../src/services/api/index', () => ({
  default: { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}))
vi.mock('../../src/services/api/payment', () => ({
  getPaymentConfig: vi.fn(), initiatePayment: vi.fn(), confirmPayment: vi.fn(), getPaymentDetail: vi.fn(),
}))
vi.mock('../../src/services/api/auth', () => ({ resendVerification: vi.fn() }))
vi.mock('../../src/services/ui/feedback', () => ({
  confirmAction: vi.fn(), notifySuccess: vi.fn(), notifyError: vi.fn(), notifyInfo: vi.fn(),
}))
vi.mock('../../src/stores/auth', () => ({
  useAuthStore: () => ({ user: { id: 1, email: 'prof@acathecpa.test', email_verified: true }, refreshMe: vi.fn() }),
}))
vi.mock('vue-router', async (importOriginal) => ({
  ...(await importOriginal<typeof import('vue-router')>()),
  useRoute: () => ({ query: { payment: '18' } }),
}))

const http = vi.mocked(apiClient)
const pay = vi.mocked(paymentApi)
const ui = vi.mocked(feedback)
const flat = (text: string) => text.replace(/\s+/g, ' ').trim()
const httpError = (status: number, data: Record<string, unknown> = {}) => Object.assign(new Error(String(status)), {
  isAxiosError: true, response: { status, data },
})
/** Texte affiché, un espace entre les éléments (Vue retire les blancs entre les balises). */
const shown = (wrapper: any) => {
  const parts: string[] = []
  const walk = (node: Node) => {
    if (node.nodeType === Node.TEXT_NODE) parts.push(node.textContent || '')
    else node.childNodes.forEach(walk)
  }
  walk(wrapper.element)
  return flat(parts.join(' '))
}
const RouterLinkStub = { props: ['to'], template: '<a :href="String(to)"><slot /></a>' }

const ACTIONS = [
  { action: 'course_plan', label: "Plan d'un cours", credits: 3 },
  { action: 'field_edit', label: "Modification d'un champ", credits: 1 },
]
const account = (over: Partial<AiAccount> = {}): AiAccount => ({
  configured: true, photos_configured: true, balance: 18,
  next_expiry: { credits: 10, expires_at: '2027-03-12T22:59:59Z' },
  batches: [
    { id: 2, plan_name: 'Essentiel', credits_granted: 60, credits_remaining: 8, purchased_at: '2026-12-12T09:00:00Z', expires_at: '2027-03-12T22:59:59Z', expired: false },
    { id: 1, plan_name: 'Découverte', credits_granted: 20, credits_remaining: 0, purchased_at: '2026-06-01T09:00:00Z', expires_at: '2026-07-01T22:59:59Z', expired: true },
  ],
  costs: { course_plan: 3, field_edit: 1 }, actions: ACTIONS as any,
  ...over,
})
const PLANS = [{ id: 2, name: 'Essentiel', description: 'Pour rédiger plusieurs cours', price: 5000, credits: 60, validity_days: 90 }]

/** Réponses de l'API selon l'adresse. */
const routeGets = (routes: Record<string, unknown>) => {
  http.get.mockImplementation((async (url: string) => {
    if (!(url in routes)) throw new Error(`GET inattendu : ${url}`)
    const value = routes[url]
    if (value instanceof Error) throw value
    return { data: value }
  }) as any)
}

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
})

describe('Mes crédits IA', () => {
  const PaymentModalStub = defineComponent({ name: 'PaymentModal', props: ['open', 'target'], template: '<div class="pay-stub" />' })
  const mountPage = async (acc: AiAccount) => {
    routeGets({ '/ai/account': acc, '/ai/plans': PLANS, '/ai/usage': { count: 0, results: [] } })
    const wrapper = mount(AiCreditsPage, { global: { stubs: { PaymentModal: PaymentModalStub, RouterLink: RouterLinkStub } } })
    await flushPromises()
    return wrapper
  }

  it('shows the balance, the next expiry, the plans and the costs', async () => {
    const wrapper = await mountPage(account())
    const text = flat(wrapper.text())
    expect(flat(wrapper.get('.balance-value').text())).toBe('18 crédits')
    expect(flat(wrapper.get('.balance-expiry').text())).toBe('dont 10 expirent le 12/03/2027')
    expect(flat(wrapper.get('.plan-price').text())).toBe('5 000 FCFA')
    expect(flat(wrapper.get('.plan-facts').text())).toBe('60 crédits valable 90 jours')
    expect(text).toContain('Ce que coûte chaque action')
    expect(shown(wrapper)).toContain("Plan d'un cours 3 crédits")
    expect(text).not.toMatch(/essai|gratuit/i)
  })

  it('says « valables jusqu’au » when the whole balance expires the same day', async () => {
    const wrapper = await mountPage(account({ balance: 10 }))
    expect(flat(wrapper.get('.balance-expiry').text())).toBe('valables jusqu’au 12/03/2027')
  })

  it('greys the expired purchases', async () => {
    const wrapper = await mountPage(account())
    const rows = wrapper.findAll('tr.batch-expired')
    expect(rows).toHaveLength(1)
    expect(flat(rows[0].text())).toContain('Découverte Expiré')
  })

  it('opens the payment window for the chosen plan', async () => {
    const wrapper = await mountPage(account())
    await wrapper.get('.plan-card button').trigger('click')
    const target = wrapper.getComponent(PaymentModalStub).props('target')
    expect(target).toMatchObject({ kind: 'ai_plan', id: 2, title: 'Essentiel', price: 5000, currency: 'FCFA' })
    expect(flat(target.detail.value)).toBe('60 crédits, valables 90 jours')
  })

  it('reads the balance again after the payment', async () => {
    const wrapper = await mountPage(account())
    routeGets({ '/ai/account': account({ balance: 78 }), '/ai/plans': PLANS, '/ai/usage': { count: 0, results: [] } })
    wrapper.getComponent(PaymentModalStub).vm.$emit('paid')
    await flushPromises()
    expect(flat(wrapper.get('.balance-value').text())).toBe('78 crédits')
  })

  it('says the assistant is not available yet and blocks the purchases', async () => {
    const wrapper = await mountPage(account({ configured: false }))
    expect(flat(wrapper.get('[role="status"]').text())).toBe('L’assistant IA n’est pas encore disponible. Revenez bientôt.')
    expect(wrapper.get('.plan-card button').attributes('disabled')).toBeDefined()
  })

  it('shows the refunded requests at 0 credit', async () => {
    routeGets({
      '/ai/account': account(), '/ai/plans': PLANS,
      '/ai/usage': { count: 1, results: [{ id: 1, action: 'course_plan', action_label: "Plan d'un cours", credits: 3,
        status: 'refunded', status_label: 'Échouée, crédits rendus', target_label: '', created_at: '2026-12-16T09:00:00Z' }] },
    })
    const wrapper = mount(AiCreditsPage, { global: { stubs: { PaymentModal: PaymentModalStub, RouterLink: RouterLinkStub } } })
    await flushPromises()
    expect(flat(wrapper.text())).toContain('0 crédit (3 rendus)')
  })
})

describe('Administration de l’assistant IA', () => {
  const COSTS = ACTIONS
  const STATS = {
    revenue: 12000, plans_sold: 3, credits_sold: 140, credits_used: 66, credits_expired: 0,
    requests: { course_plan: 5 }, failed_requests: 2, estimated_cost_usd: 12.4,
    users: [{ user_id: 4, name: 'Professeur 1', email: 'prof1@example.com', credits_bought: 140, credits_used: 66, balance: 74 }],
  }
  const PLAN = { id: 1, name: 'Découverte', description: '', price: 2000, credits: 20, validity_days: 30, is_active: true, sort_order: 0, purchases_count: 1 }
  const mountAdmin = async () => {
    routeGets({ '/ai/account': account(), '/ai/admin/plans': [PLAN], '/ai/admin/costs': COSTS, '/ai/admin/stats': STATS })
    const wrapper = mount(AiSettingsPage, { global: { stubs: { DateFieldFr: true, RouterLink: RouterLinkStub } } })
    await flushPromises()
    return wrapper
  }

  it('offers to deactivate a plan that was already bought instead of deleting it', async () => {
    const message = 'Cet abonnement a déjà été acheté : désactivez-le plutôt.'
    http.delete.mockRejectedValue(httpError(409, { detail: message, code: 'PLAN_IN_USE' }))
    http.patch.mockResolvedValue({ data: { ...PLAN, is_active: false } })
    ui.confirmAction.mockResolvedValue(true)
    const wrapper = await mountAdmin()
    await wrapper.get('button[aria-label="Supprimer l’abonnement Découverte"]').trigger('click')
    await flushPromises()
    expect(ui.confirmAction).toHaveBeenCalledTimes(2)
    expect(ui.confirmAction.mock.calls[1][0]).toMatchObject({ title: message, confirmText: 'Désactiver' })
    expect(http.patch).toHaveBeenCalledWith('/ai/admin/plans/1', { is_active: false })
    expect(flat(wrapper.get('#ai-panel-plans tbody tr').text())).toContain('Désactivé')
  })

  it('refuses a free action before calling the API', async () => {
    const wrapper = await mountAdmin()
    await wrapper.get('#cost-field_edit').setValue('0')
    await wrapper.get('#ai-panel-costs form').trigger('submit')
    expect(wrapper.get('#ai-panel-costs [role="alert"]').text())
      .toBe('Chaque coût est un nombre entier entre 1 et 1 000 crédits (rien n’est gratuit).')
    expect(http.put).not.toHaveBeenCalled()

    http.put.mockResolvedValue({ data: COSTS.map(c => (c.action === 'field_edit' ? { ...c, credits: 2 } : c)) })
    await wrapper.get('#cost-field_edit').setValue('2')
    await wrapper.get('#ai-panel-costs form').trigger('submit')
    await flushPromises()
    expect(http.put).toHaveBeenCalledWith('/ai/admin/costs', { costs: { course_plan: 3, field_edit: 2 } })
    expect(ui.notifySuccess).toHaveBeenCalledWith('Coûts enregistrés.')
  })

  it('checks the plan fields with the same limits as the API', async () => {
    const wrapper = await mountAdmin()
    await wrapper.findAll('button').find(b => b.text().includes('Nouvel abonnement'))!.trigger('click')
    await wrapper.get('#plan-name').setValue('Pro')
    await wrapper.get('#plan-price').setValue('50')
    await wrapper.get('.modal-card form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('#plan-price + .invalid-feedback').text()).toBe('Un prix entier entre 100 et 10 000 000 FCFA.')
    expect(http.post).not.toHaveBeenCalled()
  })

  it('shows the revenue, the cost of Claude and the biggest users', async () => {
    const wrapper = await mountAdmin()
    const tile = (label: string) => flat(wrapper.findAll('.stat-tile').find(t => t.text().includes(label))!.get('.stat-value').text())
    expect(tile('Chiffre d’affaires')).toBe('12 000 FCFA')
    expect(tile('Abonnements vendus')).toBe('3')
    expect(tile('Crédits expirés')).toBe('0')
    expect(tile('Demandes échouées')).toBe('2')
    expect(tile('Coût estimé de Claude')).toBe('environ 12,40 $')
    expect(flat(wrapper.get('#ai-panel-stats').text())).toContain('Professeur 1')
    expect(http.get).toHaveBeenCalledWith('/ai/admin/stats', { params: expect.objectContaining({ from: expect.any(String), to: expect.any(String) }) })
  })
})

describe('Achat d’un abonnement IA', () => {
  const config = {
    provider: 'simulation', mode: 'sandbox', available: true, card: true, sandbox_notice: '',
    mobile_money: [{ id: 'mtn', label: 'MTN Mobile Money', country: 'BJ', country_label: 'Bénin', dial_code: '229' }],
  }
  const target = {
    kind: 'ai_plan' as const, id: 2, title: 'Essentiel', price: 5000, currency: 'FCFA',
    detail: { label: 'Crédits', value: '60 crédits, valables 90 jours' },
  }

  it('sends the plan, not a course, and tells that the credits are available', async () => {
    pay.getPaymentConfig.mockResolvedValue(config as any)
    pay.initiatePayment.mockResolvedValue({ id: 18, amount: 5000, currency: 'XOF', status: 'completed', ai_plan_id: 2, ai_plan_name: 'Essentiel' } as any)
    const wrapper = mount(PaymentModal, { props: { open: true, target }, global: { stubs: { teleport: true, RouterLink: true } } })
    await flushPromises()
    expect(shown(wrapper.get('.pay-summary'))).toContain('Achat Abonnement IA Crédits 60 crédits, valables 90 jours')
    await wrapper.get('#pay-phone').setValue('01 97 00 00 00')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    const sent = pay.initiatePayment.mock.calls[0][0] as Record<string, unknown>
    expect(sent.ai_plan_id).toBe(2)
    expect(sent.course_id).toBeUndefined()
    expect(sent.content_id).toBeUndefined()
    expect(flat(wrapper.get('.pay-text').text())).toBe("Les crédits de l'abonnement Essentiel sont disponibles.")
    expect(flat(wrapper.text())).toContain('Voir mes crédits')
  })

  it('brings the card payment back to the credits page', async () => {
    pay.getPaymentDetail.mockResolvedValue({ id: 18, status: 'completed', amount: 5000, currency: 'XOF', ai_plan_id: 2, ai_plan_name: 'Essentiel' } as any)
    const wrapper = mount(PaymentReturnPage, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()
    expect(flat(wrapper.get('.return-text').text())).toBe("Les crédits de l'abonnement Essentiel sont disponibles.")
    const link = wrapper.findAll('a').find(a => a.text().includes('Voir mes crédits IA'))!
    expect(link.attributes('href')).toBe('/ai-credits')
  })
})
