// Fenêtre de paiement et page de retour FeexPay (recette du 15/12).
// Aucun appel réseau : l'API de paiement est simulée.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import PaymentModal from '../../src/components/payment/PaymentModal.vue'
import PaymentReturnPage from '../../src/views/payment/PaymentReturnPage.vue'
import * as paymentApi from '../../src/services/api/payment'

vi.mock('../../src/services/api/payment', () => ({
  getPaymentConfig: vi.fn(), initiatePayment: vi.fn(), confirmPayment: vi.fn(), getPaymentDetail: vi.fn(),
}))
vi.mock('../../src/services/api/auth', () => ({ resendVerification: vi.fn() }))
vi.mock('../../src/stores/auth', () => ({
  useAuthStore: () => ({ user: { email: 'afiavi@acathecpa.test', email_verified: true }, refreshMe: vi.fn() }),
}))
vi.mock('vue-router', async (importOriginal) => ({
  ...(await importOriginal<typeof import('vue-router')>()),
  useRoute: () => ({ query: { payment: '7' } }),
}))

const api = vi.mocked(paymentApi)
const SANDBOX_NOTICE =
  "Paiement de test FeexPay : aucun argent réel n'est débité. Utilisez un numéro de test se terminant par 00 " +
  "(paiement accepté), 01 (paiement refusé) ou 05 (paiement accepté après quelques instants d'attente)."

const config = {
  provider: 'feexpay', mode: 'sandbox', available: true, card: true, sandbox_notice: SANDBOX_NOTICE,
  mobile_money: [{ id: 'mtn', label: 'MTN Mobile Money', country: 'BJ', country_label: 'Bénin', dial_code: '229' }],
} as const
const target = { kind: 'course' as const, id: 3, title: 'Homilétique', price: 5000 }
const pending = { id: 7, user_id: 1, amount: 5000, currency: 'XOF', status: 'pending', created_at: '2026-12-15T10:00:00Z' }
const httpError = (status: number, detail: string) => Object.assign(new Error(String(status)), {
  isAxiosError: true, response: { status, data: { detail } },
})

async function openModal() {
  api.getPaymentConfig.mockResolvedValue(config as any)
  const wrapper = mount(PaymentModal, {
    props: { open: true, target },
    global: { stubs: { teleport: true, RouterLink: true } },
  })
  await flushPromises()
  await wrapper.get('#pay-phone').setValue('01 97 00 00 00')
  return wrapper
}

beforeEach(() => vi.clearAllMocks())
afterEach(() => vi.useRealTimers())

describe('PaymentModal', () => {
  it('shows the test numbers given by the server', async () => {
    const wrapper = await openModal()
    expect(wrapper.get('.pay-notice').text()).toBe(SANDBOX_NOTICE)
  })

  it('does not blame the number when the payment service is down', async () => {
    const message = 'Le service de paiement ne répond pas pour le moment. Réessayez dans quelques minutes.'
    api.initiatePayment.mockRejectedValue(httpError(503, message))
    const wrapper = await openModal()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toBe(message)
  })

  it('explains that a payment already waits on the phone', async () => {
    const message = 'Une demande de paiement pour cet achat attend déjà votre validation sur le +229 01 97 00 00 00. ' +
      'Validez-la sur ce téléphone, ou réessayez dans quelques minutes.'
    api.initiatePayment.mockRejectedValue(httpError(409, message))
    const wrapper = await openModal()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toBe(message)
  })

  it('follows the earlier request instead of sending a new one', async () => {
    api.initiatePayment.mockResolvedValue({ ...pending, reused: true } as any)
    const wrapper = await openModal()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('.pay-title').text()).toBe('Validez sur votre téléphone')
    expect(wrapper.text()).toContain("attend déjà votre validation sur le +229 01 97 00 00 00 : aucune nouvelle demande n'a été envoyée")
  })

  it('stops the spinner after the waiting time and offers to check again', async () => {
    vi.useFakeTimers()
    api.initiatePayment.mockResolvedValue(pending as any)
    api.getPaymentDetail.mockResolvedValue(pending as any)
    const wrapper = await openModal()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.find('.pay-result .pay-spinner').exists()).toBe(true)

    await vi.advanceTimersByTimeAsync(5 * 60 * 1000 + 8000)
    await flushPromises()
    expect(wrapper.get('.pay-title').text()).toBe('Confirmation en attente')
    expect(wrapper.find('.pay-result .pay-spinner').exists()).toBe(false)
    expect(wrapper.find('.pay-result .bi-hourglass-split').exists()).toBe(true)

    api.getPaymentDetail.mockResolvedValue({ ...pending, status: 'completed' } as any)
    await wrapper.findAll('button').find(b => b.text().includes('Vérifier à nouveau'))!.trigger('click')
    await flushPromises()
    expect(wrapper.get('.pay-title').text()).toBe('Paiement confirmé')
  })
})

describe('PaymentReturnPage', () => {
  it('stops the spinner after the waiting time and offers to check again', async () => {
    vi.useFakeTimers()
    api.getPaymentDetail.mockResolvedValue({ ...pending, course_id: 3, course_title: 'Homilétique' } as any)
    const wrapper = mount(PaymentReturnPage, { global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } } })
    await flushPromises()
    expect(wrapper.find('.return-spinner').exists()).toBe(true)

    await vi.advanceTimersByTimeAsync(46 * 4000)
    await flushPromises()
    expect(wrapper.get('h1').text()).toBe('Confirmation en attente')
    expect(wrapper.find('.return-spinner').exists()).toBe(false)

    api.getPaymentDetail.mockResolvedValue({ ...pending, status: 'completed', course_id: 3, course_title: 'Homilétique' } as any)
    await wrapper.findAll('button').find(b => b.text().includes('Vérifier à nouveau'))!.trigger('click')
    await flushPromises()
    expect(wrapper.get('h1').text()).toBe('Paiement confirmé')
  })
})
