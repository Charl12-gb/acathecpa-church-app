import apiClient from './index'

/** Le certificat en PDF, généré par le serveur (avec lien et QR code de vérification). */
export const getCertificatePdf = async (certificateId: number): Promise<Blob> => {
  const response = await apiClient.get<Blob>(`/certificates/${certificateId}/pdf`, { responseType: 'blob' })
  return response.data
}

/** Adresse publique de vérification d'un code de certificat. */
export const certificateVerifyUrl = (code: string): string =>
  `${window.location.origin}/certificates/verify/${encodeURIComponent(code)}`

/** Paramètres > Certificats : signataire imprimé sous la signature. */
export interface CertificateSettings {
  signatory_name: string
  signatory_title: string
  updated_at?: string | null
  updated_by_name?: string | null
}

/** Administrateurs uniquement. */
export const getCertificateSettings = async (): Promise<CertificateSettings> =>
  (await apiClient.get<CertificateSettings>('/settings/certificates')).data

export const updateCertificateSettings = async (
  data: Pick<CertificateSettings, 'signatory_name' | 'signatory_title'>,
): Promise<CertificateSettings> =>
  (await apiClient.patch<CertificateSettings>('/settings/certificates', data)).data
