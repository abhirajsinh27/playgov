import { cleanup, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { api } from '../../services/api';
import { ManagerApplicationsPage } from './ManagerApplicationsPage';

describe('ManagerApplicationsPage', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('renders the certificate control for a pending application', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({
      to_verify: [{
        id: 'registration-1',
        user: { full_name: 'Test Applicant', email: 'applicant@example.com' },
        sport: { name: 'Swimming' },
        facility: { name: 'Test Complex' },
        created_at: '2026-01-01T10:00:00Z',
        days_waiting: 1,
        seats_left: 2,
        doctor_letter_path: '/api/v1/registrations/registration-1/letter',
      }],
      approved_waiting_payment: [],
    });

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <ManagerApplicationsPage />
      </QueryClientProvider>
    );

    expect(await screen.findByRole('button', { name: 'View certificate' })).toBeInTheDocument();
  });
});
