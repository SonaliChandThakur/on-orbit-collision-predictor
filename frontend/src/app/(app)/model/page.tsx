"use client";

import { useEffect, useState } from "react";

import { FeatureImportanceChart } from "@/components/charts";
import { DataRow, EmptyState, ErrorNote, LoadingBlock, Panel } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { formatDateTime, formatNumber } from "@/lib/format";
import type { ModelInfo } from "@/lib/types";

export default function ModelPage() {
  const [info, setInfo] = useState<ModelInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    void (async () => {
      try {
        const data = await api.modelInfo();
        if (!cancelled) setInfo(data);
      } catch (caught) {
        if (!cancelled) {
          setError(caught instanceof ApiError ? caught.detail : "Could not load model info.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, []);

  const metadata = info?.metadata ?? {};
  const regression = metadata.regression;
  const classification = metadata.classification;

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-xl font-semibold tracking-tight">Risk-evolution model</h1>
        <p className="mt-1 max-w-3xl text-sm leading-relaxed text-muted">
          The model does not compute collision probability — Foster&apos;s integral already does
          that exactly under the short-encounter assumptions. It predicts how the probability will{" "}
          <em>evolve</em>: given a CDM issued days before closest approach, what the risk will look
          like once tracking has tightened the covariance and the miss vector has settled.
        </p>
      </header>

      <ErrorNote message={error} />

      {loading ? (
        <Panel>
          <LoadingBlock label="Loading model report" />
        </Panel>
      ) : !info?.available ? (
        <Panel>
          <EmptyState
            title="No trained model is loaded"
            description="Predictions currently fall back to the analytic probability alone. Train a model to enable the risk-evolution forecast."
          />
          <div className="border-t border-hull px-5 py-4">
            <p className="text-xs uppercase tracking-wider text-muted">Run this</p>
            <pre className="mono mt-2 overflow-x-auto rounded-lg bg-void/70 p-4 text-xs text-accent">
              npm run train
            </pre>
            <p className="mt-2 text-xs text-muted">
              Simulates 8,000 conjunction events and fits both model heads. Takes about 90
              seconds; the API picks the artifacts up on its next start.
            </p>
          </div>
        </Panel>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricTile
              label="Mean absolute error"
              value={regression ? formatNumber(regression.mae, 3) : "—"}
              hint="log₁₀ units of Pc"
            />
            <MetricTile
              label="Beats baseline by"
              value={
                regression
                  ? `${regression.mae_improvement_over_baseline > 0 ? "−" : "+"}${formatNumber(
                      Math.abs(regression.mae_improvement_over_baseline),
                      3,
                    )}`
                  : "—"
              }
              hint="MAE vs carrying Pc forward unchanged"
              accent={
                regression && regression.mae_improvement_over_baseline > 0 ? "#38bdf8" : "#fb923c"
              }
            />
            <MetricTile
              label="ROC AUC"
              value={classification ? formatNumber(classification.roc_auc, 3) : "—"}
              hint="crossing the 1e-4 alert threshold"
            />
            <MetricTile
              label="Training rows"
              value={metadata.n_rows ? metadata.n_rows.toLocaleString() : "—"}
              hint={`${(metadata.n_events ?? 0).toLocaleString()} simulated events`}
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Panel title="Regression — log₁₀(Pc) in the final CDM">
              <div className="px-5 py-2">
                <dl>
                  <DataRow label="MAE" value={regression ? formatNumber(regression.mae, 4) : "—"} />
                  <DataRow label="RMSE" value={regression ? formatNumber(regression.rmse, 4) : "—"} />
                  <DataRow label="R²" value={regression ? formatNumber(regression.r2, 4) : "—"} />
                  <DataRow
                    label="Baseline MAE"
                    value={regression ? formatNumber(regression.baseline_mae, 4) : "—"}
                  />
                  <DataRow
                    label="Baseline R²"
                    value={regression ? formatNumber(regression.baseline_r2, 4) : "—"}
                  />
                </dl>
              </div>
              <p className="border-t border-hull px-5 py-3 text-xs leading-relaxed text-muted">
                The baseline is <strong>persistence</strong>: assume the final probability equals
                the one in the CDM you already hold. Any model that cannot beat that is not worth
                deploying, so it is reported alongside every metric rather than left out.
              </p>
            </Panel>

            <Panel title="Classification — crosses the alert threshold">
              {classification ? (
                <>
                  <div className="px-5 py-2">
                    <dl>
                      <DataRow
                        label="Positive rate"
                        value={`${(classification.positive_rate * 100).toFixed(1)}%`}
                      />
                      <DataRow label="ROC AUC" value={formatNumber(classification.roc_auc, 4)} />
                      <DataRow
                        label="Average precision"
                        value={formatNumber(classification.average_precision, 4)}
                      />
                      <DataRow
                        label="Brier score"
                        value={formatNumber(classification.brier_score, 4)}
                      />
                    </dl>
                  </div>
                  <p className="border-t border-hull px-5 py-3 text-xs leading-relaxed text-muted">
                    Trained with isotonic calibration: the downstream decision is a threshold on
                    the score, so how well the probabilities are calibrated matters more than raw
                    ranking. The Brier score is what tracks that.
                  </p>
                </>
              ) : (
                <EmptyState title="No classification head in this artifact" />
              )}
            </Panel>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Panel title="Feature importance (permutation)">
              <FeatureImportanceChart features={metadata.feature_importance ?? []} />
              <p className="border-t border-hull px-5 py-3 text-xs leading-relaxed text-muted">
                Mahalanobis distance — the miss expressed in units of combined uncertainty —
                dominates, which is the physically correct answer: it is the dimensionless quantity
                that actually sets the probability.
              </p>
            </Panel>

            <Panel title="Artifact">
              <div className="px-5 py-2">
                <dl>
                  <DataRow label="Version" value={info.version} />
                  <DataRow label="Trained at" value={formatDateTime(metadata.trained_at)} />
                  <DataRow
                    label="Alert threshold"
                    value={metadata.alert_threshold_pc?.toExponential(0) ?? "—"}
                  />
                  <DataRow
                    label="Train / test rows"
                    value={`${(metadata.n_train_rows ?? 0).toLocaleString()} / ${(
                      metadata.n_test_rows ?? 0
                    ).toLocaleString()}`}
                  />
                  <DataRow
                    label="Training time"
                    value={
                      metadata.training_seconds ? `${formatNumber(metadata.training_seconds, 1)} s` : "—"
                    }
                  />
                </dl>
              </div>
              <div className="border-t border-hull px-5 py-4">
                <p className="text-xs uppercase tracking-wider text-muted">Held out by event</p>
                <p className="mt-2 text-xs leading-relaxed text-muted">
                  The split is made across whole conjunction events, never individual CDMs.
                  Splitting by row would leak: several CDMs from the same conjunction share a
                  label, so the model would be scored on events it had already partly seen.
                </p>
              </div>
            </Panel>
          </div>
        </>
      )}
    </div>
  );
}

function MetricTile({
  label,
  value,
  hint,
  accent,
}: {
  label: string;
  value: string;
  hint?: string;
  accent?: string;
}) {
  return (
    <div className="panel px-5 py-4">
      <p className="text-xs font-medium uppercase tracking-wider text-muted">{label}</p>
      <p className="mono mt-2 text-2xl font-semibold" style={accent ? { color: accent } : undefined}>
        {value}
      </p>
      {hint && <p className="mt-1 text-xs text-muted">{hint}</p>}
    </div>
  );
}
