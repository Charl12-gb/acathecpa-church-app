/**
 * @file Defines TypeScript interfaces for Admin Dashboard related API data structures.
 */

/**
 * Represents overall statistics for the admin dashboard.
 */
export interface AdminDashboardStats {
  /** Total number of users in the system. */
  total_users: number;
  /** Total number of professors. */
  total_professors: number;
  /** Total number of courses offered. */
  total_courses: number;
  /** Number of new course enrollments in the last month. */
  new_enrollments_last_month: number;
}

/**
 * Represents statistics for a single professor, typically used in lists on the admin dashboard.
 */
export interface ProfessorStat {
  /** Professor's unique identifier. */
  id: number;
  /** Professor's full name. */
  name: string;
  /** Professor's email address. */
  email: string;
  /** Number of courses taught by the professor. */
  courses_count: number;
  /** Number of published courses by the professor. */
  published_courses_count: number;
  /** Total number of students enrolled in the professor's courses. */
  students_count: number;
  /** Number of active students enrolled in the professor's courses. */
  active_students_count: number;
  /** Average rating of the professor's courses. */
  average_rating: number;
  /** Professor specialization. */
  specialization?: string | null;
  /** Professor phone number. */
  phone?: string | null;
  /** Account status. */
  is_active: boolean;
  /** Latest published course date in ISO format. */
  latest_course_published_at?: string | null;
}

/**
 * Represents a single recent activity item in the system.
 */
export interface RecentActivityItem {
  /** Activity unique identifier ("course-3", "user-12", "audit-40"). */
  id: string;
  /** Name of the user who performed the action. */
  user_name: string;
  /** Activity code: 'course_created', 'user_registered' or an audit action ('user.deactivated'…). */
  action: string;
  /** Name of the resource involved (e.g., course title, section name). */
  resource_name: string;
  /** Timestamp of when the activity occurred (ISO format string). */
  timestamp: string;
}

/**
 * Represents the distribution of users by role.
 */
export interface UserDistribution {
  /** Total number of students. */
  students_count: number;
  /** Total number of professors. */
  professors_count: number;
  /** Total number of administrators. */
  admins_count: number;
}

/**
 * Represents the number of user registrations for a specific month.
 */
export interface MonthlyRegistration {
  /** Short French month label (e.g. "août", "déc."). */
  month: string;
  /** ISO date of the first day of the month (e.g. "2026-08-01"). */
  month_start?: string;
  /** Number of registrations in that month. */
  count: number;
}
