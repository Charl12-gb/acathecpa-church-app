import apiClient from './index'

/** Le certificat en PDF, généré par le serveur (avec lien et QR code de vérification). */
export const getCertificatePdf = async (certificateId: number): Promise<Blob> => {
  const response = await apiClient.get<Blob>(`/certificates/${certificateId}/pdf`, { responseType: 'blob' })
  return response.data
}

/** Adresse publique de vérification d'un code de certificat. */
export const certificateVerifyUrl = (code: string): string =>
  `${window.location.origin}/certificates/verify/${encodeURIComponent(code)}`
