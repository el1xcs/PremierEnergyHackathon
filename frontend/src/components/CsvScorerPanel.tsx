import { useState, type DragEvent } from "react";
import { ArrowUpRight, Download, FileSpreadsheet, Play, Upload } from "lucide-react";
import { scoreCsvUpload } from "../api";
import type { CsvScoreResponse, MitigationName, ScenarioName } from "../types";

interface CsvScorerPanelProps {
  scenario: ScenarioName;
  onScenarioChange: (s: ScenarioName) => void;
  mitigation: MitigationName;
  onMitigationChange: (m: MitigationName) => void;
  duration: number;
  onDurationChange: (h: number) => void;
  file: File | null;
  fileName: string | null;
  onFileSelect: (f: File | null) => void;
  result: CsvScoreResponse | null;
  onResultChange: (r: CsvScoreResponse | null) => void;
  onInspectContingency: (elements: string[]) => void;
}

const SAMPLE_N2_CSV = `contingency_id,element_1,element_2
C01_ISACCEA_SINGLE,L_ISACCEA_VULCANESTI_400,
C02_SOUTH_330_PAIR,L_VULCANESTI_MGRES_330,L_VULCANESTI_ARTSYZ_330
C03_MGRES_CHISINAU_DUAL,L_MGRES_CHISINAU_330_1,L_MGRES_CHISINAU_330_2
C04_CHISINAU_TRAFO_DUAL,T_CHISINAU_330_110_1,T_CHISINAU_330_110_2
C05_ISACCEA_NOVODNISTROVSK,L_ISACCEA_VULCANESTI_400,L_BALTI_NOVODNISTROVSK_330
C06_VULCANESTI_CHISINAU_LINK,L_VULCANESTI_MGRES_330,L_MGRES_CHISINAU_330_1
C07_CENTER_CORRIDOR,L_CHISINAU_STRASENI_330,L_STRASENI_BALTI_330
C08_NORTH_330_RING,L_STRASENI_BALTI_330,L_RIBNITA_BALTI_330
C09_NORTH_UA_TIES,L_BALTI_NOVODNISTROVSK_330,L_RIBNITA_PODILSK_330
C10_SOUTH_110_TWIN,L_VULCANESTI_CAHUL_110,L_VULCANESTI_TARACLIA_110
C11_RO_110_SOUTH_CENTER,L_RO_HUSI_HINCESTI_110,L_RO_TUTORA_UNGHENI_110
C12_BALTI_TRAFO_DUAL,T_BALTI_330_110_1,T_BALTI_330_110_2
C13_EAST_330_CORRIDOR,L_MGRES_RIBNITA_330,L_RIBNITA_BALTI_330
C14_ORHEI_CORRIDOR,L_CHISINAU_ORHEI_110,L_ORHEI_REZINA_110
C15_HINCESTI_CORRIDOR,L_HINCESTI_CHISINAU_110,L_CAUSENI_CHISINAU_110
C16_VULCANESTI_AT_SINGLE,T_VULCANESTI_400_330,
C17_SOUTH_330_AND_110,L_VULCANESTI_MGRES_330,L_COMRAT_CIMISLIA_110
C18_DUBASARI_ISOLATION,L_ORHEI_DUBASARI_110,L_DUBASARI_CHISINAU_110`;

export function CsvScorerPanel({
  scenario,
  onScenarioChange,
  mitigation,
  onMitigationChange,
  duration,
  onDurationChange,
  file,
  fileName,
  onFileSelect,
  result,
  onResultChange,
  onInspectContingency,
}: CsvScorerPanelProps) {
  const [dragging, setDragging] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function scoreFile(targetFile: File) {
    setLoading(true);
    setError(null);
    try {
      const res = await scoreCsvUpload({
        file: targetFile,
        scenario,
        mitigation,
        duration_hours: duration,
      });
      onResultChange(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to score CSV");
    } finally {
      setLoading(false);
    }
  }

  function handleDrop(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setDragging(false);
    const dropped = e.dataTransfer.files?.[0];
    if (dropped) {
      onFileSelect(dropped);
    }
  }

  function handleRunBuiltInSample() {
    const sampleFile = new File([SAMPLE_N2_CSV], "sample_n2.csv", { type: "text/csv" });
    onFileSelect(sampleFile);
    void scoreFile(sampleFile);
  }

  function handleDownloadTemplate() {
    const blob = new Blob([SAMPLE_N2_CSV], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "moldova_n2_template.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  function handleExportCsv() {
    if (!result) return;
    const headers = [
      "rank",
      "contingency_id",
      "outage_elements",
      "mwh_unserved",
      "mw_shed_peak",
      "bess_dispatched_mwh",
      "cascade_depth",
      "islands_formed",
      "people_affected",
    ];
    const lines = [
      headers.join(","),
      ...result.rows.map((r) =>
        [
          r.rank,
          `"${r.contingency_id}"`,
          `"${r.outage_elements}"`,
          r.mwh_unserved,
          r.mw_shed_peak,
          r.bess_dispatched_mwh,
          r.cascade_depth,
          r.islands_formed,
          r.people_affected,
        ].join(",")
      ),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `moldova_scored_${result.scenario}_${result.mitigation}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-[#37475A] bg-[#232F3E] p-4 shadow-xl">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <FileSpreadsheet className="h-4 w-4 text-[#FEBD69]" />
            <h2 className="text-sm font-semibold text-white">Judge Hidden N-1 / N-2 CSV Scorer</h2>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={handleRunBuiltInSample}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#FEBD69]/50 bg-[#131A22] px-3 py-1.5 text-xs font-semibold text-[#FEBD69] hover:bg-[#37475A] disabled:opacity-50"
            >
              <Play className="h-3 w-3 fill-current" /> Try Built-in Sample N-2 (18 scenarios)
            </button>
            <button
              type="button"
              onClick={handleDownloadTemplate}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#37475A] bg-[#131A22] px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-[#37475A]"
            >
              <Download className="h-3.5 w-3.5" /> Download Template
            </button>
          </div>
        </div>

        <p className="mb-4 text-xs text-slate-300">
          Drag and drop or select any CSV with columns{" "}
          <code className="text-[#FEBD69]">contingency_id,element_1,element_2</code> or{" "}
          <code className="text-[#FEBD69]">contingency_id,elements</code> (semicolon/pipe separated) to
          compute <span className="font-semibold text-white">MWh unserved per contingency</span>.
        </p>

        <div className="grid gap-3 md:grid-cols-4">
          <label
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
            className={`flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed px-3 py-2.5 text-xs transition ${
              dragging
                ? "border-[#FEBD69] bg-[#37475A] text-white"
                : "border-[#37475A] bg-[#131A22] text-slate-200 hover:border-[#FEBD69]"
            }`}
          >
            <Upload className="h-4 w-4 shrink-0 text-[#FEBD69]" />
            <span className="truncate">{fileName ?? "Drop or browse N-2 CSV..."}</span>
            <input
              type="file"
              accept=".csv,text/csv"
              className="hidden"
              onChange={(e) => onFileSelect(e.target.files?.[0] ?? null)}
            />
          </label>

          <select
            value={scenario}
            onChange={(e) => onScenarioChange(e.target.value as ScenarioName)}
            className="rounded-lg border border-[#37475A] bg-[#131A22] px-3 py-2 text-xs text-gray-100"
          >
            <option value="mgres_offline">MGRES Offline</option>
            <option value="winter_peak">Winter Peak</option>
            <option value="summer_normal">Summer Normal</option>
          </select>

          <select
            value={mitigation}
            onChange={(e) => onMitigationChange(e.target.value as MitigationName)}
            className="rounded-lg border border-[#37475A] bg-[#131A22] px-3 py-2 text-xs text-gray-100"
          >
            <option value="baseline">Baseline (No New Investments)</option>
            <option value="vulcanesti_chisinau">+ 400 kV Vulcănești–Chișinău</option>
            <option value="bess_60mwh">+ 60 MWh BESS</option>
            <option value="balti_suceava">+ 400 kV Bălți–Suceava</option>
            <option value="vc_plus_bess">+ Vulcănești–Chișinău &amp; BESS</option>
            <option value="all_mitigations">+ All Mitigations</option>
          </select>

          <div className="flex gap-2">
            <input
              type="number"
              min={1}
              max={24}
              value={duration}
              onChange={(e) => onDurationChange(Number(e.target.value) || 4)}
              className="w-20 rounded-lg border border-[#37475A] bg-[#131A22] px-2.5 py-2 font-mono text-xs text-gray-100"
              title="Duration (hours)"
            />
            <button
              type="button"
              disabled={!file || loading}
              onClick={() => file && void scoreFile(file)}
              className="flex-1 rounded-lg bg-[#FEBD69] px-3 py-2 text-xs font-bold text-[#131A22] hover:bg-[#ffc982] disabled:opacity-50"
            >
              {loading ? "Scoring..." : "Score CSV"}
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/50 bg-rose-950/40 px-4 py-3 text-xs text-rose-200">
          {error}
        </div>
      )}

      {result && (
        <div className="space-y-3 rounded-xl border border-[#37475A] bg-[#232F3E] p-4 shadow-xl">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-5 text-xs">
              <div>
                <span className="text-slate-400">Scored: </span>
                <span className="font-mono font-semibold text-white">{result.count}</span>
              </div>
              <div>
                <span className="text-slate-400">Total Unserved: </span>
                <span className="font-mono font-semibold text-rose-400">
                  {result.total_mwh_unserved.toLocaleString()} MWh
                </span>
              </div>
              <div>
                <span className="text-slate-400">Worst Contingency: </span>
                <span className="font-mono font-semibold text-[#FEBD69]">
                  {result.max_mwh_unserved.toFixed(1)} MWh
                </span>
              </div>
            </div>

            <button
              type="button"
              onClick={handleExportCsv}
              className="flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-[#131A22] px-3 py-1.5 text-xs font-semibold text-emerald-300 hover:bg-[#37475A]"
            >
              <Download className="h-3.5 w-3.5" /> Export Scored CSV
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#37475A] text-[11px] uppercase text-slate-400">
                <tr>
                  <th className="py-2 pr-2">#</th>
                  <th className="py-2 px-2">ID</th>
                  <th className="py-2 px-2">Outage Elements</th>
                  <th className="py-2 px-2 text-right">MWh Unserved</th>
                  <th className="py-2 px-2 text-right">MW Shed</th>
                  <th className="py-2 px-2 text-right">BESS MWh</th>
                  <th className="py-2 px-2 text-right">Cascades</th>
                  <th className="py-2 px-2 text-right">People</th>
                  <th className="py-2 pl-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#37475A]/60">
                {result.rows.map((r) => (
                  <tr
                    key={r.contingency_id}
                    onClick={() => onInspectContingency(r.outage_elements.split(";").filter(Boolean))}
                    className="cursor-pointer transition hover:bg-[#37475A]/50"
                  >
                    <td className="py-2 pr-2 font-mono text-slate-400">{r.rank}</td>
                    <td className="py-2 px-2 font-medium text-white">{r.contingency_id}</td>
                    <td className="py-2 px-2 font-mono text-[11px] text-slate-200">{r.outage_elements}</td>
                    <td className="py-2 px-2 text-right font-mono font-semibold text-rose-400">
                      {r.mwh_unserved.toFixed(1)}
                    </td>
                    <td className="py-2 px-2 text-right font-mono text-slate-200">
                      {r.mw_shed_peak.toFixed(1)}
                    </td>
                    <td className="py-2 px-2 text-right font-mono text-emerald-300">
                      {r.bess_dispatched_mwh.toFixed(1)}
                    </td>
                    <td className="py-2 px-2 text-right font-mono text-[#FEBD69]">{r.cascade_depth}</td>
                    <td className="py-2 px-2 text-right font-mono text-slate-200">
                      {r.people_affected.toLocaleString()}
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
        </div>
      )}
    </div>
  );
}
