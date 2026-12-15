// src/features/auth/authSlice.js

import { createSlice, createAsyncThunk } from '@reduxjs/toolkit';
import apiClient from '../../api/apiClient';
import { 
  setToken,
  setRefreshToken,
  setUser, 
  getToken, 
  getRefreshToken,
  getUser, 
  clearAuthData 
} from '../../utils/storage';
import { initializeCsrfToken } from '../../utils/csrf';
import { logAuthError } from '../../utils/errorLogger';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000/api';

export const loginUser = createAsyncThunk(
  'auth/login',
  async ({ username, password }, { rejectWithValue }) => {
    try {
      const response = await apiClient.post(`${API_BASE_URL}/auth/login`, {
        username,
        password,
      });

      const accessToken = response.data.access_token || response.data.token;
      const refreshToken = response.data.refresh_token;

      if (accessToken) {
        setToken(accessToken);
      }
      if (refreshToken) {
        setRefreshToken(refreshToken);
      }
      if (response.data.user) {
        setUser(response.data.user);
      }
      
      initializeCsrfToken();
      
      return {
        ...response.data,
        token: accessToken,
      };
    } catch (error) {
      logAuthError(error, 'login');
      return rejectWithValue(
        error.response?.data?.error || error.response?.data?.message || 'Login failed'
      );
    }
  }
);

export const registerUser = createAsyncThunk(
  'auth/register',
  async ({ username, email, password, role }, { rejectWithValue }) => {
    try {
      const response = await apiClient.post(`${API_BASE_URL}/auth/register`, {
        username,
        email,
        password,
        role: role || 'viewer',
      });
      
      return response.data;
    } catch (error) {
      logAuthError(error, 'register');
      return rejectWithValue(
        error.response?.data?.error || error.response?.data?.message || 'Registration failed'
      );
    }
  }
);

export const logoutUser = createAsyncThunk(
  'auth/logout',
  async (_, { rejectWithValue }) => {
    try {
      const token = getToken();
      const refreshToken = getRefreshToken();
      if (token) {
        await apiClient.post(`${API_BASE_URL}/auth/logout`, {
          refresh_token: refreshToken,
          revoke_all: true,
        });
      }
    } catch (error) {
      logAuthError(error, 'logout');
    } finally {
      clearAuthData();
    }
  }
);

const loadUserFromStorage = () => {
  try {
    const token = getToken();
    const user = getUser();
    
    if (token && user) {
      initializeCsrfToken();
      
      return {
        isAuthenticated: true,
        user,
        token,
      };
    }
  } catch (error) {
    console.error('Error loading user from storage:', error);
    clearAuthData();
  }
  
  return {
    isAuthenticated: false,
    user: null,
    token: null,
  };
};

const initialState = {
  ...loadUserFromStorage(),
  loading: false,
  error: null,
  registerSuccess: false,
};

const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    clearError: (state) => {
      state.error = null;
    },
    clearRegisterSuccess: (state) => {
      state.registerSuccess = false;
    },
    updateUser: (state, action) => {
      state.user = action.payload;
      setUser(action.payload);
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(loginUser.pending, (state) => {
        state.loading = true;
        state.error = null;
      })
      .addCase(loginUser.fulfilled, (state, action) => {
        state.loading = false;
        state.isAuthenticated = true;
        state.user = action.payload.user;
        state.token = action.payload.token;
        state.error = null;
      })
      .addCase(loginUser.rejected, (state, action) => {
        state.loading = false;
        state.isAuthenticated = false;
        state.user = null;
        state.token = null;
        state.error = action.payload;
      })
      .addCase(registerUser.pending, (state) => {
        state.loading = true;
        state.error = null;
        state.registerSuccess = false;
      })
      .addCase(registerUser.fulfilled, (state) => {
        state.loading = false;
        state.registerSuccess = true;
        state.error = null;
      })
      .addCase(registerUser.rejected, (state, action) => {
        state.loading = false;
        state.registerSuccess = false;
        state.error = action.payload;
      })
      .addCase(logoutUser.fulfilled, (state) => {
        state.isAuthenticated = false;
        state.user = null;
        state.token = null;
        state.error = null;
        state.loading = false;
      });
  },
});

export const { clearError, clearRegisterSuccess, updateUser } = authSlice.actions;
export default authSlice.reducer;
