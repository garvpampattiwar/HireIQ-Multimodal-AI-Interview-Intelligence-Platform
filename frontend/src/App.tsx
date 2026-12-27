import { lazy, Suspense } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { getStoredToken } from './api/client';

// Lazy-loaded routes for code splitting & fast initial load
const HomePage = lazy(() => import('./pages/HomePage'));
const InterviewSessionPage = lazy(() => import('./pages/candidate/InterviewSessionPage'));
const LoginPage = lazy(() => import('./pages/manager/LoginPage'));
const DashboardPage = lazy(() => import('./pages/manager/DashboardPage'));
const CandidateDetailPage = lazy(() => import('./pages/manager/CandidateDetailPage'));
const ComparePage = lazy(() => import('./pages/manager/ComparePage'));
const RubricsPage = lazy(() => import('./pages/manager/RubricsPage'));
const QuestionsPage = lazy(() => import('./pages/manager/QuestionsPage'));

function RequireAuth({ children }: { children: JSX.Element }) {
  if (!getStoredToken()) {
    return <Navigate to="/login" replace />;
  }
  return children;
}

function LoadingFallback() {
  return (
    <div className="container mono text-sm" style={{ color: 'var(--accent)', paddingTop: '4rem' }}>
      &gt; Loading module...
    </div>
  );
}

export default function App() {
  return (
    <Suspense fallback={<LoadingFallback />}>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/interview/:token" element={<InterviewSessionPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/dashboard"
          element={
            <RequireAuth>
              <DashboardPage />
            </RequireAuth>
          }
        />
        <Route
          path="/candidates/:sessionId"
          element={
            <RequireAuth>
              <CandidateDetailPage />
            </RequireAuth>
          }
        />
        <Route
          path="/compare"
          element={
            <RequireAuth>
              <ComparePage />
            </RequireAuth>
          }
        />
        <Route
          path="/rubrics"
          element={
            <RequireAuth>
              <RubricsPage />
            </RequireAuth>
          }
        />
        <Route
          path="/questions"
          element={
            <RequireAuth>
              <QuestionsPage />
            </RequireAuth>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
