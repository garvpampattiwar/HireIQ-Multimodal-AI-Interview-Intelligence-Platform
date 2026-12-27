import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { apiRequest, downloadReportPdf } from '../../api/client';
import { Layout } from '../../components/Layout';
import { Pagination } from '../../components/Pagination';
import { StatusBadge } from '../../components/StatusBadge';
import { CandidateListItem, InterviewRecord, Paginated } from '../../types';

export default function DashboardPage() {
  const navigate = useNavigate();
  const [data, setData] = useState<Paginated<CandidateListItem>>({
    items: [],
    total: 0,
    page: 1,
    page_size: 10,
    total_pages: 1,
  });
  const [interviews, setInterviews] = useState<InterviewRecord[]>([]);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [recFilter, setRecFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [selected, setSelected] = useState<string[]>([]);
  const [error, setError] = useState('');

  // Invite form state
  const [showInvite, setShowInvite] = useState(false);
  const [invInterviewId, setInvInterviewId] = useState('');
  const [invName, setInvName] = useState('');
  const [invEmail, setInvEmail] = useState('');
  const [createdLink, setCreatedLink] = useState('');

  const loadData = useCallback(async () => {
    setError('');
    try {
      const qs = new URLSearchParams({
        page: String(page),
        page_size: '10',
        sort_by: 'created_at',
        sort_dir: 'desc',
      });
      if (search.trim()) qs.set('search', search.trim());
      if (recFilter) qs.set('recommendation', recFilter);
      if (statusFilter) qs.set('status', statusFilter);

      const res = await apiRequest<Paginated<CandidateListItem>>(`/candidates?${qs.toString()}`);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load candidates');
    }
  }, [page, search, recFilter, statusFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    apiRequest<Paginated<InterviewRecord>>('/interviews?page=1&page_size=50')
      .then((res) => {
        setInterviews(res.items);
        if (res.items.length > 0 && !invInterviewId) setInvInterviewId(res.items[0].id);
      })
      .catch(() => undefined);
  }, []);

  const toggleSelect = (id: string) => {
    setSelected((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : prev.length < 10 ? [...prev, id] : prev,
    );
  };

  const handleInvite = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setCreatedLink('');
    try {
      const res = await apiRequest<{ interview_link: string }>('/sessions', {
        method: 'POST',
        body: JSON.stringify({
          interview_id: invInterviewId,
          candidate_name: invName,
          candidate_email: invEmail,
        }),
      });
      setCreatedLink(res.interview_link);
      setInvName('');
      setInvEmail('');
      loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create interview link');
    }
  };

  const proceedCount = data.items.filter((i) => i.recommendation === 'proceed').length;
  const reviewCount = data.items.filter((i) => i.has_manual_review || i.recommendation === 'manual_review').length;

  return (
    <Layout variant="manager">
      <div className="flex-between mb-2">
        <div>
          <h1 style={{ margin: 0, fontSize: '1.5rem', color: 'var(--accent)' }}>Candidate Evaluations</h1>
          <p className="text-muted text-sm" style={{ margin: '0.2rem 0 0' }}>
            Human-in-the-loop review console. Sentiment &amp; confidence signals never change rubric scores.
          </p>
        </div>
        <div className="flex-row">
          {selected.length >= 2 && (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => navigate(`/compare?ids=${encodeURIComponent(selected.join(','))}`)}
            >
              Compare Selected ({selected.length})
            </button>
          )}
          <button type="button" className="btn" onClick={() => setShowInvite((v) => !v)}>
            + Invite Candidate
          </button>
        </div>
      </div>

      <div className="grid-4 mb-2">
        <div className="stat-card">
          <div className="stat-label">Total Sessions</div>
          <div className="stat-value">{data.total}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Interview Templates</div>
          <div className="stat-value">{interviews.length}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Proceed (Page)</div>
          <div className="stat-value" style={{ color: 'var(--accent)' }}>{proceedCount}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Manual Review (Page)</div>
          <div className="stat-value" style={{ color: reviewCount > 0 ? 'var(--error)' : 'var(--cyan)' }}>
            {reviewCount}
          </div>
        </div>
      </div>

      {showInvite && (
        <div className="panel mb-2">
          <div className="panel-header"><span>CREATE://UNIQUE_INTERVIEW_LINK</span></div>
          <div className="panel-body">
            <form onSubmit={handleInvite} className="grid-3">
              <div>
                <label className="label">Interview Template</label>
                <select className="select" value={invInterviewId} onChange={(e) => setInvInterviewId(e.target.value)} required>
                  {interviews.map((i) => (
                    <option key={i.id} value={i.id}>{i.title}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label">Candidate Name</label>
                <input className="input" value={invName} onChange={(e) => setInvName(e.target.value)} required />
              </div>
              <div>
                <label className="label">Candidate Email</label>
                <input type="email" className="input" value={invEmail} onChange={(e) => setInvEmail(e.target.value)} required />
              </div>
              <div style={{ gridColumn: '1 / -1' }} className="flex-row">
                <button type="submit" className="btn">Generate One-Time Link</button>
                {createdLink && (
                  <code className="text-xs mono" style={{ color: 'var(--accent)', wordBreak: 'break-all' }}>
                    {createdLink}
                  </code>
                )}
              </div>
            </form>
          </div>
        </div>
      )}

      {error && <div className="alert alert-error mb-2">{error}</div>}

      <div className="panel">
        <div className="panel-header">
          <span>SESSIONS://PAGINATED_INDEX</span>
          <div className="flex-row">
            <input
              className="input"
              style={{ width: 200, padding: '0.32rem 0.6rem', fontSize: '0.78rem' }}
              placeholder="Search name/email..."
              value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            />
            <select
              className="select"
              style={{ width: 150, padding: '0.32rem 0.5rem', fontSize: '0.78rem' }}
              value={recFilter}
              onChange={(e) => { setRecFilter(e.target.value); setPage(1); }}
            >
              <option value="">All Recs</option>
              <option value="proceed">Proceed</option>
              <option value="hold">Hold</option>
              <option value="reject">Reject</option>
              <option value="manual_review">Manual Review</option>
            </select>
            <select
              className="select"
              style={{ width: 145, padding: '0.32rem 0.5rem', fontSize: '0.78rem' }}
              value={statusFilter}
              onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
            >
              <option value="">All Status</option>
              <option value="invited">Invited</option>
              <option value="in_progress">In Progress</option>
              <option value="processing">Processing</option>
              <option value="completed">Completed</option>
              <option value="manual_review">Manual Review</option>
            </select>
          </div>
        </div>
        <div className="panel-body">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 32 }}>Cmp</th>
                  <th>Candidate</th>
                  <th>Interview</th>
                  <th>Progress</th>
                  <th>Score</th>
                  <th>Recommendation</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.items.length === 0 ? (
                  <tr>
                    <td colSpan={8} className="text-muted mono text-xs" style={{ textAlign: 'center', padding: '1.5rem' }}>
                      No candidate sessions found. Use "+ Invite Candidate" to generate a unique interview link.
                    </td>
                  </tr>
                ) : (
                  data.items.map((item) => (
                    <tr key={item.session_id}>
                      <td>
                        <input
                          type="checkbox"
                          checked={selected.includes(item.session_id)}
                          onChange={() => toggleSelect(item.session_id)}
                          aria-label={`Select ${item.candidate_name} for comparison`}
                        />
                      </td>
                      <td>
                        <div style={{ fontWeight: 600 }}>{item.candidate_name}</div>
                        <div className="text-xs text-muted">{item.candidate_email}</div>
                      </td>
                      <td className="text-sm">{item.interview_title}</td>
                      <td className="mono text-xs">{item.answered_count}/{item.total_questions}</td>
                      <td className="mono" style={{ color: 'var(--cyan)', fontWeight: 700 }}>
                        {item.overall_score !== null ? `${item.overall_score.toFixed(1)}` : '—'}
                      </td>
                      <td><StatusBadge value={item.recommendation} /></td>
                      <td><StatusBadge value={item.status} /></td>
                      <td>
                        <div className="flex-row">
                          <Link to={`/candidates/${item.session_id}`} className="btn btn-ghost btn-sm">
                            Inspect
                          </Link>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => downloadReportPdf(item.session_id, item.candidate_name).catch((e) => setError(e.message))}
                          >
                            PDF
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          <Pagination page={data.page} totalPages={data.total_pages} total={data.total} onPageChange={setPage} />
        </div>
      </div>
    </Layout>
  );
}
