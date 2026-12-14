// Modération de tous les cours par l'administration (admins et super admins).
import apiClient from './index';

export type AdminCourseStatus = 'draft' | 'published' | 'archived' | (string & {});

export interface AdminCourseInstructor {
  id: number;
  name: string;
  email: string;
  role: string | null;
}

export interface AdminCourseRow {
  id: number;
  title: string;
  image_url: string | null;
  category: string | null;
  level: string | null;
  price: number | null;
  is_free: boolean;
  status: AdminCourseStatus;
  instructor: AdminCourseInstructor | null;
  students_count: number;
  revenue: number;
  created_at: string;
  updated_at: string;
}

export interface AdminCourseOptions {
  statuses: AdminCourseStatus[];
  instructors: AdminCourseInstructor[];
}

/** Libellés des statuts de cours. */
export const COURSE_STATUS_LABELS: Record<string, string> = {
  draft: 'Brouillon',
  published: 'Publié',
  archived: 'Archivé',
};

export const courseStatusLabel = (status: string | null | undefined): string =>
  (status && COURSE_STATUS_LABELS[status]) || status || '—';

export const getAdminCourses = async (
  params: { search?: string; status?: string; instructor?: number } = {},
): Promise<AdminCourseRow[]> => (await apiClient.get<AdminCourseRow[]>('/admin/courses', { params })).data;

export const getAdminCourseOptions = async (): Promise<AdminCourseOptions> =>
  (await apiClient.get<AdminCourseOptions>('/admin/courses/options')).data;

export const updateAdminCourse = async (
  courseId: number,
  data: { status?: AdminCourseStatus; instructor_id?: number },
): Promise<AdminCourseRow> => (await apiClient.patch<AdminCourseRow>(`/admin/courses/${courseId}`, data)).data;

export const deleteAdminCourse = async (courseId: number): Promise<void> => {
  await apiClient.delete(`/admin/courses/${courseId}`);
};
