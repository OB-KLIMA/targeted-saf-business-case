"""Poll-Schumann aircraft parameters of business jets, scaled from the types of the model.

The Poll-Schumann model of pycontrails has a single business jet, the Gulfstream G550.
``business_jet_specs.csv`` holds the published specifications, with their sources, of those
under 30 t. `scaled_params` puts them in place of those of the Embraer 135: masses, wing area
and span, number of engines, thrust, maximum Mach number and ceiling. The fuel flows at
take-off and idle follow the thrust, and the lift coefficient of least drag the square root
of the wing aspect ratio.

What is not published stays that of the Embraer: the drag shape of the airframe, the engine
efficiency and the fuselage interference. The wave drag is that of the G550: the wing of the
Embraer is made for lower speeds than those of business jets.

Against the fuel of the published maximum ranges, the scaling brings the mean error from 23 to
4 % for mid-size jets and from 122 to -10 % for light jets. It does not improve that of jets
over 30 t, which stay the G550, the three-engine ones with their number of engines.
"""

import dataclasses
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import pandas as pd
from pycontrails.models.ps_model import PSAircraftEngineParams, load_aircraft_engine_params
from pycontrails.models.ps_model.ps_aircraft_params import (
    crossover_pressure_altitude,
    impact_pressure_max_operating_limits,
)


if TYPE_CHECKING:
    from collections.abc import Mapping


SPECS = Path(__file__).with_name("business_jet_specs.csv")
SCALED_TYPE = "E135"
WING_TYPE = "GLF5"  # type of the wave drag, and stand-in of the jets over 30 t
THREE_ENGINE_JETS = ("FA7X", "FA8X")  # over 30 t
# Parameters of the wave drag, which depend on the sweep and the technology of the wing.
WAVE_DRAG = ("cos_sweep", "wing_constant", "j_1", "j_2", "x_ref")
N_PER_KN = 1000.0
FT_PER_FLIGHT_LEVEL = 100.0


class Specs(NamedTuple):
    """Published specifications of a business jet, a row of ``SPECS``."""

    icao: str
    model: str
    mtow_kg: float
    mlw_kg: float
    mzfw_kg: float
    oew_kg: float
    wing_area_m2: float
    span_m: float
    n_engine: int
    thrust_kn_per_engine: float
    mmo: float
    ceiling_ft: float


def read_specs(path: Path = SPECS) -> list[Specs]:
    """Read the specifications of the business jets.

    Parameters
    ----------
    path
        The CSV of the specifications.

    Returns
    -------
    list[Specs]
        A row per ICAO type designator.

    Raises
    ------
    ValueError
        If a specification is missing or the masses are out of order.
    """
    table = pd.read_csv(path)[list(Specs._fields)]
    in_order = (
        (table["oew_kg"] < table["mzfw_kg"])
        & (table["mzfw_kg"] < table["mtow_kg"])
        & (table["mlw_kg"] <= table["mtow_kg"])
    )
    wrong = table["icao"][table.isna().any(axis=1) | ~in_order]
    if len(wrong):
        msg = f"{path}: missing values or masses out of order for {', '.join(wrong)}"
        raise ValueError(msg)
    return [Specs(*row) for row in table.itertuples(index=False)]


def scaled_params(
    specs: Specs, types: Mapping[str, PSAircraftEngineParams]
) -> PSAircraftEngineParams:
    """Return the parameters of ``SCALED_TYPE``, scaled to the specifications of a business jet.

    Parameters
    ----------
    specs
        The specifications of the business jet.
    types
        The types of the Poll-Schumann model.

    Returns
    -------
    pycontrails.models.ps_model.PSAircraftEngineParams
        The parameters of the business jet.
    """
    stand_in = types[SCALED_TYPE]
    thrust = specs.n_engine * specs.thrust_kn_per_engine * N_PER_KN
    thrust_ratio = thrust / stand_in.f_00
    aspect_ratio = specs.span_m**2 / specs.wing_area_m2
    p_i_max = impact_pressure_max_operating_limits(specs.mmo)
    return dataclasses.replace(
        stand_in,
        **{name: getattr(types[WING_TYPE], name) for name in WAVE_DRAG},
        manufacturer="",
        aircraft_type=specs.model,
        n_engine=specs.n_engine,
        amass_mtow=specs.mtow_kg,
        amass_mlw=specs.mlw_kg,
        amass_mzfw=specs.mzfw_kg,
        amass_oew=specs.oew_kg,
        amass_mpl=specs.mzfw_kg - specs.oew_kg,
        wing_surface_area=specs.wing_area_m2,
        wing_span=specs.span_m,
        wing_aspect_ratio=aspect_ratio,
        c_l_do=stand_in.c_l_do * (aspect_ratio / stand_in.wing_aspect_ratio) ** 0.5,
        f_00=thrust,
        ff_max_sls=stand_in.ff_max_sls * thrust_ratio,
        ff_idle_sls=stand_in.ff_idle_sls * thrust_ratio,
        fl_max=specs.ceiling_ft / FT_PER_FLIGHT_LEVEL,
        max_mach_num=specs.mmo,
        p_i_max=p_i_max,
        p_inf_co=crossover_pressure_altitude(specs.mmo, p_i_max),
    )


def business_jet_params() -> dict[str, PSAircraftEngineParams]:
    """Return the parameters of the business jets that need others than their stand-in's.

    Returns
    -------
    dict[str, pycontrails.models.ps_model.PSAircraftEngineParams]
        The parameters by ICAO type designator.
    """
    types = load_aircraft_engine_params()
    three_engines = dataclasses.replace(types[WING_TYPE], n_engine=3)
    return {
        **{specs.icao: scaled_params(specs, types) for specs in read_specs()},
        **dict.fromkeys(THREE_ENGINE_JETS, three_engines),
    }
