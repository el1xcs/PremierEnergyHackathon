import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import { Crosshair, Eye, EyeOff, Layers, Moon, ShieldCheck, Sun, Tag } from "lucide-react";
import type { GridBus, GridLine, SimulationResponse, ZoneFeature, ZonesGeoJSON } from "../types";

interface GridMapProps {
  buses: GridBus[];
  lines: GridLine[];
  zones: ZonesGeoJSON | null;
  showWorldPop: boolean;
  showLabels: boolean;
  darkMap: boolean;
  selectedOutages: string[];
  simulation: SimulationResponse | null;
  baselineSimulation: SimulationResponse | null;
  activeWaveIdx: number;
  onToggleOutage: (elementName: string) => void;
  onToggleWorldPop: (v: boolean) => void;
  onToggleLabels: (v: boolean) => void;
  onToggleDarkMap: (v: boolean) => void;
}

const MAJOR_HUB_LABELS: Record<string, string> = {
  MD_CHISINAU_330: "Chișinău",
  MD_VULCANESTI_400: "Vulcănești",
  MD_MGRES_330: "MGRES",
  MD_BALTI_330: "Bălți",
  MD_STRASENI_330: "Strășeni",
  MD_CAHUL_110: "Cahul",
  MD_COMRAT_110: "Comrat",
  MD_UNGHENI_110: "Ungheni",
  MD_SOROCA_110: "Soroca",
  RO_ISACCEA_400: "Isaccea (RO)",
  RO_SUCEAVA_400: "Suceava (RO)",
  UA_NOVODNISTROVSK_330: "Novodnistrovsk (UA)",
};

function getZoneStyle(props: ZoneFeature["properties"], isSimActive: boolean): L.PathOptions {
  if (isSimActive) {
    if (props.status === "blackout") {
      return { fillColor: "#ef4444", fillOpacity: 0.45, color: "#fca5a5", weight: 1.5 };
    }
    if (props.status === "islanded") {
      return { fillColor: "#FEBD69", fillOpacity: 0.38, color: "#FEBD69", weight: 1.4 };
    }
    if (props.status === "stressed") {
      return { fillColor: "#FEBD69", fillOpacity: 0.24, color: "#fde68a", weight: 1.2 };
    }
    if (props.status === "islanded_served") {
      return { fillColor: "#60a5fa", fillOpacity: 0.22, color: "#60a5fa", weight: 1.2 };
    }
    return { fillColor: "#34d399", fillOpacity: 0.08, color: "#37475A", weight: 1 };
  }

  const density = props.pop_density_per_km2;
  const fillOpacity = density > 300 ? 0.32 : density > 100 ? 0.2 : 0.11;
  return {
    fillColor: "#37475A",
    fillOpacity,
    color: "#64748b",
    weight: 1,
  };
}

function getLineColor(
  loading: number,
  isTripped: boolean,
  isOverloaded: boolean,
  isSelected: boolean,
  isMitigation: boolean
): string {
  if (isTripped) return "#ef4444";
  if (isSelected) return "#FEBD69";
  if (isOverloaded || loading >= 100) return "#f97316";
  if (loading >= 75) return "#FEBD69";
  if (loading >= 45) return "#fde68a";
  if (isMitigation) return "#34d399";
  return "#60a5fa";
}

export function GridMap({
  buses,
  lines,
  zones,
  showWorldPop,
  showLabels,
  darkMap,
  selectedOutages,
  simulation,
  baselineSimulation,
  activeWaveIdx,
  onToggleOutage,
  onToggleWorldPop,
  onToggleLabels,
  onToggleDarkMap,
}: GridMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const zonesLayerRef = useRef<L.LayerGroup | null>(null);
  const linesLayerRef = useRef<L.LayerGroup | null>(null);
  const busesLayerRef = useRef<L.LayerGroup | null>(null);
  const labelsLayerRef = useRef<L.LayerGroup | null>(null);
  const onToggleOutageRef = useRef(onToggleOutage);
  const [legendOpen, setLegendOpen] = useState(true);

  useEffect(() => {
    onToggleOutageRef.current = onToggleOutage;
  }, [onToggleOutage]);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [47.15, 28.55],
      zoom: 7,
      minZoom: 6,
      maxZoom: 12,
      zoomControl: true,
    });

    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);

    zonesLayerRef.current = L.layerGroup().addTo(map);
    linesLayerRef.current = L.layerGroup().addTo(map);
    busesLayerRef.current = L.layerGroup().addTo(map);
    labelsLayerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const tilePane = map.getPane("tilePane");
    if (tilePane) {
      tilePane.classList.toggle("map-dark", darkMap);
    }
  }, [darkMap]);

  useEffect(() => {
    const group = zonesLayerRef.current;
    if (!group) return;
    group.clearLayers();

    if (!showWorldPop || !zones) return;

    const isSimActive = Boolean(simulation);
    L.geoJSON(zones as unknown as GeoJSON.GeoJsonObject, {
      style: (feature) => {
        const props = (feature as unknown as ZoneFeature).properties;
        return getZoneStyle(props, isSimActive);
      },
      onEachFeature: (feature, layer) => {
        const props = (feature as unknown as ZoneFeature).properties;
        const shedPct = (props.shed_fraction * 100).toFixed(1);
        const statusBadge = props.status.replace("_", " ").toUpperCase();
        layer.bindTooltip(
          `<div class="space-y-0.5">
            <div class="font-semibold text-[#FEBD69]">${props.label}</div>
            <div>Region: <span class="text-white">${props.region}</span></div>
            <div>Population: <span class="font-mono text-white">${props.population.toLocaleString()}</span> (${props.area_km2} km&sup2;)</div>
            <div>Status: <span class="font-semibold text-[#FEBD69]">${statusBadge}</span> | Shed: <span class="font-mono">${shedPct}%</span></div>
            <div>People Affected: <span class="font-mono text-rose-300 font-semibold">${props.people_affected.toLocaleString()}</span></div>
          </div>`,
          { sticky: true, className: "scada-tooltip" }
        );
      },
    }).addTo(group);
  }, [zones, showWorldPop, simulation]);

  useEffect(() => {
    const lineGroup = linesLayerRef.current;
    const busGroup = busesLayerRef.current;
    if (!lineGroup || !busGroup) return;
    lineGroup.clearLayers();
    busGroup.clearLayers();

    const trippedUpToWave = new Set<string>();
    const overloadedAtWave = new Map<string, number>();

    if (simulation && simulation.waves.length > 0) {
      const clampedIdx = Math.min(activeWaveIdx, simulation.waves.length - 1);
      for (let i = 0; i <= clampedIdx; i++) {
        for (const el of simulation.waves[i].tripped_elements) {
          trippedUpToWave.add(el);
        }
      }
      for (const ev of simulation.waves[clampedIdx].overloaded_elements) {
        overloadedAtWave.set(ev.name, ev.loading_percent);
      }
    }

    const selectedSet = new Set(selectedOutages);
    const islandedSet = new Set(simulation?.islanded_buses ?? []);
    const blackedOutSet = new Set(simulation?.blacked_out_buses ?? []);
    const isFinalWave =
      !simulation || activeWaveIdx >= Math.max(0, simulation.waves.length - 1);

    for (const line of lines) {
      if (!line.in_service) {
        if (!line.is_mitigation) continue;
        const blueprint = L.polyline([line.from_coords, line.to_coords], {
          color: "#34d399",
          weight: 2.2,
          opacity: 0.35,
          dashArray: "5 8",
        });
        blueprint.bindTooltip(
          `<div class="space-y-0.5">
            <div class="font-semibold text-emerald-300">${line.name} (OFFLINE)</div>
            <div class="text-slate-300">${line.from_bus} &harr; ${line.to_bus}</div>
            <div>${line.vn_kv} kV &bull; ${line.length_km} km &bull; ${line.capacity_mva} MVA</div>
            <div class="text-[#FEBD69] text-[11px]">Toggle investment ON in sidebar to energize</div>
          </div>`,
          { sticky: true, className: "scada-tooltip" }
        );
        blueprint.addTo(lineGroup);
        continue;
      }

      const isTripped = trippedUpToWave.has(line.name);
      const isSelected = selectedSet.has(line.name);
      const waveOverload = overloadedAtWave.get(line.name);
      const isOverloaded = waveOverload !== undefined;

      const loading = isTripped
        ? 0
        : waveOverload ??
          (simulation && isFinalWave
            ? simulation.final_line_loadings[line.name] ?? line.loading_percent
            : line.loading_percent);

      const weight = line.vn_kv >= 400 ? 4.5 : line.vn_kv >= 330 ? 3.2 : 2.1;
      const color = getLineColor(loading, isTripped, isOverloaded, isSelected, line.is_mitigation);

      const polyline = L.polyline([line.from_coords, line.to_coords], {
        color,
        weight: isSelected || isOverloaded ? weight + 1.5 : weight,
        opacity: isTripped ? 0.55 : 0.94,
        dashArray: isTripped ? "6 6" : undefined,
      });

      polyline.on("click", () => onToggleOutageRef.current(line.name));

      const stateText = isTripped
        ? '<span class="text-rose-400 font-semibold">TRIPPED / OUT OF SERVICE</span>'
        : isOverloaded
        ? `<span class="text-[#FEBD69] font-semibold">OVERLOAD ${loading.toFixed(1)}%</span>`
        : isSelected
        ? '<span class="text-[#FEBD69] font-semibold">QUEUED FOR OUTAGE</span>'
        : `<span class="text-sky-300">Loading: ${loading.toFixed(1)}%</span>`;

      polyline.bindTooltip(
        `<div class="space-y-0.5">
          <div class="font-semibold text-white">${line.name}</div>
          <div class="text-slate-300">${line.from_bus} &harr; ${line.to_bus}</div>
          <div>${line.vn_kv} kV &bull; ${line.length_km} km &bull; ${line.capacity_mva} MVA</div>
          <div>${stateText}</div>
          <div class="text-[10px] text-slate-400 pt-0.5">Click line to toggle in N-k outage</div>
        </div>`,
        { sticky: true, className: "scada-tooltip" }
      );

      polyline.addTo(lineGroup);
    }

    for (const bus of buses) {
      if (!bus.in_service) continue;
      const isBlackout = blackedOutSet.has(bus.bus_id);
      const isIslanded = islandedSet.has(bus.bus_id);
      const shedFrac = simulation?.bus_shed_fraction[bus.bus_id] ?? 0;

      let fillColor = bus.is_boundary ? "#FEBD69" : bus.vn_kv >= 330 ? "#60a5fa" : "#e2e8f0";
      let strokeColor = "#131A22";
      let radius = bus.vn_kv >= 400 ? 7 : bus.vn_kv >= 330 ? 5.5 : 4.2;

      if (bus.has_bess) {
        fillColor = "#34d399";
        strokeColor = "#ffffff";
        radius = 8.5;
      }
      if (isBlackout) {
        fillColor = "#ef4444";
        strokeColor = "#fecaca";
        radius += 1.5;
      } else if (isIslanded) {
        fillColor = "#FEBD69";
        strokeColor = "#131A22";
      }

      const marker = L.circleMarker([bus.lat, bus.lon], {
        radius,
        color: strokeColor,
        weight: bus.has_bess || isBlackout ? 2 : 1.4,
        fillColor,
        fillOpacity: 0.96,
      });

      marker.bindTooltip(
        `<div class="space-y-0.5">
          <div class="font-semibold text-white">${bus.label}</div>
          <div class="text-slate-300 font-mono text-[11px]">${bus.bus_id} (${bus.vn_kv} kV)</div>
          <div>Load: <span class="font-mono">${bus.load_mw.toFixed(1)} MW</span> | Gen: <span class="font-mono">${bus.gen_mw.toFixed(1)} MW</span></div>
          ${bus.has_bess ? '<div class="text-emerald-300 font-semibold">60 MWh / 30 MW BESS Connected</div>' : ""}
          ${simulation && bus.load_mw > 0 ? `<div>Shed: <span class="font-mono text-[#FEBD69]">${(shedFrac * 100).toFixed(1)}%</span></div>` : ""}
        </div>`,
        { className: "scada-tooltip" }
      );

      marker.addTo(busGroup);
    }
  }, [buses, lines, selectedOutages, simulation, activeWaveIdx]);

  useEffect(() => {
    const labelGroup = labelsLayerRef.current;
    if (!labelGroup) return;
    labelGroup.clearLayers();
    if (!showLabels) return;

    for (const bus of buses) {
      if (!bus.in_service) continue;
      const shortName = MAJOR_HUB_LABELS[bus.bus_id];
      if (!shortName) continue;
      const labelText = bus.has_bess ? `${shortName} + BESS` : shortName;
      L.marker([bus.lat, bus.lon], {
        interactive: false,
        opacity: 0,
      })
        .bindTooltip(labelText, {
          permanent: true,
          direction: "right",
          offset: [7, 0],
          className: "substation-label",
        })
        .addTo(labelGroup);
    }
  }, [buses, showLabels]);

  const savedMwh =
    baselineSimulation && simulation
      ? baselineSimulation.mwh_unserved - simulation.mwh_unserved
      : 0;
  const savedPct =
    baselineSimulation && baselineSimulation.mwh_unserved > 0
      ? (savedMwh / baselineSimulation.mwh_unserved) * 100
      : 0;
  const residentsSaved =
    baselineSimulation && simulation
      ? Math.max(0, baselineSimulation.people_affected - simulation.people_affected)
      : 0;

  return (
    <div className="relative h-full w-full overflow-hidden rounded-xl border border-[#37475A] bg-[#131A22] shadow-2xl">
      <div ref={containerRef} className="h-full w-full" />

      {/* Top-Center Live Mitigation Impact HUD */}
      {baselineSimulation && simulation && savedMwh > 0.1 && (
        <div className="pointer-events-none absolute top-3 left-1/2 z-[400] -translate-x-1/2 whitespace-nowrap rounded-full border border-[#FEBD69]/60 bg-[#232F3E]/95 px-4 py-1.5 text-xs shadow-xl backdrop-blur">
          <span className="inline-flex items-center gap-1.5 font-semibold text-[#FEBD69]">
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
            Mitigation Impact: -{savedMwh.toFixed(1)} MWh (-{savedPct.toFixed(0)}%)
            {residentsSaved > 0 && (
              <span className="font-normal text-gray-200">
                &bull; {residentsSaved.toLocaleString()} residents protected
              </span>
            )}
          </span>
        </div>
      )}

      {/* Top-Right Floating Map Controls */}
      <div className="absolute top-3 right-3 z-[400] flex items-center gap-1 rounded-lg border border-[#37475A] bg-[#232F3E]/95 p-1 shadow-xl backdrop-blur">
        <button
          type="button"
          onClick={() => onToggleLabels(!showLabels)}
          title="Toggle hub labels"
          className={`flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-semibold transition ${
            showLabels
              ? "bg-[#FEBD69] text-[#131A22]"
              : "text-slate-300 hover:bg-[#37475A] hover:text-white"
          }`}
        >
          <Tag className="h-3.5 w-3.5" />
          Labels
        </button>
        <button
          type="button"
          onClick={() => onToggleWorldPop(!showWorldPop)}
          title="Toggle WorldPop population overlay"
          className={`flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-semibold transition ${
            showWorldPop
              ? "bg-[#37475A] text-[#FEBD69] ring-1 ring-[#FEBD69]/40"
              : "text-slate-300 hover:bg-[#37475A] hover:text-white"
          }`}
        >
          <Layers className="h-3.5 w-3.5" />
          WorldPop
        </button>
        <button
          type="button"
          onClick={() => onToggleDarkMap(!darkMap)}
          title="Switch map theme"
          className="flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium text-slate-200 transition hover:bg-[#37475A]"
        >
          {darkMap ? <Moon className="h-3.5 w-3.5 text-[#FEBD69]" /> : <Sun className="h-3.5 w-3.5 text-[#FEBD69]" />}
        </button>
        <button
          type="button"
          onClick={() => mapRef.current?.setView([47.15, 28.55], 7)}
          title="Re-center on Moldova"
          className="flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium text-slate-200 transition hover:bg-[#37475A]"
        >
          <Crosshair className="h-3.5 w-3.5" />
        </button>
      </div>

      {/* Bottom-Left Collapsible Legend */}
      <div className="absolute bottom-3 left-3 z-[400] rounded-lg border border-[#37475A] bg-[#232F3E]/95 px-3 py-2 text-[11px] text-slate-200 shadow-xl backdrop-blur">
        <button
          type="button"
          onClick={() => setLegendOpen((o) => !o)}
          className="flex w-full items-center justify-between gap-4 font-semibold uppercase tracking-wider text-[#FEBD69] hover:text-white"
        >
          <span>Grid &amp; WorldPop Legend</span>
          {legendOpen ? <EyeOff className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
        </button>

        {legendOpen && (
          <div className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-slate-200">
            <div className="flex items-center gap-1.5">
              <span className="h-1 w-4 rounded bg-blue-400" />
              <span>Normal (&lt;45%)</span>
            </div>
            <div className="flex items-center gap-1.5">
              <span className="h-1 w-4 rounded bg-emerald-400" />
              <span>Investment Online</span>
            </div>
            <div className="flex items-center gap-1.5">
              <span className="h-1 w-4 rounded bg-[#FEBD69]" />
              <span>High Load / Queued</span>
            </div>
            <div className="flex items-center gap-1.5">
              <span className="h-1 w-4 rounded border-b-2 border-dashed border-rose-500" />
              <span>Tripped / Overload</span>
            </div>
            <div className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-emerald-400 ring-1 ring-white" />
              <span>60 MWh BESS</span>
            </div>
            <div className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#FEBD69]" />
              <span>RO / UA Tie</span>
            </div>
            {showWorldPop && (
              <>
                <div className="flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-sm bg-red-500/80 ring-1 ring-red-300" />
                  <span>Blackout Zone</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-sm bg-[#FEBD69]/70 ring-1 ring-[#FEBD69]" />
                  <span>Islanded Shed</span>
                </div>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
