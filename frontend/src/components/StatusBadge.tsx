interface StatusBadgeProps {
  value: string | null | undefined;
}

export function StatusBadge({ value }: StatusBadgeProps) {
  const norm = (value || 'pending').toLowerCase();
  let cls = 'badge-muted';
  if (['proceed', 'scored', 'completed', 'succeeded', 'valid'].includes(norm)) {
    cls = 'badge-green';
  } else if (['in_progress', 'processing', 'transcribing', 'analyzing', 'scoring', 'running', 'hold', 'uploaded'].includes(norm)) {
    cls = norm === 'hold' ? 'badge-warn' : 'badge-cyan';
  } else if (['reject', 'failed', 'manual_review', 'expired'].includes(norm)) {
    cls = 'badge-red';
  }
  return <span className={`badge ${cls}`}>{norm.replace(/_/g, ' ')}</span>;
}
