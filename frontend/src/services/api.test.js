import { afterEach, describe, expect, it, vi } from 'vitest';
import { api } from './api';
import { useAuthStore } from '../store/useAuthStore';

const response = (status, payload) => ({
  status,
  ok: status >= 200 && status < 300,
  statusText: status === 401 ? 'Unauthorized' : 'OK',
  headers: new Headers(),
  json: vi.fn().mockResolvedValue(payload),
});

describe('api request refresh handling', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    useAuthStore.setState({
      token: null,
      user: null,
      role: null,
      isAuthenticated: false,
      authReady: false,
    });
  });

  it('uses one refresh request for concurrent 401 responses', async () => {
    let refreshCalls = 0;
    const fetchMock = vi.fn(async (url, options) => {
      if (String(url).endsWith('/api/v1/auth/refresh')) {
        refreshCalls += 1;
        await Promise.resolve();
        return response(200, {
          access_token: 'fresh-token',
          user: { id: 'citizen-1', role: 'citizen' },
        });
      }

      const headers = new Headers(options.headers);
      return headers.get('Authorization') === 'Bearer fresh-token'
        ? response(200, { ok: true })
        : response(401, { detail: 'Expired' });
    });
    vi.stubGlobal('fetch', fetchMock);
    useAuthStore.setState({
      token: 'expired-token',
      user: { id: 'citizen-1', role: 'citizen' },
      role: 'citizen',
      isAuthenticated: true,
      authReady: true,
    });

    const results = await Promise.all([
      api.get('/api/v1/first'),
      api.get('/api/v1/second'),
    ]);

    expect(results).toEqual([{ ok: true }, { ok: true }]);
    expect(refreshCalls).toBe(1);
    expect(fetchMock).toHaveBeenCalledTimes(5);
  });
});
