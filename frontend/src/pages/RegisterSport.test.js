import { cleanup, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import RegisterSport from './RegisterSport';
import { api } from '../services/api';
import { useAuthStore } from '../store/useAuthStore';

describe('RegisterSport payment mode', () => {
  beforeEach(() => {
    useAuthStore.setState({
      token: 'access-token',
      user: {
        id: 'citizen-1',
        role: 'citizen',
        full_name: 'Test Citizen',
        phone: '9876543210',
        date_of_birth: '1990-01-01',
        address: 'Ahmedabad',
        emergency_contact_name: 'Emergency Contact',
        emergency_contact_phone: '9876543211',
      },
      role: 'citizen',
      isAuthenticated: true,
      authReady: true,
    });
    vi.spyOn(api, 'get').mockImplementation((endpoint) => {
      if (endpoint === '/api/v1/facilities/') return Promise.resolve([]);
      if (endpoint === '/api/v1/registrations/my') {
        return Promise.resolve([{
          id: 'registration-1',
          facility_id: 'facility-1',
          sport_id: 'sport-1',
          status: 'approved',
          payment_status: 'unpaid',
          created_at: '2026-01-01T10:00:00Z',
          facility: { name: 'Test Complex' },
          sport: { name: 'Swimming', monthly_price: 500 },
        }]);
      }
      if (endpoint === '/api/v1/registrations/payment/mode') {
        return Promise.resolve({ mode: 'test' });
      }
      throw new Error(`Unexpected API request: ${endpoint}`);
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    useAuthStore.setState({
      token: null,
      user: null,
      role: null,
      isAuthenticated: false,
      authReady: false,
    });
  });

  it('shows the no-real-money banner in Razorpay test mode', async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={['/register-sport']}>
          <RegisterSport />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(await screen.findByRole('status')).toHaveTextContent(
      'TEST MODE: no real money is charged.'
    );
  });
});
