import { useAuthStore } from '../store/useAuthStore';

const BASE_URL = import.meta.env.VITE_API_URL || '';
const CSRF_HEADERS = { 'X-Requested-With': 'playgov' };
let refreshPromise;

const isFormData = (body) => typeof FormData !== 'undefined' && body instanceof FormData;
const isAuthEndpoint = (endpoint) =>
  /\/api\/v1\/auth\/(login|refresh|logout|register)$/.test(endpoint);

async function performRefresh() {
  const refreshRequest = async () => {
    const response = await fetch(`${BASE_URL}/api/v1/auth/refresh`, {
      method: 'POST',
      credentials: 'include',
      headers: CSRF_HEADERS,
    });
    if (!response.ok) {
      const error = new Error('Refresh session expired');
      error.status = response.status;
      throw error;
    }
    return response.json();
  };

  if (typeof navigator !== 'undefined' && navigator.locks?.request) {
    return navigator.locks.request('playgov-refresh-session', refreshRequest);
  }
  return refreshRequest();
}

export function refreshAuthSession() {
  if (!refreshPromise) {
    refreshPromise = performRefresh().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

function expireSession() {
  if (!useAuthStore.getState().isAuthenticated) return;
  useAuthStore.getState().logout();
  window.dispatchEvent(new Event('playgov:session-expired'));
}

async function parseResponse(response, responseType) {
  if (response.status === 204) return null;
  return responseType === 'blob' ? response.blob() : response.json();
}

async function request(endpoint, options = {}, responseType = 'json') {
  const send = async (token) => {
    const headers = new Headers(options.headers || {});
    if (options.body !== undefined && !isFormData(options.body) && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json');
    }
    if (token) headers.set('Authorization', `Bearer ${token}`);

    return fetch(`${BASE_URL}${endpoint}`, {
      ...options,
      headers,
      credentials: 'include',
    });
  };

  let token = useAuthStore.getState().token;
  let response = await send(token);
  if (response.status === 401 && !isAuthEndpoint(endpoint)) {
    const latestToken = useAuthStore.getState().token;
    try {
      if (latestToken && latestToken !== token) {
        token = latestToken;
      } else {
        const session = await refreshAuthSession();
        useAuthStore.getState().setAuth(session.access_token, session.user, false);
        token = session.access_token;
      }
      response = await send(token);
    } catch (error) {
      if (error.status === 429) {
        const limitedError = new Error('Too many requests. Please wait a moment before trying again.');
        limitedError.status = 429;
        throw limitedError;
      }
      if (useAuthStore.getState().isAuthenticated) expireSession();
      const sessionError = new Error('Session expired');
      sessionError.status = 401;
      throw sessionError;
    }
    if (response.status === 401) {
      expireSession();
      const sessionError = new Error('Session expired');
      sessionError.status = 401;
      throw sessionError;
    }
  }

  if (!response.ok) {
    let detail = response.statusText || 'Something went wrong';
    try {
      const payload = await response.json();
      detail = payload.detail || detail;
    } catch {
      // Keep the HTTP status message when the response has no JSON body.
    }
    const error = new Error(
      response.status === 429
        ? 'Too many requests. Please wait a moment before trying again.'
        : detail
    );
    error.status = response.status;
    error.retryAfter = response.headers.get('Retry-After');
    throw error;
  }

  if (response.status === 204) return null;
  return parseResponse(response, responseType);
}

export const api = {
  get: (endpoint, options = {}) => request(endpoint, { ...options, method: 'GET' }),
  getBlob: (endpoint) => request(endpoint, { method: 'GET' }, 'blob'),
  post: (endpoint, body, options = {}) => request(endpoint, {
    ...options,
    method: 'POST',
    body: isFormData(body) || body === undefined ? body : JSON.stringify(body),
  }),
  patch: (endpoint, body, options = {}) => request(endpoint, {
    ...options,
    method: 'PATCH',
    body: body === undefined ? undefined : JSON.stringify(body),
  }),
  delete: (endpoint, options = {}) => request(endpoint, { ...options, method: 'DELETE' }),
};
