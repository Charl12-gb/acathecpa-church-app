// Based on backend/app/schemas/token.py
export interface TokenResponse {
  access_token: string;
  refresh_token?: string;
  token_type: string;
}

// For login form data (OAuth2PasswordRequestForm)
export interface LoginPayload {
  username: string; // Corresponds to email in our case
  password: string;
}

/** Email preferences of the logged-in user (profile > Notifications). */
export interface NotificationPreferences {
  /** Live session scheduled or moved in one of the user's courses. */
  notify_live_sessions: boolean;
  /** News of the academy (new courses, events). */
  notify_newsletter: boolean;
}

/** Public figures shown on the home page (GET /stats). */
export interface PublicStats {
  courses: number;
  professors: number;
  students: number;
  certificates: number;
  countries: number;
}
