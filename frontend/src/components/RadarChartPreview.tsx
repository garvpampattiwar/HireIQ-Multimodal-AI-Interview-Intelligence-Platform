interface RadarChartPreviewProps {
  dimensionScores: Record<string, number>;
  size?: number;
}

export function RadarChartPreview({ dimensionScores, size = 280 }: RadarChartPreviewProps) {
  const entries = Object.entries(dimensionScores);
  if (entries.length < 3) {
    return (
      <div className="text-muted text-sm mono" style={{ padding: '1rem 0' }}>
        Need at least 3 scored rubric dimensions to draw radar polygon.
      </div>
    );
  }

  const cx = size / 2;
  const cy = size / 2;
  const radius = size * 0.34;
  const angleStep = (Math.PI * 2) / entries.length;

  const pointAt = (idx: number, pct: number) => {
    const angle = idx * angleStep - Math.PI / 2;
    const r = radius * (Math.max(0, Math.min(100, pct)) / 100);
    return [cx + Math.cos(angle) * r, cy + Math.sin(angle) * r] as const;
  };

  const polygonPoints = entries
    .map(([, val], idx) => pointAt(idx, val).join(','))
    .join(' ');

  return (
    <svg
      width={size}
      height={size}
      viewBox={`0 0 ${size} ${size}`}
      role="img"
      aria-label="Rubric skill dimensions radar chart"
      style={{ display: 'block', margin: '0 auto', maxWidth: '100%' }}
    >
      {[25, 50, 75, 100].map((level) => (
        <polygon
          key={level}
          points={entries.map((_, i) => pointAt(i, level).join(',')).join(' ')}
          fill="none"
          stroke="rgba(0, 229, 255, 0.16)"
          strokeWidth={1}
        />
      ))}
      {entries.map(([label], i) => {
        const [x, y] = pointAt(i, 100);
        const [lx, ly] = pointAt(i, 122);
        return (
          <g key={label}>
            <line x1={cx} y1={cy} x2={x} y2={y} stroke="rgba(0, 255, 156, 0.2)" strokeWidth={1} />
            <text
              x={lx}
              y={ly}
              fill="#8ea59c"
              fontSize={9.5}
              fontFamily="JetBrains Mono, monospace"
              textAnchor="middle"
              dominantBaseline="middle"
            >
              {label.length > 16 ? `${label.slice(0, 15)}…` : label}
            </text>
          </g>
        );
      })}
      <polygon
        points={polygonPoints}
        fill="rgba(0, 255, 156, 0.2)"
        stroke="#00FF9C"
        strokeWidth={2}
      />
      {entries.map(([label, val], i) => {
        const [px, py] = pointAt(i, val);
        return <circle key={label} cx={px} cy={py} r={3.5} fill="#00E5FF" />;
      })}
    </svg>
  );
}
