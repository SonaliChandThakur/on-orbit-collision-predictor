export type Role = "ADMIN" | "ANALYST" | "OPERATOR" | "VIEWER";

export type RiskLevel = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | "NONE" | "UNKNOWN";

export type RecommendedAction =
  | "EXECUTE_MANEUVER"
  | "PLAN_MANEUVER"
  | "COORDINATE_WITH_OPERATOR"
  | "REQUEST_TRACKING"
  | "MONITOR"
  | "NO_ACTION";

export interface Profile {
  display_name: string;
  title: string;
  bio: string;
  phone: string;
  avatar_url: string;
  timezone: string;
  alert_threshold: number;
  email_alerts: boolean;
  updated_at: string;
}

export interface User {
  id: number;
  email: string;
  username: string;
  first_name: string;
  last_name: string;
  role: Role;
  organization: string;
  is_active: boolean;
  is_admin: boolean;
  date_joined: string;
  last_login: string | null;
  profile?: Profile;
}

export interface AdminUser extends User {
  prediction_count: number;
  report_count: number;
}

export interface CdmSummary {
  id: number;
  message_id: string;
  creation_date: string;
  originator: string;
  tca: string;
  miss_distance: number;
  miss_distance_km: number;
  relative_speed: number | null;
  collision_probability: number | null;
  sat1_object_designator: string;
  sat1_object_name: string;
  sat1_object_type: string;
  sat2_object_designator: string;
  sat2_object_name: string;
  sat2_object_type: string;
  latest_risk_level: RiskLevel | null;
  latest_probability: number | null;
  created_at: string;
}

export interface Cdm extends CdmSummary {
  ccsds_cdm_vers: string;
  message_for: string;
  collision_probability_method: string;
  sat1_maneuverable: string;
  sat1_operator_organization: string;
  sat1_international_designator: string;
  sat1_covariance_method: string;
  sat1_reference_frame: string;
  sat1_x: number;
  sat1_y: number;
  sat1_z: number;
  sat1_x_dot: number;
  sat1_y_dot: number;
  sat1_z_dot: number;
  sat1_cr_r: number | null;
  sat1_ct_t: number | null;
  sat1_cn_n: number | null;
  sat2_maneuverable: string;
  sat2_operator_organization: string;
  sat2_international_designator: string;
  sat2_covariance_method: string;
  sat2_reference_frame: string;
  sat2_x: number;
  sat2_y: number;
  sat2_z: number;
  sat2_x_dot: number;
  sat2_y_dot: number;
  sat2_z_dot: number;
  sat2_cr_r: number | null;
  sat2_ct_t: number | null;
  sat2_cn_n: number | null;
  lead_time_days: number;
  extra_fields: Record<string, unknown>;
  source: string;
  latest_prediction: {
    id: number;
    probability: number;
    risk_level: RiskLevel;
    recommended_action: RecommendedAction;
    created_at: string;
  } | null;
}

export interface EncounterPlane {
  miss_distance_m: number;
  relative_speed_m_s: number;
  projected_miss_m: [number, number];
  projected_covariance_m2: [[number, number], [number, number]];
  sigma_major_m: number;
  sigma_minor_m: number;
  correlation: number;
  mahalanobis_distance: number;
}

export interface KeplerianElements {
  semi_major_axis_km: number;
  eccentricity: number;
  inclination_deg: number;
  raan_deg: number;
  arg_perigee_deg: number;
  true_anomaly_deg: number;
  period_minutes: number;
  perigee_altitude_km: number;
  apogee_altitude_km: number;
}

export interface Prediction {
  id: number;
  cdm: number;
  cdm_message_id: string;
  primary_name: string;
  secondary_name: string;
  tca: string;
  probability: number;
  analytic_probability: number;
  monte_carlo_probability: number | null;
  monte_carlo_standard_error: number | null;
  maximum_probability: number | null;
  ml_probability: number | null;
  ml_high_risk_probability: number | null;
  risk_level: RiskLevel;
  recommended_action: RecommendedAction;
  rationale: string[];
  miss_distance_km: number;
  relative_speed_km_s: number;
  mahalanobis_distance: number;
  hard_body_radius_m: number;
  time_to_tca_days: number;
  orbital_regime: string;
  relative_inclination_deg: number | null;
  encounter_plane: EncounterPlane;
  primary_elements: KeplerianElements;
  secondary_elements: KeplerianElements;
  features: Record<string, number>;
  method: "ENSEMBLE" | "ANALYTIC";
  model_version: string;
  compute_ms: number;
  created_by_email: string | null;
  is_actionable: boolean;
  created_at: string;
}

/** Ad-hoc assessments are not persisted, so they have no id or CDM. */
export interface AdhocResult
  extends Omit<
    Prediction,
    | "id"
    | "cdm"
    | "cdm_message_id"
    | "primary_name"
    | "secondary_name"
    | "tca"
    | "created_by_email"
    | "is_actionable"
    | "created_at"
  > {
  model_available: boolean;
  tracks: OrbitTracks;
}

export interface OrbitTracks {
  primary: [number, number, number][];
  secondary: [number, number, number][];
  primary_position_km: [number, number, number];
  secondary_position_km: [number, number, number];
  primary_name?: string;
  secondary_name?: string;
  tca?: string;
  miss_distance_km?: number;
}

export interface Report {
  id: number;
  title: string;
  summary: string;
  notes: string;
  status: "DRAFT" | "FINAL" | "ARCHIVED";
  is_shared: boolean;
  owner: number;
  owner_email: string;
  predictions: Prediction[];
  prediction_count: number;
  highest_risk: RiskLevel;
  created_at: string;
  updated_at: string;
}

export type ReportSummary = Omit<Report, "predictions" | "owner" | "notes">;

export interface Dashboard {
  generated_at: string;
  window_days: number;
  totals: {
    cdms: number;
    predictions: number;
    reports: number;
    upcoming_conjunctions: number;
  };
  risk_breakdown: Partial<Record<RiskLevel, number>>;
  timeline: { date: string; conjunctions: number }[];
  upcoming: CdmSummary[];
  recent_predictions: Prediction[];
}

export interface ModelMetadata {
  model_version?: string;
  trained_at?: string;
  n_events?: number;
  n_rows?: number;
  n_train_rows?: number;
  n_test_rows?: number;
  alert_threshold_pc?: number;
  regression?: {
    target: string;
    mae: number;
    rmse: number;
    r2: number;
    baseline_mae: number;
    baseline_rmse: number;
    baseline_r2: number;
    mae_improvement_over_baseline: number;
  };
  classification?: {
    target: string;
    positive_rate: number;
    roc_auc: number;
    average_precision: number;
    brier_score: number;
  } | null;
  feature_importance?: { feature: string; importance: number }[] | null;
  training_seconds?: number;
}

export interface ModelInfo {
  available: boolean;
  version: string;
  metadata: ModelMetadata;
}

export interface AdminMetrics {
  generated_at: string;
  users: { total: number; active: number; admins: number; new_this_week: number };
  cdms: { total: number; upcoming: number; ingested_24h: number };
  predictions: {
    total: number;
    last_24h: number;
    by_risk_level: Partial<Record<RiskLevel, number>>;
    actionable: number;
  };
  api: {
    sample_size: number;
    avg_duration_ms: number;
    p95_duration_ms: number;
    error_rate: number;
  };
  model: ModelInfo;
}

export interface ActivityEntry {
  id: number;
  actor: number | null;
  actor_email: string;
  action: string;
  description: string;
  metadata: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
