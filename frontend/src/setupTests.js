import '@testing-library/jest-dom';

// Mock window.matchMedia
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: jest.fn().mockImplementation(query => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: jest.fn(),
    removeListener: jest.fn(),
    addEventListener: jest.fn(),
    removeEventListener: jest.fn(),
    dispatchEvent: jest.fn(),
  })),
});

// Mock ResizeObserver
global.ResizeObserver = jest.fn().mockImplementation(() => ({
  observe: jest.fn(),
  unobserve: jest.fn(),
  disconnect: jest.fn(),
}));


// Node polyfills required by react-router / MUI under jsdom
import { TextEncoder, TextDecoder } from 'util';

if (typeof globalThis.TextEncoder === 'undefined') {
  globalThis.TextEncoder = TextEncoder;
}
if (typeof globalThis.TextDecoder === 'undefined') {
  globalThis.TextDecoder = TextDecoder;
}

// ---------------------------------------------------------------------------
// Recharts mock: chart internals are third-party code; the product logic
// under test is the data preparation and interaction around the charts.
jest.mock('recharts', () => {
  const React = require('react');

  const makeChart = (name) =>
    React.forwardRef((props, ref) =>
      React.createElement(
        'div',
        { 'data-testid': `recharts-${name}`, 'data-chart': name, ref },
        props.children || null
      )
    );

  const makePrimitive = (name) =>
    React.forwardRef((props, ref) =>
      React.createElement('div', {
        'data-testid': `recharts-${name}`,
        'data-key': props.dataKey || '',
        ref,
      })
    );

  return {
    ResponsiveContainer: makeChart('ResponsiveContainer'),
    LineChart: makeChart('LineChart'),
    BarChart: makeChart('BarChart'),
    AreaChart: makeChart('AreaChart'),
    PieChart: makeChart('PieChart'),
    ScatterChart: makeChart('ScatterChart'),
    ComposedChart: makeChart('ComposedChart'),
    RadarChart: makeChart('RadarChart'),
    Line: makePrimitive('Line'),
    Bar: makePrimitive('Bar'),
    Area: makePrimitive('Area'),
    Pie: makePrimitive('Pie'),
    Cell: makePrimitive('Cell'),
    Scatter: makePrimitive('Scatter'),
    Dot: makePrimitive('Dot'),
    ZAxis: makePrimitive('ZAxis'),
    XAxis: makePrimitive('XAxis'),
    YAxis: makePrimitive('YAxis'),
    CartesianGrid: makePrimitive('CartesianGrid'),
    Tooltip: makePrimitive('Tooltip'),
    Legend: makePrimitive('Legend'),
    ReferenceLine: makePrimitive('ReferenceLine'),
    LabelList: makePrimitive('LabelList'),
    PolarGrid: makePrimitive('PolarGrid'),
    PolarAngleAxis: makePrimitive('PolarAngleAxis'),
    PolarRadiusAxis: makePrimitive('PolarRadiusAxis'),
    Radar: makePrimitive('Radar'),
  };
});

// socket.io-client mock: a controllable fake socket for the WebSocket client.
jest.mock('socket.io-client', () => {
  const fakeSocket = () => {
    const state = { handlers: {}, connected: false, id: 'mock-socket-id' };
    const socket = {
      connected: false,
      id: 'mock-socket-id',
      on: jest.fn((event, cb) => {
        state.handlers[event] = cb;
      }),
      off: jest.fn((event) => {
        delete state.handlers[event];
      }),
      emit: jest.fn(),
      disconnect: jest.fn(() => {
        socket.connected = false;
      }),
      connect: jest.fn(() => {
        socket.connected = true;
      }),
      __state: state,
    };
    return socket;
  };
  const lastSocket = { current: null };
  const io = jest.fn(() => {
    lastSocket.current = fakeSocket();
    return lastSocket.current;
  });
  io.__lastSocket = lastSocket;
  return { io };
});

// jsdom canvas 2D context stub for the 3D/thermovision canvas previews
// (jsdom's getContext exists but returns null without the canvas package)
HTMLCanvasElement.prototype.getContext = jest.fn(() =>
    new Proxy(
      {},
      {
        get: (target, prop) => {
          if (prop === 'measureText') return () => ({ width: 10 });
          if (prop === 'createLinearGradient' || prop === 'createRadialGradient') {
            return () => ({ addColorStop: () => {} });
          }
          if (prop === 'getImageData') return () => ({ data: new Uint8ClampedArray(4) });
          if (typeof prop === 'string') return () => undefined;
          return undefined;
        },
        set: () => true,
      }
    )
  );
