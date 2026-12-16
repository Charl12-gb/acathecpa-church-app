import apiClient from './index';

export type PaymentMethodId = 'mobile_money' | 'card';

export interface PaymentCreate {
  course_id?: number;
  content_id?: number;
  /** Abonnement de l'assistant IA (crédits). */
  ai_plan_id?: number;
  /** Ignoré par le serveur : le prix vient toujours du catalogue. */
  amount?: number;
  currency?: string;
  payment_method?: PaymentMethodId;
  /** Réseau Mobile Money FeexPay (mtn, moov, celtiis_bj…). */
  channel?: string;
  phone_number?: string;
}

export interface PaymentResponse {
  id: number;
  user_id: number;
  course_id?: number | null;
  content_id?: number | null;
  content_type?: 'article' | 'podcast' | null;
  /** Achat d'un abonnement de l'assistant IA. */
  ai_plan_id?: number | null;
  ai_plan_name?: string | null;
  amount: number;
  currency: string;
  status: 'pending' | 'completed' | 'failed' | 'refunded';
  payment_method?: string | null;
  provider?: string | null;
  channel?: string | null;
  /** Carte, Wave, Orange : page FeexPay où terminer le paiement. */
  payment_url?: string | null;
  failure_message?: string | null;
  transaction_ref?: string | null;
  created_at: string;
  completed_at?: string | null;
  course_title?: string | null;
  content_title?: string | null;
  /** Paiement déjà commencé (ou déjà payé) pour cet achat, renvoyé au lieu d'un nouveau débit. */
  reused?: boolean;
}

export interface MobileMoneyChannel {
  id: string;
  label: string;
  country: string;
  country_label: string;
  dial_code: string;
}

export interface PaymentConfig {
  provider: 'feexpay' | 'simulation';
  /** 'sandbox' : paiements de test FeexPay ; 'simulation' : développement. */
  mode: 'sandbox' | 'live' | 'simulation';
  available: boolean;
  mobile_money: MobileMoneyChannel[];
  card: boolean;
  /** Mode test FeexPay : numéros de test à utiliser (texte du serveur). */
  sandbox_notice?: string | null;
}

export const getPaymentConfig = async (): Promise<PaymentConfig> => {
  const response = await apiClient.get<PaymentConfig>('/payments/config');
  return response.data;
};

export const initiatePayment = async (data: PaymentCreate): Promise<PaymentResponse> => {
  const response = await apiClient.post<PaymentResponse>('/payments/', data);
  return response.data;
};

/** Mode simulation (développement uniquement) : refusé par le serveur sinon. */
export const confirmPayment = async (paymentId: number): Promise<PaymentResponse> => {
  const response = await apiClient.post<PaymentResponse>(`/payments/${paymentId}/confirm`);
  return response.data;
};

export const getMyPayments = async (): Promise<PaymentResponse[]> => {
  const response = await apiClient.get<PaymentResponse[]>('/payments/me');
  return response.data;
};

/** Le serveur revérifie auprès de FeexPay un paiement encore en attente. */
export const getPaymentDetail = async (paymentId: number): Promise<PaymentResponse> => {
  const response = await apiClient.get<PaymentResponse>(`/payments/${paymentId}`);
  return response.data;
};
