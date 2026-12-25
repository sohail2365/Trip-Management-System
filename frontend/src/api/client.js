import axios from 'axios';

const api = axios.create({
  baseURL: '/api',
  headers: { 'Content-Type': 'application/json' },
});

export function getToken() {
  return localStorage.getItem('access_token');
}

export function setToken(token) {
  localStorage.setItem('access_token', token);
}

export function clearToken() {
  localStorage.removeItem('access_token');
}

export function isLoggedIn() {
  return !!getToken();
}

// Request interceptor — har API call mein token attach
api.interceptors.request.use((config) => {
  const token = getToken();
  if (token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Response interceptor — 401/403 handling
api.interceptors.response.use(
  (res) => res,
  (error) => {
    const status = error.response?.status;
    const url = error.config?.url || '';
    const isLoginRequest = url.includes('/auth/login');

    if (status === 401 && !isLoginRequest) {
      clearToken();
      if (window.location.pathname !== '/login') {
        window.location.href = '/login';
      }
    } else if (status === 403) {
      const detail = error.response?.data?.detail || '';
      if (
        detail.includes('Tenant context missing') ||
        detail.includes('Tenant suspended') ||
        detail.includes('Not a superadmin token')
      ) {
        clearToken();
        if (window.location.pathname !== '/login') {
          window.location.href = '/login';
        }
      }
    }

    return Promise.reject(error);
  }
);

export default api;import axios from 'axios';

const api = axios.create({
  baseURL: '/api',
  headers: { 'Content-Type': 'application/json' },
});

export function getToken() {
  return localStorage.getItem('access_token');
}
export function setToken(token) {
  localStorage.setItem('access_token', token);
}
export function clearToken() {
  localStorage.removeItem('access_token');
}
export function isLoggedIn() {
  return !!getToken();
}

api.interceptors.request.use((config) => {
  const token = getToken();
  if (token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (res) => res,
  (error) => {
    const status = error.response?.status;
    const url = error.config?.url || '';
    const isAuthCall = url.includes('/auth/login') || url.includes('/auth/register');

    if (status === 401 && !isAuthCall) {
      clearToken();
      if (window.location.pathname !== '/login') window.location.href = '/login';
    } else if (status === 403) {
      const detail = error.response?.data?.detail || '';
      if (
        detail.includes('Tenant context missing') ||
        detail.includes('Tenant suspended') ||
        detail.includes('Not a superadmin token')
      ) {
        clearToken();
        if (window.location.pathname !== '/login') window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);

export default api;