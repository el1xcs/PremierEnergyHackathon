import { useCallback, useEffect, useRef, useState } from "react";
import { Activity, BarChart3, FileSpreadsheet, Map as MapIcon } from "lucide-react";
import { fetchGrid, fetchHealth, fetchZones, runSimulation, runSweep } from "./api";
import { CascadeReplayPanel } from "./components/CascadeReplayPanel";
import { ControlSidebar } from "./components/ControlSidebar";
import { CsvScorerPanel } from "./components/CsvScorerPanel";
import { GridMap } from "./components/GridMap";
import { ResiliencePanel } from "./components/ResiliencePanel";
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

type TabKey = "map" | "resilience" | "csv";

const SWEEP_STORAGE_KEY = "moldova_grid_sweep_v1";
const CSV_STORAGE_KEY = "moldova_grid_csv_v1";

const DEFAULT_SWEEP_ESTIMATE_SEC: Record<SweepMode, number> = {
  n1: 20,
  n2_backbone: 32,
  n1_and_n2_backbone: 52,
  n2_all: 290,
};

function loadSessionJson<T>(key: string): T | null {
  try {
    const raw = window.sessionStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

function saveSessionJson(key: string, value: unknown): void {
  try {
    if (value === null) {
      window.sessionStorage.removeItem(key);
    } else {
      window.sessionStorage.setItem(key, JSON.stringify(value));
    }
  } catch {
    // ignore storage quota errors
  }
}

export function App() {
  const [tab, setTab] = useState<TabKey>("map");
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);

  const [scenario, setScenario] = useState<ScenarioName>("mgres_offline");
  const [vulcanestiChisinau, setVulcanestiChisinau] = useState(false);
  const [bess60Mwh, setBess60Mwh] = useState(false);
  const [baltiSuceava, setBaltiSuceava] = useState(false);

  const [showWorldPop, setShowWorldPop] = useState(true);
  const [showLabels, setShowLabels] = useState(true);
  const [darkMap, setDarkMap] = useState(true);
  const [durationHours, setDurationHours] = useState(4);

  const [grid, setGrid] = useState<GridResponse | null>(null);
  const [baseZones, setBaseZones] = useState<ZonesGeoJSON | null>(null);
  const [selectedOutages, setSelectedOutages] = useState<string[]>([
    "L_VULCANESTI_MGRES_330",
    "L_VULCANESTI_ARTSYZ_330",
  ]);
  const [simulation, setSimulation] = useState<SimulationResponse | null>(null);
  const [baselineSimulation, setBaselineSimulation] = useState<SimulationResponse | null>(null);
  const [activeWaveIdx, setActiveWaveIdx] = useState(0);
  const [isSimulating, setIsSimulating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Persistent Resilience & Investments state (preserved across tab switches & reloads)
  const [sweepMode, setSweepMode] = useState<SweepMode>("n1_and_n2_backbone");
  const [sweepData, setSweepData] = useState<SweepResponse | null>(() =>
    loadSessionJson<SweepResponse>(SWEEP_STORAGE_KEY)
  );
  const [sweepLoading, setSweepLoading] = useState(false);
  const [sweepError, setSweepError] = useState<string | null>(null);
  const [sweepStartedAt, setSweepStartedAt] = useState<number | null>(null);
  const [sweepElapsedSec, setSweepElapsedSec] = useState<number>(0);
  const [sweepExpectedSec, setSweepExpectedSec] = useState<number>(
    DEFAULT_SWEEP_ESTIMATE_SEC.n1_and_n2_backbone
  );
  const [lastSweepDurationSec, setLastSweepDurationSec] = useState<number | null>(null);
  const sweepEstimatesRef = useRef<Record<SweepMode, number>>({ ...DEFAULT_SWEEP_ESTIMATE_SEC });

  // Persistent Judge CSV Scorer state (preserved across tab switches & reloads)
  const [csvScenario, setCsvScenario] = useState<ScenarioName>("mgres_offline");
  const [csvMitigation, setCsvMitigation] = useState<MitigationName>("baseline");
  const [csvDuration, setCsvDuration] = useState<number>(4);
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvFileName, setCsvFileName] = useState<string | null>(null);
  const [csvResult, setCsvResult] = useState<CsvScoreResponse | null>(() =>
    loadSessionJson<CsvScoreResponse>(CSV_STORAGE_KEY)
  );

  const simRequestIdRef = useRef(0);

  useEffect(() => {
    saveSessionJson(SWEEP_STORAGE_KEY, sweepData);
  }, [sweepData]);

  useEffect(() => {
    saveSessionJson(CSV_STORAGE_KEY, csvResult);
  }, [csvResult]);

  useEffect(() => {
    fetchHealth()
      .then(() => setApiOnline(true))
      .catch(() => setApiOnline(false));
    fetchZones()
      .then((z) => setBaseZones(z))
      .catch(() => {
        // handled via API status badge
      });
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetchGrid({
      scenario,
      vulcanesti_chisinau: vulcanestiChisinau,
      bess_60mwh: bess60Mwh,
      balti_suceava: baltiSuceava,
    })
      .then((res) => {
        if (!cancelled) {
          setGrid(res);
          setApiOnline(true);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Unable to load grid from FastAPI");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [scenario, vulcanestiChisinau, bess60Mwh, baltiSuceava]);

  const executeSimulation = useCallback(
    async (outages: string[]) => {
      const reqId = ++simRequestIdRef.current;
      setIsSimulating(true);
      setError(null);

      const hasMitigation = vulcanestiChisinau || bess60Mwh || baltiSuceava;

      try {
        const activePromise = runSimulation({
          scenario,
          vulcanesti_chisinau: vulcanestiChisinau,
          bess_60mwh: bess60Mwh,
          balti_suceava: baltiSuceava,
          outage_elements: outages,
          duration_hours: durationHours,
        });

        const basePromise =
          hasMitigation && outages.length > 0
            ? runSimulation({
                scenario,
                vulcanesti_chisinau: false,
                bess_60mwh: false,
                balti_suceava: false,
                outage_elements: outages,
                duration_hours: durationHours,
              })
            : Promise.resolve(null);

        const [res, baseRes] = await Promise.all([activePromise, basePromise]);
        if (reqId !== simRequestIdRef.current) return;

        setSimulation(res);
        setBaselineSimulation(baseRes);
        setActiveWaveIdx(Math.max(0, res.waves.length - 1));
      } catch (err) {
        if (reqId !== simRequestIdRef.current) return;
        setError(err instanceof Error ? err.message : "Simulation error");
      } finally {
        if (reqId === simRequestIdRef.current) {
          setIsSimulating(false);
        }
      }
    },
    [scenario, vulcanestiChisinau, bess60Mwh, baltiSuceava, durationHours]
  );

  useEffect(() => {
    if (selectedOutages.length > 0) {
      void executeSimulation(selectedOutages);
    } else {
      simRequestIdRef.current += 1;
      setSimulation(null);
      setBaselineSimulation(null);
    }
  }, [executeSimulation, selectedOutages]);

  useEffect(() => {
    if (!sweepLoading || sweepStartedAt === null) return;
    const interval = window.setInterval(() => {
      setSweepElapsedSec((Date.now() - sweepStartedAt) / 1000);
    }, 250);
    return () => window.clearInterval(interval);
  }, [sweepLoading, sweepStartedAt]);

  const handleRunSweep = useCallback(async () => {
    const startMs = Date.now();
    setSweepStartedAt(startMs);
    setSweepElapsedSec(0);
    setSweepExpectedSec(sweepEstimatesRef.current[sweepMode] ?? 52);
    setSweepLoading(true);
    setSweepError(null);
    try {
      const res = await runSweep({
        scenario,
        mode: sweepMode,
        duration_hours: durationHours,
        workers: 4,
      });
      const elapsed = (Date.now() - startMs) / 1000;
      setLastSweepDurationSec(elapsed);
      if (elapsed > 2.5) {
        sweepEstimatesRef.current[sweepMode] = Math.round(elapsed);
      }
      setSweepData(res);
    } catch (err) {
      setSweepError(err instanceof Error ? err.message : "Failed to run sweep");
    } finally {
      setSweepLoading(false);
      setSweepStartedAt(null);
    }
  }, [scenario, sweepMode, durationHours]);

  const handleToggleOutage = useCallback((name: string) => {
    setSelectedOutages((prev) =>
      prev.includes(name) ? prev.filter((item) => item !== name) : [...prev, name]
    );
  }, []);

  const handleInspectContingency = useCallback((elements: string[]) => {
    setSelectedOutages(elements);
    setTab("map");
  }, []);

  return (
    <div className="scada-grid-bg flex min-h-screen flex-col text-gray-100">
      {/* Top Header */}
      <header className="border-b border-[#37475A] bg-[#232F3E]/95 px-4 py-2.5 shadow-lg backdrop-blur">
        <div className="mx-auto flex max-w-[1640px] flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#FEBD69]/15 text-[#FEBD69] ring-1 ring-[#FEBD69]/40">
              <Activity className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-sm font-bold tracking-tight text-white sm:text-base">
                Keep the Lights On — Moldova Grid N-k Cascade Simulator
              </h1>
              <p className="text-[11px] text-slate-300">
                36-Bus 400/330/110 kV DC-Flow Cascade &bull; 60 MWh BESS &bull; WorldPop Impact Overlay
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {grid && (
              <div className="hidden items-center gap-3 rounded-lg border border-[#37475A] bg-[#131A22] px-3 py-1.5 text-[11px] xl:flex">
                <span className="text-slate-400">
                  Load: <strong className="font-mono text-white">{grid.summary.total_load_mw} MW</strong>
                </span>
                <span className="text-[#37475A]">|</span>
                <span className="text-slate-400">
                  Domestic: <strong className="font-mono text-emerald-400">{grid.summary.domestic_gen_mw} MW</strong>
                </span>
                <span className="text-[#37475A]">|</span>
                <span className="text-slate-400">
                  Imports: <strong className="font-mono text-[#FEBD69]">{grid.summary.ro_ua_import_mw} MW</strong>
                </span>
              </div>
            )}

            {/* Navigation Tabs */}
            <nav className="flex rounded-lg border border-[#37475A] bg-[#131A22] p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setTab("map")}
                className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 font-semibold transition ${
                  tab === "map"
                    ? "bg-[#FEBD69] text-[#131A22] shadow-sm"
                    : "text-slate-300 hover:bg-[#37475A]/50 hover:text-white"
                }`}
              >
                <MapIcon className="h-3.5 w-3.5" /> Live Cascade Map
              </button>
              <button
                type="button"
                onClick={() => setTab("resilience")}
                className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 font-semibold transition ${
                  tab === "resilience"
                    ? "bg-[#FEBD69] text-[#131A22] shadow-sm"
                    : "text-slate-300 hover:bg-[#37475A]/50 hover:text-white"
                }`}
              >
                <BarChart3 className="h-3.5 w-3.5" /> Resilience &amp; Investments
                {sweepData && tab !== "resilience" && (
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" title="Saved results ready" />
                )}
              </button>
              <button
                type="button"
                onClick={() => setTab("csv")}
                className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 font-semibold transition ${
                  tab === "csv"
                    ? "bg-[#FEBD69] text-[#131A22] shadow-sm"
                    : "text-slate-300 hover:bg-[#37475A]/50 hover:text-white"
                }`}
              >
                <FileSpreadsheet className="h-3.5 w-3.5" /> Judge CSV Scorer
                {csvResult && tab !== "csv" && (
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" title="Saved results ready" />
                )}
              </button>
            </nav>

            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold ${
                apiOnline
                  ? "bg-[#131A22] text-emerald-300 ring-1 ring-emerald-500/40"
                  : "bg-[#131A22] text-rose-300 ring-1 ring-rose-500/40"
              }`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${apiOnline ? "bg-emerald-400" : "bg-rose-400"}`} />
              {apiOnline ? "API Online" : "API Offline"}
            </span>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto flex w-full max-w-[1640px] flex-1 flex-col gap-3 p-3.5">
        {error && (
          <div className="rounded-lg border border-rose-500/50 bg-rose-950/40 px-4 py-2 text-xs text-rose-200">
            {error}
          </div>
        )}

        {tab === "map" && (
          <div className="grid flex-1 gap-3.5 lg:grid-cols-[340px_1fr]">
            <div className="lg:h-[calc(100vh-110px)]">
              <ControlSidebar
                scenario={scenario}
                onScenarioChange={setScenario}
                vulcanestiChisinau={vulcanestiChisinau}
                onToggleVulcanesti={setVulcanestiChisinau}
                bess60Mwh={bess60Mwh}
                onToggleBess={setBess60Mwh}
                baltiSuceava={baltiSuceava}
                onToggleBalti={setBaltiSuceava}
                durationHours={durationHours}
                onDurationChange={setDurationHours}
                selectedOutages={selectedOutages}
                onRemoveOutage={(name) => setSelectedOutages((p) => p.filter((x) => x !== name))}
                onAddOutage={(name) =>
                  setSelectedOutages((p) => (p.includes(name) ? p : [...p, name]))
                }
                onSelectPreset={(elements) => setSelectedOutages(elements)}
                onSimulate={() => void executeSimulation(selectedOutages)}
                onReset={() => {
                  setSelectedOutages([]);
                  setSimulation(null);
                  setBaselineSimulation(null);
                }}
                onOpenResilience={() => setTab("resilience")}
                presets={grid?.contingencies_presets ?? []}
                lines={grid?.lines ?? []}
                trafos={grid?.trafos ?? []}
                isSimulating={isSimulating}
              />
            </div>

            <div className="flex flex-col gap-3">
              <div className="h-[520px] lg:h-[calc(100vh-370px)] lg:min-h-[430px]">
                <GridMap
                  buses={grid?.buses ?? []}
                  lines={grid?.lines ?? []}
                  zones={simulation?.zones_geojson ?? baseZones}
                  showWorldPop={showWorldPop}
                  showLabels={showLabels}
                  darkMap={darkMap}
                  selectedOutages={selectedOutages}
                  simulation={simulation}
                  baselineSimulation={baselineSimulation}
                  activeWaveIdx={activeWaveIdx}
                  onToggleOutage={handleToggleOutage}
                  onToggleWorldPop={setShowWorldPop}
                  onToggleLabels={setShowLabels}
                  onToggleDarkMap={setDarkMap}
                />
              </div>

              <CascadeReplayPanel
                simulation={simulation}
                baselineSimulation={baselineSimulation}
                activeWaveIdx={activeWaveIdx}
                onWaveChange={setActiveWaveIdx}
              />
            </div>
          </div>
        )}

        {tab === "resilience" && (
          <ResiliencePanel
            scenario={scenario}
            durationHours={durationHours}
            mode={sweepMode}
            onModeChange={setSweepMode}
            data={sweepData}
            loading={sweepLoading}
            error={sweepError}
            elapsedSec={sweepElapsedSec}
            expectedSec={sweepExpectedSec}
            lastDurationSec={lastSweepDurationSec}
            onRunSweep={() => void handleRunSweep()}
            onClearData={() => {
              setSweepData(null);
              setLastSweepDurationSec(null);
            }}
            onInspectContingency={handleInspectContingency}
          />
        )}

        {tab === "csv" && (
          <CsvScorerPanel
            scenario={csvScenario}
            onScenarioChange={setCsvScenario}
            mitigation={csvMitigation}
            onMitigationChange={setCsvMitigation}
            duration={csvDuration}
            onDurationChange={setCsvDuration}
            file={csvFile}
            fileName={csvFileName}
            onFileSelect={(nextFile) => {
              setCsvFile(nextFile);
              setCsvFileName(nextFile ? nextFile.name : null);
            }}
            result={csvResult}
            onResultChange={setCsvResult}
            onInspectContingency={handleInspectContingency}
          />
        )}
      </main>
    </div>
  );
}

export default App;
