import { ReactNode } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import { apiRequest, setStoredToken } from '../api/client';

interface LayoutProps {
  children: ReactNode;
  variant?: 'manager' | 'candidate' | 'public';
}

export function Layout({ children, variant = 'manager' }: LayoutProps) {
  const navigate = useNavigate();

  const handleLogout = async () => {
    try {
      await apiRequest('/auth/logout', { method: 'POST' });
    } catch {
      // clear local token anyway
    }
    setStoredToken(null);
    navigate('/login');
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <Link to={variant === 'manager' ? '/dashboard' : '/'} className="brand">
          <span className="brand-dot" aria-hidden="true" />
          <span>HIREIQ://CONSOLE</span>
        </Link>

        {variant === 'manager' && (
          <nav className="nav-links" aria-label="Manager navigation">
            <NavLink to="/dashboard" className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
              Candidates
            </NavLink>
            <NavLink to="/compare" className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
              Compare
            </NavLink>
            <NavLink to="/rubrics" className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
              Rubrics
            </NavLink>
            <NavLink to="/questions" className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
              Question Bank
            </NavLink>
            <button type="button" className="btn btn-ghost btn-sm" onClick={handleLogout}>
              Logout
            </button>
          </nav>
        )}

        {variant === 'candidate' && (
          <div className="mono text-xs text-muted">
            AUDIO_POLICY: DELETED_POST_TRANSCRIPTION
          </div>
        )}
      </header>

      <main className="container">{children}</main>
    </div>
  );
}
