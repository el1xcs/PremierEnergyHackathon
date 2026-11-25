import { useMemo, useState } from "react";
import { ArrowUpRight, Award, Loader2, Play, TrendingDown } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { runSweep } from "../api";
import type { ScenarioName, SweepMode, SweepResponse } from "../types";

interface ResiliencePanelProps {
  scenario: ScenarioName;
  durationHours: number;
  onInspectContingency: (elements: string[]) => void;
}

const SERIES_COLORS: Record<string, string> = {
  baseline: "#f87171",
  vulcanesti_chisinau: "#60a5fa",
  bess_60mwh: "#FEBD69",
  balti_suceava: "#34d399",
  vc_plus_bess: "#e2e8f0",
};

export function ResiliencePanel({
  scenario,
  durationHours,
  onInspectContingency,
}: ResiliencePanelProps) {
  const [mode, setMode] = useState<SweepMode>("n1_and_n2_backbone");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<SweepResponse | null>(null);

  async function handleRunSweep() {
    setLoading(true);
    setError(null);
    try {
      const res = await runSweep({ scenario, mode, duration_hours: durationHours, workers: 4 });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run sweep");
    } finally {
      setLoading(false);
    }
  }

  const chartData = useMemo(() => {
    if (!data) return [];
    const keys = Object.keys(data.summaries);
    const total = data.summaries.baseline?.curve_points.length ?? 0;
    if (total === 0) return [];

    const step = total > 180 ? Math.ceil(total / 150) : 1;
    const rows: Record<string, number>[] = [];

    for (let i = 0; i < total; i += step) {
      const row: Record<string, number> = { rank: i + 1 };
      for (const k of keys) {
        const pt = data.summaries[k]?.curve_points[i];
        if (pt) row[k] = pt.mwh_unserved;
      }
      rows.push(row);
    }
    return rows;
  }, [data]);

  const barData = useMemo(() => {
    if (!data) return [];
    return data.deltas.map((d) => ({
      key: d.mitigation_key,
      name: d.label.replace("+ ", ""),
      savedMwh: d.total_mwh_saved,
      reductionPct: d.pct_mwh_reduction,
    }));
  }, [data]);

  return (
    <div className="space-y-4">
      {/* Controls Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#37475A] bg-[#232F3E] p-4 shadow-xl">
        <div>
          <h2 className="text-sm font-semibold text-white">
            Resilience Exceedance Curves &amp; Investment Delta Analysis
          </h2>
          <p className="text-xs text-slate-300">
            Compares identical N-1 / N-2 catalogs across Baseline, 400 kV Vulcănești–Chișinău, 60 MWh BESS,
            and 400 kV Bălți–Suceava under <span className="font-mono text-[#FEBD69]">{scenario}</span>.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={mode}
            onChange={(e) => setMode(e.target.value as SweepMode)}
            className="rounded-lg border border-[#37475A] bg-[#131A22] px-3 py-2 text-xs text-gray-100 focus:border-[#FEBD69] focus:outline-none"
          >
            <option value="n1">N-1 All Lines &amp; Trafos (~50 scenarios, fast)</option>
            <option value="n1_and_n2_backbone">N-1 + N-2 Backbone (128 scenarios)</option>
            <option value="n2_all">N-2 All Line Pairs (780 scenarios)</option>
          </select>
          <button
            type="button"
            onClick={handleRunSweep}
            disabled={loading}
            className="flex items-center gap-2 rounded-lg bg-[#FEBD69] px-4 py-2 text-xs font-bold text-[#131A22] shadow-lg transition hover:bg-[#ffc982] disabled:opacity-60"
          >
            {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5 fill-current" />}
            {loading ? "Computing Sweeps..." : "Run Investment Comparison"}
          </button>
        </div>
      </div>

      {loading && (
        <div className="flex items-center gap-3 rounded-xl border border-[#FEBD69]/40 bg-[#232F3E] px-4 py-3 text-xs text-[#FEBD69]">
          <Loader2 className="h-4 w-4 animate-spin" />
          Running DC-flow cascade sweeps across 5 investment configurations (results are cached after the first run)...
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-rose-500/50 bg-rose-950/40 px-4 py-3 text-xs text-rose-200">
          {error}
        </div>
      )}

      {!data && !loading && (
        <div className="rounded-xl border border-dashed border-[#37475A] bg-[#232F3E]/60 p-10 text-center text-xs text-slate-300">
          Click <span className="font-semibold text-[#FEBD69]">Run Investment Comparison</span> to rank every
          single and double outage and measure which investment saves the most MWh.
        </div>
      )}

      {data && (
        <>
          {/* Winner Callouts */}
          <div className="grid gap-3 md:grid-cols-3">
            <div className="rounded-xl border border-[#FEBD69]/55 bg-[#232F3E] p-3.5 shadow-lg">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#FEBD69]">
                <Award className="h-4 w-4" /> Best Single Investment
              </div>
              <div className="mt-1 text-base font-bold text-white">
                {data.best_single_mitigation
                  ? data.summaries[data.best_single_mitigation]?.label
                  : "N/A"}
              </div>
              <div className="text-xs text-slate-300">
                Across {data.contingency_count} contingencies ({data.duration_hours}h window)
              </div>
            </div>

            <div className="rounded-xl border border-[#37475A] bg-[#232F3E] p-3.5 shadow-lg">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-emerald-400">
                <TrendingDown className="h-4 w-4" /> Best MWh Saved / \$M CAPEX
              </div>
              <div className="mt-1 text-base font-bold text-white">
                {data.best_value_mitigation
                  ? data.summaries[data.best_value_mitigation]?.label
                  : "N/A"}
              </div>
              <div className="text-xs text-slate-300">
                Highest resilience return per public CAPEX dollar
              </div>
            </div>

            <div className="rounded-xl border border-[#37475A] bg-[#232F3E] p-3.5 shadow-lg">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-rose-400">
                Baseline Total Unserved Energy
              </div>
              <div className="mt-1 font-mono text-xl font-bold text-white">
                {data.summaries.baseline?.total_mwh_unserved.toLocaleString()} MWh
              </div>
              <div className="text-xs text-slate-300">
                Worst: {data.summaries.baseline?.max_mwh_unserved} MWh | Cascades:{" "}
                {data.summaries.baseline?.cascade_count}
              </div>
            </div>
          </div>

          {/* Side-by-Side Charts */}
          <div className="grid gap-4 xl:grid-cols-[1.5fr_1fr]">
            <div className="rounded-xl border border-[#37475A] bg-[#232F3E] p-4 shadow-xl">
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-300">
                Resilience Exceedance Curves (Lower Curve = More Resilient)
              </h3>
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData} margin={{ top: 5, right: 20, bottom: 15, left: 5 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#37475A" />
                    <XAxis
                      dataKey="rank"
                      stroke="#94a3b8"
                      fontSize={11}
                      label={{
                        value: "Contingency Rank (Worst → Mildest)",
                        position: "insideBottom",
                        offset: -8,
                        fill: "#cbd5e1",
                        fontSize: 11,
                      }}
                    />
                    <YAxis
                      stroke="#94a3b8"
                      fontSize={11}
                      label={{
                        value: "MWh Unserved",
                        angle: -90,
                        position: "insideLeft",
                        fill: "#cbd5e1",
                        fontSize: 11,
                      }}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#131A22",
                        borderColor: "#37475A",
                        borderRadius: "8px",
                        fontSize: "12px",
                        color: "#f3f4f6",
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "8px" }} />
                    {Object.keys(data.summaries).map((key) => (
                      <Line
                        key={key}
                        type="monotone"
                        dataKey={key}
                        name={data.summaries[key].label}
                        stroke={SERIES_COLORS[key] ?? "#e2e8f0"}
                        strokeWidth={key === "baseline" ? 2.6 : 2}
                        dot={false}
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-[#37475A] bg-[#232F3E] p-4 shadow-xl">
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-300">
                Total Energy Saved by Investment (MWh)
              </h3>
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={barData} layout="vertical" margin={{ top: 5, right: 25, bottom: 5, left: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#37475A" />
                    <XAxis type="number" stroke="#94a3b8" fontSize={11} />
                    <YAxis type="category" dataKey="name" stroke="#e2e8f0" fontSize={10} width={145} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#131A22",
                        borderColor: "#37475A",
                        borderRadius: "8px",
                        fontSize: "12px",
                        color: "#f3f4f6",
                      }}
                    />
                    <Bar dataKey="savedMwh" name="MWh Saved" radius={[0, 6, 6, 0]}>
                      {barData.map((entry) => (
                        <Cell key={entry.key} fill={SERIES_COLORS[entry.key] ?? "#FEBD69"} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Mitigation Delta Table */}
          <div className="overflow-x-auto rounded-xl border border-[#37475A] bg-[#232F3E] p-4 shadow-xl">
            <h3 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
              Resilience-Curve Delta vs. Baseline
            </h3>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#37475A] text-[11px] uppercase text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Mitigation</th>
                  <th className="py-2 px-3 text-right">MWh Saved</th>
                  <th className="py-2 px-3">Reduction %</th>
                  <th className="py-2 px-3 text-right">Worst-Case Delta</th>
                  <th className="py-2 px-3 text-right">Cascades Prevented</th>
                  <th className="py-2 px-3 text-right">Est. CAPEX</th>
                  <th className="py-2 pl-3 text-right">MWh / $M</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#37475A]/60">
                {data.deltas.map((d) => (
                  <tr key={d.mitigation_key} className="hover:bg-[#37475A]/45">
                    <td className="py-2.5 pr-3 font-medium text-white">{d.label}</td>
                    <td className="py-2.5 px-3 text-right font-mono font-semibold text-emerald-400">
                      +{d.total_mwh_saved.toLocaleString()}
                    </td>
                    <td className="py-2.5 px-3">
                      <div className="flex items-center gap-2">
                        <div className="h-1.5 w-20 overflow-hidden rounded-full bg-[#131A22]">
                          <div
                            className="h-full rounded-full bg-[#FEBD69]"
                            style={{ width: `${Math.min(100, d.pct_mwh_reduction)}%` }}
                          />
                        </div>
                        <span className="font-mono text-[#FEBD69]">{d.pct_mwh_reduction.toFixed(1)}%</span>
                      </div>
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono text-slate-200">
                      {d.max_mwh_delta.toFixed(1)} MWh
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono text-[#FEBD69]">
                      {d.cascades_prevented}
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono text-slate-400">
                      ${d.est_capex_musd.toFixed(0)}M
                    </td>
                    <td className="py-2.5 pl-3 text-right font-mono font-semibold text-emerald-300">
                      {d.mwh_saved_per_musd.toFixed(2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Top 15 Worst Baseline Outages */}
          <div className="overflow-x-auto rounded-xl border border-[#37475A] bg-[#232F3E] p-4 shadow-xl">
            <h3 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
              Top 15 Worst Baseline Contingencies
            </h3>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#37475A] text-[11px] uppercase text-slate-400">
                <tr>
                  <th className="py-2 pr-2">#</th>
                  <th className="py-2 px-2">Contingency Elements</th>
                  <th className="py-2 px-2 text-right">MWh Unserved</th>
                  <th className="py-2 px-2 text-right">Peak Shed</th>
                  <th className="py-2 px-2 text-right">Cascades</th>
                  <th className="py-2 px-2 text-right">Islands</th>
                  <th className="py-2 px-2 text-right">People</th>
                  <th className="py-2 pl-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#37475A]/60">
                {data.top_baseline_outages.map((row) => (
                  <tr
                    key={row.contingency_id}
                    onClick={() => onInspectContingency(row.outage_elements)}
                    className="cursor-pointer transition hover:bg-[#37475A]/50"
                  >
                    <td className="py-2 pr-2 font-mono text-slate-400">{row.rank}</td>
                    <td className="py-2 px-2 font-mono text-[11px] text-slate-200">
                      {row.outage_elements.join(" + ")}
                    </td>
                    <td className="py-2 px-2 text-right font-mono font-semibold text-rose-400">
                      {row.mwh_unserved.toFixed(1)}
                    </td>
                    <td className="py-2 px-2 text-right font-mono text-slate-200">
                      {row.mw_shed_peak.toFixed(1)} MW
                    </td>
                    <td className="py-2 px-2 text-right font-mono text-[#FEBD69]">
                      {row.cascade_depth}
                    </td>
                    <td className="py-2 px-2 text-right font-mono text-blue-400">
                      {row.islands_formed}
                    </td>
                    <td className="py-2 px-2 text-right font-mono text-slate-200">
                      {row.people_affected.toLocaleString()}
                    </td>
                    <td className="py-2 pl-2 text-right">
                      <span className="inline-flex items-center gap-1 rounded bg-[#FEBD69]/15 px-2 py-0.5 text-[11px] font-semibold text-[#FEBD69]">
                        Inspect <ArrowUpRight className="h-3 w-3" />
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
