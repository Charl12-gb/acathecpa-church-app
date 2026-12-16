import apiClient from './index';
import { 
    Professor,
    ProfessorProfile,
    ProfessorProfileCreatePayload,
    ProfessorProfileUpdatePayload,
} from '../../types/api';

import { getUserById, getUsers as getAllUsers } from './user';

export interface ProfessorUserAndProfileCreatePayload {
    name?: string;
    email: string;
    password?: string;
    phone?: string | null;
    country?: string | null;
    birthdate?: string | null;
    specialization: string;
    bio?: string | null;
    education?: any[];
    experience?: any[];
    skills?: string[];
    social_links?: any;
    /** Photo envoyée par /uploads/ (catégorie image). */
    avatar_url?: string | null;
}

/** Réponse de la création : `invitation_sent` dit si un email d'invitation est parti. */
export type ProfessorCreateResult = Professor & { invitation_sent?: boolean };

export async function getProfessor(userId: number): Promise<Professor> {
    const user = await getUserById(userId);
    return user as Professor;
}

export async function createProfessorUserAndProfile(payload: ProfessorUserAndProfileCreatePayload): Promise<ProfessorCreateResult> {
    const response = await apiClient.post<ProfessorCreateResult>(`/professors/`, payload);
    return response.data;
}

export async function createProfessorProfile(userId: number, profileData: ProfessorProfileCreatePayload): Promise<ProfessorProfile> {
    const response = await apiClient.post<ProfessorProfile>(`professors/${userId}/profile`, profileData);
    return response.data;
}

export async function updateProfessorProfile(userId: number, profileData: ProfessorProfileUpdatePayload): Promise<ProfessorProfile> {
    const response = await apiClient.put<ProfessorProfile>(`professors/${userId}/profile`, profileData);
    return response.data;
}

export async function deleteProfessorProfile(userId: number): Promise<void> {
    await apiClient.delete(`professors/${userId}/profile`);
}

export async function getProfessors(params: { skip?: number; limit?: number; [key: string]: any } = {}): Promise<Professor[]> {
  const { skip = 0, limit = 100, ...rest } = params;
  const users = await getAllUsers('professor', skip, limit, rest);
  return users as Professor[];
}

/** The logged-in professor's own public profile (shown to students on course pages). */
export interface MyProfessorProfile {
  specialization: string;
  bio: string | null;
  skills: string[];
}

export const getMyProfessorProfile = async (): Promise<MyProfessorProfile> => {
  const response = await apiClient.get<MyProfessorProfile>('/professors/me/profile');
  return response.data;
};

export const updateMyProfessorProfile = async (data: Partial<MyProfessorProfile>): Promise<MyProfessorProfile> => {
  const response = await apiClient.put<MyProfessorProfile>('/professors/me/profile', data);
  return response.data;
};
