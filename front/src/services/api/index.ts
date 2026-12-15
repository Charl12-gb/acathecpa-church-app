import axios, { AxiosInstance, InternalAxiosRequestConfig, AxiosError } from 'axios';
import router from '../../router';
import { useAuthStore } from '../../stores/auth';
import { notifyInfo } from '../ui/feedback';
import { API_BASE_URL } from './Env';

let isRefreshing = false;
let failedQueue: any[] = [];

// Session expirée : une page publique reste affichée (visiteur), une page privée
// renvoie à la connexion avec un message (25d).
const SESSION_EXPIRED_MESSAGE = 'Votre session a expiré. Reconnectez-vous pour retrouver votre espace.';

const withoutSession = (request: any) => {
  if (request.headers) delete request.headers.Authorization;
  return request;
};

const processQueue = (error: any, token: string | null = null) => {
  failedQueue.forEach(prom => {
    if (error) {
      prom.reject(error);
    } else {
      prom.resolve(token);
    }
  });

  failedQueue = [];
};

const apiClient: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request Interceptor
apiClient.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = localStorage.getItem('token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error: AxiosError) => Promise.reject(error)
);

// Refresh token function (extracted here for clarity)
const refreshToken = async (): Promise<string> => {
  const currentRefreshToken = localStorage.getItem('refreshToken');
  if (!currentRefreshToken) {
    throw new Error('No refresh token available');
  }

  const response = await axios.post(`${API_BASE_URL}/auth/token/refresh`, null, {
    headers: {
      Authorization: `Bearer ${currentRefreshToken}`,
    },
  });

  const { access_token: newAccessToken, refresh_token: newRefreshToken } = response.data;

  localStorage.setItem('token', newAccessToken);
  if (newRefreshToken) {
    localStorage.setItem('refreshToken', newRefreshToken);
  }

  return newAccessToken;
};

// Response Interceptor
apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError & { config: any }) => {
    const originalRequest = error.config;

    // A visitor without a session gets a plain 401 on public pages
    // (catalogue, course page): there is nothing to refresh or expire.
    const hasSession = !!localStorage.getItem('refreshToken');

    if (error.response?.status === 401 && hasSession && !originalRequest._retry) {
      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          failedQueue.push({
            resolve: (token: string | null) => {
              if (token) originalRequest.headers.Authorization = 'Bearer ' + token;
              else withoutSession(originalRequest);
              resolve(apiClient(originalRequest));
            },
            reject: (err: any) => reject(err),
          });
        });
      }

      originalRequest._retry = true;
      isRefreshing = true;

      try {
        const newToken = await refreshToken();
        processQueue(null, newToken);
        originalRequest.headers.Authorization = 'Bearer ' + newToken;
        return apiClient(originalRequest);
      } catch (err) {
        useAuthStore().clearSession();
        const current = router.currentRoute.value;
        const privatePage = current.matched.some(record => record.meta.requiresAuth);

        if (!privatePage) {
          // Page publique (catalogue, fiche d'un cours…) : on la garde, en visiteur.
          processQueue(null, null);
          notifyInfo(SESSION_EXPIRED_MESSAGE);
          return apiClient(withoutSession(originalRequest));
        }

        processQueue(err, null);
        router.push({ name: 'login', query: { sessionExpired: '1', redirect: current.fullPath } });
        return Promise.reject(err);
      } finally {
        isRefreshing = false;
      }
    }

    return Promise.reject(error);
  }
);

export default apiClient;
