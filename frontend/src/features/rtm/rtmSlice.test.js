import rtmReducer, {
  addDataPoint,
  addAlert,
  markAsAnomaly,
  setConnectionStatus,
} from './rtmSlice';

// The reducer's own initial state is the source of truth for these tests.
const initialState = rtmReducer(undefined, { type: '@@INIT' });

describe('RTM Slice', () => {
  it('should return initial state', () => {
    const state = rtmReducer(undefined, { type: '@@INIT' });
    expect(state).toEqual(initialState);
    expect(Array.isArray(state.liveData)).toBe(true);
    expect(state.isConnected).toBe(false);
    expect(state.status).toBe('idle');
  });

  it('should handle addDataPoint', () => {
    const dataPoint = {
      time_id: 987654321,
      Pressure_In: 3.5,
      Efficiency: 0.85,
    };

    const before = initialState.liveData.length;
    const newState = rtmReducer(initialState, addDataPoint(dataPoint));
    expect(newState.liveData).toHaveLength(before + 1);
    expect(newState.liveData[newState.liveData.length - 1]).toEqual(dataPoint);

    // Duplicate time_id must not be appended twice
    const dedup = rtmReducer(newState, addDataPoint(dataPoint));
    expect(dedup.liveData).toHaveLength(before + 1);
  });

  it('should handle addAlert', () => {
    const alert = {
      id: 'alert-test-1',
      message: 'Anomaly detected',
      timestamp: '2024-01-01T12:00:00Z',
    };

    const newState = rtmReducer(initialState, addAlert(alert));
    // New alerts are pushed to the front of the list
    expect(newState.alerts[0]).toEqual(alert);
    expect(newState.alerts).toHaveLength(initialState.alerts.length + 1);

    // Consecutive duplicate messages are ignored
    const dedup = rtmReducer(newState, addAlert({ ...alert, id: 'alert-test-2' }));
    expect(dedup.alerts).toHaveLength(newState.alerts.length);
  });

  it('should handle markAsAnomaly for an unseen data point', () => {
    const anomaly = { time_id: 555555, causes: ['High_Vibration'] };
    const newState = rtmReducer(initialState, markAsAnomaly(anomaly));
    // The point is not in liveData yet: stored for later matching
    expect(newState.unmatchedAnomalies[555555]).toEqual(['High_Vibration']);
  });

  it('should handle markAsAnomaly for an existing data point', () => {
    const timeId = 777777;
    const withPoint = rtmReducer(
      initialState,
      addDataPoint({ time_id: timeId, Pressure_In: 3.5 })
    );
    const newState = rtmReducer(
      withPoint,
      markAsAnomaly({ time_id: timeId, causes: ['Pressure_Drop'] })
    );
    const point = newState.liveData.find((p) => p.time_id === timeId);
    expect(point.anomalyCauses).toEqual(['Pressure_Drop']);
    expect(newState.anomalyCauseCounts['Pressure_Drop']).toBe(
      (withPoint.anomalyCauseCounts['Pressure_Drop'] ?? 0) + 1
    );
  });

  it('should handle setConnectionStatus', () => {
    const newState = rtmReducer(initialState, setConnectionStatus(true));
    expect(newState.isConnected).toBe(true);
  });
});
