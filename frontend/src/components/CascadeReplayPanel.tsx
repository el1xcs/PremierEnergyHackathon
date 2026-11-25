import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Pause,
  Play,
  ShieldCheck,
  Users,
  ZapOff,
} from "lucide-react";
import type { SimulationResponse } from "../types";

interface CascadeReplayPanelProps {
  simulation: SimulationResponse | null;
  baselineSimulation: SimulationResponse | null;
  activeWaveIdx: number;
  onWaveChange: (idx: number) => void;
}

export function CascadeReplayPanel({
  simulation,
  baselineSimulation,
  activeWaveIdx,
  onWaveChange,
}: CascadeReplayPanelProps) {
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    setPlaying(false);
  }, [simulation?.contingency_id]);

  useEffect(() => {
    if (!playing || !simulation) return;
    if (activeWaveIdx >= simulation.waves.length - 1) {
      setPlaying(false);
      return;
    }
    const timer = window.setTimeout(() => {
      onWaveChange(activeWaveIdx + 1);
    }, 1100);
    return () => window.clearTimeout(timer);
  }, [playing, activeWaveIdx, simulation, onWaveChange]);

  const affectedZones = useMemo(() => {
    if (!simulation) return [];
    return [...simulation.zones_geojson.features]
      .filter((f) => f.properties.people_affected > 0 || f.properties.shed_fraction > 0)
      .sort((a, b) => b.properties.people_affected - a.properties.people_affected)
      .slice(0, 6);
  }, [simulation]);

  if (!simulation) {
    return (
      <div className="rounded-xl border border-[#37475A] bg-[#232F3E] p-4 text-xs text-slate-300">
        Select one or more lines/transformers on the map (or pick a crisis preset on the left) to
        inspect wave-by-wave thermal tripping, islanding, 60 MWh BESS dispatch, and WorldPop population
        impact.
      </div>
    );
  }

  const waves = simulation.waves;
  const currentWave = waves[Math.min(activeWaveIdx, Math.max(0, waves.length - 1))];

  const savedMwh =
    baselineSimulation && baselineSimulation.mwh_unserved > simulation.mwh_unserved
      ? baselineSimulation.mwh_unserved - simulation.mwh_unserved
      : 0;
  const savedPct =
    baselineSimulation && baselineSimulation.mwh_unserved > 0
      ? (savedMwh / baselineSimulation.mwh_unserved) * 100
      : 0;
  const cascadesPrevented = baselineSimulation
    ? Math.max(0, baselineSimulation.cascade_depth - simulation.cascade_depth)
    : 0;
  const peopleProtected = baselineSimulation
    ? Math.max(0, baselineSimulation.people_affected - simulation.people_affected)
    : 0;

  return (
    <div className="space-y-3 rounded-xl border border-[#37475A] bg-[#232F3E] p-3.5 shadow-xl">
      {/* Live Mitigation Impact Banner */}
      {baselineSimulation && savedMwh > 0.1 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#FEBD69]/50 bg-[#37475A]/70 px-3.5 py-2 text-xs">
          <div className="flex items-center gap-2 font-semibold text-white">
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
            Active Investment Benefit vs. Unmitigated Baseline
          </div>
          <div className="flex flex-wrap gap-4 font-mono text-[11px]">
            <span className="text-emerald-300">
              <strong>-{savedMwh.toFixed(1)} MWh</strong> ({savedPct.toFixed(1)}% saved)
            </span>
            {cascadesPrevented > 0 && (
              <span className="text-[#FEBD69]">
                <strong>{cascadesPrevented}</strong> cascade{cascadesPrevented > 1 ? "s" : ""} prevented
              </span>
            )}
            {peopleProtected > 0 && (
              <span className="text-gray-200">
                <strong>{peopleProtected.toLocaleString()}</strong> residents protected
              </span>
            )}
          </div>
        </div>
      )}

      {/* KPI Strip */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
        <div className="rounded-lg border border-[#37475A] bg-[#131A22] px-3 py-2">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">MWh Unserved</div>
          <div
            className={`font-mono text-lg font-bold ${
              simulation.mwh_unserved > 0 ? "text-rose-400" : "text-emerald-400"
            }`}
          >
            {simulation.mwh_unserved.toFixed(1)}
          </div>
          {baselineSimulation && baselineSimulation.mwh_unserved !== simulation.mwh_unserved && (
            <div className="font-mono text-[10px] text-slate-500">
              vs {baselineSimulation.mwh_unserved.toFixed(1)} base
            </div>
          )}
        </div>

        <div className="rounded-lg border border-[#37475A] bg-[#131A22] px-3 py-2">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Peak Load Shed</div>
          <div className="font-mono text-lg font-bold text-[#FEBD69]">
            {simulation.mw_shed_peak.toFixed(1)} <span className="text-xs font-normal">MW</span>
          </div>
          <div className="font-mono text-[10px] text-slate-500">
            {simulation.served_load_mw.toFixed(0)} / {simulation.initial_load_mw.toFixed(0)} MW served
          </div>
        </div>

        <div className="rounded-lg border border-[#37475A] bg-[#131A22] px-3 py-2">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Cascade Depth</div>
          <div className="font-mono text-lg font-bold text-[#FEBD69]">
            {simulation.cascade_depth}{" "}
            <span className="text-xs font-normal text-slate-400">
              ({simulation.secondary_trips.length} trips)
            </span>
          </div>
        </div>

        <div className="rounded-lg border border-[#37475A] bg-[#131A22] px-3 py-2">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Islands Formed</div>
          <div className="font-mono text-lg font-bold text-blue-400">{simulation.islands_formed}</div>
          <div className="font-mono text-[10px] text-slate-500">
            {simulation.islanded_buses.length} MD buses isolated
          </div>
        </div>

        <div className="rounded-lg border border-[#37475A] bg-[#131A22] px-3 py-2">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">BESS Dispatched</div>
          <div className="font-mono text-lg font-bold text-emerald-400">
            {simulation.bess_dispatched_mwh.toFixed(1)}{" "}
            <span className="text-xs font-normal text-slate-400">MWh</span>
          </div>
          <div className="font-mono text-[10px] text-slate-500">
            {simulation.bess_dispatched_mw.toFixed(1)} MW peak
          </div>
        </div>

        <div className="rounded-lg border border-[#37475A] bg-[#131A22] px-3 py-2">
          <div className="flex items-center gap-1 text-[10px] uppercase tracking-wider text-slate-400">
            <Users className="h-3 w-3" /> People Affected
          </div>
          <div className="font-mono text-lg font-bold text-white">
            {simulation.people_affected.toLocaleString()}
          </div>
        </div>
      </div>

      {/* Wave Stepper + Top Affected Regions */}
      <div className="grid gap-3 xl:grid-cols-[1.45fr_1fr]">
        {currentWave && (
          <div className="rounded-lg border border-[#37475A] bg-[#131A22] p-3">
            <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold text-white">Cascade Wave Replay</span>
                <div className="flex items-center gap-1">
                  {waves.map((w, idx) => (
                    <button
                      key={w.wave}
                      type="button"
                      onClick={() => {
                        setPlaying(false);
                        onWaveChange(idx);
                      }}
                      className={`rounded px-2 py-0.5 font-mono text-[11px] font-semibold transition ${
                        idx === activeWaveIdx
                          ? "bg-[#FEBD69] text-[#131A22]"
                          : "bg-[#232F3E] text-slate-300 hover:bg-[#37475A] hover:text-white"
                      }`}
                    >
                      Wave {w.wave}
                    </button>
                  ))}
                </div>
              </div>

              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  disabled={activeWaveIdx <= 0}
                  onClick={() => onWaveChange(activeWaveIdx - 1)}
                  className="rounded border border-[#37475A] bg-[#232F3E] p-1 text-slate-200 hover:bg-[#37475A] disabled:opacity-40"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  disabled={waves.length <= 1}
                  onClick={() => {
                    if (activeWaveIdx >= waves.length - 1) onWaveChange(0);
                    setPlaying((p) => !p);
                  }}
                  className="flex items-center gap-1 rounded border border-[#FEBD69]/50 bg-[#232F3E] px-2.5 py-1 text-[11px] font-semibold text-[#FEBD69] hover:bg-[#37475A] disabled:opacity-40"
                >
                  {playing ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                  {playing ? "Pause" : "Replay"}
                </button>
                <button
                  type="button"
                  disabled={activeWaveIdx >= waves.length - 1}
                  onClick={() => onWaveChange(activeWaveIdx + 1)}
                  className="rounded border border-[#37475A] bg-[#232F3E] p-1 text-slate-200 hover:bg-[#37475A] disabled:opacity-40"
                >
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <div className="mb-1 flex items-center gap-1 text-[11px] font-semibold text-rose-400">
                  <ZapOff className="h-3.5 w-3.5" />
                  Tripped in Wave {currentWave.wave} ({currentWave.tripped_elements.length})
                </div>
                <div className="flex flex-wrap gap-1">
                  {currentWave.tripped_elements.length === 0 ? (
                    <span className="text-[11px] text-slate-500">None</span>
                  ) : (
                    currentWave.tripped_elements.map((el) => (
                      <span
                        key={el}
                        className="rounded bg-rose-950/60 px-2 py-0.5 font-mono text-[11px] text-rose-200 ring-1 ring-rose-500/40"
                      >
                        {el}
                      </span>
                    ))
                  )}
                </div>
              </div>

              <div>
                <div className="mb-1 flex items-center gap-1 text-[11px] font-semibold text-[#FEBD69]">
                  <AlertTriangle className="h-3.5 w-3.5" />
                  Thermal Overloads ({currentWave.overloaded_elements.length})
                </div>
                {currentWave.overloaded_elements.length === 0 ? (
                  <div className="text-[11px] text-emerald-400">
                    Steady state reached (Shed: {currentWave.mw_shed_total} MW, BESS:{" "}
                    {currentWave.bess_dispatch_mw} MW).
                  </div>
                ) : (
                  <div className="flex flex-wrap gap-1.5">
                    {currentWave.overloaded_elements.map((ev) => (
                      <span
                        key={ev.name}
                        className="rounded bg-[#232F3E] px-2 py-0.5 font-mono text-[11px] text-[#FEBD69] ring-1 ring-[#FEBD69]/40"
                      >
                        {ev.name} ({ev.loading_percent.toFixed(1)}%)
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {/* WorldPop Affected Regions Breakdown */}
        <div className="rounded-lg border border-[#37475A] bg-[#131A22] p-3">
          <div className="mb-2 flex items-center justify-between text-xs font-semibold text-white">
            <span>Top Affected Regions (WorldPop)</span>
            <span className="font-mono text-[10px] text-slate-400">
              {simulation.blacked_out_buses.length} blackouts
            </span>
          </div>

          {affectedZones.length === 0 ? (
            <div className="flex items-center gap-2 rounded-md border border-emerald-500/35 bg-emerald-950/25 px-3 py-2.5 text-xs text-emerald-300">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
              All 19 regional substation zones remain 100% energized.
            </div>
          ) : (
            <div className="space-y-1.5">
              {affectedZones.map((feat) => {
                const p = feat.properties;
                const pct = Math.min(100, Math.round(p.shed_fraction * 100));
                return (
                  <div key={p.bus_id} className="space-y-0.5">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="truncate font-medium text-slate-200">{p.label}</span>
                      <span className="font-mono text-[#FEBD69]">
                        {p.people_affected.toLocaleString()} ({pct}%)
                      </span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#232F3E]">
                      <div
                        className={`h-full rounded-full ${
                          pct >= 99 ? "bg-rose-500" : "bg-[#FEBD69]"
                        }`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
