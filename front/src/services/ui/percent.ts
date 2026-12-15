// Pourcentages de progression : arrondis à l'entier et écrits de la même façon
// sur toutes les pages (« 44 % »), à partir de la valeur donnée par l'API (29c).

/** 44.4 → 44 ; borné entre 0 et 100. */
export const roundPercent = (value: number | null | undefined): number =>
  Math.min(100, Math.max(0, Math.round(Number(value) || 0)))

/** 44.4 → « 44 % » (espace insécable avant le signe). */
export const percent = (value: number | null | undefined): string => `${roundPercent(value)} %`
