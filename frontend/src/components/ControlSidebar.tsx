import { useState } from "react";
import {
  ArrowRight,
  BatteryCharging,
  Layers,
  Play,
  Plus,
  RotateCcw,
  ShieldAlert,
  Zap,
} from "lucide-react";
import type { ContingencyPreset, GridLine, GridTrafo, ScenarioName } from "../types";

interface ControlSidebarProps {
  scenario: ScenarioName;
  onScenarioChange: (scenario: ScenarioName) => void;
  vulcanestiChisinau: boolean;
  onToggleVulcanesti: (v: boolean) => void;
  bess60Mwh: boolean;
  onToggleBess: (v: boolean) => void;
  baltiSuceava: boolean;
  onToggleBalti: (v: boolean) => void;
  durationHours: number;
  onDurationChange: (h: number) => void;
  selectedOutages: string[];
  onRemoveOutage: (name: string) => void;
  onAddOutage: (name: string) => void;
  onSelectPreset: (elements: string[]) => void;
  onSimulate: () => void;
  onReset: () => void;
  onOpenResilience: () => void;
  presets: ContingencyPreset[];
  lines: GridLine[];
  trafos: GridTrafo[];
  isSimulating: boolean;
}

function sameElements(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false;
  const setA = new Set(a);
  return b.every((item) => setA.has(item));
}

interface InvestmentCardProps {
  title: string;
  spec: string;
  checked: boolean;
  onChange: (next: boolean) => void;
}

function InvestmentCard({ title, spec, checked, onChange }: InvestmentCardProps) {
  return (
    <button
      type="button"
      onClick={() => onChange(!checked)}
      className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 text-left transition ${
        checked
          ? "border-[#FEBD69]/70 bg-[#37475A]/80 shadow-sm"
          : "border-[#37475A] bg-[#131A22] hover:border-slate-500"
      }`}
    >
      <div className="pr-2">
        <div className="flex items-center gap-1.5">
          <span className="text-xs font-semibold text-white">{title}</span>
          <span
            className={`rounded px-1.5 py-0.5 text-[9px] font-bold tracking-wider ${
              checked
                ? "bg-[#FEBD69] text-[#131A22]"
                : "bg-[#232F3E] text-slate-400"
            }`}
          >
            {checked ? "ONLINE" : "OFFLINE"}
          </span>
        </div>
        <div className="mt-0.5 text-[11px] text-slate-300">{spec}</div>
      </div>
      <span
        className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full transition ${
          checked ? "bg-[#FEBD69]" : "bg-[#37475A]"
        }`}
      >
        <span
          className={`inline-block h-3.5 w-3.5 transform rounded-full transition ${
            checked ? "translate-x-4.5 bg-[#131A22]" : "translate-x-1 bg-slate-200"
          }`}
        />
      </span>
    </button>
  );
}

const REGIMES: { key: ScenarioName; title: string; sub: string }[] = [
  { key: "mgres_offline", title: "MGRES Off", sub: "840 MW Crisis" },
  { key: "winter_peak", title: "Winter Peak", sub: "840 MW Normal" },
  { key: "summer_normal", title: "Summer", sub: "500 MW High RES" },
];

export function ControlSidebar({
  scenario,
  onScenarioChange,
  vulcanestiChisinau,
  onToggleVulcanesti,
  bess60Mwh,
  onToggleBess,
  baltiSuceava,
  onToggleBalti,
  durationHours,
  onDurationChange,
  selectedOutages,
  onRemoveOutage,
  onAddOutage,
  onSelectPreset,
  onSimulate,
  onReset,
  onOpenResilience,
  presets,
  lines,
  trafos,
  isSimulating,
}: ControlSidebarProps) {
  const [selectedElement, setSelectedElement] = useState<string>("");
  const availableLines = lines
    .filter((l) => l.in_service && !selectedOutages.includes(l.name))
    .sort((a, b) => a.name.localeCompare(b.name));
  const lines400 = availableLines.filter((l) => l.vn_kv >= 400);
  const lines330 = availableLines.filter((l) => l.vn_kv >= 300 && l.vn_kv < 400);
  const lines110 = availableLines.filter((l) => l.vn_kv < 300);
  const activeTrafos = trafos
    .filter((t) => t.in_service && !selectedOutages.includes(t.name))
    .sort((a, b) => a.name.localeCompare(b.name));

  return (
    <aside className="flex h-full flex-col gap-3.5 overflow-y-auto rounded-xl border border-[#37475A] bg-[#232F3E] p-3.5 shadow-xl">
      {/* Step 1: Operating Regime */}
      <section className="space-y-2">
        <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-300">
          <span className="flex h-4 w-4 items-center justify-center rounded-full bg-[#FEBD69] text-[10px] font-bold text-[#131A22]">
            1
          </span>
          <Zap className="h-3.5 w-3.5 text-[#FEBD69]" />
          Grid Operating Regime
        </div>

        <div className="grid grid-cols-3 gap-1.5">
          {REGIMES.map((r) => {
            const active = scenario === r.key;
            return (
              <button
                key={r.key}
                type="button"
                onClick={() => onScenarioChange(r.key)}
                className={`rounded-lg border px-2 py-1.5 text-left transition ${
                  active
                    ? "border-[#FEBD69] bg-[#37475A] text-white shadow-sm"
                    : "border-[#37475A] bg-[#131A22] text-slate-300 hover:border-slate-500"
                }`}
              >
                <div className="text-[11px] font-semibold">{r.title}</div>
                <div className={`text-[10px] ${active ? "text-[#FEBD69]" : "text-slate-400"}`}>
                  {r.sub}
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {/* Step 2: Strategic Investments */}
      <section className="space-y-2 border-t border-[#37475A] pt-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-300">
            <span className="flex h-4 w-4 items-center justify-center rounded-full bg-[#37475A] text-[10px] font-bold text-[#FEBD69]">
              2
            </span>
            <BatteryCharging className="h-3.5 w-3.5 text-emerald-400" />
            Grid Investments
          </div>
          <button
            type="button"
            onClick={onOpenResilience}
            className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#FEBD69] hover:text-white"
          >
            Compare All <ArrowRight className="h-3 w-3" />
          </button>
        </div>

        <InvestmentCard
          title="400 kV Vulcănești–Chișinău"
          spec="157 km, 630 MVA direct south-to-capital link"
          checked={vulcanestiChisinau}
          onChange={onToggleVulcanesti}
        />
        <InvestmentCard
          title="60 MWh BESS (Rădeni)"
          spec="30 MW / 60 MWh emergency island buffer"
          checked={bess60Mwh}
          onChange={onToggleBess}
        />
        <InvestmentCard
          title="400 kV Bălți–Suceava"
          spec="Northern 600 MVA ENTSO-E entry point"
          checked={baltiSuceava}
          onChange={onToggleBalti}
        />
      </section>

      {/* Step 3: Outage Scenario */}
      <section className="space-y-2.5 border-t border-[#37475A] pt-3">
        <div className="flex items-center justify-between">
          <span className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-300">
            <span className="flex h-4 w-4 items-center justify-center rounded-full bg-[#37475A] text-[10px] font-bold text-[#FEBD69]">
              3
            </span>
            <ShieldAlert className="h-3.5 w-3.5 text-rose-400" />
            Outage Scenario ({selectedOutages.length})
          </span>
          {selectedOutages.length > 0 && (
            <button
              type="button"
              onClick={onReset}
              className="flex items-center gap-1 text-[11px] text-slate-400 hover:text-white"
            >
              <RotateCcw className="h-3 w-3" /> Reset N-0
            </button>
          )}
        </div>

        {/* One-Click Crisis Presets */}
        <div className="space-y-1">
          {presets.map((preset) => {
            const isActive = sameElements(selectedOutages, preset.elements);
            return (
              <button
                key={preset.id}
                type="button"
                onClick={() => onSelectPreset(preset.elements)}
                className={`flex w-full items-center justify-between rounded-lg border px-2.5 py-1.5 text-left text-[11px] transition ${
                  isActive
                    ? "border-[#FEBD69] bg-[#37475A] text-white"
                    : "border-[#37475A] bg-[#131A22] text-slate-300 hover:border-slate-500 hover:text-white"
                }`}
              >
                <span className="pr-2">{preset.label}</span>
                <span
                  className={`shrink-0 rounded px-1.5 py-0.5 font-mono text-[9px] font-semibold ${
                    isActive
                      ? "bg-[#FEBD69] text-[#131A22]"
                      : "bg-[#232F3E] text-slate-300"
                  }`}
                >
                  {preset.elements.length === 1 ? "N-1" : `N-${preset.elements.length}`}
                </span>
              </button>
            );
          })}
        </div>

        {/* Queued Outage Chips */}
        {selectedOutages.length === 0 ? (
          <div className="rounded-lg border border-dashed border-[#37475A] px-3 py-2 text-center text-[11px] text-slate-400">
            Click any transmission line on the map or pick an element below
          </div>
        ) : (
          <div className="flex flex-wrap gap-1.5">
            {selectedOutages.map((name) => (
              <span
                key={name}
                className="inline-flex items-center gap-1.5 rounded-md border border-[#FEBD69]/50 bg-[#131A22] px-2 py-0.5 font-mono text-[11px] text-[#FEBD69]"
              >
                {name}
                <button
                  type="button"
                  onClick={() => onRemoveOutage(name)}
                  className="text-slate-400 hover:text-white"
                  title="Remove"
                >
                  &times;
                </button>
              </span>
            ))}
          </div>
        )}

        {/* Line & Transformer Outage Picker */}
        <div className="flex gap-1.5">
          <select
            value={selectedElement}
            onChange={(e) => setSelectedElement(e.target.value)}
            className="min-w-0 flex-1 rounded-lg border border-[#37475A] bg-[#131A22] px-2 py-1.5 text-[11px] text-gray-100 focus:border-[#FEBD69] focus:outline-none"
          >
            <option value="">+ Add line or transformer outage...</option>
            {lines400.length > 0 && (
              <optgroup label="400 kV Transmission Lines">
                {lines400.map((l) => (
                  <option key={l.name} value={l.name}>
                    {l.name} ({l.capacity_mva} MVA)
                  </option>
                ))}
              </optgroup>
            )}
            {lines330.length > 0 && (
              <optgroup label="330 kV Transmission Lines">
                {lines330.map((l) => (
                  <option key={l.name} value={l.name}>
                    {l.name} ({l.capacity_mva} MVA)
                  </option>
                ))}
              </optgroup>
            )}
            {lines110.length > 0 && (
              <optgroup label="110 kV Regional Lines">
                {lines110.map((l) => (
                  <option key={l.name} value={l.name}>
                    {l.name} ({l.capacity_mva} MVA)
                  </option>
                ))}
              </optgroup>
            )}
            {activeTrafos.length > 0 && (
              <optgroup label="Transformers">
                {activeTrafos.map((t) => (
                  <option key={t.name} value={t.name}>
                    {t.name} ({t.sn_mva} MVA)
                  </option>
                ))}
              </optgroup>
            )}
          </select>
          <button
            type="button"
            disabled={!selectedElement}
            onClick={() => {
              if (selectedElement) {
                onAddOutage(selectedElement);
                setSelectedElement("");
              }
            }}
            className="rounded-lg border border-[#37475A] bg-[#131A22] px-2 py-1.5 text-[#FEBD69] hover:bg-[#37475A] hover:text-white disabled:opacity-40"
            title="Add selected element to outage"
          >
            <Plus className="h-3.5 w-3.5" />
          </button>
        </div>

        {/* Duration Slider */}
        <div className="rounded-lg border border-[#37475A] bg-[#131A22] px-3 py-2">
          <div className="mb-1 flex items-center justify-between text-[11px]">
            <span className="flex items-center gap-1 text-slate-300">
              <Layers className="h-3.5 w-3.5 text-slate-400" />
              Outage Duration Window
            </span>
            <span className="font-mono font-semibold text-[#FEBD69]">{durationHours} h</span>
          </div>
          <input
            type="range"
            min={1}
            max={12}
            step={1}
            value={durationHours}
            onChange={(e) => onDurationChange(Number(e.target.value))}
            className="w-full accent-[#FEBD69]"
          />
        </div>

        <button
          type="button"
          onClick={onSimulate}
          disabled={isSimulating}
          className="flex w-full items-center justify-center gap-2 rounded-lg bg-[#FEBD69] px-3 py-2 text-xs font-bold text-[#131A22] shadow-lg transition hover:bg-[#ffc982] disabled:opacity-60"
        >
          <Play className="h-3.5 w-3.5 fill-current" />
          {isSimulating ? "Simulating DC Cascade..." : "Run Cascade Simulation"}
        </button>
      </section>
    </aside>
  );
}
