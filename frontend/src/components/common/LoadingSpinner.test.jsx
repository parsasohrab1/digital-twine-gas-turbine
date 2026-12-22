import React from 'react';
import { render, screen } from '@testing-library/react';
import LoadingSpinner from './LoadingSpinner';

describe('LoadingSpinner Component', () => {
  it('renders loading spinner', () => {
    render(<LoadingSpinner />);

    // The component renders a MUI CircularProgress spinner
    const spinner = screen.getByRole('progressbar');
    expect(spinner).toBeInTheDocument();
  });

  it('renders centered inside a container box', () => {
    const { container } = render(<LoadingSpinner />);
    // The Box wrapper must contain the spinner
    expect(
      container.querySelector('div')?.querySelector('.MuiCircularProgress-root')
    ).not.toBeNull();
  });
});
