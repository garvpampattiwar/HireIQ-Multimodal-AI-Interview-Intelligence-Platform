import { FormEvent, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Layout } from '../components/Layout';

export default function HomePage() {
  const [tokenInput, setTokenInput] = useState('');
  const navigate = useNavigate();

  const handleOpenSession = (e: FormEvent) => {
    e.preventDefault();
    const cleaned = tokenInput.trim();
    if (!cleaned) return;
    const parts = cleaned.split('/interview/');
    const token = parts.length > 1 ? parts[1].split(/[/?#]/)[0] : cleaned;
    navigate(`/interview/${encodeURIComponent(token)}`);
  };

  return (
    <Layout variant="public">
      <div className="panel" style={{ maxWidth: 820, margin: '3rem auto 0' }}>
        <div className="panel-header">
          <span>SYSTEM://HIREIQ_GATEWAY</span>
          <span className="badge badge-green">V1.0 READY</span>
        </div>
        <div className="panel-body">
          <h1 style={{ margin: '0 0 0.5rem', fontSize: '1.9rem', color: 'var(--accent)' }}>
            Multimodal AI Interview Intelligence
          </h1>
          <p className="text-muted" style={{ maxWidth: 660 }}>
            Structured technical and behavioral interviews with async Whisper transcription,
            configurable YAML rubrics, strict Pydantic-validated LLM evaluation, informational
            NLP signals, and printable ReportLab PDF reports. A human always makes the final hiring decision.
          </p>

          <div className="grid-2 mt-3">
            <div className="stat-card">
              <div className="stat-label">Candidate Entry</div>
              <p className="text-sm text-muted mt-1">
                Paste your unique interview link or access token to run the mic test and begin.
              </p>
              <form onSubmit={handleOpenSession} className="mt-2">
                <input
                  className="input"
                  placeholder="Paste interview token or URL..."
                  value={tokenInput}
                  onChange={(e) => setTokenInput(e.target.value)}
                  aria-label="Interview token or URL"
                />
                <button type="submit" className="btn mt-2" style={{ width: '100%' }}>
                  &gt; Launch Interview Session
                </button>
              </form>
            </div>

            <div className="stat-card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
              <div>
                <div className="stat-label">Hiring Manager Console</div>
                <p className="text-sm text-muted mt-1">
                  Review paginated evaluations, compare rubric dimensions side-by-side, inspect
                  timestamped transcripts, configure YAML rubrics, and download PDF reports.
                </p>
              </div>
              <Link to="/login" className="btn btn-secondary mt-2" style={{ width: '100%' }}>
                &gt; Manager Sign In
              </Link>
            </div>
          </div>

          <div className="pipeline-stepper mt-3" aria-label="Pipeline architecture stages">
            {['UPLOAD', 'TRANSCRIBE', 'ANALYZE', 'SCORE', 'REPORT'].map((stage, i, arr) => (
              <div key={stage} className="flex-row" style={{ gap: '0.4rem' }}>
                <span className="stage-pill">{stage}</span>
                {i < arr.length - 1 && <span className="text-muted mono">&gt;</span>}
              </div>
            ))}
          </div>
        </div>
      </div>
    </Layout>
  );
}
