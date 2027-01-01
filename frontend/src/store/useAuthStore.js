import { create } from 'zustand';

const authChannel = typeof BroadcastChannel === 'undefined'
  ? null
  : new BroadcastChannel('playgov-auth');

export const useAuthStore = create((set) => ({
  token: null,
  user: null,
  role: null,
  isAuthenticated: false,
  authReady: false,

  setAuth: (token, user, broadcast = true) => {
    set({
      token,
      user,
      role: user?.role || 'citizen',
      isAuthenticated: true,
      authReady: true,
    });
    if (broadcast) authChannel?.postMessage({ type: 'login' });
  },

  updateUser: (user) => set({
    user,
    role: user?.role || 'citizen',
  }),

  setAuthReady: (authReady) => set({ authReady }),

  logout: (broadcast = true) => {
    set({
      token: null,
      user: null,
      role: null,
      isAuthenticated: false,
      authReady: true,
    });
    if (broadcast) authChannel?.postMessage({ type: 'logout' });
  },
}));

if (authChannel) {
  authChannel.onmessage = ({ data }) => {
    if (data?.type === 'logout') {
      useAuthStore.getState().logout(false);
    } else if (data?.type === 'login') {
      useAuthStore.setState({
        token: null,
        user: null,
        role: null,
        isAuthenticated: false,
        authReady: false,
      });
      window.dispatchEvent(new Event('playgov:auth-sync'));
    }
  };
}
