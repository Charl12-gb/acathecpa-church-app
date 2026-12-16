// Parcours d'un cours, étape par étape : pour chaque section, dans l'ordre,
// son introduction (texte ou vidéo de la section), ses leçons, puis son quiz.
// Utilisé par le lecteur de cours et par la fiche du cours (Commencer,
// Continuer, Revoir) pour que les deux mènent au même endroit.
import type { CourseSection } from '../../types/api'

export interface Step {
  key: string
  kind: 'intro' | 'lesson' | 'quiz'
  section: CourseSection
  lesson?: CourseSection['lessons'][number]
}

/** Ce qu'il faut savoir de la progression de l'étudiant. */
export interface StepProgress {
  completed_lessons?: number[] | null
  test_attempts?: Array<{ test_id: number; passed: boolean }> | null
}

export const hasQuiz = (section: CourseSection): boolean => !!section.test?.id

export const stepsOf = (section: CourseSection): Step[] => {
  const out: Step[] = []
  if (section.text_content || section.video_url) {
    out.push({ key: `s${section.id}`, kind: 'intro', section })
  }
  for (const lesson of section.lessons ?? []) {
    out.push({ key: `l${lesson.id}`, kind: 'lesson', section, lesson })
  }
  if (hasQuiz(section)) {
    out.push({ key: `q${section.id}`, kind: 'quiz', section })
  }
  return out
}

export const courseSteps = (sections: CourseSection[] | null | undefined): Step[] =>
  (sections ?? []).flatMap(stepsOf)

export const stepPath = (courseId: number, step: Step): string => {
  const base = `/lesson/${courseId}`
  if (step.kind === 'lesson') return `${base}/${step.lesson!.id}`
  return `${base}/section/${step.section.id}${step.kind === 'quiz' ? '/quiz' : ''}`
}

/** Leçon terminée ou quiz réussi (une introduction n'est jamais « à faire »). */
export const isStepDone = (step: Step, progress: StepProgress | null | undefined): boolean => {
  if (step.kind === 'lesson') return !!progress?.completed_lessons?.includes(step.lesson!.id)
  if (step.kind === 'quiz') {
    return !!progress?.test_attempts?.some(a => a.test_id === step.section.test?.id && a.passed)
  }
  return false
}

/** Première étape du cours (l'introduction de la première section s'il y en a une). */
export const firstStep = (sections: CourseSection[] | null | undefined): Step | null =>
  courseSteps(sections)[0] ?? null

/**
 * Où mène « Continuer le cours » :
 * - rien de fait : la première étape (introduction comprise) ;
 * - sinon la première leçon non terminée ou le premier quiz non réussi, dans
 *   l'ordre du cours ; si c'est le début d'une section pas encore commencée,
 *   son introduction d'abord ;
 * - tout est fait : la première étape (« Revoir le cours »).
 */
export const resumeStep = (
  sections: CourseSection[] | null | undefined,
  progress: StepProgress | null | undefined,
): Step | null => {
  const steps = courseSteps(sections)
  const todo = steps.findIndex(step => step.kind !== 'intro' && !isStepDone(step, progress))
  if (todo === -1) return steps[0] ?? null
  const target = steps[todo]
  const sectionSteps = steps.filter(step => step.section.id === target.section.id)
  const sectionStarted = sectionSteps.some(step => isStepDone(step, progress))
  if (!sectionStarted && sectionSteps[0]?.kind === 'intro') return sectionSteps[0]
  return target
}

/** Icône d'une leçon selon son type : vidéo, texte ou quiz. */
export const lessonIcon = (type: string | null | undefined): string => {
  if (type === 'video') return 'bi-play-circle'
  if (type === 'quiz') return 'bi-patch-question'
  return 'bi-file-text'
}

/** Nombre à la française : 2 → « 2 », 2.5 → « 2,5 », 33.33 → « 33,33 ». */
// « Quiz : Bilan » ; pas de « Quiz : Quiz : … » quand le titre commence déjà par « Quiz ».
export const quizLabel = (title: string | null | undefined): string => {
  const text = (title ?? '').trim()
  return /^quiz\b/i.test(text) ? text : `Quiz : ${text || 'sans titre'}`
}

export const formatNumber = (value: number | null | undefined): string =>
  (Number(value) || 0).toLocaleString('fr-FR', { maximumFractionDigits: 2 })

/** Points d'un quiz : « 2/10 », « 2,5/10 ». */
export const pointsLabel = (earned: number | null | undefined, possible: number | null | undefined): string =>
  `${formatNumber(earned)}/${formatNumber(possible)}`
