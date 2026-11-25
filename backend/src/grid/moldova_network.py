"""Moldova high-voltage transmission grid model (pandapower).

Constructs a 36-bus DC-flow-ready representation of Moldova's 400/330/110 kV
transmission backbone, regional 110 kV load centers, and cross-border
interconnections with Romania (ENTSO-E) and Ukraine from public Moldelectrica,
Ministry of Energy, and ENTSO-E figures.

Supports toggleable grid scenarios and strategic investments:
- Operating presets: ``winter_peak``, ``summer_normal``, ``mgres_offline``
- ``vulcanesti_chisinau``: 400 kV Vulcănești–Chișinău line (157 km, 630 MVA)
- ``bess_60mwh``: 30 MW / 60 MWh BESS at Rădeni (Strășeni)
- ``balti_suceava``: planned 400 kV Bălți–Suceava interconnector with Romania
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from math import asin, cos, radians, sin, sqrt
from typing import Any, Literal

import pandapower as pp

ScenarioName = Literal["winter_peak", "summer_normal", "mgres_offline"]


@dataclass(frozen=True)
class GridConfig:
    """Configuration flags for building the Moldova transmission model."""

    scenario: ScenarioName = "winter_peak"
    vulcanesti_chisinau: bool = False
    bess_60mwh: bool = False
    balti_suceava: bool = False
    bess_bus_id: str = "MD_STRASENI_330"
    bess_power_mw: float = 30.0
    bess_energy_mwh: float = 60.0


@dataclass(frozen=True)
class BusSpec:
    """Static definition of a grid bus/substation."""

    bus_id: str
    name: str
    vn_kv: float
    lat: float
    lon: float
    country: Literal["MD", "RO", "UA"]
    region: str
    is_boundary: bool = False
    load_weight: float = 0.0
    population_est: int = 0
    active_by_default: bool = True


# ---------------------------------------------------------------------------
# Bus catalog (36 buses: 5 RO boundary, 3 UA boundary, 28 MD substations)
# ---------------------------------------------------------------------------
BUS_SPECS: tuple[BusSpec, ...] = (
    # Romania (ENTSO-E) boundary nodes
    BusSpec("RO_ISACCEA_400", "Isaccea 400 kV (RO)", 400.0, 45.268, 28.458, "RO", "Romania", is_boundary=True),
    BusSpec("RO_HUSI_110", "Huși 110 kV (RO)", 110.0, 46.674, 28.059, "RO", "Romania", is_boundary=True),
    BusSpec("RO_TUTORA_110", "Țuțora 110 kV (RO)", 110.0, 47.136, 27.794, "RO", "Romania", is_boundary=True),
    BusSpec("RO_STANCA_110", "Stânca 110 kV (RO)", 110.0, 47.826, 27.213, "RO", "Romania", is_boundary=True),
    BusSpec(
        "RO_SUCEAVA_400",
        "Suceava 400 kV (RO)",
        400.0,
        47.651,
        26.255,
        "RO",
        "Romania",
        is_boundary=True,
        active_by_default=False,
    ),
    # Ukraine boundary nodes
    BusSpec("UA_NOVODNISTROVSK_330", "Novodnistrovsk 330 kV (UA)", 330.0, 48.590, 27.456, "UA", "Ukraine", is_boundary=True),
    BusSpec("UA_PODILSK_330", "Podilsk 330 kV (UA)", 330.0, 47.742, 29.535, "UA", "Ukraine", is_boundary=True),
    BusSpec("UA_ARTSYZ_330", "Artsyz 330 kV (UA)", 330.0, 45.995, 29.428, "UA", "Ukraine", is_boundary=True),
    # Moldova 400 / 330 kV backbone substations
    BusSpec("MD_VULCANESTI_400", "Vulcănești 400 kV", 400.0, 45.685, 28.406, "MD", "South"),
    BusSpec("MD_VULCANESTI_330", "Vulcănești 330 kV", 330.0, 45.686, 28.408, "MD", "South"),
    BusSpec(
        "MD_CHISINAU_400",
        "Chișinău 400 kV",
        400.0,
        46.974,
        28.865,
        "MD",
        "Center",
        active_by_default=False,
    ),
    BusSpec("MD_CHISINAU_330", "Chișinău 330 kV", 330.0, 46.975, 28.867, "MD", "Center"),
    BusSpec("MD_MGRES_330", "Cuciurgan (MGRES) 330 kV", 330.0, 46.631, 29.974, "MD", "Left Bank"),
    BusSpec("MD_STRASENI_330", "Strășeni 330 kV", 330.0, 47.143, 28.606, "MD", "Center"),
    BusSpec("MD_BALTI_330", "Bălți 330 kV", 330.0, 47.763, 27.919, "MD", "North"),
    BusSpec(
        "MD_BALTI_400",
        "Bălți 400 kV",
        400.0,
        47.764,
        27.921,
        "MD",
        "North",
        active_by_default=False,
    ),
    BusSpec("MD_RIBNITA_330", "Rîbnița 330 kV", 330.0, 47.768, 29.010, "MD", "Left Bank"),
    # Moldova 110 kV regional load & distribution hubs (weights sum to 1.00)
    BusSpec("MD_CHISINAU_110", "Chișinău 110 kV", 110.0, 46.995, 28.857, "MD", "Center", load_weight=0.389, population_est=720000),
    BusSpec("MD_BALTI_110", "Bălți 110 kV", 110.0, 47.756, 27.926, "MD", "North", load_weight=0.095, population_est=210000),
    BusSpec("MD_ORHEI_110", "Orhei 110 kV", 110.0, 47.383, 28.823, "MD", "Center", load_weight=0.045, population_est=135000),
    BusSpec("MD_UNGHENI_110", "Ungheni 110 kV", 110.0, 47.211, 27.801, "MD", "Center", load_weight=0.042, population_est=125000),
    BusSpec("MD_CAHUL_110", "Cahul 110 kV", 110.0, 45.904, 28.194, "MD", "South", load_weight=0.045, population_est=130000),
    BusSpec("MD_COMRAT_110", "Comrat 110 kV", 110.0, 46.300, 28.656, "MD", "South", load_weight=0.042, population_est=125000),
    BusSpec("MD_HINCESTI_110", "Hîncești 110 kV", 110.0, 46.828, 28.591, "MD", "Center", load_weight=0.036, population_est=115000),
    BusSpec("MD_CAUSENI_110", "Căușeni 110 kV", 110.0, 46.644, 29.410, "MD", "South", load_weight=0.034, population_est=105000),
    BusSpec("MD_CALARASI_110", "Călărași 110 kV", 110.0, 47.255, 28.308, "MD", "Center", load_weight=0.032, population_est=100000),
    BusSpec("MD_EDINET_110", "Edineț 110 kV", 110.0, 48.170, 27.303, "MD", "North", load_weight=0.030, population_est=95000),
    BusSpec("MD_SOROCA_110", "Soroca 110 kV", 110.0, 48.157, 28.285, "MD", "North", load_weight=0.028, population_est=92000),
    BusSpec("MD_DROCHIA_110", "Drochia 110 kV", 110.0, 48.035, 27.812, "MD", "North", load_weight=0.025, population_est=82000),
    BusSpec("MD_FLORESTI_110", "Florești 110 kV", 110.0, 47.891, 28.301, "MD", "North", load_weight=0.024, population_est=80000),
    BusSpec("MD_CIMISLIA_110", "Cimișlia 110 kV", 110.0, 46.525, 28.764, "MD", "South", load_weight=0.022, population_est=72000),
    BusSpec("MD_TARACLIA_110", "Taraclia 110 kV", 110.0, 45.900, 28.669, "MD", "South", load_weight=0.018, population_est=55000),
    BusSpec("MD_VULCANESTI_110", "Vulcănești 110 kV", 110.0, 45.687, 28.404, "MD", "South", load_weight=0.018, population_est=50000),
    BusSpec("MD_REZINA_110", "Rezina 110 kV", 110.0, 47.749, 28.962, "MD", "North", load_weight=0.025, population_est=65000),
    BusSpec("MD_COSTESTI_110", "Costești-Stânca 110 kV", 110.0, 47.855, 27.259, "MD", "North", load_weight=0.015, population_est=45000),
    BusSpec("MD_DUBASARI_110", "Dubăsari 110 kV", 110.0, 47.266, 29.156, "MD", "Left Bank", load_weight=0.035, population_est=95000),
)

# Line electrical characteristics by voltage class (OHL typical values)
LINE_TYPES: dict[str, dict[str, float]] = {
    "400kV_HV": {"r_ohm_per_km": 0.031, "x_ohm_per_km": 0.305, "c_nf_per_km": 11.5, "max_i_ka": 1.15},   # ~800 MVA
    "400kV_VC": {"r_ohm_per_km": 0.031, "x_ohm_per_km": 0.305, "c_nf_per_km": 11.5, "max_i_ka": 0.91},   # 630 MVA (Vulcanesti-Chisinau)
    "330kV_STD": {"r_ohm_per_km": 0.052, "x_ohm_per_km": 0.325, "c_nf_per_km": 11.0, "max_i_ka": 0.875}, # 500 MVA
    "110kV_TRK": {"r_ohm_per_km": 0.120, "x_ohm_per_km": 0.380, "c_nf_per_km": 9.5, "max_i_ka": 0.65},   # 124 MVA heavy 110 kV trunk
    "110kV_STD": {"r_ohm_per_km": 0.160, "x_ohm_per_km": 0.400, "c_nf_per_km": 9.0, "max_i_ka": 0.50},   # 95 MVA standard 110 kV
}

# Scenario totals (MW) calibrated to Moldelectrica / Ministry of Energy public data
SCENARIO_PROFILES: dict[ScenarioName, dict[str, Any]] = {
    "winter_peak": {
        "total_load_mw": 840.0,
        "cet_chisinau_mw": 240.0,
        "cet_nord_mw": 32.0,
        "costesti_mw": 10.0,
        "dubasari_mw": 30.0,
        "mgres_mw": 200.0,
        "res_mw": 70.0,
        "ro_secondary_import_mw": 75.0,
        "ua_import_mw": 60.0,
    },
    "summer_normal": {
        "total_load_mw": 500.0,
        "cet_chisinau_mw": 75.0,
        "cet_nord_mw": 10.0,
        "costesti_mw": 12.0,
        "dubasari_mw": 25.0,
        "mgres_mw": 120.0,
        "res_mw": 160.0,
        "ro_secondary_import_mw": 35.0,
        "ua_import_mw": 30.0,
    },
    "mgres_offline": {
        "total_load_mw": 840.0,
        "cet_chisinau_mw": 265.0,
        "cet_nord_mw": 35.0,
        "costesti_mw": 12.0,
        "dubasari_mw": 30.0,
        "mgres_mw": 0.0,
        "res_mw": 70.0,
        "ro_secondary_import_mw": 90.0,
        "ua_import_mw": 80.0,
    },
}


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float, detour_factor: float = 1.18) -> float:
    """Approximate transmission corridor length (km) from substation coordinates."""
    r_earth_km = 6371.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat / 2.0) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2.0) ** 2
    straight_km = 2.0 * r_earth_km * asin(sqrt(a))
    return max(round(straight_km * detour_factor, 1), 2.0)


def build_moldova_grid(config: GridConfig | None = None) -> pp.pandapowerNet:
    """Build and return a configured ``pandapowerNet`` for Moldova's grid."""
    if config is None:
        config = GridConfig()
    if config.scenario not in SCENARIO_PROFILES:
        raise ValueError(f"Unknown scenario: {config.scenario}")

    profile = SCENARIO_PROFILES[config.scenario]
    net = pp.create_empty_network(name=f"Moldova_Grid_{config.scenario}", sn_mva=100.0)

    bus_idx: dict[str, int] = {}
    spec_by_id: dict[str, BusSpec] = {spec.bus_id: spec for spec in BUS_SPECS}

    # 1. Create buses
    for spec in BUS_SPECS:
        in_service = spec.active_by_default
        if spec.bus_id == "MD_CHISINAU_400":
            in_service = config.vulcanesti_chisinau
        elif spec.bus_id in ("RO_SUCEAVA_400", "MD_BALTI_400"):
            in_service = config.balti_suceava

        idx = pp.create_bus(
            net,
            vn_kv=spec.vn_kv,
            name=spec.bus_id,
            in_service=in_service,
            geodata=(spec.lon, spec.lat),
            type="b",
        )
        bus_idx[spec.bus_id] = idx

    # Store clean metadata columns on net.bus for downstream geo/API use
    net.bus["label"] = [spec_by_id[name].name for name in net.bus["name"]]
    net.bus["country"] = [spec_by_id[name].country for name in net.bus["name"]]
    net.bus["region"] = [spec_by_id[name].region for name in net.bus["name"]]
    net.bus["is_boundary"] = [spec_by_id[name].is_boundary for name in net.bus["name"]]
    net.bus["lat"] = [spec_by_id[name].lat for name in net.bus["name"]]
    net.bus["lon"] = [spec_by_id[name].lon for name in net.bus["name"]]
    net.bus["population_est"] = [spec_by_id[name].population_est for name in net.bus["name"]]

    def add_line(
        line_name: str,
        from_id: str,
        to_id: str,
        line_type: str,
        length_km: float | None = None,
        in_service: bool = True,
        parallel: int = 1,
    ) -> None:
        from_spec = spec_by_id[from_id]
        to_spec = spec_by_id[to_id]
        if from_spec.vn_kv != to_spec.vn_kv:
            raise ValueError(
                f"Voltage mismatch on line {line_name}: {from_id} ({from_spec.vn_kv} kV) "
                f"vs {to_id} ({to_spec.vn_kv} kV)"
            )
        params = LINE_TYPES[line_type]
        dist_km = length_km if length_km is not None else _haversine_km(
            from_spec.lat, from_spec.lon, to_spec.lat, to_spec.lon
        )
        pp.create_line_from_parameters(
            net,
            from_bus=bus_idx[from_id],
            to_bus=bus_idx[to_id],
            length_km=dist_km,
            r_ohm_per_km=params["r_ohm_per_km"],
            x_ohm_per_km=params["x_ohm_per_km"],
            c_nf_per_km=params["c_nf_per_km"],
            max_i_ka=params["max_i_ka"],
            name=line_name,
            in_service=in_service,
            parallel=parallel,
        )

    def add_trafo(
        trafo_name: str,
        hv_id: str,
        lv_id: str,
        sn_mva: float,
        vk_percent: float = 11.0,
        vkr_percent: float = 0.30,
        in_service: bool = True,
    ) -> None:
        hv_spec = spec_by_id[hv_id]
        lv_spec = spec_by_id[lv_id]
        pp.create_transformer_from_parameters(
            net,
            hv_bus=bus_idx[hv_id],
            lv_bus=bus_idx[lv_id],
            sn_mva=sn_mva,
            vn_hv_kv=hv_spec.vn_kv,
            vn_lv_kv=lv_spec.vn_kv,
            vkr_percent=vkr_percent,
            vk_percent=vk_percent,
            pfe_kw=90.0,
            i0_percent=0.20,
            shift_degree=0.0,
            name=trafo_name,
            in_service=in_service,
        )

    # 2. 400 kV interconnections and strategic corridors
    add_line("L_ISACCEA_VULCANESTI_400", "RO_ISACCEA_400", "MD_VULCANESTI_400", "400kV_HV")
    add_line(
        "L_VULCANESTI_CHISINAU_400",
        "MD_VULCANESTI_400",
        "MD_CHISINAU_400",
        "400kV_VC",
        length_km=157.0,
        in_service=config.vulcanesti_chisinau,
    )
    add_line(
        "L_SUCEAVA_BALTI_400",
        "RO_SUCEAVA_400",
        "MD_BALTI_400",
        "400kV_VC",
        length_km=126.0,
        in_service=config.balti_suceava,
    )

    # 3. 330 kV backbone & Ukraine interconnections
    add_line("L_VULCANESTI_MGRES_330", "MD_VULCANESTI_330", "MD_MGRES_330", "330kV_STD")
    add_line("L_VULCANESTI_ARTSYZ_330", "MD_VULCANESTI_330", "UA_ARTSYZ_330", "330kV_STD")
    add_line("L_MGRES_ARTSYZ_330", "MD_MGRES_330", "UA_ARTSYZ_330", "330kV_STD")
    add_line("L_MGRES_CHISINAU_330_1", "MD_MGRES_330", "MD_CHISINAU_330", "330kV_STD")
    add_line("L_MGRES_CHISINAU_330_2", "MD_MGRES_330", "MD_CHISINAU_330", "330kV_STD")
    add_line("L_CHISINAU_STRASENI_330", "MD_CHISINAU_330", "MD_STRASENI_330", "330kV_STD")
    add_line("L_STRASENI_BALTI_330", "MD_STRASENI_330", "MD_BALTI_330", "330kV_STD")
    add_line("L_MGRES_RIBNITA_330", "MD_MGRES_330", "MD_RIBNITA_330", "330kV_STD")
    add_line("L_RIBNITA_BALTI_330", "MD_RIBNITA_330", "MD_BALTI_330", "330kV_STD")
    add_line("L_RIBNITA_PODILSK_330", "MD_RIBNITA_330", "UA_PODILSK_330", "330kV_STD")
    add_line("L_BALTI_NOVODNISTROVSK_330", "MD_BALTI_330", "UA_NOVODNISTROVSK_330", "330kV_STD")

    # 4. Autotransformers & 330/110 kV step-down substations
    add_trafo("T_VULCANESTI_400_330", "MD_VULCANESTI_400", "MD_VULCANESTI_330", sn_mva=630.0, vk_percent=10.5)
    add_trafo("T_VULCANESTI_330_110", "MD_VULCANESTI_330", "MD_VULCANESTI_110", sn_mva=200.0)
    add_trafo(
        "T_CHISINAU_400_330",
        "MD_CHISINAU_400",
        "MD_CHISINAU_330",
        sn_mva=630.0,
        vk_percent=10.5,
        in_service=config.vulcanesti_chisinau,
    )
    add_trafo("T_CHISINAU_330_110_1", "MD_CHISINAU_330", "MD_CHISINAU_110", sn_mva=250.0)
    add_trafo("T_CHISINAU_330_110_2", "MD_CHISINAU_330", "MD_CHISINAU_110", sn_mva=250.0)
    add_trafo("T_STRASENI_330_110", "MD_STRASENI_330", "MD_CALARASI_110", sn_mva=200.0)
    add_trafo("T_MGRES_330_110", "MD_MGRES_330", "MD_CAUSENI_110", sn_mva=200.0)
    add_trafo("T_DUBASARI_330_110", "MD_MGRES_330", "MD_DUBASARI_110", sn_mva=160.0)
    add_trafo("T_RIBNITA_330_110", "MD_RIBNITA_330", "MD_REZINA_110", sn_mva=200.0)
    add_trafo("T_BALTI_330_110_1", "MD_BALTI_330", "MD_BALTI_110", sn_mva=200.0)
    add_trafo("T_BALTI_330_110_2", "MD_BALTI_330", "MD_BALTI_110", sn_mva=200.0)
    add_trafo(
        "T_BALTI_400_330",
        "MD_BALTI_400",
        "MD_BALTI_330",
        sn_mva=600.0,
        vk_percent=10.5,
        in_service=config.balti_suceava,
    )

    # 5. 110 kV regional meshed network + 110 kV Romanian cross-border ties
    # South loop
    add_line("L_VULCANESTI_CAHUL_110", "MD_VULCANESTI_110", "MD_CAHUL_110", "110kV_STD")
    add_line("L_VULCANESTI_TARACLIA_110", "MD_VULCANESTI_110", "MD_TARACLIA_110", "110kV_STD")
    add_line("L_CAHUL_COMRAT_110", "MD_CAHUL_110", "MD_COMRAT_110", "110kV_STD")
    add_line("L_TARACLIA_COMRAT_110", "MD_TARACLIA_110", "MD_COMRAT_110", "110kV_STD")
    add_line("L_COMRAT_CIMISLIA_110", "MD_COMRAT_110", "MD_CIMISLIA_110", "110kV_STD")
    add_line("L_CIMISLIA_CAUSENI_110", "MD_CIMISLIA_110", "MD_CAUSENI_110", "110kV_STD")
    add_line("L_CIMISLIA_HINCESTI_110", "MD_CIMISLIA_110", "MD_HINCESTI_110", "110kV_STD")
    add_line("L_CAUSENI_CHISINAU_110", "MD_CAUSENI_110", "MD_CHISINAU_110", "110kV_TRK")

    # Center mesh & RO 110 kV ties
    add_line("L_HINCESTI_CHISINAU_110", "MD_HINCESTI_110", "MD_CHISINAU_110", "110kV_TRK")
    add_line("L_RO_HUSI_HINCESTI_110", "RO_HUSI_110", "MD_HINCESTI_110", "110kV_STD")
    add_line("L_HINCESTI_CALARASI_110", "MD_HINCESTI_110", "MD_CALARASI_110", "110kV_STD")
    add_line("L_CALARASI_CHISINAU_110", "MD_CALARASI_110", "MD_CHISINAU_110", "110kV_TRK")
    add_line("L_CALARASI_UNGHENI_110", "MD_CALARASI_110", "MD_UNGHENI_110", "110kV_STD")
    add_line("L_RO_TUTORA_UNGHENI_110", "RO_TUTORA_110", "MD_UNGHENI_110", "110kV_STD")
    add_line("L_CHISINAU_ORHEI_110", "MD_CHISINAU_110", "MD_ORHEI_110", "110kV_TRK")
    add_line("L_ORHEI_DUBASARI_110", "MD_ORHEI_110", "MD_DUBASARI_110", "110kV_STD")
    add_line("L_DUBASARI_CHISINAU_110", "MD_DUBASARI_110", "MD_CHISINAU_110", "110kV_TRK")

    # North mesh & RO Stanca tie
    add_line("L_ORHEI_REZINA_110", "MD_ORHEI_110", "MD_REZINA_110", "110kV_STD")
    add_line("L_REZINA_FLORESTI_110", "MD_REZINA_110", "MD_FLORESTI_110", "110kV_STD")
    add_line("L_FLORESTI_BALTI_110", "MD_FLORESTI_110", "MD_BALTI_110", "110kV_TRK")
    add_line("L_FLORESTI_SOROCA_110", "MD_FLORESTI_110", "MD_SOROCA_110", "110kV_STD")
    add_line("L_SOROCA_DROCHIA_110", "MD_SOROCA_110", "MD_DROCHIA_110", "110kV_STD")
    add_line("L_DROCHIA_BALTI_110", "MD_DROCHIA_110", "MD_BALTI_110", "110kV_TRK")
    add_line("L_DROCHIA_EDINET_110", "MD_DROCHIA_110", "MD_EDINET_110", "110kV_STD")
    add_line("L_EDINET_COSTESTI_110", "MD_EDINET_110", "MD_COSTESTI_110", "110kV_STD")
    add_line("L_COSTESTI_BALTI_110", "MD_COSTESTI_110", "MD_BALTI_110", "110kV_STD")
    add_line("L_RO_STANCA_COSTESTI_110", "RO_STANCA_110", "MD_COSTESTI_110", "110kV_STD")
    add_line("L_UNGHENI_BALTI_110", "MD_UNGHENI_110", "MD_BALTI_110", "110kV_STD")

    # 6. Primary ENTSO-E slack + bounded secondary cross-border imports
    pp.create_ext_grid(net, bus=bus_idx["RO_ISACCEA_400"], vm_pu=1.0, name="EXT_RO_ISACCEA_400")

    # Secondary RO/UA boundary injections (modeled as controllable sgen with max_p_mw limits)
    ro_sec = profile["ro_secondary_import_mw"]
    pp.create_sgen(net, bus=bus_idx["RO_HUSI_110"], p_mw=ro_sec * 0.40, max_p_mw=70.0, min_p_mw=0.0, name="IMP_RO_HUSI_110")
    pp.create_sgen(net, bus=bus_idx["RO_TUTORA_110"], p_mw=ro_sec * 0.35, max_p_mw=70.0, min_p_mw=0.0, name="IMP_RO_TUTORA_110")
    pp.create_sgen(net, bus=bus_idx["RO_STANCA_110"], p_mw=ro_sec * 0.25, max_p_mw=60.0, min_p_mw=0.0, name="IMP_RO_STANCA_110")
    if config.balti_suceava:
        pp.create_sgen(net, bus=bus_idx["RO_SUCEAVA_400"], p_mw=180.0, max_p_mw=450.0, min_p_mw=0.0, name="IMP_RO_SUCEAVA_400")

    ua_imp = profile["ua_import_mw"]
    pp.create_sgen(net, bus=bus_idx["UA_NOVODNISTROVSK_330"], p_mw=ua_imp * 0.50, max_p_mw=250.0, min_p_mw=0.0, name="IMP_UA_NOVODNISTROVSK")
    pp.create_sgen(net, bus=bus_idx["UA_PODILSK_330"], p_mw=ua_imp * 0.25, max_p_mw=150.0, min_p_mw=0.0, name="IMP_UA_PODILSK")
    pp.create_sgen(net, bus=bus_idx["UA_ARTSYZ_330"], p_mw=ua_imp * 0.25, max_p_mw=150.0, min_p_mw=0.0, name="IMP_UA_ARTSYZ")

    # 7. Domestic Moldovan generation
    pp.create_sgen(net, bus=bus_idx["MD_CHISINAU_110"], p_mw=profile["cet_chisinau_mw"], max_p_mw=324.0, min_p_mw=0.0, name="GEN_TERMOELECTRICA")
    pp.create_sgen(net, bus=bus_idx["MD_BALTI_110"], p_mw=profile["cet_nord_mw"], max_p_mw=37.4, min_p_mw=0.0, name="GEN_CET_NORD")
    pp.create_sgen(net, bus=bus_idx["MD_COSTESTI_110"], p_mw=profile["costesti_mw"], max_p_mw=16.0, min_p_mw=0.0, name="GEN_COSTESTI_HPP")
    pp.create_sgen(net, bus=bus_idx["MD_DUBASARI_110"], p_mw=profile["dubasari_mw"], max_p_mw=48.0, min_p_mw=0.0, name="GEN_DUBASARI_HPP")

    mgres_in_service = config.scenario != "mgres_offline" and profile["mgres_mw"] > 0.0
    pp.create_sgen(
        net,
        bus=bus_idx["MD_MGRES_330"],
        p_mw=profile["mgres_mw"],
        max_p_mw=800.0,
        min_p_mw=0.0,
        in_service=mgres_in_service,
        name="GEN_MGRES",
    )

    # Distributed renewables (solar/wind)
    res_mw = profile["res_mw"]
    pp.create_sgen(net, bus=bus_idx["MD_COMRAT_110"], p_mw=res_mw * 0.30, max_p_mw=120.0, min_p_mw=0.0, name="GEN_RES_COMRAT")
    pp.create_sgen(net, bus=bus_idx["MD_CAHUL_110"], p_mw=res_mw * 0.25, max_p_mw=100.0, min_p_mw=0.0, name="GEN_RES_CAHUL")
    pp.create_sgen(net, bus=bus_idx["MD_BALTI_110"], p_mw=res_mw * 0.25, max_p_mw=100.0, min_p_mw=0.0, name="GEN_RES_BALTI")
    pp.create_sgen(net, bus=bus_idx["MD_ORHEI_110"], p_mw=res_mw * 0.20, max_p_mw=80.0, min_p_mw=0.0, name="GEN_RES_ORHEI")

    # 8. Regional loads (110 kV buses)
    total_load_mw = profile["total_load_mw"]
    for spec in BUS_SPECS:
        if spec.load_weight > 0.0:
            p_mw = round(total_load_mw * spec.load_weight, 2)
            pp.create_load(
                net,
                bus=bus_idx[spec.bus_id],
                p_mw=p_mw,
                q_mvar=round(p_mw * 0.25, 2),
                name=f"LOAD_{spec.bus_id}",
            )

    # 9. Optional 60 MWh / 30 MW BESS at Rădeni / Strășeni (standby at N-0)
    if config.bess_60mwh:
        if config.bess_bus_id not in bus_idx:
            raise ValueError(f"Invalid bess_bus_id: {config.bess_bus_id}")
        pp.create_storage(
            net,
            bus=bus_idx[config.bess_bus_id],
            p_mw=0.0,
            max_e_mwh=config.bess_energy_mwh,
            soc_percent=100.0,
            min_e_mwh=0.0,
            max_p_mw=config.bess_power_mw,
            min_p_mw=-config.bess_power_mw,
            name="BESS_RADENI_60MWH",
        )

    net.moldova_meta = {
        "config": asdict(config),
        "bus_idx": bus_idx,
        "slack_max_p_mw": 800.0,
    }
    return net


def summarize_base_case(config: GridConfig | None = None) -> dict[str, Any]:
    """Build the grid, solve N-0 DC power flow, and return key summary metrics."""
    net = build_moldova_grid(config)
    pp.rundcpp(net)

    active_lines = net.line[net.line["in_service"]]
    active_trafos = net.trafo[net.trafo["in_service"]]
    line_res = net.res_line.loc[active_lines.index].copy()
    line_res["name"] = active_lines["name"]
    line_res = line_res.sort_values("loading_percent", ascending=False)

    trafo_res = net.res_trafo.loc[active_trafos.index].copy()
    trafo_res["name"] = active_trafos["name"]

    active_sgen = net.sgen[net.sgen["in_service"]]
    domestic_gen = active_sgen[~active_sgen["name"].str.startswith("IMP_")]["p_mw"].sum()
    secondary_imports = active_sgen[active_sgen["name"].str.startswith("IMP_")]["p_mw"].sum()
    slack_import = float(net.res_ext_grid["p_mw"].sum())

    top_lines = [
        {
            "name": str(row["name"]),
            "p_from_mw": round(float(row["p_from_mw"]), 2),
            "loading_percent": round(float(row["loading_percent"]), 2),
        }
        for _, row in line_res.head(5).iterrows()
    ]

    mgres_chisinau = line_res[line_res["name"].str.startswith("L_MGRES_CHISINAU")]
    mgres_chisinau_loading = (
        round(float(mgres_chisinau["loading_percent"].max()), 2)
        if not mgres_chisinau.empty
        else 0.0
    )

    return {
        "scenario": net.moldova_meta["config"]["scenario"],
        "vulcanesti_chisinau": net.moldova_meta["config"]["vulcanesti_chisinau"],
        "bess_60mwh": net.moldova_meta["config"]["bess_60mwh"],
        "balti_suceava": net.moldova_meta["config"]["balti_suceava"],
        "total_buses": int(len(net.bus)),
        "active_buses": int(net.bus["in_service"].sum()),
        "active_lines": int(len(active_lines)),
        "active_trafos": int(len(active_trafos)),
        "total_load_mw": round(float(net.load["p_mw"].sum()), 2),
        "domestic_gen_mw": round(float(domestic_gen), 2),
        "ro_ua_import_mw": round(float(slack_import + secondary_imports), 2),
        "isaccea_slack_mw": round(slack_import, 2),
        "max_line_loading_pct": round(float(line_res["loading_percent"].max()), 2),
        "max_trafo_loading_pct": round(float(trafo_res["loading_percent"].max()), 2),
        "mgres_chisinau_loading_pct": mgres_chisinau_loading,
        "top_loaded_lines": top_lines,
    }
