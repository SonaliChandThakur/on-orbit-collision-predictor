"use client";

/**
 * Editable state vector and covariance for one object in a what-if
 * assessment. Sigma values are entered in metres and squared into an RTN
 * covariance by the caller.
 */

import { Panel } from "@/components/ui";

export interface ObjectForm {
  object_name: string;
  object_type: string;
  maneuverable: boolean;
  position: [string, string, string];
  velocity: [string, string, string];
  sigma_r: string;
  sigma_t: string;
  sigma_n: string;
  radius_m: string;
}

export function StateVectorEditor({
  title,
  form,
  onChange,
  accent,
}: {
  title: string;
  form: ObjectForm;
  onChange: (next: ObjectForm) => void;
  accent: string;
}) {
  const set = <K extends keyof ObjectForm>(key: K, value: ObjectForm[K]) =>
    onChange({ ...form, [key]: value });

  const setVector = (key: "position" | "velocity", index: number, value: string) => {
    const next = [...form[key]] as [string, string, string];
    next[index] = value;
    set(key, next);
  };

  return (
    <Panel
      title={
        <span className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full" style={{ backgroundColor: accent }} />
          {title}
        </span>
      }
    >
      <div className="space-y-4 px-5 py-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="label">Name</span>
            <input
              className="input"
              value={form.object_name}
              onChange={(event) => set("object_name", event.target.value)}
            />
          </label>
          <label className="block">
            <span className="label">Object type</span>
            <select
              className="input"
              value={form.object_type}
              onChange={(event) => set("object_type", event.target.value)}
            >
              {["PAYLOAD", "ROCKET BODY", "DEBRIS", "UNKNOWN"].map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div>
          <span className="label">Position — x, y, z (km, inertial)</span>
          <div className="grid grid-cols-3 gap-2">
            {form.position.map((value, index) => (
              <input
                key={index}
                className="input mono"
                value={value}
                onChange={(event) => setVector("position", index, event.target.value)}
              />
            ))}
          </div>
        </div>

        <div>
          <span className="label">Velocity — ẋ, ẏ, ż (km/s)</span>
          <div className="grid grid-cols-3 gap-2">
            {form.velocity.map((value, index) => (
              <input
                key={index}
                className="input mono"
                value={value}
                onChange={(event) => setVector("velocity", index, event.target.value)}
              />
            ))}
          </div>
        </div>

        <div>
          <span className="label">1σ uncertainty — radial, in-track, cross-track (m)</span>
          <div className="grid grid-cols-3 gap-2">
            <input
              className="input mono"
              value={form.sigma_r}
              onChange={(event) => set("sigma_r", event.target.value)}
            />
            <input
              className="input mono"
              value={form.sigma_t}
              onChange={(event) => set("sigma_t", event.target.value)}
            />
            <input
              className="input mono"
              value={form.sigma_n}
              onChange={(event) => set("sigma_n", event.target.value)}
            />
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="label">Hard-body radius (m)</span>
            <input
              className="input mono"
              value={form.radius_m}
              onChange={(event) => set("radius_m", event.target.value)}
            />
          </label>
          <label className="flex cursor-pointer items-center gap-2 self-end pb-2 text-sm text-muted">
            <input
              type="checkbox"
              className="accent-accent"
              checked={form.maneuverable}
              onChange={(event) => set("maneuverable", event.target.checked)}
            />
            Maneuverable
          </label>
        </div>
      </div>
    </Panel>
  );
}

