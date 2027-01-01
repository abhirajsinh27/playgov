import { afterEach, describe, expect, it, vi } from 'vitest';
import { useAuthStore } from './useAuthStore';

describe('auth store', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    useAuthStore.setState({
      token: null,
      user: null,
      role: null,
      isAuthenticated: false,
      authReady: false,
    });
  });

  it('keeps auth state in memory without accessing browser storage', () => {
    const storages = ['localStorage', 'sessionStorage'].map((name) => Reflect.get(window, name));
    const storageSpies = storages.flatMap((storage) =>
      ['getItem', 'setItem', 'removeItem', 'clear'].map((method) =>
        vi.spyOn(storage, method)
      )
    );

    useAuthStore.getState().setAuth(
      'access-token',
      { id: 'citizen-1', role: 'citizen' },
      false
    );
    useAuthStore.getState().logout(false);

    storageSpies.forEach((spy) => expect(spy).not.toHaveBeenCalled());
  });
});
