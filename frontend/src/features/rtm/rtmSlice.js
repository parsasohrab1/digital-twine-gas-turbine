// src/features/rtm/rtmSlice.js

import { createSlice, createAsyncThunk } from '@reduxjs/toolkit';
import { getHistoricalData } from '../../api/rtmApi';

// Async thunk to fetch historical data
export const fetchHistoricalData = createAsyncThunk(
  'rtm/fetchHistoricalData',
  async (timeRange, { rejectWithValue }) => {
    try {
      const response = await getHistoricalData(timeRange);
      // Convert the flat API data structure to a suitable format for Recharts
      const pivotedData = response.data.reduce((acc, point) => {
        let entry = acc.find(item => item.time === point.time);
        if (!entry) {
          entry = { time: point.time, time_id: point.time };
          acc.push(entry);
        }
        entry[point.field] = point.value;
        return acc;
      }, []);
      return pivotedData;
    } catch (error) {
      return rejectWithValue(error.response?.data || 'Failed to fetch data');
    }
  }
);

/**
 * Synthetic generators retained for explicit DEMO mode only.
 * Live/simulation UI starts empty and is filled by API/WebSocket.
 */
export const generateDemoLiveData = (count = 100) => {
  const now = Date.now();
  const data = [];
  for (let i = 0; i < count; i++) {
    const timestamp = new Date(now - (count - i) * 2000);
    data.push({
      time_id: `DEMO-T${i + 1}`,
      timestamp: timestamp.toISOString(),
      time: timestamp.toLocaleTimeString(),
      _data_mode: 'demo',
      Pressure_In: 1.2 + Math.sin(i * 0.1) * 0.2,
      Pressure_Out: 8.5 + Math.sin(i * 0.08) * 0.5,
      Flow_Rate: 45 + Math.sin(i * 0.12) * 5,
      Temperature_In: 420 + Math.sin(i * 0.15) * 20,
      Temperature_Out: 720 + Math.sin(i * 0.1) * 30,
      Efficiency: 0.85 + Math.sin(i * 0.05) * 0.05,
      Power_Consumption: 850 + Math.sin(i * 0.1) * 50,
      Load_Factor: 0.75 + Math.sin(i * 0.08) * 0.1,
      Vibration: 0.4 + Math.sin(i * 0.2) * 0.1,
      Ambient_Temperature: 25 + Math.sin(i * 0.05) * 3,
    });
  }
  return data;
};

export const generateDemoAlerts = (count = 10) => {
  const messages = [
    'DEMO: High vibration (synthetic)',
    'DEMO: Temperature warning (synthetic)',
    'DEMO: Pressure anomaly (synthetic)',
  ];
  const now = Date.now();
  return Array.from({ length: count }, (_, i) => ({
    id: `demo-alert-${i + 1}`,
    iso_timestamp: new Date(now - i * 600000).toISOString(),
    display_timestamp: new Date(now - i * 600000).toLocaleString(),
    message: messages[i % messages.length],
    severity: i % 3 === 0 ? 'Critical' : 'Warning',
    source: 'Demo',
    _data_mode: 'demo',
  }));
};

const dataMode = (typeof import.meta !== 'undefined' && import.meta.env?.VITE_DATA_MODE) || 'simulation';
const useDemoSeed = dataMode === 'demo';

const initialState = {
  liveData: useDemoSeed ? generateDemoLiveData() : [],
  alerts: useDemoSeed ? generateDemoAlerts() : [],
  historicalData: [],
  unmatchedAnomalies: {},
  status: 'idle',
  maxDataPoints: 150,
  isConnected: false,
  dataMode,
  anomalyCauseCounts: {},
};

export const rtmSlice = createSlice({
  name: 'rtm',
  initialState,
  reducers: {
    // Updates the WebSocket connection status
    setConnectionStatus: (state, action) => {
      state.isConnected = action.payload;
    },
    addDataPoint: (state, action) => {
      const newPoint = { ...action.payload };
      const isExisting = state.liveData.some(point => point.time_id === newPoint.time_id);

      if (!isExisting) {
        // Check if an anomaly alert for this point arrived early
        if (state.unmatchedAnomalies && state.unmatchedAnomalies[newPoint.time_id]) {
          newPoint.anomalyCauses = state.unmatchedAnomalies[newPoint.time_id];
          // Clean up the matched anomaly
          delete state.unmatchedAnomalies[newPoint.time_id];
        }

        let updatedLiveData = [...state.liveData, newPoint];
        
        // If the array exceeds the max length, trim the oldest points
        if (updatedLiveData.length > state.maxDataPoints) {
          updatedLiveData = updatedLiveData.slice(-state.maxDataPoints);
        }
        
        state.liveData = updatedLiveData;
      }
    },
    addAlert: (state, action) => {
      const lastAlert = state.alerts[0];
      if (lastAlert && lastAlert.message === action.payload.message) {
        return;
      }
      state.alerts.unshift(action.payload);
    },
    markAsAnomaly: (state, action) => {
      const { time_id, causes } = action.payload;
      
      // Iterate over the causes and increment their count
      if (causes && causes.length > 0) {
        causes.forEach(cause => {
          if (state.anomalyCauseCounts[cause]) {
            state.anomalyCauseCounts[cause] += 1;
          } else {
            state.anomalyCauseCounts[cause] = 1;
          }
        });
      }
      
      const pointIndex = state.liveData.findIndex(p => p.time_id === time_id);

      if (pointIndex !== -1) {
        // If the data point already exists, mark it as an anomaly
        state.liveData[pointIndex].anomalyCauses = causes;
      } else {
        // If the data point hasn't arrived yet, store the anomaly to match it later
        state.unmatchedAnomalies[time_id] = causes;
      }
    },
    clearHistoricalData: (state) => {
        state.historicalData = [];
        state.status = 'idle';
    },
    // New reducer to clear live data for performance (KEEP ONLY THE LATEST 75 POINTS)
    clearLiveData: (state) => {
      if (state.liveData.length > 75) {
        state.liveData = state.liveData.slice(-75);
      }
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(fetchHistoricalData.pending, (state) => {
        state.status = 'loading';
      })
      .addCase(fetchHistoricalData.fulfilled, (state, action) => {
        state.status = 'succeeded';
        state.historicalData = action.payload;
      })
      .addCase(fetchHistoricalData.rejected, (state) => {
        state.status = 'failed';
      });
  },
});

export const { 
  addDataPoint, 
  addAlert, 
  markAsAnomaly, 
  clearHistoricalData, 
  setConnectionStatus,
  clearLiveData
} = rtmSlice.actions;

export default rtmSlice.reducer;