// Constantes d'affichage du site public. L'adresse de l'API se règle dans
// services/api/Env.ts (VITE_API_URL).

// App constants
export const APP_NAME = 'ACATHECPA'
export const APP_DESCRIPTION = 'Académie de formation théologico-missionnaire'

// Color System
export const COLORS = {
  primary: '#2c3e50',    // Dark blue
  secondary: '#3498db',  // Light blue
  accent: '#e74c3c',     // Red
  success: '#2ecc71',    // Green
  warning: '#f39c12',    // Orange
  error: '#c0392b',      // Dark red
  neutral: '#ecf0f1'     // Light gray
}

export interface SocialLink {
  label: string // ex. « Facebook »
  icon: string  // classe Bootstrap Icons, ex. « bi-facebook »
  url: string   // adresse complète, ex. « https://www.facebook.com/… »
}

// Coordonnées de l'organisation, affichées dans le pied de page, la page
// Contact et les pages légales. Ne mettre que des informations réelles et
// validées : un champ vide n'est simplement pas affiché (pas d'adresse = pas
// de carte, pas de réseau = pas de bloc « Suivez-nous »).
export const ORGANISATION = {
  name: 'ACATHECPA',
  legalName: '',          // raison sociale complète, ex. « Association ACATHECPA »
  registration: '',       // numéro d'immatriculation (RCCM, IFU…)
  address: '',            // adresse postale ; sert aussi à la carte de la page Contact
  phone: '',              // ex. « +229 01 00 00 00 00 »
  email: 'info@acathecpa.com',
  privacyEmail: 'info@acathecpa.com', // adresse pour les demandes sur les données personnelles
  openingHours: '',       // ex. « Lundi au vendredi, 9 h – 17 h »
  faqUrl: '',             // page de questions fréquentes, si elle existe
  host: '',               // hébergeur du site : nom et adresse
  socialLinks: [] as SocialLink[],
  legalUpdatedAt: '18 octobre 2026',
}

// Partenaires affichés sur la page d'accueil : uniquement des partenaires
// réels ayant donné leur accord. Liste vide = section masquée.
export interface Partner {
  name: string
  logo?: string // chemin d'une image locale (ex. « /images/partenaires/xxx.png ») ou URL
  url?: string
}
export const PARTNERS: Partner[] = []

// Témoignages affichés sur la page d'accueil : uniquement des témoignages
// réels, publiés avec l'accord de leur auteur. Liste vide = section masquée.
export interface Testimonial {
  name: string     // ex. « Marie-Laure Y. »
  position: string // ex. « Étudiante en théologie »
  content: string
  avatar?: string  // photo (facultative) ; sinon les initiales sont affichées
}
export const TESTIMONIALS: Testimonial[] = []
