// Ce que l'assistant IA fait dans le formulaire de l'éditeur de cours : remplir
// le plan, trouver les leçons vides, préparer les leçons pour un quiz. Rien n'est
// enregistré ici : l'éditeur enregistre (brouillon automatique, ou « Enregistrer le cours »).
import { htmlToText, type CoursePlanResult } from '../../services/api/ai'
import { plural } from '../../services/ui/plural'
import type { BatchLesson } from './AiBatchLessonsDialog.vue'
import type { QuizSource } from './AiQuizDialog.vue'

/** Formulaire de l'éditeur (CourseEditorPage), dans la mesure utile ici. */
export interface CourseFormLike {
  title: string
  short_description: string | null
  description: string
  category: string
  level: string
  objectives: string[]
  prerequisites: string[]
  sections: any[]
}

const LEVELS = ['beginner', 'intermediate', 'advanced']

const escapeHtml = (text: string) =>
  text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')

const isBlankText = (value: string | null | undefined) => !(value ?? '').trim()
const isBlankHtml = (value: string | null | undefined) => !htmlToText(value).trim()
const isBlankList = (list: string[] | null | undefined) => !(list ?? []).some(item => item.trim())

/** Le cours a déjà des informations (titre, descriptions, objectifs ou prérequis). */
export const courseHasInfo = (form: CourseFormLike): boolean =>
  !isBlankText(form.title) || !isBlankText(form.short_description) || !isBlankText(form.description)
  || !isBlankList(form.objectives) || !isBlankList(form.prerequisites)

/**
 * Met le plan proposé dans le formulaire : les champs vides sont remplis, les
 * champs déjà remplis ne sont remplacés que si on le demande. Les sections
 * proposées s'ajoutent après les sections commencées ; seules les sections
 * vides (jamais enregistrées, sans titre ni contenu) laissent leur place.
 */
export function applyCoursePlan(
  form: CourseFormLike,
  plan: CoursePlanResult,
  options: { replaceInfo: boolean; categories: string[]; isBlankSection: (section: any) => boolean },
): void {
  const replace = options.replaceInfo
  if (plan.title && (replace || isBlankText(form.title))) form.title = plan.title
  if (plan.short_description && (replace || isBlankText(form.short_description))) form.short_description = plan.short_description
  if (plan.description && (replace || isBlankText(form.description))) form.description = plan.description
  if (plan.objectives?.length && (replace || isBlankList(form.objectives))) form.objectives = [...plan.objectives]
  if (plan.prerequisites?.length && (replace || isBlankList(form.prerequisites))) form.prerequisites = [...plan.prerequisites]
  if (LEVELS.includes(plan.level) && replace) form.level = plan.level
  if (plan.category && options.categories.includes(plan.category) && (replace || !form.category)) form.category = plan.category

  const kept = form.sections.filter(section => !options.isBlankSection(section))
  const added = (plan.sections ?? []).map(section => ({
    title: section.title,
    order: 0,
    content_type: 'text',
    video_url: null,
    text_content: section.description ? `<p>${escapeHtml(section.description)}</p>` : '',
    test: null,
    lessons: (section.lessons ?? []).map((lesson, index) => ({
      title: lesson.title,
      type: 'text',
      duration: lesson.duration || '',
      content: '',
      order: index,
      is_completed: false,
    })),
  }))
  form.sections = [...kept, ...added]
  form.sections.forEach((section, index) => { section.order = index })
}

/** Nombre de sections déjà commencées (le plan s'ajoute à leur suite). */
export const startedSections = (form: CourseFormLike, isBlankSection: (section: any) => boolean): number =>
  form.sections.filter(section => !isBlankSection(section)).length

/** Titres de toutes les leçons du cours sauf une (pour éviter les redites). */
export const otherLessonTitles = (form: CourseFormLike, except?: any): string[] =>
  form.sections
    .flatMap(section => section.lessons ?? [])
    .filter(lesson => lesson !== except && lesson.title?.trim())
    .map(lesson => lesson.title.trim())
    .slice(0, 60)

/** Clé d'une leçon du formulaire : « section:leçon ». */
export const lessonKey = (sectionIndex: number, lessonIndex: number) => `${sectionIndex}:${lessonIndex}`

export const lessonByKey = (form: CourseFormLike, key: string): any => {
  const [si, li] = key.split(':').map(Number)
  return form.sections[si]?.lessons?.[li]
}

/** Leçons de type texte, avec un titre et sans texte : à rédiger en série. */
export const emptyTextLessons = (form: CourseFormLike): BatchLesson[] =>
  form.sections.flatMap((section, si) => (section.lessons ?? [])
    .map((lesson: any, li: number) => ({ lesson, li }))
    .filter(({ lesson }: any) => lesson.type === 'text' && lesson.title?.trim() && isBlankHtml(lesson.content))
    .map(({ lesson, li }: any) => ({
      key: lessonKey(si, li),
      sectionTitle: section.title?.trim() || `Section ${si + 1}`,
      lessonTitle: lesson.title.trim(),
      otherLessons: otherLessonTitles(form, lesson),
      lesson,
    })))

/**
 * Leçon d'une rédaction en série, retrouvée dans le formulaire : la leçon elle-même
 * (même si des leçons ont été ajoutées, déplacées ou supprimées entre-temps), ou
 * null si elle a été supprimée. Sans référence, sa position (« section:leçon »).
 */
export const findBatchLesson = (form: CourseFormLike, item: BatchLesson): any => {
  if (!item.lesson) return lessonByKey(form, item.key) ?? null
  return form.sections.some(section => (section.lessons ?? []).includes(item.lesson)) ? item.lesson : null
}

/** La leçon est toujours à rédiger : encore là, de type texte et sans texte. */
export const isBatchLessonPending = (form: CourseFormLike, item: BatchLesson): boolean => {
  const lesson = findBatchLesson(form, item)
  return !!lesson && lesson.type === 'text' && isBlankHtml(lesson.content)
}

/** Textes d'une section (son texte, puis ses leçons texte), en texte brut. */
const sectionTexts = (section: any) => {
  const out: Array<{ title: string; content: string }> = []
  if (section.content_type === 'text' && !isBlankHtml(section.text_content)) {
    out.push({ title: section.title?.trim() || 'Section', content: htmlToText(section.text_content) })
  }
  for (const lesson of section.lessons ?? []) {
    if (lesson.type === 'text' && !isBlankHtml(lesson.content)) {
      out.push({ title: lesson.title?.trim() || 'Leçon', content: htmlToText(lesson.content) })
    }
  }
  return out
}

/** Sources proposées pour un quiz : la section du quiz, ou tout le cours. */
export function quizSources(form: CourseFormLike, sectionId: number | null): QuizSource[] {
  const sources: QuizSource[] = []
  const section = form.sections.find(s => s.id === sectionId)
  if (section) {
    const lessons = sectionTexts(section)
    sources.push({
      key: 'section',
      label: `Cette section (${plural(lessons.length, 'texte rédigé', 'textes rédigés')})`,
      scopeTitle: section.title?.trim() || undefined,
      lessons,
    })
  }
  const all = form.sections.flatMap(sectionTexts)
  sources.push({ key: 'course', label: `Tout le cours (${plural(all.length, 'texte rédigé', 'textes rédigés')})`, lessons: all })
  return sources
}
