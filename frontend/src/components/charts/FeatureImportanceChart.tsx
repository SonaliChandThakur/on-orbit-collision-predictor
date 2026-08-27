"use client";

export function FeatureImportanceChart({
  features,
}: {
  features: { feature: string; importance: number }[];
}) {
  if (!features.length) {
    return <p className="px-5 py-6 text-sm text-muted">No importance data in the training report.</p>;
  }

  const maxImportance = Math.max(...features.map((entry) => entry.importance), 1e-9);

  return (
    <ul className="space-y-2.5 px-5 py-4">
      {features.map((entry) => (
        <li key={entry.feature}>
          <div className="flex items-baseline justify-between gap-3">
            <span className="mono text-xs text-ink/90">{entry.feature}</span>
            <span className="mono text-xs text-muted">{entry.importance.toFixed(3)}</span>
          </div>
          <div className="mt-1 h-1.5 rounded-full bg-hull">
            <div
              className="h-1.5 rounded-full bg-accent"
              style={{ width: `${Math.max((entry.importance / maxImportance) * 100, 1)}%` }}
            />
          </div>
        </li>
      ))}
    </ul>
  );
}
