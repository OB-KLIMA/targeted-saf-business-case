"""Contrail impact of the business-jet flights leaving an airport, from EUROCONTROL data.

``notebooks/eurocontrol_flights.ipynb`` walks through it on one day. The script reads
the EUROCONTROL ADRR flights that left ``AIRPORT`` over the days from the PIAF data lake,
and logs their count per day, their aircraft types and destinations. For each day, it runs
the actual trajectories through CoCiP (pycontrails) on ERA5, burning Jet A-1 and again
burning each blend of ``SAF_BLENDS_PCT`` % SAF, logs the energy forcing, its CO2 equivalent,
the CO2 emitted and the nvPM emission indices averaged over the cruise per flight, and
saves a map of the trajectories to ``plots/original_meem/``. The results per flight of every
day go to a single CSV in ``output/original_meem/``, written again after each day. Run again
with the same arguments, the script skips the days already in that CSV, so a job stopped by
its time limit resumes where it was.

Run with ``uv run python scripts/eurocontrol_flights.py --start 2025-01-01 --days 10``; the
Slurm jobs of ``scripts/slurm/`` run it on the cluster. ``--weather cds`` reads ERA5 from
the Copernicus Climate Data Store rather than Google's ARCO-ERA5. Needs the data lake's S3
credentials, and for the CDS ``CDSAPI_URL`` and ``CDSAPI_KEY``, in ``.env`` (see
``.env.example``).

Assumptions
-----------
- Weather: ERA5 reanalysis on model levels, cut to the area of all the trajectories of the
  run and 10 degrees around, interpolated to pycontrails' default pressure levels (20,000
  to 50,000 ft), and the top-of-atmosphere radiation fluxes on a single level, over each
  day and the next one. The first run downloads it from ARCO-ERA5, the reanalysis
  regridded to 0.25 degrees on Google Cloud Storage, or from the Copernicus Climate Data
  Store, which takes longer; pycontrails caches it. With ``--drop-weather``, the script
  deletes each date once no day left in the run needs it: over long-haul flights, the area
  covers half the globe, some 8 GB a date.
- Humidity: bias-corrected by histogram matching to IAGOS, in its version for ERA5
  reanalysis on model levels.
- CoCiP: standard parameters, except a 5 min integration step (30 min by default).
- Aircraft performance: the Poll-Schumann model has a single business jet, the Gulfstream
  G550 (``GLF5``, 41 t maximum take-off mass). Each business jet flies as the model's type
  nearest in maximum take-off mass: ``GLF5`` from about 30 t, otherwise the Embraer 135
  (``E135``, 20 t). Light jets are then heavier than they are, which overstates their fuel
  burn, and three-engine jets fly with two engines. The emissions keep the engines of the
  actual type. Types without a proxy are left out. With ``--scale-stand-ins``, the jets
  under 30 t fly instead with their published masses, wing, engines and limits, and the
  others with their number of engines (see ``business_jets.py``); the results go to
  ``scaled_meem/`` in ``output/`` and ``plots/``.
- Fuel burnt below the weather's lowest level, some 20,000 ft: from the temperature of the
  standard atmosphere, without wind.
- Soot: the nvPM emission indices come from the ICAO emissions databank, brought to cruise by
  MEEM2, which pycontrails holds as experimental. With ``--meem off``, they come from its
  default, the T4/T2 method, and the results go to ``original/``, or ``scaled/`` with
  ``--scale-stand-ins``. ``--meem both`` runs both methods on the weather of each day.
  Engines without data have a constant index either way.
- Ice crystals surviving the sinking of the aircraft's wake: as large a share of their number
  as of the ice mass. With ``--unterstrasser``, the share also depends on how many crystals
  form, after large-eddy simulations, which pycontrails holds as experimental; the results go
  to subfolders ending in ``_unterstrasser``.
- Trajectories are resampled to a point a minute, as pycontrails expects; of points at the
  same time, the first is kept.
- SAF: pycontrails' blend with Jet A-1, of more hydrogen and energy per kg, so more water
  vapour, fewer soot particles and less fuel burnt. Its CO2 per kg of fuel is that of Jet
  A-1: the CO2 columns count the CO2 out of the engine, not the life-cycle saving of SAF.
- Contrail CO2 equivalent: ``EFFICACY * EF / (A_earth * year) / AGWP100_CO2``, the energy
  forcing spread over the globe and a year (W m-2 yr), weighed by the climate efficacy of
  contrail cirrus, and divided by the absolute global warming potential of CO2 over 100
  years.
"""

import argparse
import dataclasses
import datetime as dt
import logging
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from business_jets import business_jet_params
from dotenv import load_dotenv
from piaf_datalake.client import traffic
from pycontrails import Flight, MetDataset, SAFBlend
from pycontrails.core.cache import DiskCacheStore
from pycontrails.core.flight import FlightPhase
from pycontrails.datalib.ecmwf import ERA5, ERA5ARCO, ERA5ModelLevel
from pycontrails.datalib.ecmwf.arco_era5 import open_arco_era5_model_level_data
from pycontrails.models.cocip import Cocip
from pycontrails.models.emissions import Emissions
from pycontrails.models.humidity_scaling import HistogramMatching
from pycontrails.models.ps_model import PSFlight
from pycontrails.physics import constants, jet


if TYPE_CHECKING:
    from pycontrails.datalib.ecmwf.common import ECMWFAPI


AIRPORT = "LFPB"  # Paris-Le Bourget

LONG_KM = 500  # flights flown over this distance get their own top destinations
NM_TO_KM = 1.852
TOP = 15  # rows of the top aircraft types and destinations
PERCENT = 100
FT_PER_FLIGHT_LEVEL = 100.0

# The Poll-Schumann type each business jet flies as, nearest in maximum take-off mass.
PS_PROXY = {
    # 30 t and more: Gulfstream G550
    **dict.fromkeys(
        ["GLF4", "GLF6", "GA5C", "GA6C", "GA7C", "GA8C", "GLEX", "GL5T", "GL6T", "GL7T", "GL8T"],
        "GLF5",
    ),
    **dict.fromkeys(["FA6X", "FA7X", "FA8X"], "GLF5"),
    # under 30 t: Embraer 135
    **dict.fromkeys(
        ["F900", "F2TH", "FA50", "CL30", "CL35", "CL60", "E35L", "E545", "E550", "G280"],
        "E135",
    ),
    **dict.fromkeys(
        ["C700", "C750", "C680", "C68A", "C560", "C56X", "H25B", "LJ45", "LJ60", "LJ75"],
        "E135",
    ),
    **dict.fromkeys(["C510", "C525", "C25A", "C25B", "C25C", "E50P", "E55P", "PC24"], "E135"),
}

# SAF shares of the blends of the runs after Jet A-1's.
SAF_BLENDS_PCT = (5.0, 30.0, 50.0, 70.0, 100.0)
# Tag of the columns of each run, in a column name before its unit.
FUEL_TAGS = ("", *(f" saf{pct:g}" for pct in SAF_BLENDS_PCT))
MG_PER_KG = 1e6

MARGIN_DEG = 10  # around the trajectories, for the contrails to drift
# Model levels 60 to 100 (98 to 590 hPa at standard surface pressure) hold the default
# pressure levels, 121 to 451 hPa, wherever the surface is below about 3000 m.
MODEL_LEVELS = list(range(60, 101))

# CO2 equivalent of the energy forcing: the climate efficacy of contrail cirrus, and the
# absolute global warming potential of CO2 over 100 years.
EFFICACY = 0.42
AGWP100_CO2 = 8.16e-14  # W m-2 kg(CO2)-1 yr
KG_PER_T = 1000.0
TOP_IMPACT = 20  # flights of largest energy forcing logged

HIGHLIGHT_CO2E_T = 10.0  # trajectories over this contrail CO2e are drawn in colour
PLOTS = Path(__file__).resolve().parents[1] / "plots"
PLOT_DPI = 150
OUTPUT = Path(__file__).resolve().parents[1] / "output"
# Subfolders of the results, without and with --scale-stand-ins, and their suffix with MEEM2.
ORIGINAL = "original"
SCALED = "scaled"
MEEM_SUFFIX = "_meem"
UNTERSTRASSER_SUFFIX = "_unterstrasser"  # with --unterstrasser, after that of MEEM2
# Whether MEEM2 gives the nvPM emissions, in each run of a day, by the value of --meem.
MEEM_RUNS = {"off": (False,), "only": (True,), "both": (False, True)}

LOG = logging.getLogger(__name__)


class Weather(StrEnum):
    """Where ERA5 comes from."""

    CDS = "cds"  # Copernicus Climate Data Store
    ARCO = "arco"  # Google's analysis-ready, cloud-optimised ERA5


class RegionalERA5ModelLevel(ERA5ModelLevel):
    """ERA5 on model levels over an area, a few hours a request.

    Global fields would not fit on disk, and the CDS refuses a request of too many fields
    (variables x levels x hours), which pycontrails would send a month at a time.

    Parameters
    ----------
    *args, **kwargs
        Those of `ERA5ModelLevel`.
    area
        North, west, south and east edges, in degrees.
    hours_per_request
        Hours per request; a divisor of 24, so that no request spans two dates: MARS would
        return every hour asked on every date asked.
    """

    def __init__(
        self,
        *args: Any,
        area: tuple[float, float, float, float],
        hours_per_request: int = 6,
        **kwargs: Any,
    ) -> None:
        self.area = area
        self.hours_per_request = hours_per_request
        super().__init__(*args, **kwargs)

    def _mars_request_base(self, times: list[dt.datetime]) -> dict[str, str]:
        request = super()._mars_request_base(times)
        request["area"] = "/".join(str(edge) for edge in self.area)
        return request

    def download_dataset(self, times: list[dt.datetime]) -> None:
        """Download ``times`` in requests of ``hours_per_request`` hours."""
        times = sorted(times)
        for first in range(0, len(times), self.hours_per_request):
            self._download_convert_cache_handler(times[first : first + self.hours_per_request])

    def _set_cds(self) -> None:
        # pycontrails downloads in threads whose errors it drops, then fails on the missing
        # file: log the CDS error first.
        super()._set_cds()
        retrieve = self.cds.retrieve

        def retrieve_or_log(*args: Any) -> Any:
            try:
                return retrieve(*args)
            except Exception:
                LOG.exception("CDS request failed")
                raise

        self.cds.retrieve = retrieve_or_log


class RegionalERA5ARCO(ERA5ARCO):
    """ARCO-ERA5 on pressure levels, cached over an area.

    ARCO-ERA5 is read globally, but only ``area`` is kept on disk, as with the CDS.

    Parameters
    ----------
    *args, **kwargs
        Those of `ERA5ARCO`.
    area
        North, west, south and east edges, in degrees.
    """

    def __init__(self, *args: Any, area: tuple[float, float, float, float], **kwargs: Any) -> None:
        self.area = area
        super().__init__(*args, **kwargs)

    def download_dataset(self, times: list[dt.datetime]) -> None:
        """Interpolate ``times`` to the pressure levels and cache them over ``area``."""
        if not times:
            return
        north, west, south, east = self.area
        ds = open_arco_era5_model_level_data(times, self.variables, self.pressure_levels)
        self.cache_dataset(ds.sel(longitude=slice(west, east), latitude=slice(south, north)))


def read_departures(start: dt.datetime, end: dt.datetime) -> pd.DataFrame:
    """Read the flights that left ``AIRPORT`` between two times.

    Parameters
    ----------
    start, end
        Window (UTC) of the filed off-block time, ``start`` included, ``end`` excluded.

    Returns
    -------
    pandas.DataFrame
        One row per flight, with the ADRR columns the script uses.
    """
    rows = traffic(
        "ectl-adrr",
        "flights",
        start,
        end,
        columns=[
            "ectrl_id",
            "adep",
            "ades",
            "filed_off_block_time",
            "ac_type",
            "ac_operator",
            "actual_distance_flown_nm",
        ],
    ).to_pandas()
    return rows[rows["adep"] == AIRPORT].reset_index(drop=True)


def counts_with_share(codes: pd.Series, total: int) -> pd.DataFrame:
    """Count the ``TOP`` most frequent codes, with their share of the flights.

    The codes are categorical (dictionaries in the lake): the categories with no flight
    are dropped.

    Parameters
    ----------
    codes
        A code per flight, such as the aircraft type or the destination.
    total
        Number of flights the shares are of.

    Returns
    -------
    pandas.DataFrame
        ``flights`` and ``share (%)`` per code, the most frequent first.
    """
    counts = codes.value_counts()
    counts = counts[counts > 0]
    shares = (PERCENT * counts / total).round(1)
    return pd.DataFrame({"flights": counts, "share (%)": shares}).head(TOP)


def log_summary(flights: pd.DataFrame, period: str) -> None:
    """Log the departures per day, by aircraft type and by destination.

    Parameters
    ----------
    flights
        The departures, from `read_departures`.
    period
        The period they cover, for the log.
    """
    per_day = (
        flights.groupby(flights["filed_off_block_time"].dt.strftime("%Y-%m-%d"))
        .size()
        .rename_axis("day")
        .rename("flights")
    )
    LOG.info(
        "%d flights left %s %s, of %d aircraft types\n%s\n\n%s\n",
        len(flights),
        AIRPORT,
        period,
        (flights["ac_type"].value_counts() > 0).sum(),
        per_day.to_frame().T.to_string(),
        counts_with_share(flights["ac_type"], len(flights)).to_string(),
    )
    long_flights = flights[flights["actual_distance_flown_nm"] * NM_TO_KM > LONG_KM]
    for departures, label in ((flights, "flights"), (long_flights, f"flights over {LONG_KM} km")):
        LOG.info(
            "%d destinations of the %d %s from %s %s\n%s\n",
            (departures["ades"].value_counts() > 0).sum(),
            len(departures),
            label,
            AIRPORT,
            period,
            counts_with_share(departures["ades"], len(departures)).to_string(),
        )


def read_trajectories(flights: pd.DataFrame, start: dt.datetime, end: dt.datetime) -> pd.DataFrame:
    """Read the actual trajectory points of the flights.

    The window is on the time over each point, so it runs a day past ``end`` to hold the
    flights that land the next day.

    Parameters
    ----------
    flights
        The departures, from `read_departures`.
    start, end
        The window of their departures.

    Returns
    -------
    pandas.DataFrame
        One row per trajectory point.
    """
    points = traffic(
        "ectl-adrr",
        "points_actual",
        start,
        end + dt.timedelta(days=1),
        flight_ids=flights["ectrl_id"].tolist(),
        columns=[
            "ectrl_id",
            "sequence_number",
            "time_over",
            "flight_level",
            "latitude",
            "longitude",
        ],
    ).to_pandas()
    LOG.info(
        "%d flights, %d with an actual trajectory", len(flights), points["ectrl_id"].nunique()
    )
    return points


def aircraft_performance(*, scale_stand_ins: bool) -> PSFlight:
    """Return the Poll-Schumann model, extended to business jets.

    Parameters
    ----------
    scale_stand_ins
        Whether business jets fly with their own specifications, from `business_jet_params`,
        instead of as their ``PS_PROXY``.

    Returns
    -------
    pycontrails.models.ps_model.PSFlight
        The aircraft performance model.
    """
    # The weather starts at some 20,000 ft: without these, the fuel burnt below is left out.
    performance = PSFlight(
        fill_low_altitude_with_isa_temperature=True, fill_low_altitude_with_zero_wind=True
    )
    jets = business_jet_params() if scale_stand_ins else {}
    performance.aircraft_engine_params = {**performance.aircraft_engine_params, **jets}
    # Copies: pycontrails shares these dictionaries between its models.
    proxies = {ac_type: proxy for ac_type, proxy in PS_PROXY.items() if ac_type not in jets}
    performance.synonym_dict = {**performance.synonym_dict, **proxies}
    return performance


def build_fleet(
    day_flights: pd.DataFrame, points: pd.DataFrame, performance: PSFlight
) -> list[Flight]:
    """Turn the trajectories into pycontrails flights, those of a type with a proxy only.

    Parameters
    ----------
    day_flights
        The departures of a day.
    points
        Their trajectory points, from `read_trajectories`.
    performance
        The aircraft performance model, from `aircraft_performance`.

    Returns
    -------
    list[pycontrails.Flight]
        A flight per trajectory of at least two points, resampled to a point a minute.
    """
    ac_types = day_flights.set_index("ectrl_id")["ac_type"].astype(str)
    day_points = points[points["ectrl_id"].isin(ac_types.index)]
    fleet, left_out = [], []
    for ectrl_id, track in day_points.sort_values("sequence_number").groupby("ectrl_id"):
        ac_type = ac_types[ectrl_id]
        if len(track) < 2 or not performance.check_aircraft_type_availability(
            ac_type, raise_error=False
        ):
            left_out.append(ac_type)
            continue
        flight = Flight(
            longitude=track["longitude"].to_numpy(),
            latitude=track["latitude"].to_numpy(),
            altitude_ft=FT_PER_FLIGHT_LEVEL * track["flight_level"].to_numpy(),
            time=track["time_over"].dt.tz_localize(None).to_numpy(),
            attrs={"flight_id": int(ectrl_id), "aircraft_type": ac_type},
            # A few trajectories repeat a time, which resampling refuses: the first point stays.
            drop_duplicated_times=True,
        )
        fleet.append(flight.resample_and_fill("1min"))
    LOG.info(
        "%d flights through CoCiP; left out, by type: %s",
        len(fleet),
        pd.Series(left_out).value_counts().to_dict(),
    )
    return fleet


def weather_area(points: pd.DataFrame) -> tuple[float, float, float, float]:
    """Return the area of the weather: the trajectories and ``MARGIN_DEG`` around them.

    A single area for every day of a run lets the days share the hours they both need in
    the cache.

    Parameters
    ----------
    points
        The trajectory points, from `read_trajectories`.

    Returns
    -------
    tuple[float, float, float, float]
        North, west, south and east edges, in degrees.
    """
    return (
        min(90, np.ceil(points["latitude"].max()) + MARGIN_DEG),
        max(-180, np.floor(points["longitude"].min()) - MARGIN_DEG),
        max(-90, np.floor(points["latitude"].min()) - MARGIN_DEG),
        min(180, np.ceil(points["longitude"].max()) + MARGIN_DEG),
    )


def weather_sources(
    first: dt.datetime,
    last: dt.datetime,
    area: tuple[float, float, float, float],
    weather: Weather,
) -> tuple[ECMWFAPI, ECMWFAPI]:
    """Return the ERA5 sources of every hour of the dates from ``first`` to ``last``.

    MARS returns every hour of every date asked, so the sources cover whole dates.

    Parameters
    ----------
    first, last
        The first and last dates, at 00:00 UTC.
    area
        North, west, south and east edges, in degrees, from `weather_area`.
    weather
        Where ERA5 comes from.

    Returns
    -------
    tuple[pycontrails.datalib.ecmwf.common.ECMWFAPI, pycontrails.datalib.ecmwf.common.ECMWFAPI]
        The model levels interpolated to pressure levels over ``area``, and the radiation
        fluxes.
    """
    # pycontrails caches by time only, so each source and area gets its own cache.
    cachestore = DiskCacheStore(
        cache_dir=f"{DiskCacheStore().cache_dir}/{'era5ml' if weather == Weather.CDS else 'arco'}-"
        + "_".join(f"{edge:g}" for edge in area)
    )
    time_bounds = (first.replace(tzinfo=None), last.replace(tzinfo=None) + dt.timedelta(hours=23))
    variables = (*Cocip.met_variables, Cocip.optional_met_variables[1])  # no geopotential
    if weather == Weather.ARCO:
        return (
            RegionalERA5ARCO(
                time=time_bounds, variables=variables, area=area, cachestore=cachestore
            ),
            ERA5ARCO(time=time_bounds, variables=Cocip.rad_variables, pressure_levels=-1),
        )
    model_levels = RegionalERA5ModelLevel(
        time=time_bounds,
        variables=variables,
        model_levels=MODEL_LEVELS,
        area=area,
        cachestore=cachestore,
    )
    return model_levels, ERA5(time=time_bounds, variables=Cocip.rad_variables)


def read_weather(
    day: dt.datetime, area: tuple[float, float, float, float], weather: Weather
) -> tuple[MetDataset, MetDataset]:
    """Read ERA5 for the flights of a day: the day and the next one.

    The next day holds the contrails up to CoCiP's ``max_age`` (20 h).

    Parameters
    ----------
    day
        The day of the flights, at 00:00 UTC.
    area
        North, west, south and east edges, in degrees, from `weather_area`.
    weather
        Where ERA5 comes from.

    Returns
    -------
    tuple[pycontrails.MetDataset, pycontrails.MetDataset]
        The weather on pressure levels, and the top-of-atmosphere radiation fluxes.
    """
    model_levels, radiation = weather_sources(day, day + dt.timedelta(days=1), area, weather)
    met = model_levels.open_metdataset()
    rad = radiation.open_metdataset()
    LOG.info("ERA5 (%s) over %s (N, W, S, E): %s", weather, area, dict(met.data.sizes))
    return met, rad


def drop_weather(
    date: dt.datetime, area: tuple[float, float, float, float], weather: Weather
) -> None:
    """Delete the cached ERA5 of a date, once no day left in the run needs it.

    A run over long-haul flights covers half the globe: some 8 GB a date.

    Parameters
    ----------
    date
        The date, at 00:00 UTC.
    area
        North, west, south and east edges, in degrees, from `weather_area`.
    weather
        Where ERA5 comes from.
    """
    for source in weather_sources(date, date, area, weather):
        for time in source.timesteps:
            Path(source.create_cachepath(time)).unlink(missing_ok=True)


def cruise_mean(flight: Flight, variable: str) -> float:
    """Return the mean of a flight's variable over its cruise segments.

    Parameters
    ----------
    flight
        A flight from CoCiP.
    variable
        The name of the variable.

    Returns
    -------
    float
        The mean, NaN if the flight has no cruise segment.
    """
    is_cruise = flight.segment_phase() == FlightPhase.CRUISE
    return float(np.nanmean(flight[variable][is_cruise])) if is_cruise.any() else np.nan


def contrail_impact(
    fleet: list[Flight],
    met: MetDataset,
    rad: MetDataset,
    performance: PSFlight,
    emissions: Emissions,
    day_flights: pd.DataFrame,
    *,
    unterstrasser: bool = False,
) -> pd.DataFrame:
    """Run CoCiP on the flights and return their contrail impact and CO2 emitted.

    Parameters
    ----------
    fleet
        The flights, from `build_fleet`.
    met, rad
        The weather and the radiation fluxes, from `read_weather`.
    performance
        The aircraft performance model of `build_fleet`.
    emissions
        The emissions model.
    day_flights
        The departures of the day, for their destination.
    unterstrasser
        Whether the ice crystals surviving the wake depend on how many form.

    Returns
    -------
    pandas.DataFrame
        Per flight, the energy forcing (``ef (J)``), its CO2 equivalent (``co2e (t)``), the
        CO2 emitted (``co2 (t)``) and the nvPM number and mass emission indices averaged
        over the cruise (``nvpm_ei_n cruise (kg-1)``, ``nvpm_ei_m cruise (mg/kg)``; NaN
        without cruise), the largest energy forcing first.
    """
    cocip = Cocip(
        met=met,
        rad=rad,
        params={
            "dt_integration": np.timedelta64(5, "m"),
            "humidity_scaling": HistogramMatching(level_type="model", product_type="reanalysis"),
            "aircraft_performance": performance,
            "emissions": emissions,
            "unterstrasser_ice_survival_fraction": unterstrasser,
        },
    )
    flown = cocip.eval(source=fleet)
    impact = pd.DataFrame(
        {
            "ectrl_id": fl.attrs["flight_id"],
            "ac_type": fl.attrs["aircraft_type"],
            "ps_type": fl.attrs["aircraft_type_ps"],
            "ef (J)": np.nansum(fl["ef"]),
            # Fuel burnt along the trajectory (Poll-Schumann) times the CO2 emission index of
            # the fuel (Jet A-1 by default, 3.159 kg/kg).
            "co2 (t)": np.nansum(jet.fuel_burn(fl["fuel_flow"], fl.segment_duration()))
            * fl.fuel.ei_co2
            / KG_PER_T,
            "nvpm_ei_n cruise (kg-1)": cruise_mean(fl, "nvpm_ei_n"),
            "nvpm_ei_m cruise (mg/kg)": cruise_mean(fl, "nvpm_ei_m") * MG_PER_KG,
        }
        for fl in flown
    ).merge(day_flights[["ectrl_id", "ades"]].astype({"ades": str}), on="ectrl_id")
    # EF spread over the globe and a year gives a forcing in W m-2 yr, comparable to AGWP100.
    impact["co2e (t)"] = (
        EFFICACY
        * impact["ef (J)"]
        / (constants.surface_area_earth * constants.seconds_per_year)
        / AGWP100_CO2
        / KG_PER_T
    )
    return impact.sort_values("ef (J)", ascending=False, ignore_index=True)


def log_impact(impact: pd.DataFrame, label: str) -> None:
    """Log the totals and the ``TOP_IMPACT`` flights of largest energy forcing.

    Parameters
    ----------
    impact
        The contrail impact per flight, from `contrail_impact`, with that of each blend of
        ``SAF_BLENDS_PCT`` in the columns tagged as in ``FUEL_TAGS``.
    label
        What the flights are, such as their day, for the log.
    """
    formats = {
        f"{quantity}{tag} ({unit})": fmt
        for quantity, unit, fmt in (
            ("ef", "J", "{:.2e}"),
            ("co2", "t", "{:.2f}"),
            ("co2e", "t", "{:.2f}"),
            ("nvpm_ei_n cruise", "kg-1", "{:.2e}"),
            ("nvpm_ei_m cruise", "mg/kg", "{:.2f}"),
        )
        for tag in FUEL_TAGS
    }
    saf_totals = "; ".join(
        f"with {pct:g} % SAF: {(impact[f'ef{tag} (J)'].fillna(0) != 0).sum()} flights, "
        f"{impact[f'co2e{tag} (t)'].sum():.2f} t CO2e, {impact[f'co2{tag} (t)'].sum():.2f} t CO2"
        for pct, tag in zip(SAF_BLENDS_PCT, FUEL_TAGS[1:], strict=True)
    )
    top = impact.head(TOP_IMPACT)
    LOG.info(
        "%s: %d of the %d flights formed persistent contrails, total EF %.2e J "
        "(%.2f t CO2e), CO2 emitted %.2f t, warming flights %d; %s\n%s",
        label,
        (impact["ef (J)"] != 0).sum(),
        len(impact),
        impact["ef (J)"].sum(),
        impact["co2e (t)"].sum(),
        impact["co2 (t)"].sum(),
        (impact["ef (J)"] > 0).sum(),
        saf_totals,
        top.assign(**{col: top[col].map(fmt.format) for col, fmt in formats.items()}).to_string(),
    )


def save_impact(impact: pd.DataFrame, path: Path) -> None:
    """Save the contrail impact and CO2 emitted per flight, at full precision.

    Parameters
    ----------
    impact
        The contrail impact per flight, from `contrail_impact`.
    path
        The CSV file to write, replaced if it exists.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    impact.to_csv(path, index=False)


def plot_trajectories(
    points: pd.DataFrame, impact: pd.DataFrame, day: dt.datetime, folder: Path
) -> Path:
    """Save the map of a day's trajectories, those over ``HIGHLIGHT_CO2E_T`` in colour.

    Parameters
    ----------
    points
        The trajectory points of the day's flights.
    impact
        Their contrail impact, from `contrail_impact`.
    day
        The day, for the title and the file name.
    folder
        Where to write the map.

    Returns
    -------
    pathlib.Path
        The PNG file written.
    """
    highlighted = impact[impact["co2e (t)"] > HIGHLIGHT_CO2E_T].set_index("ectrl_id")
    tracks = points.sort_values("sequence_number").groupby("ectrl_id")

    fig, ax = plt.subplots(
        figsize=(10, 6), subplot_kw={"projection": ccrs.PlateCarree()}, layout="constrained"
    )
    ax.coastlines(linewidth=0.5)
    ax.gridlines(draw_labels=["bottom", "left"], linewidth=0.2)
    for ectrl_id, track in tracks:
        if ectrl_id not in highlighted.index:
            ax.plot(
                track["longitude"],
                track["latitude"],
                color="0.7",
                linewidth=0.6,
                transform=ccrs.Geodetic(),
            )
    for ectrl_id, row in highlighted.iterrows():
        track = tracks.get_group(ectrl_id)
        ax.plot(
            track["longitude"],
            track["latitude"],
            linewidth=1.8,
            label=f"{row['ac_type']} to {row['ades']}: {row['co2e (t)']:.2f} t CO2e",
            transform=ccrs.Geodetic(),
        )
    if len(highlighted):
        ax.legend(loc="lower left", fontsize="small")
    ax.set_title(
        f"Flights from {AIRPORT}, {day:%Y-%m-%d}: {len(highlighted)} of {len(impact)} "
        f"over {HIGHLIGHT_CO2E_T:g} t CO2e of contrails"
    )
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"trajectories_{AIRPORT}_{day:%Y%m%d}.png"
    fig.savefig(path, dpi=PLOT_DPI)
    plt.close(fig)
    return path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the command line.

    Parameters
    ----------
    argv
        The arguments; those of the command line by default.

    Returns
    -------
    argparse.Namespace
        ``start``, the first day (UTC), ``days``, the number of days, ``weather``, where
        ERA5 comes from, ``drop_weather``, whether to delete the cached ERA5,
        ``scale_stand_ins``, whether business jets fly with their own specifications,
        ``meem``, a key of ``MEEM_RUNS``, ``unterstrasser``, whether the ice crystals
        surviving the wake depend on how many form, and ``folder_suffix``, added to the
        subfolder.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument(
        "--start",
        required=True,
        type=lambda text: dt.datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=dt.UTC),
        help="first day of departures, YYYY-MM-DD",
    )
    parser.add_argument("--days", type=int, default=1, help="number of days (default: 1)")
    parser.add_argument(
        "--weather",
        type=Weather,
        choices=list(Weather),
        default=Weather.ARCO,
        help="where ERA5 comes from: Google's ARCO-ERA5 or the Copernicus CDS (default: arco)",
    )
    parser.add_argument(
        "--drop-weather",
        action="store_true",
        help="delete each date of cached ERA5 once no day left in the run needs it",
    )
    parser.add_argument(
        "--scale-stand-ins",
        action="store_true",
        help="fly business jets with their published specifications, not as their stand-in",
    )
    parser.add_argument(
        "--meem",
        choices=list(MEEM_RUNS),
        default="only",
        help="estimate the nvPM emissions with MEEM2 only (experimental), with the T4/T2 method "
        "(off) or with both (default: %(default)s)",
    )
    parser.add_argument(
        "--unterstrasser",
        action="store_true",
        help="let the share of ice crystals surviving the wake depend on how many form "
        "(experimental)",
    )
    parser.add_argument(
        "--folder-suffix",
        default="",
        help="added to the subfolder of the results, to keep those of an earlier run",
    )
    args = parser.parse_args(argv)
    if args.days < 1:
        parser.error("--days must be at least 1")
    return args


@dataclasses.dataclass
class Run:
    """The results of a version of the models over the days, and where they go."""

    emissions: Emissions
    unterstrasser: bool
    csv_path: Path
    maps: Path
    impacts: list[pd.DataFrame]

    def has(self, day: dt.datetime) -> bool:
        """Return whether the results hold a day."""
        return any(f"{day:%Y-%m-%d}" in set(impact["day"]) for impact in self.impacts)


def open_run(
    csv_name: str, *, scale_stand_ins: bool, use_meem: bool, unterstrasser: bool, suffix: str
) -> Run:
    """Return a run, with the results of the days already in its CSV.

    A job stopped by its time limit is submitted again: the days in the CSV are kept.

    Parameters
    ----------
    csv_name
        The name of its CSV.
    scale_stand_ins, use_meem, unterstrasser
        The options of the run, which set its subfolder.
    suffix
        Added to the subfolder.

    Returns
    -------
    Run
        The run.
    """
    subfolder = (SCALED if scale_stand_ins else ORIGINAL) + (MEEM_SUFFIX if use_meem else "")
    subfolder += (UNTERSTRASSER_SUFFIX if unterstrasser else "") + suffix
    csv_path = OUTPUT / subfolder / csv_name
    impacts = [pd.read_csv(csv_path)] if csv_path.exists() else []
    return Run(Emissions(use_meem=use_meem), unterstrasser, csv_path, PLOTS / subfolder, impacts)


def process_day(
    day: dt.datetime,
    flights: pd.DataFrame,
    points: pd.DataFrame,
    area: tuple[float, float, float, float],
    weather: Weather,
    performance: PSFlight,
    runs: list[Run],
) -> None:
    """Estimate the contrail impact of a day's flights, map them and save the CSVs.

    CoCiP runs on the same weather for each run, on Jet A-1, then on each blend of
    ``SAF_BLENDS_PCT``.

    Parameters
    ----------
    day
        The day, at 00:00 UTC.
    flights, points
        The departures of the run and their trajectory points.
    area
        The area of the weather, from `weather_area`.
    weather
        Where ERA5 comes from.
    performance
        The aircraft performance model, from `aircraft_performance`.
    runs
        The runs that lack the day, to which its results are added.
    """
    departure = flights["filed_off_block_time"]
    day_flights = flights[(departure >= day) & (departure < day + dt.timedelta(days=1))]
    fleet = build_fleet(day_flights, points, performance)
    if not fleet:
        LOG.info("%s: no flight through CoCiP", f"{day:%Y-%m-%d}")
        return
    day_points = points[points["ectrl_id"].isin(day_flights["ectrl_id"])]
    met, rad = read_weather(day, area, weather)
    for run in runs:
        impact = contrail_impact(
            fleet,
            met,
            rad,
            performance,
            run.emissions,
            day_flights,
            unterstrasser=run.unterstrasser,
        )
        per_fuel = [name for name in impact.columns if " (" in name]
        for pct, tag in zip(SAF_BLENDS_PCT, FUEL_TAGS[1:], strict=True):
            saf_fleet = [flight.copy(fuel=SAFBlend(pct)) for flight in fleet]
            saf_impact = contrail_impact(
                saf_fleet,
                met,
                rad,
                performance,
                run.emissions,
                day_flights,
                unterstrasser=run.unterstrasser,
            )
            tagged = {name: name.replace(" (", f"{tag} (") for name in per_fuel}
            impact = impact.merge(
                saf_impact[["ectrl_id", *per_fuel]].rename(columns=tagged), on="ectrl_id"
            )
        impact = impact.merge(day_flights[["ectrl_id", "actual_distance_flown_nm"]], on="ectrl_id")
        impact["distance (km)"] = impact.pop("actual_distance_flown_nm") * NM_TO_KM
        log_impact(impact, f"{day:%Y-%m-%d}")
        LOG.info("Map saved to %s", plot_trajectories(day_points, impact, day, run.maps))
        run.impacts.append(impact.assign(day=f"{day:%Y-%m-%d}"))
        # Saved after each day, so that a failure keeps the days done.
        save_impact(pd.concat(run.impacts, ignore_index=True), run.csv_path)
        LOG.info("Results of the days done saved to %s", run.csv_path)
    # Closed, so that deleting the cached files frees their space.
    met.data.close()
    rad.data.close()


def main(argv: list[str] | None = None) -> None:
    """Summarise the departures, then estimate the contrail impact of each day's flights.

    Parameters
    ----------
    argv
        The arguments; those of the command line by default.
    """
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    load_dotenv()
    start, end = args.start, args.start + dt.timedelta(days=args.days)
    period = f"from {start:%Y-%m-%d} to {end - dt.timedelta(days=1):%Y-%m-%d}"
    csv_name = f"contrail_impact_{AIRPORT}_{start:%Y%m%d}_{args.days}d.csv"
    runs = [
        open_run(
            csv_name,
            scale_stand_ins=args.scale_stand_ins,
            use_meem=use_meem,
            unterstrasser=args.unterstrasser,
            suffix=args.folder_suffix,
        )
        for use_meem in MEEM_RUNS[args.meem]
    ]

    flights = read_departures(start, end)
    log_summary(flights, period)
    points = read_trajectories(flights, start, end)
    area = weather_area(points)
    performance = aircraft_performance(scale_stand_ins=args.scale_stand_ins)

    for offset in range(args.days):
        day = start + dt.timedelta(days=offset)
        if to_do := [run for run in runs if not run.has(day)]:
            process_day(day, flights, points, area, args.weather, performance, to_do)
        else:
            LOG.info("%s: already done", f"{day:%Y-%m-%d}")
        if args.drop_weather:
            # The next day needs this day's next date only.
            drop_weather(day, area, args.weather)
    if args.drop_weather:
        drop_weather(end, area, args.weather)

    for run in runs:
        if run.impacts:
            LOG.info("Results of %s", run.csv_path)
            log_impact(
                pd.concat(run.impacts, ignore_index=True).sort_values("ef (J)", ascending=False),
                period,
            )


if __name__ == "__main__":
    main()
