import { useState } from 'react';
import { Link } from 'react-router-dom';
import api, { setToken } from '../api/client';

export default function Signup() {
  const [form, setForm] = useState({
    name: '',
    company_name: '',
    email: '',
    phone: '',
    password: '',
    confirm: '',
  });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const update = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  async function onSubmit(e) {
    e.preventDefault();
    setError('');

    if (form.password !== form.confirm) {
      setError('Passwords match nahi kar rahe');
      return;
    }

    setLoading(true);
    try {
      const res = await api.post('/auth/register', {
        name: form.name,
        company_name: form.company_name,
        email: form.email,
        phone: form.phone,
        password: form.password,
      });
      setToken(res.data.access_token);
      window.location.href = '/';
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (Array.isArray(detail)) {
        setError(detail.map((d) => d.msg).join(', '));
      } else {
        setError(detail || 'Signup failed');
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-surface-bg p-4">
      <div className="w-full max-w-sm bg-surface border border-surface-border rounded-xl p-6">
        <h1 className="text-2xl font-bold text-content mb-1">Create Account</h1>
        <p className="text-sm text-content-muted mb-6">Apna transport business set up karo</p>

        <form onSubmit={onSubmit} className="space-y-4">
          <div>
            <label className="block text-sm text-content-secondary mb-1">Full Name</label>
            <input value={form.name} onChange={update('name')} required minLength={2} autoFocus className="w-full px-3 py-2 rounded-lg border border-surface-border bg-surface text-content" />
          </div>
          <div>
            <label className="block text-sm text-content-secondary mb-1">Company Name</label>
            <input value={form.company_name} onChange={update('company_name')} required minLength={2} className="w-full px-3 py-2 rounded-lg border border-surface-border bg-surface text-content" />
          </div>
          <div>
            <label className="block text-sm text-content-secondary mb-1">Email</label>
            <input type="email" value={form.email} onChange={update('email')} required className="w-full px-3 py-2 rounded-lg border border-surface-border bg-surface text-content" />
          </div>
          <div>
            <label className="block text-sm text-content-secondary mb-1">Phone</label>
            <input type="tel" value={form.phone} onChange={update('phone')} required minLength={7} maxLength={20} className="w-full px-3 py-2 rounded-lg border border-surface-border bg-surface text-content" />
          </div>
          <div>
            <label className="block text-sm text-content-secondary mb-1">Password</label>
            <input type="password" value={form.password} onChange={update('password')} required minLength={6} className="w-full px-3 py-2 rounded-lg border border-surface-border bg-surface text-content" />
          </div>
          <div>
            <label className="block text-sm text-content-secondary mb-1">Confirm Password</label>
            <input type="password" value={form.confirm} onChange={update('confirm')} required minLength={6} className="w-full px-3 py-2 rounded-lg border border-surface-border bg-surface text-content" />
          </div>
          {error && (
            <div className="text-sm text-danger bg-danger/10 border border-danger/20 rounded-lg px-3 py-2">{error}</div>
          )}
          <button type="submit" disabled={loading} className="w-full py-2.5 rounded-lg bg-brand text-white font-medium disabled:opacity-60">
            {loading ? 'Creating account...' : 'Sign Up'}
          </button>
        </form>

        <p className="text-center text-sm text-content-muted mt-4">
          Already have an account?{' '}
          <Link to="/login" className="text-brand font-medium">
            Log in
          </Link>
        </p>
      </div>
    </div>
  );
}