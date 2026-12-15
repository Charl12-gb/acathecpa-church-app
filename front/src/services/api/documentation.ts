// Page /documentation : le code d'accès donne un laissez-passer de 12 heures,
// envoyé ensuite avec chaque demande (texte et captures).
import apiClient from './index';
import { API_BASE_URL } from './Env';

export interface DocumentationChapter {
  slug: string;
  title: string;
  markdown: string;
}

export interface DocumentationResponse {
  chapters: DocumentationChapter[];
  /** Largeur et hauteur de chaque capture (place réservée avant le chargement). */
  captures?: Record<string, [number, number]>;
  updated_at: string | null;
}

export interface DocumentationPass {
  token: string;
  expires_in: number;
}

export const requestDocumentationAccess = async (code: string): Promise<DocumentationPass> =>
  (await apiClient.post<DocumentationPass>('/documentation/acces', { code })).data;

export const fetchDocumentation = async (token: string): Promise<DocumentationResponse> =>
  // Le laissez-passer passe en paramètre : l'hébergeur ne transmet pas les en-têtes personnalisés.
  (await apiClient.get<DocumentationResponse>('/documentation/', { params: { t: token } })).data;

export const documentationCaptureUrl = (name: string, token: string): string =>
  `${API_BASE_URL}/documentation/captures/${encodeURIComponent(name)}?t=${encodeURIComponent(token)}`;
