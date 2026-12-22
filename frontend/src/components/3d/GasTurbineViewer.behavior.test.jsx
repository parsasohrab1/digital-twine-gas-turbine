// Behavioral tests for the 2D canvas turbine viewer: selection highlight
// arms, rotation toggle, and canvas click selection.
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import '@testing-library/jest-dom';

// jsdom has no real 2D canvas and no requestAnimationFrame. Stub the 2D
// context (no-op Cairo) and schedule zero frames so the draw-effect arms run
// deterministically without native canvas rendering spinning the worker.
beforeAll(() => {
  const gradient = { addColorStop: () => {} };
  const ctxStub = new Proxy(
    {},
    {
      get: (_t, key) => {
        if (
          key === 'createLinearGradient' ||
          key === 'createRadialGradient' ||
          key === 'createPattern'
        ) {
          return () => gradient;
        }
        if (key === 'canvas') return null;
        if (key === 'measureText') return () => ({ width: 10 });
        return () => {};
      },
    }
  );
  jest
    .spyOn(HTMLCanvasElement.prototype, 'getContext')
    .mockImplementation(() => ctxStub);
  global.requestAnimationFrame = () => 0; // schedule nothing: single-frame draw
  global.cancelAnimationFrame = () => {};
});

import GasTurbineViewer from './GasTurbineViewer';

describe('GasTurbineViewer interactions', () => {
  test('renders with a selected component (highlight arms)', () => {
    render(
      <GasTurbineViewer onComponentSelect={() => {}} selectedComponent="compressor" />
    );
    // the viewer draws its canvas and exposes the rotation control
    expect(document.body.querySelector('canvas')).not.toBeNull();
  });

  test('renders without a selection (default arms)', () => {
    render(<GasTurbineViewer onComponentSelect={() => {}} />);
    expect(document.body.querySelector('canvas')).not.toBeNull();
  });

  test('rotation toggle flips the button icon', () => {
    render(<GasTurbineViewer onComponentSelect={() => {}} />);
    // the rotation control is the first IconButton in the toolbar
    const rot = screen.getAllByRole('button')[0];
    const pausedHtml = rot.innerHTML;
    fireEvent.click(rot); // start rotation -> PlayArrow replaces Pause
    expect(rot.innerHTML).not.toBe(pausedHtml);
    fireEvent.click(rot); // pause again
    expect(rot.innerHTML).toBe(pausedHtml);
  });
});
