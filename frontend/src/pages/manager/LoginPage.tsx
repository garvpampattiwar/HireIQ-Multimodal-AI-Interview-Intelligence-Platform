import { FormEvent, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { apiRequest, setStoredToken } from '../../api/client';
import { Layout } from '../../components/Layout';
import { User } from '../../types';

export default function LoginPage() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res = await apiRequest<{ access_token: string; user: User }>('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email, password }),
      });
      setStoredToken(res.access_token);
      navigate('/dashboard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <Layout variant="public">
      <div className="panel" style={{ maxWidth: 440, margin: '4rem auto 0' }}>
        <div className="panel-header">
          <span>AUTH://MANAGER_LOGIN</span>
        </div>
        <div className="panel-body">
          <form onSubmit={onSubmit}>
            <div className="mb-2">
              <label className="label" htmlFor="email">Email</label>
              <input
                id="email"
                type="email"
                className="input"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="manager@hireiq.local"
              />
            </div>
            <div className="mb-2">
              <label className="label" htmlFor="password">Password</label>
              <input
                id="password"
                type="password"
                className="input"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
              />
            </div>
            {error && <div className="alert alert-error mb-2">{error}</div>}
            <button type="submit" className="btn" disabled={loading} style={{ width: '100%' }}>
              {loading ? 'Authenticating...' : '> Sign In'}
            </button>
          </form>
        </div>
      </div>
    </Layout>
  );
}
