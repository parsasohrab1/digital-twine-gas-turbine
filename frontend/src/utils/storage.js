/**
 * Auth storage helpers.
 * Prefer short-lived access tokens in sessionStorage.
 * Full httpOnly cookie transport requires backend Set-Cookie support (tracked as follow-up).
 */

const STORAGE_KEYS = {
  TOKEN: 'token',
  REFRESH_TOKEN: 'refresh_token',
  USER: 'user',
  CSRF_TOKEN: 'csrf_token',
  DATA_MODE: 'data_mode',
};

export const getToken = () => {
  try {
    return sessionStorage.getItem(STORAGE_KEYS.TOKEN);
  } catch (error) {
    console.error('Error getting token from storage:', error);
    return null;
  }
};

export const setToken = (token) => {
  try {
    if (token) {
      sessionStorage.setItem(STORAGE_KEYS.TOKEN, token);
    } else {
      sessionStorage.removeItem(STORAGE_KEYS.TOKEN);
    }
  } catch (error) {
    console.error('Error setting token in storage:', error);
  }
};

export const removeToken = () => {
  try {
    sessionStorage.removeItem(STORAGE_KEYS.TOKEN);
  } catch (error) {
    console.error('Error removing token from storage:', error);
  }
};

export const getRefreshToken = () => {
  try {
    return sessionStorage.getItem(STORAGE_KEYS.REFRESH_TOKEN);
  } catch (error) {
    console.error('Error getting refresh token from storage:', error);
    return null;
  }
};

export const setRefreshToken = (token) => {
  try {
    if (token) {
      sessionStorage.setItem(STORAGE_KEYS.REFRESH_TOKEN, token);
    } else {
      sessionStorage.removeItem(STORAGE_KEYS.REFRESH_TOKEN);
    }
  } catch (error) {
    console.error('Error setting refresh token in storage:', error);
  }
};

export const removeRefreshToken = () => {
  try {
    sessionStorage.removeItem(STORAGE_KEYS.REFRESH_TOKEN);
  } catch (error) {
    console.error('Error removing refresh token from storage:', error);
  }
};

export const getUser = () => {
  try {
    const userStr = sessionStorage.getItem(STORAGE_KEYS.USER);
    return userStr ? JSON.parse(userStr) : null;
  } catch (error) {
    console.error('Error getting user from storage:', error);
    return null;
  }
};

export const setUser = (user) => {
  try {
    if (user) {
      sessionStorage.setItem(STORAGE_KEYS.USER, JSON.stringify(user));
    } else {
      sessionStorage.removeItem(STORAGE_KEYS.USER);
    }
  } catch (error) {
    console.error('Error setting user in storage:', error);
  }
};

export const removeUser = () => {
  try {
    sessionStorage.removeItem(STORAGE_KEYS.USER);
  } catch (error) {
    console.error('Error removing user from storage:', error);
  }
};

export const getDataMode = () => {
  try {
    return (
      sessionStorage.getItem(STORAGE_KEYS.DATA_MODE) ||
      import.meta.env.VITE_DATA_MODE ||
      'simulation'
    );
  } catch {
    return 'simulation';
  }
};

export const setDataMode = (mode) => {
  try {
    sessionStorage.setItem(STORAGE_KEYS.DATA_MODE, mode);
  } catch (error) {
    console.error('Error setting data mode:', error);
  }
};

export const clearAuthData = () => {
  removeToken();
  removeRefreshToken();
  removeUser();
  removeCsrfToken();
};

export const getCsrfToken = () => {
  try {
    return sessionStorage.getItem(STORAGE_KEYS.CSRF_TOKEN);
  } catch (error) {
    console.error('Error getting CSRF token from storage:', error);
    return null;
  }
};

export const setCsrfToken = (token) => {
  try {
    if (token) {
      sessionStorage.setItem(STORAGE_KEYS.CSRF_TOKEN, token);
    } else {
      sessionStorage.removeItem(STORAGE_KEYS.CSRF_TOKEN);
    }
  } catch (error) {
    console.error('Error setting CSRF token in storage:', error);
  }
};

export const removeCsrfToken = () => {
  try {
    sessionStorage.removeItem(STORAGE_KEYS.CSRF_TOKEN);
  } catch (error) {
    console.error('Error removing CSRF token from storage:', error);
  }
};

export const isAuthenticated = () => {
  return !!getToken();
};
