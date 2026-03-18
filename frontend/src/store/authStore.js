import { create } from 'zustand';
import apiClient from '../api/apiClient';

let refreshTimeout;

const useAuthStore = create((set, get) => ({
  accessToken: null,
  _refreshPromise: null,
  role: null,
  orgId: null,
  isAuthenticated: false,

  login: async (email, password) => {
    const res = await apiClient.post('/auth/login', { email, password });
    const { access_token, role, org_id } = res.data;
    set({ accessToken: access_token, role, orgId: org_id, isAuthenticated: true });
    get().scheduleRefresh();
  },

  logout: async () => {
    clearTimeout(refreshTimeout);
    try {
      await apiClient.post('/auth/logout');
    } catch (e) {
      console.error('Logout failed:', e);
    }
    set({ accessToken: null, role: null, orgId: null, isAuthenticated: false });
  },

  refresh: async () => {
    if (get()._refreshPromise) {
      return get()._refreshPromise;
    }
    const promise = apiClient.post('/auth/refresh')
      .then(res => {
        const { access_token, role, org_id } = res.data;
        set({ accessToken: access_token, role, orgId: org_id, isAuthenticated: true, _refreshPromise: null });
        get().scheduleRefresh();
        return true;
      })
      .catch(() => {
        set({ accessToken: null, role: null, orgId: null, isAuthenticated: false, _refreshPromise: null });
        return false;
      });
    set({ _refreshPromise: promise });
    return promise;
  },

  scheduleRefresh: () => {
    clearTimeout(refreshTimeout);
    // 14 minutes (refresh 60s before 15m expiry)
    refreshTimeout = setTimeout(() => {
      get().refresh();
    }, 14 * 60 * 1000);
  }
}));

export default useAuthStore;
