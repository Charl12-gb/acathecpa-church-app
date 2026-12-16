import apiClient from './index';
import { API_URL } from './Env';

export interface UploadResult {
  url: string;             // chemin relatif retourné par l'API (ex: /media/uploads/image/xxx.png)
  filename: string;
  original_name: string;
  size: number;
  content_type: string;
  category: 'image' | 'video' | 'audio' | 'document' | 'other';
}

export type UploadCategory = UploadResult['category'];

/** Ce que le serveur accepte pour une catégorie (GET /uploads/rules). */
export interface UploadRule {
  label: string;            // « une image », « une vidéo »…
  formats: string;          // « PNG, JPG, WebP, GIF, AVIF »
  extensions: string[];     // ['png', 'jpg', 'jpeg', …]
  max_size: number;
  max_size_label: string;   // « 10 Mo »
}
export type UploadRules = Record<'image' | 'video' | 'audio' | 'document', UploadRule>;

let rulesRequest: Promise<UploadRules> | null = null;

/**
 * Formats et tailles acceptés, lus une fois sur le serveur : c'est la seule liste,
 * l'aide et le filtre de la fenêtre de choix des fichiers en découlent.
 */
export const getUploadRules = (): Promise<UploadRules> => {
  if (!rulesRequest) {
    rulesRequest = apiClient.get<UploadRules>('/uploads/rules').then((r) => r.data);
    rulesRequest.catch(() => { rulesRequest = null; }); // nouvel essai au prochain formulaire
  }
  return rulesRequest;
};

/** Valeur de l'attribut `accept` : « .png,.jpg,.jpeg,… ». */
export const acceptOf = (rule: UploadRule): string => rule.extensions.map((ext) => `.${ext}`).join(',');

/** Aide sous le champ : « PNG, JPG, WebP, GIF, AVIF (10 Mo maximum) ». */
export const helpOf = (rule: UploadRule): string => `${rule.formats} (${rule.max_size_label} maximum)`;

/** Taille en Ko / Mo / Go, jamais sous-estimée (même calcul que le serveur). */
export const humanSize = (size: number): string => {
  const units: Array<[string, number]> = [['Go', 1024 ** 3], ['Mo', 1024 ** 2], ['Ko', 1024]];
  for (const [unit, factor] of units) {
    if (size >= factor) {
      const value = Math.ceil((size / factor) * 10) / 10;
      return `${Number.isInteger(value) ? value : value.toFixed(1).replace('.', ',')} ${unit}`;
    }
  }
  return '1 Ko';
};

/**
 * Vérification avant l'envoi (mêmes règles et mêmes phrases que le serveur) :
 * une vidéo trop lourde est refusée tout de suite, pas après dix minutes d'envoi.
 */
export const uploadProblem = (file: File, rule: UploadRule): string | null => {
  const ext = (file.name.split('.').length > 1 ? file.name.split('.').pop() : '')!.toLowerCase();
  if (!rule.extensions.includes(ext)) {
    return `Ce type de fichier n'est pas accepté pour ${rule.label}. Formats acceptés : ${rule.formats}.`;
  }
  if (file.size === 0) return 'Ce fichier est vide. Choisissez un autre fichier.';
  if (file.size > rule.max_size) {
    return `Fichier trop lourd (${humanSize(file.size)}). Taille maximale pour ${rule.label} : ${rule.max_size_label}.`;
  }
  return null;
};

/**
 * Upload un fichier vers le backend Django.
 * Retourne l'objet UploadResult dont `url` est le chemin relatif (`/media/...`).
 *
 * @param file       Fichier sélectionné par l'utilisateur
 * @param category   Optionnel : force la catégorie côté serveur (image/video/audio/document)
 * @param onProgress Optionnel : callback de progression (0-100)
 */
export const uploadFile = async (
  file: File,
  category?: UploadCategory,
  onProgress?: (percent: number) => void
): Promise<UploadResult> => {
  // The file goes as the raw request body, its name and category in the URL:
  // the production host rejects every multipart/form-data request (403.4).
  const params: Record<string, string> = { filename: file.name };
  if (category) params.category = category;

  const response = await apiClient.post<UploadResult>('/uploads/', file, {
    params,
    headers: { 'Content-Type': file.type || 'application/octet-stream' },
    onUploadProgress: (evt) => {
      if (onProgress && evt.total) {
        onProgress(Math.round((evt.loaded * 100) / evt.total));
      }
    },
  });
  return response.data;
};

/**
 * Convertit une URL relative renvoyée par l'API (`/media/...`) en URL absolue
 * exploitable par <img>, <audio>, <video>, etc.
 * Les URLs déjà absolues (http(s)://) sont retournées telles quelles.
 */
export const resolveMediaUrl = (url: string | null | undefined): string => {
  if (!url) return '';
  if (/^https?:\/\//i.test(url)) return url;
  if (url.startsWith('/')) return `${API_URL}${url}`;
  return `${API_URL}/${url}`;
};
