import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import AppRoutes from './AppRoutes';
import { useAuthStore } from '../store/useAuthStore';

vi.mock('../pages/Home', () => ({
  default: () => <h1>Citizen home destination</h1>,
}));

vi.mock('../pages/Attendance', () => ({
  default: () => <h1>Citizen attendance destination</h1>,
}));

describe('role-protected routes', () => {
  afterEach(() => {
    cleanup();
    useAuthStore.setState({
      token: null,
      user: null,
      role: null,
      isAuthenticated: false,
      authReady: false,
    });
  });

  it('blocks a citizen from the manager kiosk', () => {
    useAuthStore.setState({
      token: 'access-token',
      user: { id: 'citizen-1', role: 'citizen' },
      role: 'citizen',
      isAuthenticated: true,
      authReady: true,
    });

    render(
      <MemoryRouter initialEntries={['/attendance-kiosk']}>
        <AppRoutes />
      </MemoryRouter>
    );

    expect(screen.getByRole('heading', { name: 'Access unavailable' })).toBeInTheDocument();
    expect(screen.getByText('You do not have permission to view this page.')).toBeInTheDocument();
  });

  it('sends an authenticated citizen from login to attendance', () => {
    useAuthStore.setState({
      token: 'access-token',
      user: { id: 'citizen-1', role: 'citizen' },
      role: 'citizen',
      isAuthenticated: true,
      authReady: true,
    });

    render(
      <MemoryRouter initialEntries={['/login']}>
        <AppRoutes />
      </MemoryRouter>
    );

    expect(screen.getByRole('heading', { name: 'Citizen attendance destination' })).toBeInTheDocument();
  });
});
