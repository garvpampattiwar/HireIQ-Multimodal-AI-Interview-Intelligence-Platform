import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { apiRequest } from '../../api/client';
import { Layout } from '../../components/Layout';
import { StatusBadge } from '../../components/StatusBadge';
import { CandidateListItem, Paginated } from '../../types';

interface ComparePayload {
  dimensions: string[];
  candidates: Array<{
    session_id: string;
    candidate_name: string;
    interview_title: string;
    recommendation: string | null;
    overall_score: number | null;
    dimension_scores: Record<string, number>;
    status: string;
  }>;
}

export default function ComparePage() {
  const [params] = useSearchParams();
  const [compare, setCompare] = useState<ComparePayload | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const ids = params.get('ids');
    const load = async () => {
      try {
        if (ids) {
          const data = await apiRequest<ComparePayload>(`/candidates/compare?session_ids=${encodeURIComponent(ids)}`);
          setCompare(data);
        } else {
          const list = await apiRequest<Paginated<CandidateListItem>>('/candidates?page=1&page_size=5');
          if (list.items.length === 0) {
            setCompare({ dimensions: [], candidates: [] });
            return;
          }
          const topIds = list.items.map((i) => i.session_id).join(',');
          const data = await apiRequest<ComparePayload>(`/candidates/compare?session_ids=${encodeURIComponent(topIds)}`);
          setCompare(data);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Comparison failed');
      }
    };
    load();
  }, [params]);

  return (
    <Layout variant="manager">
      <div className="flex-between mb-2">
        <h1 style={{ margin: 0, fontSize: '1.5rem', color: 'var(--accent)' }}>Side-by-Side Comparison</h1>
        <Link to="/dashboard" className="btn btn-ghost btn-sm">&lt; Candidates</Link>
      </div>
      {error && <div className="alert alert-error mb-2">{error}</div>}
      <div className="panel">
        <div className="panel-header"><span>MATRIX://RUBRIC_DIMENSIONS</span></div>
        <div className="panel-body">
          {!compare || compare.candidates.length === 0 ? (
            <div className="text-muted mono text-xs">No candidate sessions available to compare yet.</div>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Dimension / Metric</th>
                    {compare.candidates.map((c) => (
                      <th key={c.session_id}>
                        <Link to={`/candidates/${c.session_id}`}>{c.candidate_name}</Link>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td className="mono text-xs">OVERALL SCORE</td>
                    {compare.candidates.map((c) => (
                      <td key={c.session_id} className="mono" style={{ color: 'var(--cyan)', fontWeight: 700 }}>
                        {c.overall_score !== null ? c.overall_score.toFixed(1) : '—'}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="mono text-xs">RECOMMENDATION</td>
                    {compare.candidates.map((c) => (
                      <td key={c.session_id}><StatusBadge value={c.recommendation} /></td>
                    ))}
                  </tr>
                  {compare.dimensions.map((dim) => (
                    <tr key={dim}>
                      <td className="text-sm">{dim}</td>
                      {compare.candidates.map((c) => {
                        const val = c.dimension_scores[dim];
                        return (
                          <td key={c.session_id} className="mono text-sm">
                            {val !== undefined ? `${val.toFixed(1)}` : '—'}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </Layout>
  );
}
