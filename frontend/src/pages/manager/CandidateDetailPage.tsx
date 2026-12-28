import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { apiRequest, downloadReportPdf } from '../../api/client';
import { Layout } from '../../components/Layout';
import { PipelineLog } from '../../components/PipelineLog';
import { RadarChartPreview } from '../../components/RadarChartPreview';
import { StatusBadge } from '../../components/StatusBadge';
import { SessionDetail } from '../../types';

export default function CandidateDetailPage() {
  const { sessionId = '' } = useParams();
  const [detail, setDetail] = useState<SessionDetail | null>(null);
  const [error, setError] = useState('');
  const [overrideTarget, setOverrideTarget] = useState<string | null>(null);
  const [overrideScore, setOverrideScore] = useState('70');
  const [overrideReason, setOverrideReason] = useState('');
  const [overrideRec, setOverrideRec] = useState<'proceed' | 'hold' | 'reject' | ''>('');

  const load = useCallback(async () => {
    try {
      const data = await apiRequest<SessionDetail>(`/sessions/${encodeURIComponent(sessionId)}`);
      setDetail(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load session');
    }
  }, [sessionId]);

  useEffect(() => {
    load();
  }, [load]);

  const submitOverride = async (e: FormEvent, responseId: string) => {
    e.preventDefault();
    setError('');
    try {
      await apiRequest(`/sessions/${sessionId}/responses/${responseId}/override`, {
        method: 'POST',
        body: JSON.stringify({
          normalized_score: Number(overrideScore),
          reason: overrideReason,
          recommendation: overrideRec || undefined,
        }),
      });
      setOverrideTarget(null);
      setOverrideReason('');
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Override failed');
    }
  };

  const retryEvaluation = async (responseId: string) => {
    setError('');
    try {
      await apiRequest(`/sessions/${sessionId}/responses/${responseId}/retry`, {
        method: 'POST',
      });
      window.setTimeout(load, 800);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Retry evaluation failed');
    }
  };

  if (error && !detail) {
    return (
      <Layout variant="manager">
        <div className="alert alert-error">{error}</div>
      </Layout>
    );
  }

  if (!detail) {
    return (
      <Layout variant="manager">
        <div className="mono text-sm">&gt; Loading session transcript &amp; evaluations...</div>
      </Layout>
    );
  }

  return (
    <Layout variant="manager">
      <div className="flex-between mb-2">
        <div>
          <Link to="/dashboard" className="mono text-xs">&lt; Back to Candidates</Link>
          <h1 style={{ margin: '0.25rem 0 0', fontSize: '1.5rem', color: 'var(--accent)' }}>
            {detail.candidate.full_name}
          </h1>
          <div className="text-sm text-muted">
            {detail.candidate.email} | {detail.interview.title}
          </div>
        </div>
        <div className="flex-row">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => downloadReportPdf(detail.session_id, detail.candidate.full_name).catch((e) => setError(e.message))}
          >
            Download PDF Report
          </button>
        </div>
      </div>

      {error && <div className="alert alert-error mb-2">{error}</div>}

      <div className="grid-2 mb-2">
        <div className="panel">
          <div className="panel-header"><span>SUMMARY://CONTENT_RUBRIC_SCORE</span></div>
          <div className="panel-body">
            <div className="grid-2">
              <div className="stat-card">
                <div className="stat-label">Overall Score</div>
                <div className="stat-value">
                  {detail.overall_score !== null ? `${detail.overall_score.toFixed(1)}` : '—'}
                </div>
              </div>
              <div className="stat-card">
                <div className="stat-label">Recommendation</div>
                <div className="mt-1"><StatusBadge value={detail.recommendation} /></div>
              </div>
            </div>
            <div className="alert alert-info mt-2 text-xs">
              <strong>Fairness Notice:</strong> Score and recommendation come exclusively from
              answer content against the YAML rubric. A human hiring manager makes the final decision.
            </div>
          </div>
        </div>

        <div className="panel">
          <div className="panel-header"><span>RADAR://SKILL_DIMENSIONS</span></div>
          <div className="panel-body">
            <RadarChartPreview dimensionScores={detail.dimension_scores} size={250} />
          </div>
        </div>
      </div>

      <div className="panel mb-2">
        <div className="panel-header"><span>PIPELINE://EXECUTION_LOG</span></div>
        <div className="panel-body">
          <PipelineLog events={detail.pipeline_events} />
        </div>
      </div>

      {detail.responses.map((resp, idx) => (
        <div key={resp.id} className="panel mb-2">
          <div className="panel-header">
            <span>Q{idx + 1} [{resp.question_type.toUpperCase()}] — {resp.status.toUpperCase()}</span>
            <div className="flex-row">
              {resp.audio_deleted_at && (
                <span className="badge badge-green">AUDIO DELETED</span>
              )}
              {resp.evaluation?.normalized_score !== null && resp.evaluation?.normalized_score !== undefined && (
                <span className="mono" style={{ color: 'var(--cyan)', fontWeight: 700 }}>
                  {resp.evaluation.normalized_score.toFixed(1)} / 100
                </span>
              )}
              {resp.transcript_text && (resp.status === 'manual_review' || resp.evaluation?.validation_status === 'manual_review') && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => retryEvaluation(resp.id)}
                >
                  Retry LLM Score
                </button>
              )}
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setOverrideTarget(overrideTarget === resp.id ? null : resp.id)}
              >
                Human Override
              </button>
            </div>
          </div>
          <div className="panel-body">
            <p style={{ marginTop: 0, fontWeight: 600 }}>{resp.question_prompt}</p>

            {resp.evaluation?.prompt_injection_detected && (
              <div className="alert alert-error mb-2 text-xs">
                Prompt-injection attempt detected inside candidate transcript. Instructions were ignored.
              </div>
            )}

            {overrideTarget === resp.id && (
              <form onSubmit={(e) => submitOverride(e, resp.id)} className="stat-card mb-2">
                <div className="grid-3">
                  <div>
                    <label className="label">Score (0–100)</label>
                    <input type="number" min={0} max={100} className="input" value={overrideScore} onChange={(e) => setOverrideScore(e.target.value)} required />
                  </div>
                  <div>
                    <label className="label">Override Session Rec (Optional)</label>
                    <select className="select" value={overrideRec} onChange={(e) => setOverrideRec(e.target.value as 'proceed' | 'hold' | 'reject' | '')}>
                      <option value="">Keep formula</option>
                      <option value="proceed">Proceed</option>
                      <option value="hold">Hold</option>
                      <option value="reject">Reject</option>
                    </select>
                  </div>
                  <div>
                    <label className="label">Reviewer Reason</label>
                    <input className="input" minLength={5} value={overrideReason} onChange={(e) => setOverrideReason(e.target.value)} required />
                  </div>
                </div>
                <button type="submit" className="btn btn-sm mt-1">Save Human Override</button>
              </form>
            )}

            {resp.evaluation && resp.evaluation.criterion_scores.length > 0 && (
              <div className="table-wrap mb-2">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Criterion</th>
                      <th>Weight</th>
                      <th>Score (0–5)</th>
                      <th>Rationale</th>
                    </tr>
                  </thead>
                  <tbody>
                    {resp.evaluation.criterion_scores.map((cs) => (
                      <tr key={cs.criterion_key}>
                        <td className="mono text-xs">{cs.criterion_name || cs.criterion_key}</td>
                        <td className="mono text-xs">{Math.round((cs.weight || 0) * 100)}%</td>
                        <td className="mono" style={{ color: 'var(--accent)' }}>{cs.score.toFixed(1)}</td>
                        <td className="text-sm">{cs.rationale}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <div className="stat-card mb-2">
              <div className="label">Informational NLP Signals (Never Affect Score)</div>
              <div className="text-xs mono mt-1" style={{ color: 'var(--text-muted)' }}>
                KEYWORDS: {resp.nlp_keywords.join(', ') || 'none'} |{' '}
                SENTIMENT: {String(resp.sentiment_json.label || 'unavailable')}{' '}
                {resp.sentiment_json.compound !== null && resp.sentiment_json.compound !== undefined
                  ? `(${String(resp.sentiment_json.compound)})`
                  : ''}{' '}
                | PACE: {resp.confidence_json.words_per_minute ? `${String(resp.confidence_json.words_per_minute)} WPM` : 'n/a'} |{' '}
                FILLERS: {String(resp.confidence_json.filler_count ?? 0)}
              </div>
            </div>

            <div className="label">Session Transcript Replay (Timestamped)</div>
            <div className="terminal-log">
              {resp.transcript_segments.length > 0 ? (
                resp.transcript_segments.map((seg, sIdx) => (
                  <div key={sIdx}>
                    <span style={{ color: 'var(--cyan)' }}>
                      [{seg.start.toFixed(1)}s–{seg.end.toFixed(1)}s]
                    </span>{' '}
                    <span>{seg.text}</span>
                  </div>
                ))
              ) : (
                <div>{resp.transcript_text || 'Transcript pending or unavailable.'}</div>
              )}
            </div>
          </div>
        </div>
      ))}
    </Layout>
  );
}
