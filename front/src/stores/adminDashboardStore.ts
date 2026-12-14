/**
 * @file Pinia store for Admin Dashboard state and actions.
 */
import { defineStore } from 'pinia';
import type {
  AdminDashboardStats,
  ProfessorStat,
  RecentActivityItem,
  UserDistribution,
  MonthlyRegistration,
} from '../types/api/admin_dashboard';
import {
  fetchAdminDashboardStats,
  fetchAdminProfessors,
  fetchAdminRecentActivities,
  fetchAdminUserDistribution,
  fetchAdminMonthlyRegistrations,
} from '../services/api/adminDashboardService';
import { getApiErrorMessage } from '../services/api/errors';

/**
 * Interface for the Admin Dashboard store's state.
 */
export interface AdminDashboardState {
  stats: AdminDashboardStats | null;
  professors: ProfessorStat[];
  recentActivities: RecentActivityItem[];
  userDistribution: UserDistribution | null;
  monthlyRegistrations: MonthlyRegistration[];
  isLoading: boolean;
  error: string | null;
}

export const useAdminDashboardStore = defineStore('adminDashboard', {
  state: (): AdminDashboardState => ({
    stats: null,
    professors: [],
    recentActivities: [],
    userDistribution: null,
    monthlyRegistrations: [],
    isLoading: false,
    error: null,
  }),
  actions: {
    /** Runs one loader and turns its failure into a French message (never "Request failed…"). */
    async _load<T>(loader: () => Promise<T>, apply: (value: T) => void, fallback: string): Promise<void> {
      try {
        apply(await loader());
      } catch (err) {
        console.error(fallback, err);
        this.error = getApiErrorMessage(err, fallback);
      }
    },

    async loadAdminDashboardStats(): Promise<void> {
      await this._load(fetchAdminDashboardStats, v => { this.stats = v; },
        'Impossible de charger les statistiques.');
    },

    async loadAdminProfessors(): Promise<void> {
      await this._load(fetchAdminProfessors, v => { this.professors = v; },
        'Impossible de charger la liste des professeurs.');
    },

    async loadAdminRecentActivities(): Promise<void> {
      await this._load(fetchAdminRecentActivities, v => { this.recentActivities = v; },
        'Impossible de charger les activités récentes.');
    },

    async loadAdminUserDistribution(): Promise<void> {
      await this._load(fetchAdminUserDistribution, v => { this.userDistribution = v; },
        'Impossible de charger la répartition des utilisateurs.');
    },

    async loadAdminMonthlyRegistrations(): Promise<void> {
      await this._load(fetchAdminMonthlyRegistrations, v => { this.monthlyRegistrations = v; },
        'Impossible de charger les nouveaux comptes par mois.');
    },

    /** Loads every block of the dashboard; one failing block does not hide the others. */
    async loadAllAdminDashboardData(): Promise<void> {
      this.isLoading = true;
      this.error = null;
      await Promise.allSettled([
        this.loadAdminDashboardStats(),
        this.loadAdminProfessors(),
        this.loadAdminRecentActivities(),
        this.loadAdminUserDistribution(),
        this.loadAdminMonthlyRegistrations(),
      ]);
      this.isLoading = false;
    },
  },
});
