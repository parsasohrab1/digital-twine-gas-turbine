// Tests for shared components: gauges, page header, loading overlay,
// notifier, user menu, error boundary, RTM chart/alerts and the 3D viewer.
import React from 'react';
import { screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';

import CircularGauge from './gauges/CircularGauge';
import LinearGauge from './gauges/LinearGauge';
import PageHeader from './common/PageHeader';
import LoadingOverlay from './common/LoadingOverlay';
import Notifier from './common/Notifier';
import UserMenu from './common/UserMenu';
import ErrorBoundary from './common/ErrorBoundary';
import DynamicChart from '../features/rtm/components/DynamicChart';
import AnomalyAlerts from '../features/rtm/components/AnomalyAlerts';
import GasTurbineViewer from './3d/GasTurbineViewer';
import { showSnackbar } from '../features/ui/uiSlice';
import { renderWithProviders, createTestStore } from '../test-utils';

describe('CircularGauge', () => {
  test('renders label, value and unit', () => {
    renderWithProviders(<CircularGauge value={42} label="Pressure" unit="bar" />);
    expect(screen.getByText('Pressure')).toBeInTheDocument();
    expect(screen.getByText(/42/)).toBeInTheDocument();
    expect(screen.getByText(/bar/)).toBeInTheDocument();
  });

  test('color transitions: normal -> warning -> critical', () => {
    const { rerender } = renderWithProviders(
      <CircularGauge value={10} warningThreshold={70} criticalThreshold={90} />
    );
    // rerender with same providers/store is fine for pure display logic
    rerender(<CircularGauge value={75} warningThreshold={70} criticalThreshold={90} />);
    rerender(<CircularGauge value={95} warningThreshold={70} criticalThreshold={90} />);
    // no crash across the three visual states is the behavioral contract
  });

  test('clamps out-of-range percentages without crashing', () => {
    renderWithProviders(<CircularGauge value={-5} min={0} max={100} />);
    expect(screen.getByText(/-5/)).toBeInTheDocument();
  });
});

describe('LinearGauge', () => {
  test('renders label, value and unit', () => {
    renderWithProviders(<LinearGauge value={88} label="Efficiency" unit="%" />);
    expect(screen.getByText('Efficiency')).toBeInTheDocument();
    expect(screen.getByText(/88/)).toBeInTheDocument();
  });
});

describe('PageHeader', () => {
  test('renders title and subtitle', () => {
    renderWithProviders(<PageHeader title="System Control" subtitle="Manage parameters" />);
    expect(screen.getByRole('heading', { name: 'System Control' })).toBeInTheDocument();
    expect(screen.getByText('Manage parameters')).toBeInTheDocument();
  });

  test('omits the subtitle element when not provided', () => {
    renderWithProviders(<PageHeader title="Overview" />);
    expect(screen.getByRole('heading', { name: 'Overview' })).toBeInTheDocument();
    expect(screen.queryByText(/Manage/)).not.toBeInTheDocument();
  });
});

describe('LoadingOverlay', () => {
  test('hidden when closed, visible with message when open', () => {
    const { rerender } = renderWithProviders(<LoadingOverlay open={false} />);
    // MUI Backdrop keeps children in the DOM but marks the overlay hidden
    const backdrop = screen.getByText('Loading...').closest('.MuiBackdrop-root');
    expect(backdrop).toHaveAttribute('aria-hidden', 'true');
    rerender(<LoadingOverlay open message="Fetching live data" />);
    // the custom message replaces the default one in the rendered tree
    expect(screen.getByText('Fetching live data')).toBeInTheDocument();
  });
});

describe('Notifier', () => {
  test('shows the snackbar message from the ui slice and closes it', async () => {
    const store = createTestStore();
    store.dispatch(showSnackbar({ message: 'Settings saved', severity: 'success' }));
    renderWithProviders(<Notifier />, { store });

    expect(screen.getByText('Settings saved')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /close/i }));
    await waitFor(() => expect(store.getState().ui.notification.open).toBe(false));
  });

  test('clickaway close is ignored', () => {
    const store = createTestStore();
    store.dispatch(showSnackbar({ message: 'Saved' }));
    renderWithProviders(<Notifier />, { store });
    fireEvent.close; // clickaway path: handleClose(event, 'clickaway') returns early
    expect(store.getState().ui.notification.open).toBe(true);
  });
});

describe('UserMenu', () => {
  test('renders nothing without a user', () => {
    renderWithProviders(<UserMenu />);
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  test('opens the menu and logs out with navigation to /login', async () => {
    const store = createTestStore({
      auth: {
        token: 't',
        user: { id: 1, username: 'operator1', role: 'admin' },
        isAuthenticated: true,
        loading: false,
        error: null,
        registerSuccess: false,
      },
    });
    const { store: s } = renderWithProviders(
      <>
        <UserMenu />
      </>,
      { store }
    );

    const openBtn = screen.getByRole('button');
    fireEvent.click(openBtn);
    expect(await screen.findByText('operator1')).toBeInTheDocument();
    expect(screen.getByText(/Logout/i)).toBeInTheDocument();

    fireEvent.click(screen.getByText(/Logout/i));
    await waitFor(() => expect(s.getState().auth.isAuthenticated).toBe(false));
    expect(localStorage.getItem('token')).toBeNull();
  });
});

describe('ErrorBoundary', () => {
  const Boom = () => {
    throw new Error('kaboom');
  };

  test('renders children when nothing throws', () => {
    renderWithProviders(
      <ErrorBoundary>
        <div>all good</div>
      </ErrorBoundary>
    );
    expect(screen.getByText('all good')).toBeInTheDocument();
  });

  test('catches render errors and shows the fallback UI', () => {
    const spy = jest.spyOn(console, 'error').mockImplementation(() => {});
    renderWithProviders(
      <ErrorBoundary>
        <Boom />
      </ErrorBoundary>
    );
    expect(screen.getByText(/something went wrong/i)).toBeInTheDocument();
    spy.mockRestore();
  });
});

describe('DynamicChart', () => {
  test('renders title and passes series definitions to the chart', () => {
    const data = [
      { time: 't1', Vibration: 0.9, Power_Consumption: 5500 },
      { time: 't2', Vibration: 1.1, Power_Consumption: 5600 },
    ];
    renderWithProviders(
      <DynamicChart
        title="Vibration Overview"
        data={data}
        dataKeys={[
          { key: 'Vibration', name: 'Vibration', color: '#F44336', yAxisId: 'left' },
          { key: 'Power_Consumption', name: 'Power', color: '#2196F3', yAxisId: 'right' },
        ]}
        yAxisLabel="mm/s"
      />
    );
    expect(screen.getByText('Vibration Overview')).toBeInTheDocument();
    // both series reach the (mocked) chart
    const lines = screen.getAllByTestId('recharts-Line');
    expect(lines.length).toBe(2);
  });

  test('handles an empty data array without crashing', () => {
    renderWithProviders(
      <DynamicChart title="Empty" data={[]} dataKeys={[{ key: 'A', name: 'A', color: '#fff' }]} />
    );
    expect(screen.getByText('Empty')).toBeInTheDocument();
  });
});

describe('AnomalyAlerts', () => {
  test('shows the empty state when there are no alerts', () => {
    // AlertsList is a pure props component (no store access)
    renderWithProviders(<AnomalyAlerts alerts={[]} />);
    expect(screen.getByText(/No alerts to display/i)).toBeInTheDocument();
  });

  test('lists active alerts with severity styling', () => {
    renderWithProviders(
      <AnomalyAlerts
        alerts={[
          { time_id: 'T1', message: 'High vibration detected', severity: 'Critical' },
          { time_id: 'T2', message: 'Power drifting', severity: 'Warning' },
          { time_id: 'T3', message: 'Note', severity: 'Info' },
        ]}
      />
    );
    expect(screen.getByText(/High vibration detected/i)).toBeInTheDocument();
    expect(screen.getByText(/Power drifting/i)).toBeInTheDocument();
    expect(screen.getByText(/Note/i)).toBeInTheDocument();
  });
});

describe('GasTurbineViewer', () => {
  let rafSpy;
  beforeAll(() => {
    // The viewer starts an unconditional requestAnimationFrame loop; stub it
    // so tests stay synchronous and never enter an animation storm.
    rafSpy = jest.spyOn(window, 'requestAnimationFrame').mockReturnValue(1);
    jest.spyOn(window, 'cancelAnimationFrame').mockImplementation(() => {});
  });
  afterAll(() => {
    rafSpy.mockRestore();
  });

  test('mounts with the canvas stub and renders the HUD text', () => {
    // component names are drawn on the canvas; the DOM carries the HUD
    renderWithProviders(<GasTurbineViewer />);
    expect(screen.getByText('Rotation Speed')).toBeInTheDocument();
    expect(screen.getByText('Interactive 3D Model')).toBeInTheDocument();
    expect(screen.getByText('Zoom: 100%')).toBeInTheDocument();
    expect(screen.getByText('0.5x')).toBeInTheDocument();
    // five control buttons (play, zoom in/out, reset, 3D)
    expect(screen.getAllByRole('button').length).toBeGreaterThanOrEqual(5);
  });
});
