import { PipelineEvent } from '../types';

const STAGES = ['UPLOAD', 'TRANSCRIBE', 'ANALYZE', 'SCORE', 'REPORT'] as const;

interface PipelineLogProps {
  events: PipelineEvent[];
  showRawLog?: boolean;
}

/**
 * Live pipeline visualization driven strictly by real backend pipeline_events rows.
 */
export function PipelineLog({ events, showRawLog = true }: PipelineLogProps) {
  const latestByStage = new Map<string, PipelineEvent>();
  for (const ev of events) {
    latestByStage.set(ev.stage.toUpperCase(), ev);
  }

  return (
    <div>
      <div className="pipeline-stepper" role="status" aria-label="Evaluation pipeline status">
        {STAGES.map((stage, idx) => {
          const ev = latestByStage.get(stage);
          const cls = ev ? ev.status.toLowerCase() : '';
          return (
            <div key={stage} className="flex-row" style={{ gap: '0.4rem' }}>
              <span className={`stage-pill ${cls}`}>
                {stage}
                {ev ? `: ${ev.status.toUpperCase()}` : ''}
              </span>
              {idx < STAGES.length - 1 && (
                <span className="text-muted mono" aria-hidden="true">
                  &gt;
                </span>
              )}
            </div>
          );
        })}
      </div>

      {showRawLog && (
        <div className="terminal-log mt-2">
          {events.length === 0 ? (
            <div className="text-muted">&gt; Waiting for first submission event...</div>
          ) : (
            events.map((ev) => (
              <div key={ev.id}>
                <span style={{ color: 'var(--text-muted)' }}>
                  [{new Date(ev.created_at).toLocaleTimeString()}]
                </span>{' '}
                <span style={{ color: 'var(--cyan)' }}>{ev.stage}</span>{' '}
                <span
                  style={{
                    color:
                      ev.status === 'failed' || ev.status === 'manual_review'
                        ? 'var(--error)'
                        : ev.status === 'succeeded'
                          ? 'var(--accent)'
                          : 'var(--warn)',
                  }}
                >
                  [{ev.status.toUpperCase()}]
                </span>{' '}
                <span>{ev.message}</span>
                {ev.duration_ms !== null && (
                  <span style={{ color: 'var(--text-muted)' }}> ({ev.duration_ms}ms)</span>
                )}
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
