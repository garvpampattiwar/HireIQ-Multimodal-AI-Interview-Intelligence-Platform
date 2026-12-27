import { useEffect, useState } from 'react';
import { apiRequest } from '../../api/client';
import { Layout } from '../../components/Layout';
import { Paginated, RubricRecord } from '../../types';

const SAMPLE_RUBRIC_YAML = `slug: system_design_v1
name: System Design Rubric
question_type: system_design
version: 1
description: Evaluates scalability, reliability, and clear tradeoff reasoning strictly from answer content.
thresholds:
  proceed: 75
  hold: 50
criteria:
  - key: architecture_correctness
    name: Architecture Correctness
    weight: 0.5
    description: Sound component boundaries, data flow, and storage choices.
    strong_example: Identifies bottlenecks, chooses appropriate storage/queues, handles consistency.
    weak_example: Omits critical data flows or contradicts core requirements.
  - key: reliability_and_tradeoffs
    name: Reliability & Tradeoffs
    weight: 0.5
    description: Addresses retries, failure modes, monitoring, and cost/latency tradeoffs.
    strong_example: Explains idempotency, dead-letter queues, backpressure, and SLAs.
    weak_example: Assumes components never fail.
`;

export default function RubricsPage() {
  const [rubrics, setRubrics] = useState<RubricRecord[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [yamlText, setYamlText] = useState(SAMPLE_RUBRIC_YAML);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const load = async () => {
    try {
      const res = await apiRequest<Paginated<RubricRecord>>('/rubrics?page=1&page_size=50');
      setRubrics(res.items);
      if (!selectedId && res.items.length > 0) {
        setSelectedId(res.items[0].id);
        setYamlText(res.items[0].yaml_content);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load rubrics');
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleValidate = async () => {
    setError('');
    setMessage('');
    try {
      await apiRequest('/rubrics/validate', {
        method: 'POST',
        body: JSON.stringify({ yaml_content: yamlText }),
      });
      setMessage('YAML rubric schema valid (weights sum to 1.0).');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Invalid YAML rubric');
    }
  };

  const handleSave = async () => {
    setError('');
    setMessage('');
    try {
      if (selectedId) {
        const updated = await apiRequest<RubricRecord>(`/rubrics/${selectedId}`, {
          method: 'PUT',
          body: JSON.stringify({ yaml_content: yamlText }),
        });
        setMessage(`Saved new version: ${updated.slug}@v${updated.version}`);
        setSelectedId(updated.id);
      } else {
        const created = await apiRequest<RubricRecord>('/rubrics', {
          method: 'POST',
          body: JSON.stringify({ yaml_content: yamlText }),
        });
        setMessage(`Created rubric: ${created.slug}@v${created.version}`);
        setSelectedId(created.id);
      }
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save rubric');
    }
  };

  return (
    <Layout variant="manager">
      <div className="flex-between mb-2">
        <h1 style={{ margin: 0, fontSize: '1.5rem', color: 'var(--accent)' }}>YAML Rubric Builder</h1>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={() => { setSelectedId(null); setYamlText(SAMPLE_RUBRIC_YAML); setMessage(''); setError(''); }}
        >
          + New Rubric
        </button>
      </div>

      <div className="grid-2">
        <div className="panel">
          <div className="panel-header"><span>CATALOG://VERSIONED_RUBRICS</span></div>
          <div className="panel-body">
            {rubrics.map((r) => (
              <div
                key={r.id}
                className="stat-card mb-1"
                style={{
                  cursor: 'pointer',
                  borderColor: selectedId === r.id ? 'var(--accent)' : undefined,
                }}
                onClick={() => { setSelectedId(r.id); setYamlText(r.yaml_content); setMessage(''); setError(''); }}
              >
                <div className="flex-between">
                  <strong className="mono text-sm">{r.name}</strong>
                  <span className="badge badge-cyan">{r.slug}@v{r.version}</span>
                </div>
                <div className="text-xs text-muted mt-1">
                  Type: {r.question_type} | Criteria: {r.criteria_json.length} | Proceed &ge; {r.thresholds_json.proceed}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <span>{selectedId ? 'EDIT://CREATES_NEW_VERSION' : 'CREATE://NEW_YAML_RUBRIC'}</span>
          </div>
          <div className="panel-body">
            <textarea
              className="textarea"
              rows={20}
              value={yamlText}
              onChange={(e) => setYamlText(e.target.value)}
              aria-label="Rubric YAML editor"
            />
            {error && <div className="alert alert-error mt-2">{error}</div>}
            {message && <div className="alert alert-info mt-2">{message}</div>}
            <div className="flex-row mt-2">
              <button type="button" className="btn btn-secondary" onClick={handleValidate}>
                Validate YAML
              </button>
              <button type="button" className="btn" onClick={handleSave}>
                {selectedId ? 'Save as New Version' : 'Create Rubric'}
              </button>
            </div>
          </div>
        </div>
      </div>
    </Layout>
  );
}
