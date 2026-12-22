// Shared helpers for component/page tests: a fresh Redux store per render,
// router + theme providers, and small fixtures.
import React from 'react';
import { render } from '@testing-library/react';
import { Provider } from 'react-redux';
import { MemoryRouter } from 'react-router-dom';
import { ThemeProvider, createTheme, CssBaseline } from '@mui/material';
import { configureStore } from '@reduxjs/toolkit';

import authReducer from './features/auth/authSlice';
import rtmReducer from './features/rtm/rtmSlice';
import pdmReducer from './features/pdm/pdmSlice';
import rtoReducer from './features/rto/rtoSlice';
import uiReducer from './features/ui/uiSlice';
import controlReducer from './features/control/controlSlice';
import checklistReducer from './features/checklist/checklistSlice';
import analysisReducer from './features/analysis/analysisSlice';
import threeDReducer from './features/threeD/threeDSlice';

const theme = createTheme();

export const createTestStore = (preloadedState) =>
  configureStore({
    reducer: {
      auth: authReducer,
      rtm: rtmReducer,
      pdm: pdmReducer,
      rto: rtoReducer,
      ui: uiReducer,
      control: controlReducer,
      checklist: checklistReducer,
      analysis: analysisReducer,
      threeD: threeDReducer,
    },
    preloadedState,
    middleware: (getDefault) =>
      getDefault({
        immutableCheck: false,
        serializableCheck: false,
      }),
  });

export const renderWithProviders = (
  ui,
  { preloadedState, store = createTestStore(preloadedState), route = '/' } = {}
) => {
  const Wrapper = ({ children }) => (
    <Provider store={store}>
      <MemoryRouter initialEntries={[route]}>
        <ThemeProvider theme={theme}>
          <CssBaseline />
          {children}
        </ThemeProvider>
      </MemoryRouter>
    </Provider>
  );
  return { store, ...render(ui, { wrapper: Wrapper }) };
};

// Common fixture data used across page tests
export const sensorPoint = (over = {}) => ({
  timestamp: new Date().toISOString(),
  time: new Date().toLocaleTimeString(),
  Pressure_In: 1.2,
  Temperature_In: 25,
  Flow_Rate: 45,
  Pressure_Out: 4.8,
  Temperature_Out: 720,
  Efficiency: 85,
  Power_Consumption: 850,
  Vibration: 12,
  Load_Factor: 78,
  Status: 'Normal',
  ...over,
});
