import type {
  CsvScoreResponse,
  GridResponse,
  MitigationName,
  ScenarioName,
  SimulationResponse,
  SweepMode,
  SweepResponse,
  ZonesGeoJSON,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "/api";

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const err = (await res.json()) as { detail?: string };
      if (err.detail) detail = err.detail;
    } catch {
      // keep fallback message
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export async function fetchHealth(): Promise<{ status: string; service: string }> {
  const res = await fetch(`${API_BASE}/health`);
  return handleJson(res);
}

export async function fetchGrid(params: {
  scenario: ScenarioName;
  vulcanesti_chisinau: boolean;
  bess_60mwh: boolean;
  balti_suceava: boolean;
}): Promise<GridResponse> {
  const qs = new URLSearchParams({
    scenario: params.scenario,
    vulcanesti_chisinau: String(params.vulcanesti_chisinau),
    bess_60mwh: String(params.bess_60mwh),
    balti_suceava: String(params.balti_suceava),
  });
  const res = await fetch(`${API_BASE}/grid?${qs.toString()}`);
  return handleJson(res);
}

export async function fetchZones(): Promise<ZonesGeoJSON> {
  const res = await fetch(`${API_BASE}/geo/zones`);
  return handleJson(res);
}

export async function runSimulation(body: {
  scenario: ScenarioName;
  vulcanesti_chisinau: boolean;
  bess_60mwh: boolean;
  balti_suceava: boolean;
  outage_elements: string[];
  duration_hours: number;
}): Promise<SimulationResponse> {
  const res = await fetch(`${API_BASE}/simulate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return handleJson(res);
}

export async function runSweep(body: {
  scenario: ScenarioName;
  mode: SweepMode;
  duration_hours: number;
  workers?: number;
}): Promise<SweepResponse> {
  const res = await fetch(`${API_BASE}/sweep`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      scenario: body.scenario,
      mode: body.mode,
      duration_hours: body.duration_hours,
      workers: body.workers ?? 4,
      use_cache: true,
    }),
  });
  return handleJson(res);
}

export async function scoreCsvUpload(params: {
  file: File;
  scenario: ScenarioName;
  mitigation: MitigationName;
  duration_hours: number;
}): Promise<CsvScoreResponse> {
  const formData = new FormData();
  formData.append("file", params.file);
  const qs = new URLSearchParams({
    scenario: params.scenario,
    mitigation: params.mitigation,
    duration_hours: String(params.duration_hours),
  });
  const res = await fetch(`${API_BASE}/score-csv?${qs.toString()}`, {
    method: "POST",
    body: formData,
  });
  return handleJson(res);
}
