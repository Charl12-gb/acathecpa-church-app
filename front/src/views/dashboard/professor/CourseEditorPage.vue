<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, computed, nextTick, defineAsyncComponent, watch } from 'vue';
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router';
import axios from 'axios';
import CourseTestEditor from '../../../components/CourseTestEditor.vue';
import SearchableSelect from '../../../components/ui/SearchableSelect.vue';
import PageLoader from '../../../components/ui/PageLoader.vue';
import NewCategoryDialog from '../../../components/NewCategoryDialog.vue';
const FileUploader = defineAsyncComponent(() => import('../../../components/FileUploader.vue'));
const ContentEditor = defineAsyncComponent(() => import('../../../components/content/ContentEditor.vue'));
import { resolveMediaUrl } from '../../../services/api/upload';
import { getCategories, createCategory } from '../../../services/api/category';
import {
  getCourseById,
  createCourse,
  updateCourse,
  deleteCourseSection,
  createCourseSection,
  createCourseLesson,
  updateCourseSection,
  deleteCourseLesson,
  updateCourseLesson,
  publishCourse,
  videoUrlError,
} from '../../../services/api/course';
import { useAuthStore } from '../../../stores/auth';
import { confirmAction, notifyError, notifySuccess } from '../../../services/ui/feedback';
import { getApiErrorMessage } from '../../../services/api/errors';
import { plural } from '../../../services/ui/plural';
import {
  backupDateLabel,
  backupKey,
  purgeOldBackups,
  readBackup,
  removeBackup,
  timeLabel,
  writeBackup,
} from '../../../services/ui/draftBackup';
import { UserRole } from '../../../types/api/userTypes';
import type {
  Course,
  CourseSectionCreatePayload,
} from '../../../types/api';
import { CourseStatus } from '../../../types/api';
// Assistant IA (Claude) : la logique est dans components/ai.
import AiBalanceBar from '../../../components/ai/AiBalanceBar.vue';
import AiButton from '../../../components/ai/AiButton.vue';
import AiFieldEditButton from '../../../components/ai/AiFieldEditButton.vue';
import AiPhotoButton from '../../../components/ai/AiPhotoButton.vue';
import AiCoursePlanDialog from '../../../components/ai/AiCoursePlanDialog.vue';
import AiLessonDialog from '../../../components/ai/AiLessonDialog.vue';
import AiBatchLessonsDialog, { type BatchLesson } from '../../../components/ai/AiBatchLessonsDialog.vue';
import AiSectionEditDialog from '../../../components/ai/AiSectionEditDialog.vue';
import {
  applyCoursePlan,
  courseHasInfo,
  emptyTextLessons,
  findBatchLesson,
  isBatchLessonPending,
  otherLessonTitles,
  quizSources,
  startedSections,
} from '../../../components/ai/courseEditorAi';
import { useAiStore } from '../../../stores/aiAssistant';
import type { CourseLessonResult, CoursePlanResult, FieldValue, SectionEditResult } from '../../../services/api/ai';

const route = useRoute();
const router = useRouter();

const isLoading = ref(false);
// Loading an existing course: shown from the first render, until the form is filled.
const pageLoading = ref(!!route.params.id);
const loadError = ref<string | null>(null);
// /course-editor/<id> of a course that does not exist (any more): « Formation introuvable ».
const notFound = ref(false);
const error = ref<string | null>(null);
// Information after a save (e.g. the course stays a draft), shown above the form.
const notice = ref<string | null>(null);
const showPreview = ref(true);
const course_data = ref<Course | null>(null);
const courseSectionId = ref<number | null>(null);
const showTestModal = ref(false);

// Back to where the editor was opened from (« Tous les cours », tableau de bord…),
// or to the course list when the page was opened directly.
const goBack = () => {
  const back = (window.history.state as { back?: unknown } | null)?.back;
  if (typeof back === 'string' && back && !back.startsWith('/course-editor')) router.back();
  else router.push('/manage-courses');
};

// Categories loaded from the API. Only admins may create new ones.
const categories = ref<string[]>([]);
const authStore = useAuthStore();
const canCreateCategory = computed(() => authStore.hasMinRole(UserRole.ADMIN));

const loadCategories = async () => {
  try {
    const list = await getCategories();
    categories.value = list.map((c) => c.name);
  } catch {
    categories.value = [];
  }
};

const handleCategoryCreate = async (name: string) => {
  const trimmed = name.trim();
  if (!trimmed) return;
  // « théologie » when « Théologie » exists: the existing one is chosen.
  const existing = categories.value.find((c) => c.toLocaleLowerCase('fr') === trimmed.toLocaleLowerCase('fr'));
  if (existing) {
    courseForm.value.category = existing;
    return;
  }
  try {
    const created = await createCategory({ name: trimmed });
    categories.value.push(created.name); // name as tidied by the server
    courseForm.value.category = created.name;
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'La catégorie n’a pas pu être créée. Réessayez dans un instant.', { name: 'Catégorie' }));
  }
};

// Bouton + à côté du champ : fenêtre « Nouvelle catégorie » (administrateurs).
const categoryDialogOpen = ref(false);
const onCategoryCreated = (category: { name: string }, alreadyExisted: boolean) => {
  if (!alreadyExisted && !categories.value.includes(category.name)) {
    categories.value = [...categories.value, category.name].sort((a, b) => a.localeCompare(b, 'fr'));
  }
  courseForm.value.category = category.name;
  categoryDialogOpen.value = false;
  notifySuccess(alreadyExisted
    ? `La catégorie « ${category.name} » existe déjà : elle est choisie pour ce cours.`
    : `Catégorie « ${category.name} » créée et choisie pour ce cours.`);
};

// ── Step wizard ──
const currentStep = ref(1);
const totalSteps = 3;
const steps = [
  { num: 1, label: 'Informations', icon: 'bi-info-circle-fill' },
  { num: 2, label: 'Objectifs & Prérequis', icon: 'bi-trophy-fill' },
  { num: 3, label: 'Contenu', icon: 'bi-journal-richtext' },
];

const stepErrors = ref<string | null>(null);

// Brings the first invalid field into view and gives it the focus.
const focusFirstError = async () => {
  await nextTick();
  const field = document.querySelector<HTMLElement>('.editor-page .field-error, .editor-page .step-error-banner');
  const target = document.querySelector<HTMLElement>('.editor-page input.invalid, .editor-page .ss-invalid, .editor-page .field-error');
  (target || field)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  const focusable = target instanceof HTMLInputElement
    ? target
    : target?.querySelector<HTMLElement>('input, button, [tabindex]');
  focusable?.focus({ preventScroll: true });
};

const validateStep = (step: number): boolean => {
  stepErrors.value = null;
  errors.value = {};
  if (step === 1) {
    for (const [key, check] of Object.entries(step1Checks)) {
      const message = check();
      if (message) errors.value[key] = message;
    }
  }
  if (step === 3) {
    courseForm.value.sections.forEach((section: any, si: number) => {
      // A section or lesson with content needs a title (an empty one is ignored).
      if (!sectionIsBlank(section) && !section.title?.trim()) {
        errors.value[`section-${si}`] = 'Donnez un titre à cette section.';
      }
      (section.lessons || []).forEach((lesson: any, li: number) => {
        if (!lessonIsBlank(lesson) && !lesson.title?.trim()) {
          errors.value[`lesson-title-${si}-${li}`] = 'Donnez un titre à cette leçon.';
        }
        if (lesson.type !== 'video') return;
        const message = videoUrlError(lesson.content);
        if (message) errors.value[`lesson-${si}-${li}`] = message;
      });
    });
  }
  if (Object.keys(errors.value).length > 0) {
    stepErrors.value = 'Veuillez corriger les champs signalés avant de continuer.';
    void focusFirstError();
    return false;
  }
  return true;
};

const nextStep = () => {
  if (validateStep(currentStep.value) && currentStep.value < totalSteps) {
    currentStep.value++;
    window.scrollTo({ top: 0, behavior: 'smooth' });
    void flushAutosave(); // brouillon enregistré à chaque étape
  }
};

const prevStep = () => {
  if (currentStep.value > 1) {
    currentStep.value--;
    stepErrors.value = null;
    window.scrollTo({ top: 0, behavior: 'smooth' });
    void flushAutosave();
  }
};

const goToStep = (step: number) => {
  if (step < currentStep.value) {
    currentStep.value = step;
    stepErrors.value = null;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  } else if (step > currentStep.value) {
    // validate all intermediate steps
    for (let s = currentStep.value; s < step; s++) {
      if (!validateStep(s)) return;
    }
    currentStep.value = step;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }
  void flushAutosave();
};

const courseForm = ref<{
  id?: number; 
  title: string;
  description: string;
  category: string;
  level: string;  
  price: number | null;
  is_free: boolean;
  short_description: string | null;
  image_url?: string | null;
  objectives: string[]; 
  prerequisites: string[]; 
  status: CourseStatus;
  points_required_for_certificate: number | null;
  sections: any[];
}>({
  title: '',
  description: '',
  category: '',
  level: 'beginner',
  price: null,
  is_free: false, 
  short_description: null, 
  image_url: null, 
  objectives: [''],
  prerequisites: [''],
  status: CourseStatus.DRAFT,
  points_required_for_certificate: null,
  sections: [
    {
      title: '',
      order: 0,
      content_type: 'text',
      video_url: null,
      text_content: '', 
      test: null,
      lessons: [
        {
          title: '',
          type: 'video',
          duration: '',
          content: '', 
          order: 0,
          is_completed: false,
        },
      ],
    },
  ] as any[],
});

const errors = ref<Record<string, string>>({});
const clearError = (key: string) => {
  if (errors.value[key]) {
    const { [key]: _removed, ...rest } = errors.value;
    errors.value = rest;
  }
};

// Règles de l'étape 1, champ par champ (message d'erreur, ou null si le champ est bon).
const step1Checks: Record<string, () => string | null> = {
  title: () => {
    const title = courseForm.value.title;
    if (!title?.trim()) return 'Le titre est requis.';
    if (/[<>]/.test(title)) return 'Le titre ne peut pas contenir les caractères < ou >.';
    return null;
  },
  category: () => (courseForm.value.category ? null : 'La catégorie est requise.'),
  price: () => {
    const price = courseForm.value.price;
    if (price != null && price < 0) return 'Le prix ne peut pas être négatif.';
    if (!courseForm.value.is_free && (!price || price <= 0)) {
      return 'Le prix doit être supérieur à 0 pour un cours payant (ou cochez « Cours gratuit »).';
    }
    return null;
  },
};

// Une erreur déjà affichée est revérifiée à chaque saisie : elle disparaît dès que
// le champ est corrigé, sans attendre le clic sur « Suivant ».
const recheck = (key: string) => {
  if (!errors.value[key]) return;
  const message = step1Checks[key]();
  if (message) errors.value = { ...errors.value, [key]: message };
  else clearError(key);
  if (Object.keys(errors.value).length === 0) stepErrors.value = null;
};
watch(() => courseForm.value.title, () => recheck('title'));
watch(() => courseForm.value.category, () => recheck('category'));
watch(() => [courseForm.value.price, courseForm.value.is_free], () => recheck('price'));

// Computed property for total lessons count
const totalLessons = computed(() => {
  return courseForm.value.sections.reduce((total: number, section: any) => {
    return total + (section.lessons?.length || 0);
  }, 0);
});

// A professor edits only their own courses; admins may edit any course.
const canEditCourse = (course: Course) =>
  authStore.hasMinRole(UserRole.ADMIN) || course.instructor_id === authStore.user?.id;

const loadCourse = async (courseId: number) => {
    pageLoading.value = true;
    loadError.value = null;
    notFound.value = false;
    try {
      const fetchedCourse = await getCourseById(courseId);
      if (!canEditCourse(fetchedCourse)) {
        // Only its trainer (or an administrator) may edit a course.
        loadError.value = 'Vous ne pouvez modifier que vos propres cours.';
        notifyError('Vous ne pouvez modifier que vos propres cours.');
        router.replace('/manage-courses');
        return;
      }
      course_data.value = fetchedCourse;
      courseForm.value = {
        id: fetchedCourse.id,
        title: fetchedCourse.title,
        description: fetchedCourse.description || '',
        price: fetchedCourse.price ?? null,
        is_free: fetchedCourse.is_free ?? false,
        short_description: fetchedCourse.short_description || null,
        image_url: fetchedCourse.image_url || null,
        objectives: fetchedCourse.objectives && fetchedCourse.objectives?.length > 0 ? fetchedCourse.objectives : [''],
        prerequisites: fetchedCourse.prerequisites && fetchedCourse.prerequisites?.length > 0 ? fetchedCourse.prerequisites : [''],
        status: fetchedCourse.status || CourseStatus.DRAFT,
        points_required_for_certificate: fetchedCourse.points_required_for_certificate ?? null,
        category: fetchedCourse.category || '',
        level: fetchedCourse.level || 'beginner',
        sections: (fetchedCourse.sections || []).map((s: any) => ({
          id: s.id,
          title: s.title,
          order: s.order,
          content_type: s.content_type || 'text',
          video_url: s.video_url || null,
          text_content: s.text_content || '',
          test: s.test || null,
          lessons: (s.lessons || []).map((l: any) => ({
            id: l.id,
            title: l.title,
            type: l.type,
            duration: l.duration || '',
            // Video lessons keep their URL in video_url (older ones in content_body).
            content: l.type === 'video' ? (l.video_url || l.content_body || '') : (l.content_body || ''),
            order: l.order,
            is_completed: l.is_completed,
          })),
        })) as any[],
      };
      rememberSent();
      markSaved();
    } catch (err) {
      if (axios.isAxiosError(err) && err.response?.status === 404) {
        notFound.value = true;
      } else {
        console.error('Error loading course:', err);
        loadError.value = getApiErrorMessage(err, 'Impossible de charger ce cours. Vérifiez votre connexion puis rechargez la page.');
      }
    } finally {
      pageLoading.value = false;
    }
};

// ── Unsaved changes ──
// The form as last loaded or saved; leaving with other values asks first.
// Quizzes are saved by their own window: they never count as a change here,
// nor do the numbers the server gives to new sections and lessons.
const snapshotOf = (form: unknown = courseForm.value) => JSON.stringify(form, (key, value) => {
  if (key === 'test' || key === 'is_completed' || key === 'id') return undefined;
  return value === null || value === undefined ? '' : value;
});
let savedSnapshot = '';
const markSaved = () => { savedSnapshot = snapshotOf(); };
const hasUnsavedChanges = () =>
  !pageLoading.value && !loadError.value && !notFound.value && snapshotOf() !== savedSnapshot;

// ── Copie de secours dans le navigateur ──
// Tant que des modifications ne sont pas sur le serveur, une copie est gardée sur
// cet appareil (localStorage) : page fermée par erreur, onglet rechargé, session
// expirée… Elle est proposée à la prochaine ouverture du cours (ou de « Créer un
// cours » pour un cours qui n'a jamais pu être enregistré).
interface CourseBackup { form: any; step: number }
const restoreOffer = ref<{ key: string; savedAt: string; title: string; isNew: boolean; backup: CourseBackup } | null>(null);
// Le navigateur accepte-t-il les copies ? (navigation privée, espace plein…)
let backupWorks = true;
// Modifications pas encore sur le serveur (mis à jour après chaque copie ou envoi).
const dirty = ref(false);

const backupKeyFor = (id: number | 'nouveau') => {
  const userId = authStore.user?.id;
  return userId ? backupKey('cours', userId, id) : null;
};
const currentBackupKey = () => backupKeyFor(courseForm.value.id ?? 'nouveau');

const writeOrClearBackup = () => {
  if (restoreOffer.value || pageLoading.value || loadError.value || notFound.value) return;
  const key = currentBackupKey();
  dirty.value = hasUnsavedChanges();
  if (!key) return;
  if (dirty.value) {
    // Les quiz ont leur propre enregistrement : ils ne sont pas copiés.
    const form = JSON.parse(JSON.stringify(courseForm.value, (k, v) => (k === 'test' ? null : v)));
    backupWorks = writeBackup<CourseBackup>(key, { form, step: currentStep.value });
  } else {
    removeBackup(key);
  }
};

const clearBackups = () => {
  for (const key of [backupKeyFor('nouveau'), courseForm.value.id ? backupKeyFor(courseForm.value.id) : null]) {
    if (key) removeBackup(key);
  }
  dirty.value = false;
};

// Une copie plus récente que ce qui est enregistré : on propose de la reprendre.
const offerBackup = () => {
  const key = currentBackupKey();
  if (!key) return;
  const backup = readBackup<CourseBackup>(key);
  if (!backup?.data?.form) return;
  if (snapshotOf(backup.data.form) === savedSnapshot) {
    removeBackup(key); // rien de plus que ce qui est enregistré
    return;
  }
  restoreOffer.value = {
    key,
    savedAt: backup.savedAt,
    title: String(backup.data.form.title || '').trim(),
    isNew: !courseForm.value.id,
    backup: backup.data,
  };
};

const restoreBackup = () => {
  const offer = restoreOffer.value;
  if (!offer) return;
  const form = JSON.parse(JSON.stringify(offer.backup.form));
  const course = course_data.value;
  if (courseForm.value.id && course) {
    // Garder les numéros des sections et leçons qui existent encore, et leurs quiz.
    form.id = courseForm.value.id;
    const serverSections = new Map((course.sections || []).map((sec: any) => [sec.id, sec]));
    for (const section of form.sections || []) {
      const onServer: any = section.id ? serverSections.get(section.id) : null;
      if (!onServer) delete section.id;
      section.test = onServer?.test || null;
      const lessonIds = new Set((onServer?.lessons || []).map((l: any) => l.id));
      for (const lesson of section.lessons || []) {
        if (!lesson.id || !lessonIds.has(lesson.id)) delete lesson.id;
      }
    }
  } else {
    delete form.id;
    for (const section of form.sections || []) {
      delete section.id;
      section.test = null;
      for (const lesson of section.lessons || []) delete lesson.id;
    }
  }
  courseForm.value = form;
  currentStep.value = Math.min(Math.max(1, Number(offer.backup.step) || 1), totalSteps);
  restoreOffer.value = null;
  // Le watcher du formulaire garde la copie et relance l'enregistrement automatique.
};

const dismissBackup = async () => {
  const offer = restoreOffer.value;
  if (!offer) return;
  const confirmed = await confirmAction({
    title: 'Effacer le brouillon retrouvé ?',
    text: 'Ce qui avait été saisi et n’avait pas été enregistré sera définitivement effacé de cet appareil.',
    confirmText: 'Effacer',
    cancelText: 'Garder',
    danger: true,
  });
  if (!confirmed) return;
  removeBackup(offer.key);
  restoreOffer.value = null;
};

// ── Enregistrement automatique ──
// Un cours en brouillon est enregistré tout seul sur le serveur (à chaque étape,
// et quelques secondes après chaque modification) dès que l'étape 1 est remplie :
// titre, catégorie et prix (ou « Cours gratuit »). Il apparaît alors dans « Mes
// cours ». Un cours publié n'est jamais modifié en ligne sans un clic sur
// « Enregistrer le cours » : ses modifications restent dans la copie de secours.
type AutosaveState = 'idle' | 'saving' | 'saved' | 'error';
const autosaveState = ref<AutosaveState>('idle');
const autosaveAt = ref<Date | null>(null);
const autosaveError = ref('');
const autosaveSkipped = ref<string[]>([]);
// Page ouverte sur « Créer un cours » : le premier clic sur « Enregistrer le cours »
// reste dans l'éditeur pour créer les quiz, même si le brouillon existe déjà.
const openedAsNew = !route.params.id;
const manualSaveDone = ref(false);
const AUTOSAVE_DELAY = 3000;
const AUTOSAVE_MAX_WAIT = 20000;
let autosaveTimer: ReturnType<typeof setTimeout> | null = null;
let backupTimer: ReturnType<typeof setTimeout> | null = null;
let pendingSince = 0;
let inflight: Promise<boolean> | null = null;
// Page en train d'être quittée : l'adresse ne change pas (la navigation demandée continue).
let leaving = false;

const isPublishedOnline = () => course_data.value?.status === CourseStatus.PUBLISHED;
const step1Valid = () => Object.values(step1Checks).every((check) => check() === null);
const canAutosaveOnline = () =>
  !pageLoading.value && !loadError.value && !notFound.value && !isLoading.value
  && !restoreOffer.value && !isPublishedOnline() && step1Valid() && !!authStore.user;

const upperFirst = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** true si plus rien n'attend d'être envoyé. */
const runAutosave = async (): Promise<boolean> => {
  if (inflight) await inflight;
  if (!canAutosaveOnline() || !hasUnsavedChanges()) return !hasUnsavedChanges();
  const snapshot = snapshotOf();
  const track = { stage: '' };
  autosaveState.value = 'saving';
  inflight = (async () => {
    try {
      const { created, skipped } = await persistCourse('auto', track);
      autosaveSkipped.value = skipped;
      autosaveError.value = '';
      autosaveAt.value = new Date();
      autosaveState.value = 'saved';
      // Ce qui a été envoyé est sur le serveur ; un élément sauté reste « à enregistrer ».
      if (!skipped.length) savedSnapshot = snapshot;
      if (created) {
        const key = backupKeyFor('nouveau');
        if (key) removeBackup(key);
        notifySuccess('Votre cours est enregistré en brouillon : vous le retrouverez dans « Mes cours ».');
      }
      return true;
    } catch (err) {
      const reason = getApiErrorMessage(err, 'Réessayez dans un instant.', COURSE_FIELD_LABELS);
      autosaveError.value = track.stage ? `${upperFirst(track.stage)} n’a pas pu être enregistrée : ${reason}` : reason;
      autosaveState.value = 'error';
      return false;
    } finally {
      inflight = null;
      writeOrClearBackup();
    }
  })();
  return inflight;
};

const cancelAutosave = () => {
  if (autosaveTimer) clearTimeout(autosaveTimer);
  autosaveTimer = null;
  pendingSince = 0;
};
const flushAutosave = async () => {
  cancelAutosave();
  return runAutosave();
};
const scheduleAutosave = () => {
  if (autosaveTimer) clearTimeout(autosaveTimer);
  if (!pendingSince) pendingSince = Date.now();
  // Quelques secondes après la dernière frappe, et au plus tard toutes les 20 s.
  const wait = Math.max(0, Math.min(AUTOSAVE_DELAY, AUTOSAVE_MAX_WAIT - (Date.now() - pendingSince)));
  autosaveTimer = setTimeout(() => {
    autosaveTimer = null;
    pendingSince = 0;
    void runAutosave();
  }, wait);
};

watch(courseForm, () => {
  if (pageLoading.value || restoreOffer.value) return;
  if (backupTimer) clearTimeout(backupTimer);
  backupTimer = setTimeout(() => {
    backupTimer = null;
    writeOrClearBackup();
  }, 800);
  scheduleAutosave();
}, { deep: true });

// Petit état affiché dans la barre du haut.
const autosaveChip = computed(() => {
  if (pageLoading.value || loadError.value || notFound.value) return null;
  if (restoreOffer.value) {
    return { tone: 'local', icon: 'bi-pause-circle', text: 'Enregistrement automatique en attente', short: 'En attente',
      detail: 'Choisissez d’abord de reprendre ou non le brouillon retrouvé.' };
  }
  if (autosaveState.value === 'saving') {
    return { tone: 'saving', icon: '', text: 'Enregistrement…', short: 'Enregistrement…', detail: 'Enregistrement automatique du brouillon.' };
  }
  if (autosaveState.value === 'error') {
    return { tone: 'error', icon: 'bi-exclamation-triangle', text: 'Brouillon non enregistré', short: 'Non enregistré',
      detail: `${autosaveError.value} Vos modifications restent gardées sur cet appareil.` };
  }
  if (dirty.value && (isPublishedOnline() || !step1Valid())) {
    return {
      tone: 'local', icon: 'bi-laptop', text: 'Gardé sur cet appareil', short: 'Sur cet appareil',
      detail: isPublishedOnline()
        ? 'Ce cours est en ligne : vos modifications ne sont publiées qu’avec « Enregistrer le cours ». En attendant, elles sont gardées sur cet appareil.'
        : 'Le brouillon sera enregistré dans « Mes cours » dès que le titre, la catégorie et le prix (ou « Cours gratuit ») seront remplis. En attendant, il est gardé sur cet appareil.',
    };
  }
  if (autosaveState.value === 'saved' && autosaveAt.value) {
    if (autosaveSkipped.value.length) {
      return { tone: 'warn', icon: 'bi-exclamation-circle', text: `Brouillon enregistré en partie à ${timeLabel(autosaveAt.value)}`,
        short: 'Enregistré en partie',
        detail: `Pas encore enregistré : ${autosaveSkipped.value.join(' ; ')}. Complétez-les : le reste est gardé sur cet appareil.` };
    }
    return { tone: 'saved', icon: 'bi-cloud-check', text: `Brouillon enregistré à ${timeLabel(autosaveAt.value)}`,
      short: `Enregistré à ${timeLabel(autosaveAt.value)}`,
      detail: 'Le cours est enregistré automatiquement en brouillon dans « Mes cours ».' };
  }
  return null;
});

onBeforeRouteLeave(async (to) => {
  // Claude rédige encore des leçons (panneau réduit ou non) : quitter arrête la rédaction.
  if (batchDialog.value?.running && to.name !== 'login') {
    const leave = await confirmAction({
      title: 'Claude rédige encore les leçons',
      text: 'Si vous quittez cette page, la rédaction s’arrête : la leçon en cours ne sera pas ajoutée, '
        + 'mais ses crédits seront débités si Claude termine. Les leçons déjà rédigées restent dans le cours.',
      confirmText: 'Quitter quand même',
      cancelText: 'Rester sur la page',
    });
    if (!leave) return false;
  }
  if (!hasUnsavedChanges()) return true;
  writeOrClearBackup();
  // Session expirée : la copie reste sur cet appareil et sera proposée au retour.
  if (to.name === 'login') return true;
  if (canAutosaveOnline()) {
    leaving = true;
    try {
      await flushAutosave();
    } finally {
      leaving = false;
    }
    if (!hasUnsavedChanges()) return true;
  }
  const kept = backupWorks
    ? 'Elles restent gardées sur cet appareil : elles vous seront proposées quand vous reviendrez sur ce cours.'
    : 'Elles seront perdues.';
  let text: string;
  if (isPublishedOnline()) {
    text = `Ce cours est en ligne : vos modifications ne sont publiées qu’avec « Enregistrer le cours ». ${kept}`;
  } else if (!step1Valid()) {
    text = 'Le brouillon ne peut être enregistré qu’avec un titre, une catégorie et un prix (ou « Cours gratuit »). '
      + (backupWorks
        ? 'Ce que vous avez saisi reste gardé sur cet appareil : il vous sera proposé quand vous reviendrez sur ce cours.'
        : 'Ce que vous avez saisi sera perdu.');
  } else if (autosaveError.value) {
    text = `Vos dernières modifications n’ont pas pu être enregistrées. ${autosaveError.value} ${kept}`;
  } else if (autosaveSkipped.value.length) {
    text = `Pas encore enregistré : ${autosaveSkipped.value.join(' ; ')}. ${kept}`;
  } else {
    text = `Vos dernières modifications ne sont pas encore enregistrées. ${kept}`;
  }
  return confirmAction({
    title: 'Quitter sans enregistrer ?',
    text,
    confirmText: 'Quitter',
    cancelText: 'Rester sur la page',
  });
});

// Closing or reloading the tab: the copy is kept, and the browser shows its own warning.
const onBeforeUnload = (event: BeforeUnloadEvent) => {
  if (!hasUnsavedChanges() && !batchDialog.value?.running) return;
  writeOrClearBackup();
  event.preventDefault();
  event.returnValue = '';
};
// Onglet caché (autre application sur téléphone, onglet changé) : copie et envoi tout de suite.
const onVisibilityChange = () => {
  if (document.visibilityState !== 'hidden') return;
  if (backupTimer) {
    clearTimeout(backupTimer);
    backupTimer = null;
  }
  writeOrClearBackup();
  void flushAutosave();
};
onMounted(() => {
  window.addEventListener('beforeunload', onBeforeUnload);
  document.addEventListener('visibilitychange', onVisibilityChange);
});
onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', onBeforeUnload);
  document.removeEventListener('visibilitychange', onVisibilityChange);
  cancelAutosave();
  if (backupTimer) clearTimeout(backupTimer);
});

onMounted(async () => {
  purgeOldBackups();
  if (!route.params.id) markSaved(); // empty form of a new course
  await loadCategories();
  if (route.params.id) await loadCourse(Number(route.params.id));
  if (!loadError.value && !notFound.value) offerBackup();
});

// Add/remove dynamic fields
const addObjective = () => {
  courseForm.value.objectives.push('')
}

const removeObjective = (index: number) => {
  courseForm.value.objectives.splice(index, 1)
}

const addPrerequisite = () => {
  courseForm.value.prerequisites.push('')
}

const removePrerequisite = (index: number) => {
  courseForm.value.prerequisites.splice(index, 1)
}

const addSection = () => {
  courseForm.value.sections.push({
    title: '',
    order: courseForm.value.sections?.length,
    content_type: 'text',
    video_url: null,
    text_content: '',
    test: null,
    lessons: [],
  });
};

const removeSection = async (index: number, sectionId: number | null = null) => {
  if (sectionId) {
    const confirmed = await confirmAction({
      title: 'Supprimer cette section ?',
      text: 'Ses leçons et son quiz seront supprimés définitivement.',
      confirmText: 'Supprimer',
      danger: true,
    });
    if (!confirmed) return;
    try {
      await deleteCourseSection(sectionId);
    } catch (err) {
      notifyError(getApiErrorMessage(err, 'La section n’a pas pu être supprimée.'));
      return;
    }
    index = courseForm.value.sections.findIndex((s: any) => s.id === sectionId);
    if (index === -1) return;
  }
  courseForm.value.sections.splice(index, 1);
  // Update order for remaining sections
  courseForm.value.sections.forEach((section, i) => {
    section.order = i;
  });
};

const addLesson = (sectionIndex: number) => {
  courseForm.value.sections[sectionIndex].lessons.push({
    title: '',
    type: 'video',
    duration: '',
    content: '',
    order: courseForm.value.sections[sectionIndex].lessons?.length,
    is_completed: false,
  });
};

const removeLesson = async (sectionIndex: number, lessonIndex: number, lessonId: number | null = null) => {
  const lessons = courseForm.value.sections[sectionIndex].lessons;
  if (lessonId) {
    const confirmed = await confirmAction({
      title: 'Supprimer cette leçon ?',
      text: 'Elle sera supprimée définitivement du cours.',
      confirmText: 'Supprimer',
      danger: true,
    });
    if (!confirmed) return;
    try {
      await deleteCourseLesson(lessonId);
    } catch (err) {
      notifyError(getApiErrorMessage(err, 'La leçon n’a pas pu être supprimée.'));
      return;
    }
    lessonIndex = lessons.findIndex((l: any) => l.id === lessonId);
    if (lessonIndex === -1) return;
  }
  lessons.splice(lessonIndex, 1);
  lessons.forEach((lesson: any, i: number) => {
    lesson.order = i;
  });
};

const onQuizSaved = (savedTest: any) => {
  const section = courseForm.value.sections.find((sec: any) => sec.id === courseSectionId.value);
  if (section) section.test = savedTest;
};

const onQuizDeleted = () => {
  const section = courseForm.value.sections.find((sec: any) => sec.id === courseSectionId.value);
  if (section) section.test = null;
};

// « 3 questions, score requis 70 %, 2 tentatives » (vide : tentatives illimitées).
const quizSummary = (test: any) => {
  const parts = [
    plural(test.questions?.length || 0, 'question'),
    `score requis ${test.passing_score ?? 70} %`,
    test.max_attempts ? plural(test.max_attempts, 'tentative') : 'tentatives illimitées',
  ];
  if (test.duration_minutes) parts.push(`${test.duration_minutes} min`);
  return parts.join(', ');
};

// The quiz window is a Vue component: shown while showTestModal is true.
const openCreateTestModal = (incomingSectionId: number) => {
  courseSectionId.value = incomingSectionId;
  showTestModal.value = true;
};

const closeTestModal = () => {
  showTestModal.value = false;
};

// A section sends only the content of its type; the server then clears the
// other one (students no longer see a former text or video). The other content
// stays in the form until saving, so a wrong click can be undone.

// An untouched new section or lesson (no title, no content) is simply not saved.
const lessonIsBlank = (lesson: any) => !lesson.id && !lesson.title?.trim() && !lesson.content?.trim();
const sectionIsBlank = (section: any) =>
  !section.id && !section.title?.trim()
  && !(section.content_type === 'text' && section.text_content?.trim())
  && !(section.content_type === 'video' && section.video_url)
  && (section.lessons || []).every(lessonIsBlank);

// ── Envoi au serveur (« Enregistrer le cours » et enregistrement automatique) ──
// Dernier envoi de chaque objet : l'enregistrement automatique n'envoie que ce
// qui a changé depuis (le bouton, lui, envoie tout).
const lastSent = new Map<string, string>();

const coursePayloadOf = () => ({
  title: courseForm.value.title,
  description: courseForm.value.description,
  price: courseForm.value.price,
  is_free: courseForm.value.is_free,
  short_description: courseForm.value.short_description,
  image_url: courseForm.value.image_url,
  objectives: courseForm.value.objectives.filter(o => o.trim() !== ''),
  prerequisites: courseForm.value.prerequisites.filter(p => p.trim() !== ''),
  category: courseForm.value.category,
  level: courseForm.value.level,
  points_required_for_certificate: courseForm.value.points_required_for_certificate || null,
});

const sectionPayloadOf = (section: any, sectionIndex: number): CourseSectionCreatePayload => ({
  title: section.title,
  order: sectionIndex,
  content_type: section.content_type,
  video_url: section.content_type === 'video' ? section.video_url : undefined,
  text_content: section.content_type === 'text' ? section.text_content : undefined,
});

const lessonPayloadOf = (lesson: any, lessonIndex: number, sectionId: number) => {
  const isVideo = lesson.type === 'video';
  return {
    title: lesson.title,
    type: lesson.type,
    duration: lesson.duration,
    content_body: isVideo ? null : lesson.content,
    video_url: isVideo ? lesson.content : null,
    order: lessonIndex,
    section_id: sectionId,
  };
};

// Ce que le serveur a, d'après le cours tel qu'il vient d'être chargé.
const rememberSent = () => {
  lastSent.clear();
  lastSent.set('course', JSON.stringify(coursePayloadOf()));
  courseForm.value.sections.forEach((section: any, si: number) => {
    if (!section.id) return;
    lastSent.set(`section:${section.id}`, JSON.stringify(sectionPayloadOf(section, si)));
    (section.lessons || []).forEach((lesson: any, li: number) => {
      if (lesson.id) lastSent.set(`lesson:${lesson.id}`, JSON.stringify(lessonPayloadOf(lesson, li, section.id)));
    });
  });
};

/**
 * Envoie le cours, puis ses sections et ses leçons. Chaque objet garde son numéro
 * dès sa création : un nouvel essai le met à jour au lieu d'en créer un second.
 * `track.stage` dit ce qui était en cours d'envoi si une requête échoue.
 * En mode « auto », le statut n'est jamais changé, et une section ou une leçon
 * incomplète (sans titre, lien vidéo à corriger) est sautée et signalée.
 */
const persistCourse = async (
  mode: 'manual' | 'auto',
  track: { stage: string },
): Promise<{ courseId: number; created: boolean; skipped: string[] }> => {
  const auto = mode === 'auto';
  const skipped: string[] = [];
  const base = coursePayloadOf();
  const baseJson = JSON.stringify(base);
  const payload: any = { ...base };
  // Publishing is checked by the server (the course needs content), so it is
  // done after the sections and lessons are saved.
  if (!auto && courseForm.value.status !== CourseStatus.PUBLISHED) payload.status = CourseStatus.DRAFT;

  // 1. The course itself. A new course keeps its number at once: if a later
  //    step fails, the next click updates it instead of creating a second one.
  track.stage = '';
  let courseId = courseForm.value.id as number;
  const created = !courseId;
  if (created) {
    const course = await createCourse({ ...payload, status: CourseStatus.DRAFT });
    courseId = course.id;
    courseForm.value.id = course.id;
    course_data.value = course;
    if (!leaving && route.params.id !== String(course.id)) await router.replace(`/course-editor/${course.id}`);
  } else if (!auto || lastSent.get('course') !== baseJson) {
    await updateCourse(courseId, payload);
  }
  lastSent.set('course', baseJson);

  // 2. Sections and lessons: each one keeps its number as soon as it is created.
  for (const [sectionIndex, section] of courseForm.value.sections.entries()) {
    if (sectionIsBlank(section)) continue;
    const sectionName = `la section ${sectionIndex + 1}${section.title?.trim() ? ` « ${section.title.trim()} »` : ''}`;
    if (auto && !section.title?.trim()) {
      skipped.push(`${sectionName} (titre manquant)`);
      continue;
    }
    track.stage = sectionName;
    const sectionPayload = sectionPayloadOf(section, sectionIndex);
    const sectionJson = JSON.stringify(sectionPayload);
    if (section.id) {
      if (!auto || lastSent.get(`section:${section.id}`) !== sectionJson) {
        await updateCourseSection(section.id, sectionPayload);
      }
    } else {
      const newSection = await createCourseSection(courseId, sectionPayload);
      section.id = newSection.id;
    }
    lastSent.set(`section:${section.id}`, sectionJson);

    for (const [lessonIndex, lesson] of (section.lessons || []).entries()) {
      if (lessonIsBlank(lesson)) continue;
      const lessonName = `la leçon ${lessonIndex + 1}${lesson.title?.trim() ? ` « ${lesson.title.trim()} »` : ''} de la section ${sectionIndex + 1}`;
      if (auto && !lesson.title?.trim()) {
        skipped.push(`${lessonName} (titre manquant)`);
        continue;
      }
      if (auto && lesson.type === 'video' && videoUrlError(lesson.content)) {
        skipped.push(`${lessonName} (lien vidéo à corriger)`);
        continue;
      }
      track.stage = lessonName;
      const lessonPayload: any = lessonPayloadOf(lesson, lessonIndex, section.id);
      const lessonJson = JSON.stringify(lessonPayload);
      if (lesson.id) {
        if (!auto || lastSent.get(`lesson:${lesson.id}`) !== lessonJson) {
          await updateCourseLesson(lesson.id, lessonPayload);
        }
      } else {
        const newLesson = await createCourseLesson(section.id, lessonPayload);
        lesson.id = newLesson.id;
      }
      lastSent.set(`lesson:${lesson.id}`, lessonJson);
    }
  }
  track.stage = '';
  return { courseId, created, skipped };
};

const saveCourse = async () => {
  // L'enregistrement automatique en cours se termine d'abord, puis s'arrête.
  cancelAutosave();
  if (inflight) await inflight;
  isLoading.value = true;
  error.value = null;
  notice.value = null;
  errors.value = {};

  if (!validateStep(1)) {
    currentStep.value = 1;
    isLoading.value = false;
    void focusFirstError();
    return;
  }
  if (!validateStep(3)) {
    currentStep.value = 3;
    isLoading.value = false;
    return;
  }

  // What is being saved when a request fails, to say exactly what was not saved.
  const track = { stage: '' };
  try {
    const title = courseForm.value.title;
    const wantsPublished = courseForm.value.status === CourseStatus.PUBLISHED;
    const hasLesson = courseForm.value.sections.some((sec: any) =>
      (sec.lessons || []).some((l: any) => l.title?.trim()) || sec.test?.questions?.length);
    if (wantsPublished && !hasLesson) {
      error.value = 'Ajoutez au moins une leçon avant de publier, ou enregistrez le cours en brouillon.';
      window.scrollTo({ top: 0, behavior: 'smooth' });
      currentStep.value = totalSteps;
      isLoading.value = false;
      return;
    }

    // Premier enregistrement d'un cours ouvert sur « Créer un cours » (même si
    // l'enregistrement automatique en a déjà fait un brouillon).
    const firstSaveOfNew = openedAsNew && !manualSaveDone.value;
    const { courseId, created } = await persistCourse('manual', track);
    const isNew = created || firstSaveOfNew;

    // 3. Publication: if refused, the course stays a draft and the page says why.
    let publishRefusal: string | null = null;
    if (wantsPublished && course_data.value?.status !== CourseStatus.PUBLISHED) {
      try {
        course_data.value = await publishCourse(courseId);
      } catch (publishErr) {
        publishRefusal = getApiErrorMessage(publishErr, 'publication refusée');
      }
    }
    markSaved();
    clearBackups();
    manualSaveDone.value = true;
    autosaveState.value = 'idle';
    autosaveError.value = '';
    autosaveSkipped.value = [];

    if (isNew) {
      // Stay in the editor of the saved course: its sections now exist, so
      // their quizzes can be created right away.
      await loadCourse(courseId);
      currentStep.value = totalSteps;
    }
    if (publishRefusal) {
      notice.value = `« ${title} » est enregistré en brouillon : ${publishRefusal}`;
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } else if (isNew) {
      notifySuccess('Cours enregistré. Vous pouvez maintenant créer les quiz de vos sections.');
    } else {
      notifySuccess('Cours enregistré.');
      goBack();
    }
  } catch (err: any) {
    console.error('Erreur lors de l\'enregistrement du cours:', err);
    const reason = getApiErrorMessage(err, 'Réessayez dans un instant.', COURSE_FIELD_LABELS);
    const stage = track.stage;
    error.value = stage
      ? `Le cours n’est enregistré qu’en partie : ${stage} n’a pas pu être enregistrée.\n${reason}\n`
        + 'Ce qui la précède est bien enregistré. Corrigez puis cliquez de nouveau sur « Enregistrer le cours » : rien ne sera créé en double.'
      : `Le cours n’a pas pu être enregistré.\n${reason}`;
    window.scrollTo({ top: 0, behavior: 'smooth' }); // the message is above the form
  } finally {
    isLoading.value = false;
  }
};

const COURSE_FIELD_LABELS: Record<string, string> = {
  video_url: 'Lien de la vidéo',
  text_content: 'Contenu de la section',
  content_body: 'Contenu de la leçon',
  points_required_for_certificate: 'Points requis pour le certificat',
  category: 'Catégorie',
  level: 'Niveau',
};

// Price shown in the preview: never a negative or empty amount.
const previewPrice = computed(() => {
  const price = courseForm.value.price;
  if (courseForm.value.is_free) return 'Gratuit';
  if (price == null || !(price > 0)) return null;
  return `${price.toLocaleString('fr-FR')} XOF`;
});

// Toggle preview
const togglePreview = () => {
  showPreview.value = !showPreview.value;
};

const handleImageError = (event: Event) => {
  const target = event.target as HTMLImageElement | null;
  if (target) {
    target.style.display = 'none';
  }
};

const previewSections = computed(() => {
  return (courseForm.value.sections || []).filter((section: any) => section?.title?.trim());
});

const previewLessons = (section: any) => {
  return (section?.lessons || []).filter((lesson: any) => lesson?.title?.trim());
};

// Preview course removed as redundant

// ── Assistant IA (Claude) ──
// Claude propose, la personne voit l'aperçu et accepte : le texte va dans le
// formulaire, enregistré comme d'habitude avec « Enregistrer le cours ».
const ai = useAiStore();
onMounted(() => { void ai.load(); });

const aiContext = computed(() => ({
  kind: 'course' as const,
  title: courseForm.value.title?.trim() || undefined,
  description: (courseForm.value.short_description || courseForm.value.description || '').trim().slice(0, 1000) || undefined,
}));
const aiCourse = computed(() => ({
  title: courseForm.value.title?.trim() || '',
  description: (courseForm.value.short_description || courseForm.value.description || '').trim().slice(0, 1000) || undefined,
  level: courseForm.value.level,
}));
const noCourseTitle = computed(() => (courseForm.value.title?.trim() ? null : 'Donnez d’abord un titre au cours (étape 1).'));

// Plan du cours
const planOpen = ref(false);
const applyPlan = ({ plan, replaceInfo }: { plan: CoursePlanResult; replaceInfo: boolean }) => {
  applyCoursePlan(courseForm.value, plan, { replaceInfo, categories: categories.value, isBlankSection: sectionIsBlank });
  planOpen.value = false;
  notifySuccess('Plan ajouté à l’éditeur. Relisez-le, puis cliquez sur « Enregistrer le cours ».');
};

// Une leçon
const lessonTarget = ref<{ si: number; li: number } | null>(null);
const targetLesson = computed(() => {
  const t = lessonTarget.value;
  return t ? courseForm.value.sections[t.si]?.lessons?.[t.li] : null;
});
const targetSection = computed(() => (lessonTarget.value ? courseForm.value.sections[lessonTarget.value.si] : null));
const lessonAiReason = (lesson: any) => noCourseTitle.value || (lesson.title?.trim() ? null : 'Donnez d’abord un titre à la leçon.');
const applyLesson = (result: CourseLessonResult) => {
  const lesson = targetLesson.value;
  if (!lesson) return;
  lesson.content = result.content_body;
  if (result.duration) lesson.duration = result.duration;
};

// Toutes les leçons vides, l'une après l'autre
const batchOpen = ref(false);
const batchLessons = computed(() => emptyTextLessons(courseForm.value));
// Le panneau peut être réduit pendant la rédaction : le cours reste modifiable. Chaque
// texte va dans sa leçon (même déplacée) et n'écrase jamais un texte saisi entre-temps.
const batchDialog = ref<{ running: boolean } | null>(null);
const batchLessonPending = (item: BatchLesson) => isBatchLessonPending(courseForm.value, item);
const onBatchWritten = ({ item, result }: { item: BatchLesson; result: CourseLessonResult }) => {
  if (!batchLessonPending(item)) return;
  const lesson = findBatchLesson(courseForm.value, item);
  lesson.content = result.content_body;
  if (result.duration) lesson.duration = result.duration;
};

// Une section (son texte et ses leçons)
const sectionTarget = ref<number | null>(null);
const sectionForAi = computed(() => {
  const section = sectionTarget.value === null ? null : courseForm.value.sections[sectionTarget.value];
  if (!section) return null;
  return {
    title: section.title?.trim() || '',
    // Seule une section « Texte » a un texte ; les leçons vidéo n'envoient que leur titre.
    text_content: section.content_type === 'text' ? (section.text_content || '') : undefined,
    lessons: (section.lessons || []).map((l: any) =>
      (l.type === 'text' ? { title: l.title || '', content_body: l.content || '' } : { title: l.title || '' })),
  };
});
const applySectionEdit = (result: SectionEditResult['section']) => {
  const section = sectionTarget.value === null ? null : courseForm.value.sections[sectionTarget.value];
  if (!section) return;
  if (result.title?.trim()) section.title = result.title;
  if (section.content_type === 'text') section.text_content = result.text_content ?? section.text_content;
  (section.lessons || []).forEach((lesson: any, i: number) => {
    const proposed = result.lessons[i];
    if (!proposed) return;
    if (proposed.title?.trim()) lesson.title = proposed.title;
    if (lesson.type === 'text') lesson.content = proposed.content_body ?? lesson.content;
  });
};

const setField = (field: 'title' | 'short_description' | 'description', value: FieldValue) => {
  courseForm.value[field] = Array.isArray(value) ? value.join('\n') : value;
};
const setList = (field: 'objectives' | 'prerequisites', value: FieldValue) => {
  const list = (Array.isArray(value) ? value : String(value).split('\n')).map(v => v.trim()).filter(Boolean);
  courseForm.value[field] = list.length ? list : [''];
};
const asText = (value: FieldValue) => (Array.isArray(value) ? value.join('\n') : value);
const fieldLabel = (prefix: string, title: string | null | undefined) =>
  (title?.trim() ? `${prefix} « ${title.trim()} »` : prefix).slice(0, 100);

// Sources du quiz ouvert (texte des leçons, tel qu'il est dans l'éditeur)
const quizAiSources = computed(() => quizSources(courseForm.value, courseSectionId.value));
</script>

<template>
  <div class="editor-page">
    <!-- ── Toolbar ── -->
    <header v-if="!notFound" class="editor-toolbar">
      <div class="toolbar-left">
        <button class="btn-back" @click="goBack" title="Retour" aria-label="Retour">
          <i class="bi bi-arrow-left"></i>
        </button>
        <div class="toolbar-info">
          <h1 class="toolbar-title">{{ route.params.id ? 'Modifier le cours' : 'Créer un cours' }}</h1>
          <!-- Stepper sous le titre -->
          <div v-if="!pageLoading && !loadError" class="toolbar-stepper">
            <div v-for="step in steps" :key="step.num" class="stepper-item" :class="{ active: currentStep === step.num, done: currentStep > step.num }" @click="goToStep(step.num)">
              <div class="stepper-circle">
                <i v-if="currentStep > step.num" class="bi bi-check-lg"></i>
                <span v-else>{{ step.num }}</span>
              </div>
              <div class="stepper-label">
                <span class="stepper-label-text">{{ step.label }}</span>
              </div>
              <div v-if="step.num < totalSteps" class="stepper-line"></div>
            </div>
          </div>
        </div>
      </div>

      <div v-if="!pageLoading && !loadError" class="toolbar-actions">
        <div v-if="autosaveChip" class="autosave-chip" :class="`is-${autosaveChip.tone}`" :title="autosaveChip.detail" role="status">
          <span v-if="autosaveChip.tone === 'saving'" class="autosave-spinner" aria-hidden="true"></span>
          <i v-else class="bi" :class="autosaveChip.icon" aria-hidden="true"></i>
          <span class="autosave-text">{{ autosaveChip.text }}</span>
          <span class="autosave-short" aria-hidden="true">{{ autosaveChip.short }}</span>
          <span class="visually-hidden">{{ autosaveChip.detail }}</span>
          <button v-if="autosaveChip.tone === 'error'" type="button" class="autosave-retry" @click="flushAutosave">Réessayer</button>
        </div>
        <div class="toolbar-stats">
          <span class="stat-chip"><i class="bi bi-layers"></i> {{ plural(courseForm.sections.length, 'section') }}</span>
          <span class="stat-chip"><i class="bi bi-play-circle"></i> {{ plural(totalLessons, 'leçon') }}</span>
        </div>
        <button class="btn-preview" :class="{ active: showPreview }" @click="togglePreview" :disabled="isLoading">
          <i class="bi bi-eye"></i>
          <span class="btn-label">{{ showPreview ? 'Masquer aperçu' : 'Aperçu' }}</span>
        </button>
      </div>
    </header>

    <!-- Loading -->
    <PageLoader v-if="pageLoading" text="Chargement du cours…" />

    <!-- Course that does not exist (any more): no editor at all -->
    <section v-if="notFound" class="not-found-card" role="alert">
      <i class="bi bi-journal-x" aria-hidden="true"></i>
      <h1>Formation introuvable</h1>
      <p>Ce cours n’existe pas ou a été supprimé. Vérifiez le lien, ou retrouvez vos cours dans la liste.</p>
      <div class="not-found-actions">
        <button type="button" class="btn-step-prev" @click="goBack">
          <i class="bi bi-arrow-left"></i> Retour
        </button>
        <RouterLink to="/manage-courses" class="btn-step-next">
          <i class="bi bi-journal-bookmark"></i> Voir mes cours
        </RouterLink>
      </div>
    </section>

    <!-- Load error (the form stays hidden) or save error (shown above the form) -->
    <div v-if="loadError || error" class="error-banner" role="alert">
      <i class="bi bi-exclamation-triangle"></i>
      <span class="pre-line">{{ loadError || error }}</span>
    </div>
    <div v-if="notice && !loadError" class="notice-banner" role="status">
      <i class="bi bi-info-circle-fill"></i>
      <span>{{ notice }}</span>
      <button type="button" @click="notice = null" aria-label="Fermer"><i class="bi bi-x-lg"></i></button>
    </div>
    <div v-if="restoreOffer && !loadError && !pageLoading" class="restore-banner" role="alert">
      <i class="bi bi-clock-history" aria-hidden="true"></i>
      <div class="restore-text">
        <strong>{{ restoreOffer.isNew ? 'Un cours que vous aviez commencé n’a pas été enregistré' : 'Des modifications non enregistrées ont été retrouvées' }}</strong>
        <span>
          <template v-if="restoreOffer.isNew && restoreOffer.title">« {{ restoreOffer.title }} », gardé</template>
          <template v-else-if="restoreOffer.isNew">Gardé</template>
          <template v-else>Elles ont été gardées</template>
          sur cet appareil {{ backupDateLabel(restoreOffer.savedAt) }}. L’enregistrement automatique attend votre choix.
        </span>
      </div>
      <div class="restore-actions">
        <button type="button" class="btn-restore" @click="restoreBackup">
          <i class="bi bi-arrow-counterclockwise" aria-hidden="true"></i> Reprendre
        </button>
        <button type="button" class="btn-restore-dismiss" @click="dismissBackup">Ignorer</button>
      </div>
    </div>

    <!-- ── Main layout ── -->
    <div class="editor-grid" :class="{ 'with-preview': showPreview }" v-if="!pageLoading && !loadError && !notFound">

      <!-- ─ Form column ─ -->
      <div class="form-col">

        <AiBalanceBar />

        <!-- Step error -->
        <div v-if="stepErrors" class="step-error-banner">
          <i class="bi bi-exclamation-circle"></i>
          <span>{{ stepErrors }}</span>
        </div>

        <!-- ═══ ÉTAPE 1 : Informations de base ═══ -->
        <div v-show="currentStep === 1">
        <section class="editor-card">
          <div class="card-head">
            <span class="card-icon"><i class="bi bi-info-circle-fill"></i></span>
            <h2>Informations de base</h2>
          </div>
          <div class="card-inner">
            <div v-if="ai.available" class="ai-cta">
              <p>Claude peut vous proposer le titre, les objectifs, les sections et les leçons de ce cours.</p>
              <AiButton action="course_plan" label="Rédiger le plan avec Claude" @click="planOpen = true" />
            </div>

            <div class="field">
              <label for="course-title">Titre du cours <span class="req">*</span></label>
              <input id="course-title" type="text" :class="{ invalid: errors.title }" v-model="courseForm.title" placeholder="Ex : Introduction à l'Ancien Testament">
              <span v-if="errors.title" class="field-error">{{ errors.title }}</span>
              <div class="ai-inline">
                <AiFieldEditButton label="Titre du cours" format="text" :value="courseForm.title" :context="aiContext"
                  @apply="v => setField('title', v)" />
              </div>
            </div>

            <div class="field">
              <label>Description courte</label>
              <textarea v-model="courseForm.short_description" rows="2" placeholder="Ex : Parcourir les grands livres de l'Ancien Testament et leur message"></textarea>
              <div class="ai-inline">
                <AiFieldEditButton label="Description courte du cours" format="text" :value="courseForm.short_description"
                  :context="aiContext" @apply="v => setField('short_description', v)" />
              </div>
            </div>

            <div class="field-row">
              <div class="field">
                <label>Catégorie <span class="req">*</span></label>
                <div class="category-row">
                  <SearchableSelect
                    v-model="courseForm.category"
                    :options="categories"
                    :invalid="!!errors.category"
                    placeholder="Sélectionner une catégorie"
                    :creatable="canCreateCategory"
                    @create="handleCategoryCreate"
                  />
                  <button v-if="canCreateCategory" type="button" class="btn-add-category"
                    title="Ajouter une catégorie qui n’existe pas" aria-label="Ajouter une catégorie"
                    @click="categoryDialogOpen = true">
                    <i class="bi bi-plus-lg" aria-hidden="true"></i>
                  </button>
                </div>
                <small v-if="!canCreateCategory" class="field-hint">Catégorie absente ? Demandez-la à l'administration.</small>
                <span v-if="errors.category" class="field-error">{{ errors.category }}</span>
              </div>
              <div class="field">
                <label>Niveau</label>
                <SearchableSelect
                  v-model="courseForm.level"
                  :options="[
                    { value: 'beginner', label: 'Débutant' },
                    { value: 'intermediate', label: 'Intermédiaire' },
                    { value: 'advanced', label: 'Avancé' },
                  ]"
                  :searchable="false"
                />
              </div>
            </div>

            <div class="field-row">
              <div class="field checkbox-field">
                <label class="cb-label">
                  <input type="checkbox" v-model="courseForm.is_free" @change="courseForm.price = courseForm.is_free ? null : courseForm.price">
                  <span class="cb-box"><i class="bi bi-check"></i></span>
                  Cours gratuit
                </label>
              </div>
              <div class="field" v-if="!courseForm.is_free">
                <label for="course-price">Prix (XOF) <span class="req">*</span></label>
                <input id="course-price" type="number" :class="{ invalid: errors.price }" v-model.number="courseForm.price" min="1" step="1" placeholder="Ex : 5000">
                <span v-if="errors.price" class="field-error">{{ errors.price }}</span>
              </div>
            </div>

            <div class="field">
              <label>Image du cours</label>
              <FileUploader v-model="courseForm.image_url" category="image" />
              <AiPhotoButton :query="courseForm.title" @apply="p => courseForm.image_url = p.url" />
            </div>

            <div class="field-row">
              <div class="field">
                <label>Statut du cours</label>
                <SearchableSelect
                  v-model="courseForm.status"
                  :options="[
                    { value: CourseStatus.DRAFT, label: 'Brouillon' },
                    { value: CourseStatus.PUBLISHED, label: 'Publié' },
                  ]"
                  :searchable="false"
                />
              </div>
              <div class="field" style="flex:2">
                <label for="points-required">Points requis pour le certificat</label>
                <input id="points-required" type="number" min="0" step="1"
                  v-model.number="courseForm.points_required_for_certificate" placeholder="Aucun minimum">
                <small class="field-hint">Total des points des quiz réussis. Laissez vide pour n'exiger que la fin du cours.</small>
              </div>
            </div>

            <div class="field">
              <label>Description détaillée</label>
              <textarea v-model="courseForm.description" rows="4" placeholder="Décrivez votre cours en détail"></textarea>
              <div class="ai-inline">
                <AiFieldEditButton label="Description détaillée du cours" format="text" :value="courseForm.description"
                  :context="aiContext" @apply="v => setField('description', v)" />
              </div>
            </div>
          </div>
        </section>
        </div>

        <!-- ═══ ÉTAPE 2 : Objectifs & Prérequis ═══ -->
        <div v-show="currentStep === 2">
        <section class="editor-card">
          <div class="card-head">
            <span class="card-icon icon-green"><i class="bi bi-trophy-fill"></i></span>
            <h2>Objectifs d'apprentissage</h2>
          </div>
          <div class="card-inner">
            <div v-for="(_objective, index) in courseForm.objectives" :key="index" class="list-field">
              <span class="list-num">{{ index + 1 }}</span>
              <input type="text" v-model="courseForm.objectives[index]" placeholder="Ex : Situer les grands livres de la Bible dans leur contexte">
              <button class="btn-icon danger" @click="removeObjective(Number(index))" :disabled="courseForm.objectives?.length === 1" title="Supprimer">
                <i class="bi bi-x-lg"></i>
              </button>
            </div>
            <div class="list-actions">
              <button class="btn-add" @click="addObjective"><i class="bi bi-plus-circle"></i> Ajouter un objectif</button>
              <AiFieldEditButton label="Objectifs d'apprentissage" format="list" :value="courseForm.objectives"
                :context="aiContext" @apply="v => setList('objectives', v)" />
            </div>
          </div>
        </section>

        <!-- Card : Prérequis -->
        <section class="editor-card">
          <div class="card-head">
            <span class="card-icon icon-orange"><i class="bi bi-bookmark-check-fill"></i></span>
            <h2>Prérequis</h2>
          </div>
          <div class="card-inner">
            <div v-for="(_prerequisite, index) in courseForm.prerequisites" :key="index" class="list-field">
              <span class="list-num">{{ index + 1 }}</span>
              <input type="text" v-model="courseForm.prerequisites[index]" placeholder="Ex : Avoir lu l'Évangile selon Marc">
              <button class="btn-icon danger" @click="removePrerequisite(Number(index))" :disabled="courseForm.prerequisites?.length === 1" title="Supprimer">
                <i class="bi bi-x-lg"></i>
              </button>
            </div>
            <div class="list-actions">
              <button class="btn-add" @click="addPrerequisite"><i class="bi bi-plus-circle"></i> Ajouter un prérequis</button>
              <AiFieldEditButton label="Prérequis" format="list" :value="courseForm.prerequisites"
                :context="aiContext" @apply="v => setList('prerequisites', v)" />
            </div>
          </div>
        </section>
        </div>

        <!-- ═══ ÉTAPE 3 : Contenu du cours ═══ -->
        <div v-show="currentStep === 3">
        <section class="editor-card">
          <div class="card-head">
            <span class="card-icon icon-purple"><i class="bi bi-journal-richtext"></i></span>
            <h2>Contenu du cours</h2>
          </div>
          <div class="card-inner">
            <div v-if="ai.available" class="ai-cta">
              <p>Claude peut proposer un plan, puis rédiger les leçons de type texte.</p>
              <div class="ai-cta-actions">
                <AiButton action="course_plan" label="Rédiger le plan avec Claude" @click="planOpen = true" />
                <AiButton action="course_lesson" label="Rédiger toutes les leçons vides" icon="bi-collection"
                  :disabled-reason="noCourseTitle || (batchLessons.length ? null : 'Aucune leçon de type texte n’est vide.')"
                  @click="batchOpen = true" />
              </div>
            </div>


            <div v-for="(section, sectionIndex) in courseForm.sections" :key="sectionIndex" class="section-block">
              <!-- Section header -->
              <div class="section-head">
                <div class="section-head-left">
                  <span class="section-badge">{{ sectionIndex + 1 }}</span>
                  <span class="section-title-label">Section {{ sectionIndex + 1 }}</span>
                </div>
                <div class="section-head-right">
                  <button v-if="section?.id" class="btn-quiz" @click="openCreateTestModal(section?.id)">
                    <i class="bi bi-patch-question"></i> Quiz
                  </button>
                  <button class="btn-icon danger" @click="removeSection(Number(sectionIndex), section?.id)" :disabled="courseForm.sections?.length === 1" title="Supprimer la section">
                    <i class="bi bi-trash3"></i>
                  </button>
                </div>
              </div>

              <!-- Section body -->
              <div class="section-body">
                <div class="field">
                  <label :for="`section-title-${sectionIndex}`">Titre de la section</label>
                  <input
                    :id="`section-title-${sectionIndex}`"
                    type="text"
                    v-model="section.title"
                    :class="{ invalid: errors[`section-${sectionIndex}`] }"
                    placeholder="Ex : Introduction aux concepts de base"
                    @input="clearError(`section-${sectionIndex}`)"
                  >
                  <span v-if="errors[`section-${sectionIndex}`]" class="field-error">{{ errors[`section-${sectionIndex}`] }}</span>
                  <div class="ai-inline">
                    <AiButton action="section_edit" label="Modifier la section avec Claude" icon="bi-magic" size="sm"
                      :disabled-reason="noCourseTitle || (section.title?.trim() ? null : 'Donnez d’abord un titre à la section.')"
                      @click="sectionTarget = Number(sectionIndex)" />
                  </div>
                </div>

                <div class="field">
                  <label>Type de contenu</label>
                  <div class="type-selector">
                    <label class="type-option" :class="{ selected: section.content_type === 'text' }">
                      <input type="radio" :name="'stype'+sectionIndex" value="text" v-model="section.content_type">
                      <i class="bi bi-file-earmark-text"></i> Texte
                    </label>
                    <label class="type-option" :class="{ selected: section.content_type === 'video' }">
                      <input type="radio" :name="'stype'+sectionIndex" value="video" v-model="section.content_type">
                      <i class="bi bi-camera-video"></i> Vidéo
                    </label>
                    <label class="type-option" :class="{ selected: section.content_type === 'quiz' }">
                      <input type="radio" :name="'stype'+sectionIndex" value="quiz" v-model="section.content_type">
                      <i class="bi bi-ui-checks"></i> Quiz
                    </label>
                  </div>
                </div>

                <!-- Text content -->
                <div v-if="section.content_type === 'text'" class="field">
                  <label>Contenu texte</label>
                  <ContentEditor v-model="section.text_content" compact placeholder="Saisissez le contenu texte de cette section…" />
                  <div class="ai-inline">
                    <AiFieldEditButton :label="fieldLabel('Texte de la section', section.title)" format="html"
                      :value="section.text_content" :context="aiContext" @apply="v => section.text_content = asText(v)" />
                  </div>
                </div>

                <!-- Video content -->
                <div v-else-if="section.content_type === 'video'" class="field">
                  <label>Fichier vidéo</label>
                  <FileUploader v-model="section.video_url" category="video" />
                </div>

                <!-- Quiz content -->
                <div v-else-if="section.content_type === 'quiz'" class="quiz-config">
                  <div class="quiz-config-head">
                    <h3>Quiz de la section</h3>
                    <button v-if="section.id" type="button" class="btn-outline-sm" @click="openCreateTestModal(section.id)">
                      <i class="bi bi-pencil-square"></i> {{ section.test?.id ? 'Modifier le quiz' : 'Créer le quiz' }}
                    </button>
                  </div>
                  <p v-if="section.test?.id" class="quiz-hint">
                    <i class="bi bi-patch-check"></i>
                    « {{ section.test.title }} » : {{ quizSummary(section.test) }}.
                  </p>
                  <p v-else-if="section.id" class="quiz-hint"><i class="bi bi-lightbulb"></i> Aucun quiz pour l'instant.</p>
                  <p v-else class="quiz-hint"><i class="bi bi-lightbulb"></i> Enregistrez le cours une première fois pour pouvoir créer le quiz de cette section.</p>
                </div>

                <!-- Lessons -->
                <div class="lessons-zone">
                  <div class="lessons-head">
                    <span class="lessons-title"><i class="bi bi-collection-play"></i> Leçons complémentaires</span>
                    <span class="lessons-count">{{ plural(section.lessons?.length, 'leçon') }}</span>
                  </div>

                  <div v-if="section.lessons?.length === 0" class="lessons-empty">
                    <i class="bi bi-plus-circle-dotted"></i>
                    <p>Aucune leçon complémentaire</p>
                    <button class="btn-add small" @click="addLesson(Number(sectionIndex))">Ajouter la première leçon</button>
                  </div>

                  <div v-else class="lessons-list">
                    <div v-for="(lesson, lessonIndex) in section.lessons" :key="lessonIndex" class="lesson-card">
                      <div class="lesson-card-head">
                        <span class="lesson-num">{{ Number(lessonIndex) + 1 }}</span>
                        <span class="lesson-label">Leçon {{ Number(lessonIndex) + 1 }}</span>
                        <button class="btn-icon danger small" @click="removeLesson(Number(sectionIndex), Number(lessonIndex), lesson?.id)" title="Supprimer">
                          <i class="bi bi-x-lg"></i>
                        </button>
                      </div>
                      <div class="lesson-card-body">
                        <div class="field-row triple">
                          <div class="field" style="flex:3">
                            <input
                              type="text"
                              v-model="lesson.title"
                              :class="{ invalid: errors[`lesson-title-${sectionIndex}-${lessonIndex}`] }"
                              placeholder="Titre de la leçon"
                              aria-label="Titre de la leçon"
                              @input="clearError(`lesson-title-${sectionIndex}-${lessonIndex}`)"
                            >
                            <span v-if="errors[`lesson-title-${sectionIndex}-${lessonIndex}`]" class="field-error">{{ errors[`lesson-title-${sectionIndex}-${lessonIndex}`] }}</span>
                          </div>
                          <div class="field" style="flex:1">
                            <SearchableSelect
                              v-model="lesson.type"
                              :options="[
                                { value: 'video', label: 'Vidéo' },
                                { value: 'text', label: 'Texte' },
                              ]"
                              :searchable="false"
                            />
                          </div>
                          <div class="field" style="flex:1">
                            <input type="text" v-model="lesson.duration" placeholder="10min">
                          </div>
                        </div>
                        <div class="field">
                          <template v-if="lesson.type === 'video'">
                            <input
                              type="url"
                              v-model.trim="lesson.content"
                              :class="{ invalid: errors[`lesson-${sectionIndex}-${lessonIndex}`] }"
                              placeholder="URL de la vidéo (YouTube, Vimeo…)"
                              @input="clearError(`lesson-${sectionIndex}-${lessonIndex}`)"
                            >
                            <span v-if="errors[`lesson-${sectionIndex}-${lessonIndex}`]" class="field-error">{{ errors[`lesson-${sectionIndex}-${lessonIndex}`] }}</span>
                            <small v-else class="field-hint">Lien d'une vidéo YouTube ou Vimeo, par ex. https://www.youtube.com/watch?v=…</small>
                          </template>
                          <template v-else>
                            <ContentEditor v-model="lesson.content" compact placeholder="Contenu texte de la leçon" />
                            <div class="ai-inline">
                              <AiButton action="course_lesson" label="Rédiger avec Claude" size="sm"
                                :disabled-reason="lessonAiReason(lesson)"
                                @click="lessonTarget = { si: Number(sectionIndex), li: Number(lessonIndex) }" />
                              <AiFieldEditButton :label="fieldLabel('Contenu de la leçon', lesson.title)" format="html"
                                :value="lesson.content" :context="aiContext" @apply="v => lesson.content = asText(v)" />
                            </div>
                          </template>
                        </div>
                      </div>
                    </div>

                    <button class="btn-add small" @click="addLesson(Number(sectionIndex))">
                      <i class="bi bi-plus-circle"></i> Ajouter une leçon
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <button class="btn-add-section" @click="addSection">
              <i class="bi bi-plus-circle"></i> Ajouter une section
            </button>
          </div>
        </section>
        </div>

        <!-- ── Navigation buttons ── -->
        <div class="step-nav">
          <button v-if="currentStep > 1" class="btn-step-prev" @click="prevStep">
            <i class="bi bi-arrow-left"></i> Précédent
          </button>
          <div v-else></div>
          <button v-if="currentStep < totalSteps" class="btn-step-next" @click="nextStep">
            Suivant <i class="bi bi-arrow-right"></i>
          </button>
          <button v-else class="btn-save" @click="saveCourse" :disabled="isLoading">
            <span v-if="isLoading" class="spinner"></span>
            <i v-else class="bi bi-check-circle"></i>
            {{ isLoading ? 'Enregistrement…' : 'Enregistrer le cours' }}
          </button>
        </div>
      </div>

      <!-- ─ Preview column ─ -->
      <aside v-if="showPreview" class="preview-col">
        <div class="preview-panel">
          <div class="preview-head">
            <h2>Aperçu du cours</h2>
            <span class="pill">{{ plural(totalLessons, 'leçon') }}</span>
          </div>

          <div class="preview-body">
            <!-- Image -->
            <div class="preview-img-wrap">
              <img v-if="courseForm.image_url" :src="resolveMediaUrl(courseForm.image_url)" @error="handleImageError" alt="Aperçu">
              <div v-else class="preview-img-empty"><i class="bi bi-image"></i><span>Aucune image</span></div>
            </div>

            <h3 class="preview-title">{{ courseForm.title || 'Titre du cours' }}</h3>

            <div class="preview-tags">
              <span class="tag blue">{{ courseForm.category || 'Catégorie' }}</span>
              <span class="tag">{{ courseForm.level === 'beginner' ? 'Débutant' : courseForm.level === 'intermediate' ? 'Intermédiaire' : 'Avancé' }}</span>
              <span v-if="courseForm.is_free" class="tag green">Gratuit</span>
              <span v-else-if="previewPrice" class="tag orange">{{ previewPrice }}</span>
              <span v-else class="tag">Prix à définir</span>
            </div>

            <p v-if="courseForm.short_description" class="preview-desc">{{ courseForm.short_description }}</p>

            <!-- Objectives -->
            <div v-if="courseForm.objectives.some(o => o.trim())" class="preview-block">
              <h4><i class="bi bi-trophy"></i> Ce que vous apprendrez</h4>
              <ul>
                <li v-for="(obj, i) in courseForm.objectives.filter(o => o.trim())" :key="i">
                  <i class="bi bi-check2-circle"></i> {{ obj }}
                </li>
              </ul>
            </div>

            <!-- Prerequisites -->
            <div v-if="courseForm.prerequisites.some(r => r.trim())" class="preview-block">
              <h4><i class="bi bi-bookmark-check"></i> Prérequis</h4>
              <ul>
                <li v-for="(req, i) in courseForm.prerequisites.filter(r => r.trim())" :key="i">
                  <i class="bi bi-dot"></i> {{ req }}
                </li>
              </ul>
            </div>

            <!-- Sections -->
            <div class="preview-block">
              <h4><i class="bi bi-journal-richtext"></i> Contenu</h4>
              <div v-for="(section, index) in previewSections" :key="index" class="pv-section">
                <div class="pv-section-head">
                  <i :class="section.content_type === 'video' ? 'bi bi-play-circle-fill' : section.content_type === 'quiz' ? 'bi bi-patch-question-fill' : 'bi bi-file-earmark-text-fill'"></i>
                  <div>
                    <span class="pv-section-title">{{ section.title }}</span>
                    <span class="pv-section-meta">{{ plural(section.lessons?.length, 'leçon') }}</span>
                  </div>
                </div>
                <div v-if="previewLessons(section).length" class="pv-lessons">
                  <div v-for="(lesson, li) in previewLessons(section)" :key="li" class="pv-lesson">
                    <i class="bi bi-play-btn"></i>
                    <span>{{ lesson.title }}</span>
                    <span class="pv-dur">{{ lesson.duration }}</span>
                  </div>
                </div>
              </div>
            </div>

            <!-- Status -->
            <div class="preview-block">
              <h4><i class="bi bi-flag"></i> Statut</h4>
              <span class="tag" :class="courseForm.status === 'published' ? 'green' : 'yellow'">
                {{ courseForm.status === 'published' ? 'Publié' : 'Brouillon' }}
              </span>
            </div>

            <!-- Description -->
            <div v-if="courseForm.description" class="preview-block">
              <h4><i class="bi bi-card-text"></i> Description</h4>
              <p class="preview-full-desc">{{ courseForm.description }}</p>
            </div>
          </div>
        </div>
      </aside>
    </div>

    <CourseTestEditor
      v-if="courseSectionId !== null && showTestModal"
      :key="courseSectionId"
      :section-id="courseSectionId"
      modal-id="testEditorModal"
      :ai-course-title="courseForm.title"
      :ai-sources="quizAiSources"
      @saved="onQuizSaved"
      @deleted="onQuizDeleted"
      @close="closeTestModal"
    />

    <!-- Fenêtres de Claude -->
    <AiCoursePlanDialog
      :open="planOpen"
      :categories="categories"
      :initial-topic="courseForm.title"
      :initial-level="courseForm.level"
      :existing-sections="startedSections(courseForm, sectionIsBlank)"
      :has-info="courseHasInfo(courseForm)"
      @close="planOpen = false"
      @apply="applyPlan"
    />
    <AiLessonDialog
      v-if="targetLesson && targetSection"
      :open="!!lessonTarget"
      :course="aiCourse"
      :section-title="targetSection.title?.trim() || `Section ${(lessonTarget?.si ?? 0) + 1}`"
      :lesson-title="targetLesson.title?.trim() || ''"
      :other-lessons="otherLessonTitles(courseForm, targetLesson)"
      :has-content="!!targetLesson.content?.trim()"
      @close="lessonTarget = null"
      @apply="applyLesson"
    />
    <AiBatchLessonsDialog
      ref="batchDialog"
      :open="batchOpen"
      :course="aiCourse"
      :lessons="batchLessons"
      :is-pending="batchLessonPending"
      @close="batchOpen = false"
      @reopen="batchOpen = true"
      @written="onBatchWritten"
    />
    <AiSectionEditDialog
      v-if="sectionForAi"
      :open="sectionTarget !== null"
      :course="{ title: aiCourse.title, description: aiCourse.description }"
      :section="sectionForAi"
      @close="sectionTarget = null"
      @apply="applySectionEdit"
    />

    <NewCategoryDialog
      v-if="canCreateCategory"
      :open="categoryDialogOpen"
      :existing="categories"
      @close="categoryDialogOpen = false"
      @created="onCategoryCreated"
    />
  </div>
</template>

<style scoped lang="scss">
/* ── Palette ── */
$primary: #2453a7;
$primary-dark: #1a3f8a;
$primary-soft: #eaf2ff;
$dark: #1a2332;
$gray: #6b7280;
$gray-light: #f4f7fb;
$border: #dfe8f6;
$radius: 14px;
$radius-sm: 10px;
$shadow: 0 2px 12px rgba(36,83,167,.07);
$green: #16a34a;
$green-soft: #ecfdf5;
$orange: #ea580c;
$orange-soft: #fff7ed;
$purple: #7c3aed;
$purple-soft: #f3f0ff;
$red: #dc2626;
$red-soft: #fef2f2;
$yellow: #ca8a04;
$yellow-soft: #fefce8;

/* ── Page ── */
.editor-page {
  max-width: 1440px;
  margin: 0 auto;
  padding: 0 24px 48px;
}

/* ── Toolbar ── */
.editor-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px 20px;
  background: #fff;
  border: 1px solid $border;
  border-radius: $radius;
  padding: 16px 24px;
  margin-bottom: 28px;
  box-shadow: $shadow;
}
.toolbar-left {
  display: flex;
  align-items: center;
  gap: 14px;
  flex: 1 1 auto;
  min-width: 0;
}
.toolbar-info {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}
.btn-back {
  width: 40px; height: 40px;
  border-radius: 10px;
  border: 1px solid $border;
  background: $gray-light;
  color: $dark;
  font-size: 1.1rem;
  cursor: pointer;
  display: grid; place-items: center;
  transition: .2s;
  &:hover { background: $primary-soft; color: $primary; border-color: $primary; }
}
.toolbar-title {
  font-size: 1.15rem;
  font-weight: 700;
  color: $dark;
  margin: 0;
  line-height: 1.2;
}
.toolbar-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px 12px;
  margin-left: auto;
}
.toolbar-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.stat-chip {
  white-space: nowrap;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  background: $primary-soft;
  color: $primary;
  font-size: .78rem;
  font-weight: 600;
  padding: 5px 12px;
  border-radius: 20px;
  i { font-size: .85rem; }
}
.btn-preview, .btn-save {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 9px 18px;
  border-radius: $radius-sm;
  font-size: .85rem;
  font-weight: 600;
  border: none;
  cursor: pointer;
  transition: .2s;
}
.btn-preview {
  background: $gray-light;
  color: $gray;
  border: 1px solid $border;
  &:hover, &.active { background: $primary-soft; color: $primary; border-color: $primary; }
}
.btn-save {
  background: $primary;
  color: #fff;
  &:hover { background: $primary-dark; }
  &:disabled { opacity: .6; cursor: not-allowed; }
}
.btn-label { white-space: nowrap; }
.spinner {
  width: 16px; height: 16px;
  border: 2px solid rgba(255,255,255,.3);
  border-top-color: #fff;
  border-radius: 50%;
  animation: spin .6s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

/* ── Loading / Error ── */
.loading-state {
  text-align: center;
  padding: 80px 0;
  color: $gray;
  .spinner-lg {
    width: 40px; height: 40px;
    border: 3px solid $border;
    border-top-color: $primary;
    border-radius: 50%;
    animation: spin .7s linear infinite;
    margin: 0 auto 16px;
  }
}
.error-banner {
  display: flex;
  align-items: center;
  gap: 10px;
  background: $red-soft;
  color: $red;
  border: 1px solid $red;
  border-radius: $radius-sm;
  padding: 12px 18px;
  margin-bottom: 20px;
  font-size: .9rem;
  font-weight: 500;
  .pre-line { white-space: pre-line; }
}
.not-found-card {
  max-width: 560px;
  margin: 48px auto;
  padding: 40px 28px;
  text-align: center;
  background: #fff;
  border: 1px solid $border;
  border-radius: $radius;
  box-shadow: $shadow;
  > i { font-size: 2.6rem; color: $primary; }
  h1 { font-size: 1.35rem; font-weight: 700; color: $dark; margin: 12px 0 8px; }
  p { color: $gray; margin: 0 auto 24px; max-width: 420px; }
}
.not-found-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 12px;
  a { text-decoration: none; }
}
.notice-banner {
  display: flex;
  align-items: center;
  gap: 10px;
  background: #fff7e6;
  color: #7a4b00;
  border: 1px solid #f5d48a;
  border-radius: $radius-sm;
  padding: 12px 18px;
  margin-bottom: 20px;
  font-size: .9rem;
  font-weight: 500;
  span { flex: 1; }
  button { background: none; border: 0; color: inherit; cursor: pointer; }
}

/* ── Grid ── */
.editor-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 28px;
  &.with-preview {
    grid-template-columns: 1fr 380px;
  }
}

/* ── Editor card ── */
.editor-card {
  background: #fff;
  border: 1px solid $border;
  border-radius: $radius;
  box-shadow: $shadow;
  margin-bottom: 24px;
  overflow: hidden;
}
.card-head {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 18px 24px;
  border-bottom: 1px solid $border;
  background: $gray-light;
  h2 {
    font-size: 1rem;
    font-weight: 700;
    color: $dark;
    margin: 0;
  }
}
.card-icon {
  width: 34px; height: 34px;
  border-radius: 9px;
  display: grid; place-items: center;
  font-size: 1rem;
  background: $primary-soft;
  color: $primary;
  &.icon-green { background: $green-soft; color: $green; }
  &.icon-orange { background: $orange-soft; color: $orange; }
  &.icon-purple { background: $purple-soft; color: $purple; }
}
.card-inner {
  padding: 24px;
}

/* ── Fields ── */
.field {
  margin-bottom: 18px;
  &:last-child { margin-bottom: 0; }
  label {
    display: block;
    font-size: .82rem;
    font-weight: 600;
    color: $dark;
    margin-bottom: 6px;
  }
  input[type="text"], input[type="url"], input[type="number"],
  textarea, select {
    width: 100%;
    padding: 10px 14px;
    border: 1px solid $border;
    border-radius: $radius-sm;
    font-size: .88rem;
    color: $dark;
    background: #fff;
    transition: .2s;
    &:focus {
      outline: none;
      border-color: $primary;
      box-shadow: 0 0 0 3px rgba($primary, .1);
    }
    &.invalid {
      border-color: $red;
      &:focus { box-shadow: 0 0 0 3px rgba($red, .1); }
    }
    &::placeholder { color: #b0b8c9; }
  }
  textarea { resize: vertical; }
  select { cursor: pointer; }
}
.field-row {
  display: flex;
  gap: 16px;
  & > .field { flex: 1; }
  &.triple { gap: 12px; }
}
.field-error {
  display: block;
  font-size: .78rem;
  color: $red;
  margin-top: 4px;
}
.field-hint {
  display: block;
  font-size: .76rem;
  color: $gray;
  margin-top: 6px;
  i { margin-right: 4px; }
}
.req { color: $red; }

/* ── Enregistrement automatique ── */
.autosave-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 100%;
  padding: 5px 10px;
  border-radius: 20px;
  font-size: .76rem;
  font-weight: 600;
  white-space: nowrap;
  background: $gray-light;
  color: $gray;
  cursor: default;
  i { font-size: .9rem; }
  &.is-saved { background: $green-soft; color: $green; }
  &.is-saving { background: $primary-soft; color: $primary; }
  &.is-local { background: $yellow-soft; color: $yellow; }
  &.is-warn { background: $orange-soft; color: $orange; }
  &.is-error { background: $red-soft; color: $red; }
}
.autosave-text, .autosave-short { overflow: hidden; text-overflow: ellipsis; }
.autosave-short { display: none; }
.autosave-spinner {
  width: 12px;
  height: 12px;
  border: 2px solid rgba($primary, .25);
  border-top-color: $primary;
  border-radius: 50%;
  animation: autosave-spin .8s linear infinite;
}
@keyframes autosave-spin { to { transform: rotate(360deg); } }
.autosave-retry {
  margin-left: 2px;
  padding: 0 0 0 6px;
  border: 0;
  border-left: 1px solid rgba($red, .3);
  background: transparent;
  color: inherit;
  font-weight: 700;
  text-decoration: underline;
  cursor: pointer;
}
.restore-banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px 16px;
  margin-bottom: 20px;
  padding: 14px 18px;
  border: 1px solid #fde68a;
  border-radius: $radius;
  background: $yellow-soft;
  color: #713f12;
  > i { font-size: 1.3rem; color: $yellow; }
}
.restore-text {
  flex: 1 1 280px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: .86rem;
  strong { font-size: .92rem; color: #713f12; }
}
.restore-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.btn-restore, .btn-restore-dismiss {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  border-radius: $radius-sm;
  font-size: .84rem;
  font-weight: 600;
  cursor: pointer;
}
.btn-restore { border: 0; background: $primary; color: #fff; &:hover { background: $primary-dark; } }
.btn-restore-dismiss { border: 1px solid #e5d9a8; background: #fff; color: #713f12; &:hover { background: #fffdf3; } }
@media (prefers-reduced-motion: reduce) { .autosave-spinner { animation-duration: 2s; } }

/* ── Catégorie : liste + bouton « + » (administrateurs) ── */
.category-row {
  display: flex;
  align-items: stretch;
  gap: 8px;
  & > :first-child { flex: 1; min-width: 0; }
}
.btn-add-category {
  flex-shrink: 0;
  width: 42px;
  min-height: 42px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid $primary;
  border-radius: $radius-sm;
  background: $primary-soft;
  color: $primary;
  font-size: 1.05rem;
  transition: .2s;
  &:hover { background: $primary; color: #fff; }
  &:focus-visible { outline: none; box-shadow: 0 0 0 3px rgba($primary, .25); }
}

/* ── Checkbox ── */
// La case se place à hauteur du champ voisin (« Prix ») : sous l'emplacement
// de son libellé, centrée sur la hauteur du champ.
.checkbox-field { display: flex; align-items: flex-start; padding-top: 26px; }
// « .field .cb-label » : plus précis que « .field label » (display: block), qui
// envoyait la case au-dessus de son libellé (18j).
.field .cb-label,
.cb-label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 42px;
  margin-bottom: 0;
  font-size: .88rem;
  font-weight: 500;
  color: $dark;
  cursor: pointer;
  // Masquée mais toujours atteignable au clavier (Tab puis Espace).
  input {
    position: absolute;
    width: 1px; height: 1px;
    opacity: 0;
    pointer-events: none;
  }
  &.small { font-size: .82rem; }
}
.cb-box {
  flex-shrink: 0;
  width: 20px; height: 20px;
  border: 2px solid $border;
  border-radius: 5px;
  display: grid; place-items: center;
  font-size: .7rem;
  color: transparent;
  transition: .2s;
}
.cb-label input:checked + .cb-box {
  background: $primary;
  border-color: $primary;
  color: #fff;
}
.cb-label input:focus-visible + .cb-box {
  border-color: $primary;
  box-shadow: 0 0 0 3px rgba($primary, .2);
}

/* ── List fields (objectives / prerequisites) ── */
.list-field {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
  input {
    flex: 1;
    padding: 10px 14px;
    border: 1px solid $border;
    border-radius: $radius-sm;
    font-size: .88rem;
    color: $dark;
    transition: .2s;
    &:focus { outline: none; border-color: $primary; box-shadow: 0 0 0 3px rgba($primary,.1); }
    &::placeholder { color: #b0b8c9; }
  }
}
.list-num {
  width: 28px; height: 28px;
  border-radius: 50%;
  background: $primary-soft;
  color: $primary;
  font-size: .75rem;
  font-weight: 700;
  display: grid; place-items: center;
  flex-shrink: 0;
}

/* ── Icon buttons ── */
.btn-icon {
  width: 34px; height: 34px;
  border-radius: 8px;
  border: 1px solid $border;
  background: #fff;
  color: $gray;
  font-size: .85rem;
  cursor: pointer;
  display: grid; place-items: center;
  transition: .2s;
  flex-shrink: 0;
  &.danger:hover { background: $red-soft; color: $red; border-color: $red; }
  &.small { width: 28px; height: 28px; font-size: .7rem; border-radius: 6px; }
  &:disabled { opacity: .35; cursor: not-allowed; }
}

/* ── Add buttons ── */
.btn-add {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  background: $primary-soft;
  color: $primary;
  border: 1px dashed $primary;
  border-radius: $radius-sm;
  font-size: .82rem;
  font-weight: 600;
  cursor: pointer;
  transition: .2s;
  &:hover { background: $primary; color: #fff; }
  &.small { padding: 6px 12px; font-size: .78rem; }
}
.btn-add-section {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  width: 100%;
  padding: 14px;
  background: $primary-soft;
  color: $primary;
  border: 2px dashed rgba($primary, .35);
  border-radius: $radius;
  font-size: .9rem;
  font-weight: 700;
  cursor: pointer;
  transition: .2s;
  &:hover { background: $primary; color: #fff; border-color: $primary; }
}

/* ── Section block ── */
.section-block {
  border: 1px solid $border;
  border-radius: $radius;
  margin-bottom: 20px;
  overflow: hidden;
  background: #fff;
}
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 20px;
  background: linear-gradient(135deg, $primary-soft, #f0f4ff);
  border-bottom: 1px solid $border;
}
.section-head-left {
  display: flex;
  align-items: center;
  gap: 10px;
}
.section-badge {
  width: 30px; height: 30px;
  border-radius: 8px;
  background: $primary;
  color: #fff;
  font-size: .82rem;
  font-weight: 700;
  display: grid; place-items: center;
}
.section-title-label {
  font-size: .9rem;
  font-weight: 700;
  color: $dark;
}
.section-head-right {
  display: flex;
  align-items: center;
  gap: 8px;
}
.btn-quiz {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 14px;
  border-radius: 8px;
  background: $purple-soft;
  color: $purple;
  border: 1px solid rgba($purple, .3);
  font-size: .78rem;
  font-weight: 600;
  cursor: pointer;
  transition: .2s;
  &:hover { background: $purple; color: #fff; }
}
.section-body {
  padding: 20px;
}

/* ── Type selector (radio cards) ── */
.type-selector {
  display: flex;
  gap: 10px;
}
.type-option {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 10px 14px;
  border: 1px solid $border;
  border-radius: $radius-sm;
  font-size: .82rem;
  font-weight: 600;
  color: $gray;
  cursor: pointer;
  transition: .2s;
  input { display: none; }
  i { font-size: 1rem; }
  &:hover { border-color: $primary; color: $primary; }
  &.selected {
    background: $primary-soft;
    border-color: $primary;
    color: $primary;
  }
}

/* ── Quiz config ── */
.quiz-config {
  background: $gray-light;
  border: 1px solid $border;
  border-radius: $radius-sm;
  padding: 18px;
  margin-bottom: 18px;
}
.quiz-config-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
  h3 {
    font-size: .9rem;
    font-weight: 700;
    color: $dark;
    margin: 0;
  }
}
.btn-outline-sm {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 12px;
  border: 1px solid $primary;
  border-radius: 7px;
  background: transparent;
  color: $primary;
  font-size: .76rem;
  font-weight: 600;
  cursor: pointer;
  transition: .2s;
  &:hover { background: $primary; color: #fff; }
}
.quiz-hint {
  margin-top: 14px;
  padding: 10px 14px;
  background: $primary-soft;
  border-radius: 8px;
  font-size: .78rem;
  color: $primary-dark;
  i { margin-right: 6px; }
}

/* ── Lessons ── */
.lessons-zone {
  margin-top: 22px;
  padding-top: 18px;
  border-top: 1px dashed $border;
}
.lessons-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}
.lessons-title {
  font-size: .88rem;
  font-weight: 700;
  color: $dark;
  i { margin-right: 6px; color: $primary; }
}
.lessons-count {
  font-size: .76rem;
  color: $gray;
  background: $gray-light;
  padding: 3px 10px;
  border-radius: 12px;
  white-space: nowrap;
  flex-shrink: 0;
}
.lessons-empty {
  text-align: center;
  padding: 24px;
  color: $gray;
  i { font-size: 2rem; display: block; margin-bottom: 8px; opacity: .4; }
  p { font-size: .82rem; margin: 0 0 10px; }
}
.lessons-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.lesson-card {
  border: 1px solid $border;
  border-radius: $radius-sm;
  overflow: hidden;
  background: #fff;
}
.lesson-card-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: $gray-light;
  border-bottom: 1px solid $border;
}
.lesson-num {
  width: 22px; height: 22px;
  border-radius: 50%;
  background: $primary-soft;
  color: $primary;
  font-size: .68rem;
  font-weight: 700;
  display: grid; place-items: center;
}
.lesson-label {
  flex: 1;
  font-size: .8rem;
  font-weight: 600;
  color: $dark;
}
.lesson-card-body {
  padding: 12px 14px;
}

/* ── Preview panel ── */
.preview-col {
  position: relative;
}
.preview-panel {
  position: sticky;
  top: 20px;
  background: #fff;
  border: 1px solid $border;
  border-radius: $radius;
  box-shadow: $shadow;
  overflow: hidden;
}
.preview-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  border-bottom: 1px solid $border;
  background: $gray-light;
  h2 {
    font-size: .95rem;
    font-weight: 700;
    color: $dark;
    margin: 0;
  }
}
.pill {
  background: $primary-soft;
  color: $primary;
  font-size: .72rem;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 12px;
}
.preview-body {
  padding: 20px;
  max-height: calc(100vh - 140px);
  overflow-y: auto;
}
.preview-img-wrap {
  border-radius: $radius-sm;
  overflow: hidden;
  margin-bottom: 16px;
  img {
    width: 100%;
    height: 180px;
    object-fit: cover;
    display: block;
  }
}
.preview-img-empty {
  height: 160px;
  background: $gray-light;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  color: #b0b8c9;
  border-radius: $radius-sm;
  i { font-size: 2rem; }
  span { font-size: .8rem; }
}
.preview-title {
  font-size: 1.1rem;
  font-weight: 700;
  color: $dark;
  margin: 0 0 10px;
}
.preview-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 14px;
}
.tag {
  display: inline-block;
  padding: 4px 10px;
  border-radius: 6px;
  font-size: .72rem;
  font-weight: 600;
  background: $gray-light;
  color: $gray;
  &.blue { background: $primary-soft; color: $primary; }
  &.green { background: $green-soft; color: $green; }
  &.orange { background: $orange-soft; color: $orange; }
  &.yellow { background: $yellow-soft; color: $yellow; }
}
.preview-desc {
  font-size: .82rem;
  color: $gray;
  margin: 0 0 16px;
  line-height: 1.5;
}
.preview-block {
  margin-bottom: 18px;
  h4 {
    font-size: .82rem;
    font-weight: 700;
    color: $dark;
    margin: 0 0 10px;
    display: flex;
    align-items: center;
    gap: 6px;
    i { color: $primary; font-size: .9rem; }
  }
  ul {
    list-style: none;
    padding: 0;
    margin: 0;
    li {
      font-size: .8rem;
      color: $gray;
      padding: 3px 0;
      display: flex;
      align-items: center;
      gap: 6px;
      i { color: $green; font-size: .85rem; }
    }
  }
}
.preview-full-desc {
  font-size: .8rem;
  color: $gray;
  line-height: 1.55;
  max-height: 140px;
  overflow-y: auto;
  margin: 0;
}

/* Preview sections */
.pv-section {
  border: 1px solid $border;
  border-radius: $radius-sm;
  margin-bottom: 10px;
  overflow: hidden;
}
.pv-section-head {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  background: $gray-light;
  i { color: $primary; font-size: .95rem; }
}
.pv-section-title {
  display: block;
  font-size: .8rem;
  font-weight: 600;
  color: $dark;
}
.pv-section-meta {
  display: block;
  font-size: .7rem;
  color: $gray;
}
.pv-lessons {
  padding: 8px 14px;
}
.pv-lesson {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 5px 0;
  font-size: .76rem;
  color: $gray;
  border-bottom: 1px solid $border;
  &:last-child { border-bottom: none; }
  i { font-size: .75rem; color: $primary; }
  span:first-of-type { flex: 1; }
}
.pv-dur {
  font-size: .7rem;
  color: #b0b8c9;
}

/* ── Stepper (under title) ── */
.toolbar-stepper {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  row-gap: 4px;
}
.stepper-item {
  display: flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  flex-shrink: 0;
  padding: 2px 6px;
  border-radius: 6px;
  transition: .2s;
  &:hover { background: rgba($primary-soft, .5); }
}
.stepper-circle {
  width: 22px; height: 22px;
  border-radius: 50%;
  display: grid; place-items: center;
  font-size: .68rem;
  font-weight: 700;
  border: 1.5px solid $border;
  background: $gray-light;
  color: $gray;
  transition: .3s;
  span { line-height: 1; }
}
.stepper-label {
  display: flex;
  flex-direction: column;
}
.stepper-label-text {
  font-size: .74rem;
  font-weight: 600;
  color: $gray;
  transition: .3s;
}
.stepper-line {
  flex: 0 0 20px;
  height: 1.5px;
  background: $border;
  margin: 0 4px;
  transition: .3s;
}
.stepper-item.active {
  .stepper-circle {
    background: $primary;
    border-color: $primary;
    color: #fff;
    box-shadow: 0 0 0 2px rgba($primary, .1);
  }
  .stepper-label-text { color: $primary; font-weight: 700; }
}
.stepper-item.done {
  .stepper-circle {
    background: $green;
    border-color: $green;
    color: #fff;
  }
  .stepper-label-text { color: $green; }
  & + .stepper-item .stepper-line,
  .stepper-line {
    background: $green;
  }
}
.stepper-item.done .stepper-line {
  background: $green;
}

/* ── Step navigation ── */
.step-nav {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 8px;
  padding: 0 2px;
}
.btn-step-prev, .btn-step-next {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 12px 28px;
  border-radius: $radius-sm;
  font-size: .88rem;
  font-weight: 600;
  cursor: pointer;
  transition: .2s;
  border: none;
}
.btn-step-prev {
  background: $gray-light;
  color: $gray;
  border: 1px solid $border;
  &:hover { background: $primary-soft; color: $primary; border-color: $primary; }
}
.btn-step-next {
  background: $primary;
  color: #fff;
  &:hover { background: $primary-dark; }
}

/* ── Step error banner ── */
.step-error-banner {
  display: flex;
  align-items: center;
  gap: 10px;
  background: $orange-soft;
  color: $orange;
  border: 1px solid rgba($orange, .3);
  border-radius: $radius-sm;
  padding: 12px 18px;
  margin-bottom: 20px;
  font-size: .85rem;
  font-weight: 500;
  i { font-size: 1.1rem; }
}

/* ── Assistant IA (Claude) ── */
.ai-cta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 16px;
  margin-bottom: 20px;
  padding: 12px 16px;
  border: 1px dashed rgba(109, 40, 217, .35);
  border-radius: $radius-sm;
  background: #fbfaff;
  p { margin: 0; flex: 1 1 260px; font-size: .86rem; color: #4b3a75; }
}
.ai-cta-actions { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-start; }
.ai-inline {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 6px;
  &:empty { display: none; }
}
.list-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

/* ── Responsive ── */
@media (max-width: 1100px) {
  .editor-grid.with-preview {
    grid-template-columns: 1fr;
  }
  .preview-panel {
    position: relative;
    top: auto;
  }
}
@media (max-width: 768px) {
  .editor-toolbar {
    flex-direction: column;
    align-items: flex-start;
    gap: 12px;
  }
  .toolbar-actions {
    flex-wrap: wrap;
    width: 100%;
  }
  .toolbar-stats { order: 2; width: 100%; }
  // Pastille du brouillon à gauche, bouton d'aperçu à droite, sur la même ligne.
  .autosave-chip { min-width: 0; margin-right: auto; }
  .autosave-text { display: none; }
  .autosave-short { display: inline; }
  .field-row { flex-direction: column; gap: 0; }
  .checkbox-field { padding-top: 0; }
  .field-row.triple { flex-direction: column; gap: 0; }
  .type-selector { flex-direction: column; }
  .editor-page { padding: 0 12px 32px; }
  .card-inner { padding: 16px; }
  .section-body { padding: 14px; }
  .btn-label { display: none; }
  .toolbar-stepper { display: none; }
  .stepper-line { flex: 0 0 20px; margin: 0 4px; }
  .stepper-label-text { font-size: .72rem; }
  .stepper-circle { width: 28px; height: 28px; font-size: .72rem; }
  .step-nav { gap: 12px; }
  .btn-step-prev, .btn-step-next { padding: 10px 20px; font-size: .82rem; }
}
</style>