import apiClient from './index';
import { User, UserCreatePayload, TokenResponse, LoginPayload, MeUpdatePayload } from '../../types/api';
import type { NotificationPreferences, PublicStats } from '../../types/api/authTypes';

export const register = async (userData: UserCreatePayload): Promise<User> => {
  const response = await apiClient.post<User>('/auth/register', userData);
  return response.data;
};

export const login = async (credentials: LoginPayload): Promise<TokenResponse> => {
  // FastAPI's OAuth2PasswordRequestForm expects form data
  const formData = new URLSearchParams();
  formData.append('username', credentials.username);
  formData.append('password', credentials.password);

  const response = await apiClient.post<TokenResponse>('/auth/login', formData, {
    headers: {
      'Content-Type': 'application/x-www-form-urlencoded',
    },
  });
  return response.data;
};

export const refreshToken = async (currentToken: string): Promise<TokenResponse> => {
  const response = await apiClient.post<TokenResponse>('/auth/token/refresh', null, { // No body needed for this specific endpoint
     headers: {
         'Authorization': `Bearer ${currentToken}`
     }
  });
  return response.data;
};

export const getMe = async (): Promise<User> => {
  const response = await apiClient.get<User>('/auth/users/me');
  return response.data;
};

export const updateMe = async (data: MeUpdatePayload): Promise<User> => {
  const response = await apiClient.patch<User>('/auth/users/me', data);
  return response.data;
};

export const requestPasswordReset = async (email: string): Promise<{ message: string }> => {
  const response = await apiClient.post<{ message: string }>('/auth/forgot-password', { email });
  return response.data; // Backend returns a message like {"message": "..."}
};

export const resetPassword = async (token: string, newPassword: string): Promise<{ message: string }> => {
  const response = await apiClient.post<{ message: string }>('/auth/reset-password', {
    token: token,
    new_password: newPassword,
  });
  return response.data; // Backend returns a message like {"message": "..."}
};

/** Réponse du changement de mot de passe : les autres appareils sont déconnectés,
 * celui-ci reçoit de nouveaux jetons pour rester connecté. */
export interface ChangePasswordResponse {
  message: string;
  access_token?: string;
  refresh_token?: string;
}

/** The logged-in user changes their own password. */
export const changePassword = async (currentPassword: string, newPassword: string): Promise<ChangePasswordResponse> => {
  const response = await apiClient.post<ChangePasswordResponse>('/auth/change-password', {
    current_password: currentPassword,
    new_password: newPassword,
  });
  return response.data;
};

/** Confirms the email address from the link sent at sign-up. */
export const verifyEmail = async (token: string): Promise<{ message: string }> =>
  (await apiClient.post<{ message: string }>('/auth/verify-email', { token })).data;

/** Sends the confirmation link again to the logged-in user. */
export const resendVerification = async (): Promise<{ message: string }> =>
  (await apiClient.post<{ message: string }>('/auth/resend-verification')).data;

/** Email preferences of the logged-in user. */
export const getNotificationPreferences = async (): Promise<NotificationPreferences> =>
  (await apiClient.get<NotificationPreferences>('/auth/notification-preferences')).data;

export const updateNotificationPreferences = async (
  data: Partial<NotificationPreferences>,
): Promise<NotificationPreferences> =>
  (await apiClient.patch<NotificationPreferences>('/auth/notification-preferences', data)).data;

/** Public figures of the home page (published courses, professors, students…). */
export const getPublicStats = async (): Promise<PublicStats> =>
  (await apiClient.get<PublicStats>('/stats')).data;
