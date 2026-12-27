interface PaginationProps {
  page: number;
  totalPages: number;
  total: number;
  onPageChange: (page: number) => void;
}

export function Pagination({ page, totalPages, total, onPageChange }: PaginationProps) {
  return (
    <div className="flex-between mt-2 text-xs mono text-muted">
      <span>
        TOTAL: <strong style={{ color: 'var(--cyan)' }}>{total}</strong> | PAGE {page} / {Math.max(1, totalPages)}
      </span>
      <div className="flex-row">
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
        >
          &lt; PREV
        </button>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          disabled={page >= totalPages}
          onClick={() => onPageChange(page + 1)}
        >
          NEXT &gt;
        </button>
      </div>
    </div>
  );
}
