export type ScenarioName = "mgres_offline" | "winter_peak" | "summer_normal";
export type SweepMode = "n1" | "n2_backbone" | "n1_and_n2_backbone" | "n2_all";
export type MitigationName =
  | "baseline"
  | "vulcanesti_chisinau"
  | "bess_60mwh"
  | "balti_suceava"
  | "vc_plus_bess"
  | "all_mitigations";

export interface GridSummary {
  scenario: ScenarioName;
  vulcanesti_chisinau: boolean;
  bess_60mwh: boolean;
  balti_suceava: boolean;
  active_buses: number;
  active_lines: number;
  active_trafos: number;
  total_load_mw: number;
  domestic_gen_mw: number;
  ro_ua_import_mw: number;
  max_line_loading_pct: number;
  max_trafo_loading_pct: number;
}

export interface GridBus {
  bus_id: string;
  label: string;
  vn_kv: number;
  lat: number;
  lon: number;
  country: "MD" | "RO" | "UA";
  region: string;
  is_boundary: boolean;
  in_service: boolean;
  load_mw: number;
  gen_mw: number;
  population_est: number;
  has_bess: boolean;
}

export interface GridLine {
  name: string;
  from_bus: string;
  to_bus: string;
  from_coords: [number, number];
  to_coords: [number, number];
  vn_kv: number;
  length_km: number;
  capacity_mva: number;
  p_from_mw: number;
  loading_percent: number;
  in_service: boolean;
  is_mitigation: boolean;
}

export interface GridTrafo {
  name: string;
  hv_bus: string;
  lv_bus: string;
  sn_mva: number;
  p_hv_mw: number;
  loading_percent: number;
  in_service: boolean;
}

export interface ContingencyPreset {
  id: string;
  label: string;
  elements: string[];
}

export interface GridResponse {
  summary: GridSummary;
  buses: GridBus[];
  lines: GridLine[];
  trafos: GridTrafo[];
  contingencies_presets: ContingencyPreset[];
}

export interface ZoneProperties {
  bus_id: string;
  label: string;
  region: string;
  lat: number;
  lon: number;
  population: number;
  area_km2: number;
  pop_density_per_km2: number;
  shed_fraction: number;
  people_affected: number;
  is_islanded: boolean;
  is_blacked_out: boolean;
  status: "normal" | "stressed" | "islanded_served" | "islanded" | "blackout";
}

export interface ZoneFeature {
  type: "Feature";
  properties: ZoneProperties;
  geometry: GeoJSON.Geometry;
}

export interface ZonesGeoJSON {
  type: "FeatureCollection";
  metadata: {
    source: string;
    zone_count: number;
    total_population: number;
    total_people_affected: number;
  };
  features: ZoneFeature[];
}

export interface OverloadEvent {
  name: string;
  element_type: "line" | "trafo";
  loading_percent: number;
  p_mw: number;
}

export interface CascadeWave {
  wave: number;
  tripped_elements: string[];
  overloaded_elements: OverloadEvent[];
  islands_count: number;
  mw_shed_total: number;
  bess_dispatch_mw: number;
}

export interface SimulationResponse {
  contingency_id: string;
  outage_elements: string[];
  duration_hours: number;
  initial_load_mw: number;
  served_load_mw: number;
  mw_shed_peak: number;
  mwh_unserved: number;
  bess_dispatched_mw: number;
  bess_dispatched_mwh: number;
  cascade_depth: number;
  secondary_trips: string[];
  islands_formed: number;
  islanded_buses: string[];
  blacked_out_buses: string[];
  bus_shed_mw: Record<string, number>;
  bus_shed_fraction: Record<string, number>;
  people_affected: number;
  final_line_loadings: Record<string, number>;
  waves: CascadeWave[];
  zones_geojson: ZonesGeoJSON;
}

export interface CurvePoint {
  rank: number;
  percentile: number;
  mwh_unserved: number;
  mw_shed_peak: number;
  contingency_id: string;
}

export interface ResilienceSummary {
  mitigation_key: string;
  label: string;
  config: Record<string, unknown>;
  total_contingencies: number;
  total_mwh_unserved: number;
  mean_mwh_unserved: number;
  p95_mwh_unserved: number;
  max_mwh_unserved: number;
  worst_contingency_id: string;
  zero_loss_count: number;
  cascade_count: number;
  islanding_count: number;
  total_people_affected_sum: number;
  max_people_affected: number;
  curve_points: CurvePoint[];
}

export interface ImprovedContingency {
  contingency_id: string;
  baseline_mwh: number;
  mitigated_mwh: number;
  mwh_saved: number;
}

export interface MitigationDelta {
  mitigation_key: string;
  label: string;
  total_mwh_saved: number;
  pct_mwh_reduction: number;
  max_mwh_delta: number;
  cascades_prevented: number;
  contingencies_improved: number;
  new_zero_loss_contingencies: number;
  max_people_saved: number;
  est_capex_musd: number;
  mwh_saved_per_musd: number;
  top_improved_contingencies: ImprovedContingency[];
}

export interface TopOutageRow {
  rank: number;
  contingency_id: string;
  outage_elements: string[];
  mwh_unserved: number;
  mw_shed_peak: number;
  cascade_depth: number;
  islands_formed: number;
  people_affected: number;
}

export interface SweepResponse {
  scenario: ScenarioName;
  mode: string;
  duration_hours: number;
  contingency_count: number;
  best_single_mitigation: string | null;
  best_value_mitigation: string | null;
  summaries: Record<string, ResilienceSummary>;
  deltas: MitigationDelta[];
  top_baseline_outages: TopOutageRow[];
}

export interface CsvScoredRow {
  rank: number;
  contingency_id: string;
  outage_elements: string;
  mwh_unserved: number;
  mw_shed_peak: number;
  served_load_mw: number;
  bess_dispatched_mwh: number;
  cascade_depth: number;
  secondary_trips_count: number;
  islands_formed: number;
  people_affected: number;
  blacked_out_buses_count: number;
}

export interface CsvScoreResponse {
  scenario: ScenarioName;
  mitigation: MitigationName;
  duration_hours: number;
  count: number;
  total_mwh_unserved: number;
  max_mwh_unserved: number;
  rows: CsvScoredRow[];
}
