// Accord des compteurs en français : singulier pour 0 et 1, pluriel à partir de 2.

/** Le mot seul : pluralWord(1, 'étudiant') → « étudiant », pluralWord(3, 'étudiant') → « étudiants ». */
export const pluralWord = (count: number | null | undefined, singular: string, pluralForm = `${singular}s`): string =>
  Math.abs(Number(count) || 0) >= 2 ? pluralForm : singular

/** Le nombre et le mot : plural(1, 'étudiant') → « 1 étudiant », plural(12, 'leçon') → « 12 leçons ». */
export const plural = (count: number | null | undefined, singular: string, pluralForm = `${singular}s`): string => {
  const n = Number(count) || 0
  return `${n.toLocaleString('fr-FR')} ${pluralWord(n, singular, pluralForm)}`
}
