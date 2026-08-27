import type { RecommendedAction, RiskLevel } from "./types";

/**
 * Smallest probability the engine reports. The ML head is clamped to the range
 * it was trained on (1e-12), so anything at that value is a floor, not an
 * estimate — rendering it as "1.00e-12" would claim a precision that is not
 * there. Below the floor we say so instead.
 */
export const PROBABILITY_FLOOR = 1e-12;

/** Scientific notation, the way conjunction reports write probabilities. */
export function formatProbability(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (value === 0) return "0";
  if (value <= PROBABILITY_FLOOR) return "< 10⁻¹²";
  if (value >= 0.01) return value.toFixed(4);
  const exponent = Math.floor(Math.log10(value));
  const mantissa = value / 10 ** exponent;
  return `${mantissa.toFixed(2)}×10${superscript(exponent)}`;
}

/** Plain "1.2e-5" form, for tables where alignment matters more than typography. */
export function formatProbabilityPlain(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (value === 0) return "0";
  if (value <= PROBABILITY_FLOOR) return "< 1e-12";
  return value.toExponential(2);
}

const SUPERSCRIPTS: Record<string, string> = {
  "0": "⁰",
  "1": "¹",
  "2": "²",
  "3": "³",
  "4": "⁴",
  "5": "⁵",
  "6": "⁶",
  "7": "⁷",
  "8": "⁸",
  "9": "⁹",
  "-": "⁻",
};

function superscript(value: number): string {
  return String(value)
    .split("")
    .map((character) => SUPERSCRIPTS[character] ?? character)
    .join("");
}

export function formatDistance(km: number | null | undefined): string {
  if (km === null || km === undefined || Number.isNaN(km)) return "—";
  if (Math.abs(km) < 1) return `${(km * 1000).toFixed(0)} m`;
  if (Math.abs(km) < 100) return `${km.toFixed(3)} km`;
  return `${km.toFixed(1)} km`;
}

export function formatSpeed(kmPerSecond: number | null | undefined): string {
  if (kmPerSecond === null || kmPerSecond === undefined) return "—";
  return `${kmPerSecond.toFixed(3)} km/s`;
}

export function formatNumber(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
    timeZoneName: "short",
  });
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleDateString(undefined, { month: "short", day: "2-digit", year: "numeric" });
}

/** "in 3.2 d" / "4 h ago" - lead time is the number operators scan for first. */
export function formatLeadTime(target: string | null | undefined): string {
  if (!target) return "—";
  const milliseconds = new Date(target).getTime() - Date.now();
  if (Number.isNaN(milliseconds)) return "—";

  const past = milliseconds < 0;
  const hours = Math.abs(milliseconds) / 3_600_000;

  let text: string;
  if (hours < 1) text = `${Math.round(hours * 60)} min`;
  else if (hours < 48) text = `${hours.toFixed(1)} h`;
  else text = `${(hours / 24).toFixed(1)} d`;

  return past ? `${text} ago` : `in ${text}`;
}

export function formatDays(days: number | null | undefined): string {
  if (days === null || days === undefined) return "—";
  if (days < 1) return `${(days * 24).toFixed(1)} h`;
  return `${days.toFixed(2)} d`;
}

export const RISK_COLOURS: Record<RiskLevel, string> = {
  CRITICAL: "#f43f5e",
  HIGH: "#fb923c",
  MEDIUM: "#facc15",
  LOW: "#38bdf8",
  NONE: "#64748b",
  UNKNOWN: "#475569",
};

export const RISK_ORDER: RiskLevel[] = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "NONE"];

export function riskColour(level: RiskLevel | null | undefined): string {
  return RISK_COLOURS[level ?? "UNKNOWN"] ?? RISK_COLOURS.UNKNOWN;
}

export const ACTION_LABELS: Record<RecommendedAction, string> = {
  EXECUTE_MANEUVER: "Execute avoidance maneuver",
  PLAN_MANEUVER: "Plan avoidance maneuver",
  COORDINATE_WITH_OPERATOR: "Coordinate with operator",
  REQUEST_TRACKING: "Request additional tracking",
  MONITOR: "Monitor",
  NO_ACTION: "No action required",
};

export function actionLabel(action: RecommendedAction | null | undefined): string {
  if (!action) return "—";
  return ACTION_LABELS[action] ?? action;
}

export function objectTypeLabel(type: string | null | undefined): string {
  if (!type) return "Unknown";
  return type
    .toLowerCase()
    .split(" ")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}
