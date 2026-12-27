import { FormEvent, useCallback, useEffect, useState } from 'react';
import { apiRequest } from '../../api/client';
import { Layout } from '../../components/Layout';
import { Pagination } from '../../components/Pagination';
import { InterviewRecord, Paginated, QuestionRecord } from '../../types';

export default function QuestionsPage() {
  const [data, setData] = useState<Paginated<QuestionRecord>>({
    items: [],
    total: 0,
    page: 1,
    page_size: 10,
    total_pages: 1,
  });
  const [interviews, setInterviews] = useState<InterviewRecord[]>([]);
  const [page, setPage] = useState(1);
  const [promptText, setPromptText] = useState('');
  const [qType, setQType] = useState('technical');
  const [limitSec, setLimitSec] = useState(180);
  const [interviewId, setInterviewId] = useState('');
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      const res = await apiRequest<Paginated<QuestionRecord>>(`/questions?page=${page}&page_size=10`);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load questions');
    }
  }, [page]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    apiRequest<Paginated<InterviewRecord>>('/interviews?page=1&page_size=50')
      .then((res) => {
        setInterviews(res.items);
        if (res.items.length > 0) setInterviewId(res.items[0].id);
      })
      .catch(() => undefined);
  }, []);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      await apiRequest('/questions', {
        method: 'POST',
        body: JSON.stringify({
          prompt_text: promptText,
          question_type: qType,
          time_limit_sec: Number(limitSec),
          interview_id: interviewId || null,
          is_bank_item: true,
          order_index: data.total,
        }),
      });
      setPromptText('');
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add question');
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await apiRequest(`/questions/${id}`, { method: 'DELETE' });
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete question');
    }
  };

  return (
    <Layout variant="manager">
      <h1 style={{ margin: '0 0 1rem', fontSize: '1.5rem', color: 'var(--accent)' }}>Question Bank</h1>

      <div className="panel mb-2">
        <div className="panel-header"><span>CREATE://QUESTION</span></div>
        <div className="panel-body">
          <form onSubmit={handleCreate}>
            <div className="mb-2">
              <label className="label">Question Prompt</label>
              <textarea className="textarea" rows={3} value={promptText} onChange={(e) => setPromptText(e.target.value)} required />
            </div>
            <div className="grid-3">
              <div>
                <label className="label">Type</label>
                <select className="select" value={qType} onChange={(e) => setQType(e.target.value)}>
                  <option value="technical">Technical</option>
                  <option value="behavioral">Behavioral</option>
                  <option value="system_design">System Design</option>
                </select>
              </div>
              <div>
                <label className="label">Time Limit (sec)</label>
                <input type="number" min={30} max={900} className="input" value={limitSec} onChange={(e) => setLimitSec(Number(e.target.value))} />
              </div>
              <div>
                <label className="label">Assign to Interview</label>
                <select className="select" value={interviewId} onChange={(e) => setInterviewId(e.target.value)}>
                  <option value="">Shared Bank Only</option>
                  {interviews.map((i) => (
                    <option key={i.id} value={i.id}>{i.title}</option>
                  ))}
                </select>
              </div>
            </div>
            {error && <div className="alert alert-error mt-2">{error}</div>}
            <button type="submit" className="btn mt-2">Add Question</button>
          </form>
        </div>
      </div>

      <div className="panel">
        <div className="panel-header"><span>BANK://INDEX</span></div>
        <div className="panel-body">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Prompt</th>
                  <th>Type</th>
                  <th>Limit</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((q) => (
                  <tr key={q.id}>
                    <td className="text-sm">{q.prompt_text}</td>
                    <td><span className="badge badge-cyan">{q.question_type}</span></td>
                    <td className="mono text-xs">{q.time_limit_sec}s</td>
                    <td>
                      <button type="button" className="btn btn-danger btn-sm" onClick={() => handleDelete(q.id)}>
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={data.page} totalPages={data.total_pages} total={data.total} onPageChange={setPage} />
        </div>
      </div>
    </Layout>
  );
}
