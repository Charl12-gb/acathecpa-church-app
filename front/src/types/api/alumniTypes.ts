export interface Alumnus {
  id: number;
  name: string;
  country?: string | null;
  /** Photo choisie par l'alumni dans son profil (vide : initiales). */
  avatar_url?: string | null;
  certificates_count: number;
  formations: string[];
}
