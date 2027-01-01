"""Basic statistics of a run of ``eurocontrol_flights.py``: contrail impact on Jet A-1 and SAF.

Reads the CSVs of a run (all those in ``output/scaled_meem_full_flight/`` by default), logs the
totals per month, per fuel, per day and per aircraft type, the contrail CO2e against the CO2,
per km flown and saved per tonne of the SAF budget, per month, and how concentrated the contrail
impact is on a few flights, and saves eight figures to the same subfolder of ``plots/``: the
contrail CO2e per day and fuel, the share of the impact by share of flights, the SAF reduction
of each flight's contrail CO2e against that of its nvPM number in cruise, the benefit of 50
% SAF by SAF allocated, best flights first, the change of the contrail EF by share of flights
getting SAF, for each blend within the same SAF, the benefit of 50 % SAF on the best days
against the best flights, the SAF that the best flights take per flight, day and week, and the
change of the contrail EF, the nvPM emissions and the fuel with the blend.

The benefit of a SAF blend to a flight is the contrail CO2e it saves against Jet A-1; the
SAF it takes is the blend's share of the fuel burnt, from the CO2 emitted and the CO2 per kg
of fuel, which pycontrails keeps that of Jet A-1. The benefit leaves out the life-cycle CO2
saving of SAF.

With SAF making ``SAF_USAGE_SHARE`` of all the fuel, the script compares a blend of that
share on every flight with the same SAF on the flights of best benefit per tonne of SAF, as
a 30 %, 50 %, 70 % or 100 % blend: the targeted SAF service against spreading the SAF. It then
puts the blend on every flight of the best days instead, which is simpler to run at an airport,
and compares it with as much SAF on the best flights.

Run with ``uv run python scripts/contrail_stats.py`` or with the paths of some CSVs, such as
the batches of a month, read as one run.
"""

import argparse
import logging
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import MaxNLocator
from pycontrails import JetA


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output"
# Subfolder of OUTPUT, as eurocontrol_flights.py names them.
DEFAULT_FOLDER = "scaled_meem_full_flight"
CSV_PATTERN = "contrail_impact_*.csv"  # the CSVs that eurocontrol_flights.py writes
PLOTS = ROOT / "plots"
PLOT_DPI = 150

# Fuels of the run: label, tag of their columns, colour (sequential blue, light to dark with
# the SAF share).
FUELS = (
    ("Jet A-1", "", "#84b9f3"),
    ("5 % SAF", " saf5", "#519ced"),
    ("30 % SAF", " saf30", "#257de0"),
    ("50 % SAF", " saf50", "#1b64be"),
    ("70 % SAF", " saf70", "#1350a1"),
    ("100 % SAF", " saf100", "#0e3d7e"),
)
COLOURS = {label: colour for label, _, colour in FUELS}
INK = "#191919"
INK_SECONDARY = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"

PERCENT = 100
TOP_SHARES = (0.01, 0.05, 0.10)  # shares of the flights whose share of the impact is logged
TOP_TYPES = 10
# Flights below this contrail CO2e on Jet A-1 are left out of the reduction scatter: their
# relative changes are noise.
MIN_CO2E_T = 1.0
MARKER_SIZE = 64  # points squared, about 8 px
DAY_TICKS = 5  # days between the ticks of the daily plot
MONTH_GAP = 2  # days left blank between the months of the daily plot
MARGIN = 0.1  # share of the axis ranges added past the ends of the targeting curves

SAF50 = " saf50"  # tag of the columns of the 50 % blend
SAF50_SHARE = 0.5
# Blends that targeting puts on the best flights: tag of their columns, SAF share.
TARGETED_BLENDS = ((" saf30", 0.3), (SAF50, SAF50_SHARE), (" saf70", 0.7), (" saf100", 1.0))
KG_PER_T = 1000
EI_CO2 = JetA().ei_co2  # kg CO2 per kg of fuel, the same for SAF in pycontrails
NEGLIGIBLE_T = 0.01  # contrail CO2e changes below this count as none
TOP_FLIGHTS = 15  # flights of largest benefit, and of largest loss, logged
SAF_USAGE_SHARE = 0.05  # SAF share of all the fuel burnt, compared spread and targeted
USAGE_BLEND = f" saf{PERCENT * SAF_USAGE_SHARE:g}"  # tag of the blend of that share
# Variables whose change with the blend is plotted: label, colour (categorical slots 1-4).
BLEND_VARIABLES = (
    ("Contrail EF", "#257de0"),
    ("nvPM number EI, cruise", "#f47230"),
    ("nvPM mass EI, cruise", "#00b894"),
    ("Fuel burnt", "#f2a600"),
)
# SAF shares of all the fuel burnt marked on the curves of the EF change, the largest last.
BUDGET_SHARES = (0.01, 0.02, SAF_USAGE_SHARE)
DAYS_COLOUR = "#f47230"  # targeting by day, against the blue of targeting by flight
LABELLED_DAYS = 3  # best days named on the plot of targeting by day
SAF_BINS_T = {"flight": 0.5, "day": 1.0, "week": 5.0}  # bin widths of the SAF histograms
DAYS_PER_WEEK = 7

LOG = logging.getLogger(__name__)


def read_impact(path: Path) -> pd.DataFrame:
    """Read the CSV of a run and check it holds every fuel and the distance flown.

    Parameters
    ----------
    path
        The CSV written by ``eurocontrol_flights.py``.

    Returns
    -------
    pandas.DataFrame
        A row per flight.

    Raises
    ------
    ValueError
        If a column is missing, as in a CSV of a run without SAF or without distances.
    """
    impact = pd.read_csv(path)
    required = [f"co2e{tag} (t)" for _, tag, _ in FUELS] + ["distance (km)"]
    missing = [name for name in required if name not in impact]
    if missing:
        msg = f"{path} lacks the columns {missing}: is it from an older run?"
        raise ValueError(msg)
    return impact


def blend_changes(impact: pd.DataFrame) -> pd.DataFrame:
    """Return the change of the contrail EF, the nvPM emissions and the fuel with the blend.

    Parameters
    ----------
    impact
        A row per flight, from `read_impact`.

    Returns
    -------
    pandas.DataFrame
        A row per SAF share of the blend, in percent, and a column per variable of
        ``BLEND_VARIABLES``: its change from Jet A-1, in percent. The EF is that of all the
        flights; the nvPM indices are their cruise means weighted by the fuel on Jet A-1, over
        the flights with a cruise on every fuel; the fuel is that of all the flights, from
        their CO2, whose emission index pycontrails keeps that of Jet A-1.
    """
    labels = [label for label, _ in BLEND_VARIABLES]
    nvpm = [
        f"nvpm_ei_{kind} cruise{tag} ({unit})"
        for _, tag, _ in FUELS
        for kind, unit in (("n", "kg-1"), ("m", "mg/kg"))
    ]
    cruising = impact.dropna(subset=nvpm)
    fuel = cruising["co2 (t)"]

    def totals(tag: str) -> list[float]:
        return [
            impact[f"ef{tag} (J)"].sum(),
            (cruising[f"nvpm_ei_n cruise{tag} (kg-1)"] * fuel).sum() / fuel.sum(),
            (cruising[f"nvpm_ei_m cruise{tag} (mg/kg)"] * fuel).sum() / fuel.sum(),
            impact[f"co2{tag} (t)"].sum(),
        ]

    table = pd.DataFrame(
        [totals(tag) for _, tag, _ in FUELS],
        index=pd.Index([blend_pct(tag) for _, tag, _ in FUELS], name="saf (%)"),
        columns=labels,
    )
    return PERCENT * (table / table.iloc[0] - 1)


def blend_pct(tag: str) -> float:
    """Return the SAF share, in percent, of the fuel of a column tag, 0 for Jet A-1."""
    return float(tag.removeprefix(" saf") or 0)


def month_totals(impact: pd.DataFrame) -> pd.DataFrame:
    """Return the totals on Jet A-1 of each month and of all.

    Parameters
    ----------
    impact
        A row per flight, from `read_impact`.

    Returns
    -------
    pandas.DataFrame
        A row per month, then ``all``: the days, the flights, the CO2 emitted, the
        contrail CO2e, the distance flown, the contrail CO2e per km flown and the ratio of
        the contrail CO2e to the CO2.
    """

    def totals(flights: pd.DataFrame) -> pd.Series:
        return pd.Series(
            {
                "days": flights["day"].nunique(),
                "flights": len(flights),
                "co2 (t)": flights["co2 (t)"].sum(),
                "contrail co2e (t)": flights["co2e (t)"].sum(),
                "distance (km)": flights["distance (km)"].sum(),
            }
        )

    rows = {month: totals(flights) for month, flights in impact.groupby(impact["day"].str[:7])}
    rows["all"] = totals(impact)
    table = pd.DataFrame(rows).T.astype({"days": int, "flights": int})
    table["contrail co2e per km (kg)"] = (
        KG_PER_T * table["contrail co2e (t)"] / table["distance (km)"]
    )
    table["contrail co2e / co2"] = table["contrail co2e (t)"] / table["co2 (t)"]
    return table


def fuel_totals(impact: pd.DataFrame) -> pd.DataFrame:
    """Return, per fuel, the flights with contrails, the CO2 and the contrail CO2e.

    Parameters
    ----------
    impact
        A row per flight, from `read_impact`.

    Returns
    -------
    pandas.DataFrame
        A row per fuel, with the change of the contrail CO2e from Jet A-1 in percent.
    """
    totals = pd.DataFrame(
        {
            label: {
                "contrail flights": (impact[f"ef{tag} (J)"] != 0).sum(),
                "co2 (t)": impact[f"co2{tag} (t)"].sum(),
                "co2e (t)": impact[f"co2e{tag} (t)"].sum(),
            }
            for label, tag, _ in FUELS
        }
    ).T.astype({"contrail flights": int})
    totals["co2e change (%)"] = PERCENT * (totals["co2e (t)"] / totals["co2e (t)"].iloc[0] - 1)
    return totals


def daily_totals(impact: pd.DataFrame) -> pd.DataFrame:
    """Return, per day, the flights, those with contrails, and the contrail CO2e per fuel.

    Parameters
    ----------
    impact
        A row per flight, from `read_impact`.

    Returns
    -------
    pandas.DataFrame
        A row per day.
    """
    by_day = impact.groupby("day")
    return pd.DataFrame(
        {
            "flights": by_day.size(),
            "contrail flights": by_day["ef (J)"].apply(lambda ef: (ef != 0).sum()),
            "co2 (t)": by_day["co2 (t)"].sum(),
            **{f"co2e {label} (t)": by_day[f"co2e{tag} (t)"].sum() for label, tag, _ in FUELS},
        }
    )


def type_totals(impact: pd.DataFrame) -> pd.DataFrame:
    """Return, per aircraft type, the flights, the CO2 and the contrail CO2e per fuel.

    Parameters
    ----------
    impact
        A row per flight, from `read_impact`.

    Returns
    -------
    pandas.DataFrame
        A row per type, the largest contrail CO2e on Jet A-1 first.
    """
    by_type = impact.groupby("ac_type")
    totals = pd.DataFrame(
        {
            "proxy": by_type["ps_type"].first(),
            "flights": by_type.size(),
            "contrail flights": by_type["ef (J)"].apply(lambda ef: (ef != 0).sum()),
            "co2 (t)": by_type["co2 (t)"].sum(),
            "nvpm_ei_n cruise (kg-1)": by_type["nvpm_ei_n cruise (kg-1)"].mean(),
            **{f"co2e {label} (t)": by_type[f"co2e{tag} (t)"].sum() for label, tag, _ in FUELS},
        }
    )
    totals["co2e change 100 % SAF (%)"] = PERCENT * (
        totals["co2e 100 % SAF (t)"] / totals["co2e Jet A-1 (t)"] - 1
    )
    return totals.sort_values("co2e Jet A-1 (t)", ascending=False)


def impact_shares(co2e: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    """Return the cumulative shares of flights and of warming, the largest warming first.

    Only warming counts: cooling flights would bring the curve back down.

    Parameters
    ----------
    co2e
        The contrail CO2e per flight.

    Returns
    -------
    tuple[numpy.ndarray, numpy.ndarray]
        The share of the flights and the share of the warming they make, both from 0 to 1.
    """
    warming = np.sort(co2e.clip(lower=0).to_numpy())[::-1]
    flights = np.arange(len(warming) + 1) / len(warming)
    shares = np.concatenate([[0.0], np.cumsum(warming) / warming.sum()])
    return flights, shares


def blend_benefit(impact: pd.DataFrame, tag: str, share: float) -> pd.DataFrame:
    """Return the contrail benefit of a SAF blend to each flight.

    Parameters
    ----------
    impact
        A row per flight, from `read_impact`.
    tag
        The tag of the blend's columns, such as ``SAF50``.
    share
        The SAF share of the blend.

    Returns
    -------
    pandas.DataFrame
        A row per flight: the contrail CO2e on Jet A-1 and on the blend, the benefit, in
        tonnes and in percent of the Jet A-1 impact, the SAF burnt, the benefit per tonne of
        SAF, and the change of the nvPM number in cruise; the largest benefit first.
    """
    saf_t = share * impact[f"co2{tag} (t)"] / EI_CO2
    benefit = impact["co2e (t)"] - impact[f"co2e{tag} (t)"]
    flights = pd.DataFrame(
        {
            "day": impact["day"],
            "ac_type": impact["ac_type"],
            "ades": impact["ades"],
            "co2e (t)": impact["co2e (t)"],
            "co2e blend (t)": impact[f"co2e{tag} (t)"],
            "benefit (t)": benefit,
            # Of the size of the Jet A-1 impact, so that a loss is negative for a cooling
            # flight too; undefined for flights without contrails on Jet A-1.
            "benefit (%)": PERCENT
            * benefit
            / impact["co2e (t)"].abs().where(impact["co2e (t)"] != 0),
            "saf (t)": saf_t,
            "benefit per saf (t/t)": benefit / saf_t.where(saf_t > 0),
            "nvpm_ei_n change (%)": PERCENT
            * (impact[f"nvpm_ei_n cruise{tag} (kg-1)"] / impact["nvpm_ei_n cruise (kg-1)"] - 1),
        }
    )
    return flights.sort_values("benefit (t)", ascending=False, ignore_index=True)


def log_benefit(flights: pd.DataFrame) -> None:
    """Log the diagnostics of the benefit of a 50 % SAF blend, flight by flight.

    Parameters
    ----------
    flights
        A row per flight, from `blend_benefit` for the 50 % blend.
    """
    benefit = flights["benefit (t)"]
    gain, loss = benefit > NEGLIGIBLE_T, benefit < -NEGLIGIBLE_T
    total, saf = benefit.sum(), flights["saf (t)"].sum()
    LOG.info(
        "50 %% SAF on every flight: %.2f t CO2e of contrails saved with %.1f t SAF, "
        "%.2f t CO2e per t SAF. Flights: %d gain, %d lose, %d unchanged (within %g t). "
        "Gains %.2f t, losses %.2f t.",
        total,
        saf,
        total / saf,
        gain.sum(),
        loss.sum(),
        len(flights) - gain.sum() - loss.sum(),
        NEGLIGIBLE_T,
        benefit[gain].sum(),
        benefit[loss].sum(),
    )
    # Best flights first by benefit per tonne of SAF, as a targeted service would choose.
    ranked = flights.sort_values("benefit per saf (t/t)", ascending=False)
    for top in TOP_SHARES:
        best = ranked.head(round(top * len(ranked)))
        LOG.info(
            "Best %g %% of the flights (%d): %.0f %% of the benefit with %.1f %% of the SAF, "
            "%.2f t CO2e per t SAF",
            PERCENT * top,
            len(best),
            PERCENT * best["benefit (t)"].sum() / total,
            PERCENT * best["saf (t)"].sum() / saf,
            best["benefit (t)"].sum() / best["saf (t)"].sum(),
        )
    described = flights.loc[gain | loss, ["benefit (t)", "benefit (%)", "benefit per saf (t/t)"]]
    LOG.info("Flights whose contrails change\n%s\n", described.describe().round(2).to_string())
    LOG.info("Largest benefits\n%s\n", flights.head(TOP_FLIGHTS).round(2).to_string(index=False))
    LOG.info(
        "Largest losses\n%s\n",
        flights[loss].tail(TOP_FLIGHTS).iloc[::-1].round(2).to_string(index=False),
    )
    by_type = flights.groupby("ac_type")[["co2e (t)", "benefit (t)", "saf (t)"]].sum()
    by_type["benefit (%)"] = PERCENT * by_type["benefit (t)"] / by_type["co2e (t)"]
    by_type["benefit per saf (t/t)"] = by_type["benefit (t)"] / by_type["saf (t)"]
    LOG.info(
        "Benefit per aircraft type, top %d\n%s\n",
        TOP_TYPES,
        by_type.sort_values("benefit (t)", ascending=False).head(TOP_TYPES).round(2).to_string(),
    )


def best_flights(impact: pd.DataFrame, tag: str, share: float, budget: float) -> pd.DataFrame:
    """Return the flights of best benefit per tonne of SAF that a blend fuels within a budget.

    Parameters
    ----------
    impact
        A row per flight, from `read_impact`.
    tag
        The tag of the blend's columns.
    share
        The SAF share of the blend.
    budget
        The SAF available, in tonnes; whole flights, until the next one would exceed it.

    Returns
    -------
    pandas.DataFrame
        The rows of `blend_benefit` for those flights, best benefit per tonne of SAF first.
    """
    ranked = blend_benefit(impact, tag, share).sort_values(
        "benefit per saf (t/t)", ascending=False
    )
    return ranked[ranked["saf (t)"].cumsum() <= budget]


def usage_budget(impact: pd.DataFrame) -> float:
    """Return the SAF, in tonnes, of a ``SAF_USAGE_SHARE`` blend on every flight."""
    return float(blend_benefit(impact, USAGE_BLEND, SAF_USAGE_SHARE)["saf (t)"].sum())


def compare_usage(impact: pd.DataFrame) -> pd.DataFrame:
    """Compare the contrail CO2e saved by SAF making ``SAF_USAGE_SHARE`` of all the fuel.

    The SAF is that of a blend of that share on every flight; targeting puts as much SAF as
    a blend of ``TARGETED_BLENDS`` on the flights of best benefit per tonne of SAF, whole
    flights, until the next one would exceed it.

    Parameters
    ----------
    impact
        A row per flight, from `read_impact`.

    Returns
    -------
    pandas.DataFrame
        A row per way of using the SAF: the flights getting SAF, the SAF, the contrail CO2e
        saved, per tonne of SAF, and against the spread blend.
    """
    budget = usage_budget(impact)
    rows = {
        f"{PERCENT * SAF_USAGE_SHARE:g} % blend on every flight": blend_benefit(
            impact, USAGE_BLEND, SAF_USAGE_SHARE
        ),
    }
    for tag, share in TARGETED_BLENDS:
        rows[f"{PERCENT * share:g} % blend on the best flights"] = best_flights(
            impact, tag, share, budget
        )
    usage = pd.DataFrame(
        {
            name: {
                "flights": len(flights),
                "saf (t)": flights["saf (t)"].sum(),
                "co2e saved (t)": flights["benefit (t)"].sum(),
            }
            for name, flights in rows.items()
        }
    ).T.astype({"flights": int})
    usage["saved per saf (t/t)"] = usage["co2e saved (t)"] / usage["saf (t)"]
    usage["saved vs spread"] = usage["co2e saved (t)"] / usage["co2e saved (t)"].iloc[0]
    return usage


def budget_ratios(impact: pd.DataFrame) -> pd.DataFrame:
    """Return the contrail ratios of each use of the SAF budget, per month and for all.

    The budget is ``SAF_USAGE_SHARE`` of all the fuel: of the month's, targeted at the best
    flights of the month, or of all the months', targeted at the best flights of all.

    Parameters
    ----------
    impact
        A row per flight, from `read_impact`.

    Returns
    -------
    pandas.DataFrame
        A row per ratio and use of the SAF, a column per month, then ``all``: the contrail
        CO2e of all the flights against their CO2 on Jet A-1 and per km flown, and the
        contrail CO2e saved per tonne of the budget.
    """

    def ratios(flights: pd.DataFrame) -> pd.Series:
        saved = compare_usage(flights)["co2e saved (t)"]
        co2e = flights["co2e (t)"].sum() - pd.concat([pd.Series({"Jet A-1": 0.0}), saved])
        return pd.concat(
            {
                "contrail co2e / co2": co2e / flights["co2 (t)"].sum(),
                "contrail co2e per km (kg)": KG_PER_T * co2e / flights["distance (km)"].sum(),
                "co2e saved per saf budget (t/t)": saved / usage_budget(flights),
            }
        )

    columns = {month: ratios(flights) for month, flights in impact.groupby(impact["day"].str[:7])}
    return pd.DataFrame({**columns, "all": ratios(impact)})


def best_days(impact: pd.DataFrame, tag: str, share: float, budget: float) -> pd.DataFrame:
    """Return the days of best benefit per tonne of SAF that a blend fuels within a budget.

    Every flight of a day gets the blend, those that lose included.

    Parameters
    ----------
    impact
        A row per flight, from `read_impact`.
    tag
        The tag of the blend's columns.
    share
        The SAF share of the blend.
    budget
        The SAF available, in tonnes; whole days, until the next one would exceed it.

    Returns
    -------
    pandas.DataFrame
        A row per day, best benefit per tonne of SAF first: the flights, the SAF, the benefit
        and the benefit per tonne of SAF.
    """
    by_day = blend_benefit(impact, tag, share).groupby("day")
    days = by_day[["saf (t)", "benefit (t)"]].sum()
    days.insert(0, "flights", by_day.size())
    days["benefit per saf (t/t)"] = days["benefit (t)"] / days["saf (t)"]
    ranked = days.sort_values("benefit per saf (t/t)", ascending=False)
    return ranked[ranked["saf (t)"].cumsum() <= budget]


def compare_days(impact: pd.DataFrame) -> pd.DataFrame:
    """Compare SAF on every flight of the best days with as much SAF on the best flights.

    The SAF available is that of a ``SAF_USAGE_SHARE`` blend on every flight.

    Parameters
    ----------
    impact
        A row per flight, from `read_impact`.

    Returns
    -------
    pandas.DataFrame
        A row per blend of ``TARGETED_BLENDS``: the days and flights getting SAF, the SAF, the
        contrail CO2e saved, per tonne of SAF, that saved by as much SAF on the best flights,
        and the first as a share of the second.
    """
    budget = usage_budget(impact)
    rows = {}
    for tag, share in TARGETED_BLENDS:
        days = best_days(impact, tag, share, budget)
        saf, saved = days["saf (t)"].sum(), days["benefit (t)"].sum()
        by_flight = best_flights(impact, tag, share, saf)["benefit (t)"].sum()
        rows[f"{PERCENT * share:g} % blend on the best days"] = {
            "days": len(days),
            "flights": days["flights"].sum(),
            "saf (t)": saf,
            "co2e saved (t)": saved,
            "saved per saf (t/t)": saved / saf,
            "best flights: co2e saved (t)": by_flight,
            "saved vs best flights (%)": PERCENT * saved / by_flight,
        }
    return pd.DataFrame(rows).T.astype({"days": int, "flights": int})


def saf_supplied(impact: pd.DataFrame) -> dict[str, pd.Series]:
    """Return the SAF that targeting by flight supplies per flight, per day and per week.

    The 50 % blend goes to the best flights, within the SAF of a ``SAF_USAGE_SHARE`` blend on
    every flight. Weeks run from Monday to Sunday.

    Parameters
    ----------
    impact
        A row per flight, from `read_impact`.

    Returns
    -------
    dict[str, pandas.Series]
        The SAF in tonnes, by key of ``SAF_BINS_T``: that of each flight getting some, and of
        every day and week of the run, 0 without any.
    """
    flights = best_flights(impact, SAF50, SAF50_SHARE, usage_budget(impact))
    all_days = sorted(impact["day"].unique())
    days = flights.groupby("day")["saf (t)"].sum().reindex(all_days, fill_value=0.0)
    weeks = days.groupby(week_of(days.index)).sum()
    return {"flight": flights["saf (t)"], "day": days, "week": weeks}


def week_of(days: pd.Index) -> pd.PeriodIndex:
    """Return the week, from Monday to Sunday, of each day."""
    return pd.to_datetime(days).to_period("W-SUN")


def supply_summary(supplied: dict[str, pd.Series]) -> pd.DataFrame:
    """Summarise the SAF supplied per flight, per day and per week.

    Parameters
    ----------
    supplied
        From `saf_supplied`.

    Returns
    -------
    pandas.DataFrame
        A row per flight, day and week: how many there are, how many get SAF, and the mean,
        median, 90th percentile and maximum, in tonnes, those without SAF included.
    """
    return pd.DataFrame(
        {
            f"per {period}": {
                "count": len(saf),
                "with saf": (saf > 0).sum(),
                "mean (t)": saf.mean(),
                "median (t)": saf.median(),
                "90th percentile (t)": saf.quantile(0.9),
                "max (t)": saf.max(),
            }
            for period, saf in supplied.items()
        }
    ).T.astype({"count": int, "with saf": int})


def style_axes(ax: plt.Axes) -> None:
    """Make the grid and axes recessive."""
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
    ax.tick_params(colors=INK_SECONDARY, labelsize="small")


def save(fig: plt.Figure, name: str) -> Path:
    """Save a figure to ``PLOTS`` and close it.

    Parameters
    ----------
    fig
        The figure.
    name
        The path in ``PLOTS``, without extension.

    Returns
    -------
    pathlib.Path
        The PNG written.
    """
    path = PLOTS / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=PLOT_DPI)
    plt.close(fig)
    return path


def plot_daily(days: pd.DataFrame, stem: str) -> Path:
    """Plot the contrail CO2e per day and fuel, the months side by side.

    Parameters
    ----------
    days
        A row per day, from `daily_totals`.
    stem
        Name of the run, for the file name.

    Returns
    -------
    pathlib.Path
        The PNG written.
    """
    fig, ax = plt.subplots(figsize=(12, 5), layout="constrained")
    dates = pd.to_datetime(days.index)
    month_of_day = dates.to_period("M")
    gaps = MONTH_GAP * pd.factorize(month_of_day)[0]
    positions = pd.Series(np.arange(len(days)) + gaps, index=days.index)
    ax.axhline(0, color=AXIS, linewidth=1)
    months = [month for _, month in positions.groupby(month_of_day)]
    for month in months:
        if month is not months[0]:
            ax.axvline(
                month.iloc[0] - (1 + MONTH_GAP) / 2,
                color=INK_SECONDARY,
                linewidth=1,
                linestyle=":",
            )
        ax.text(
            month.mean(),
            -0.08,
            f"{pd.Timestamp(month.index[0]):%B %Y}",
            transform=ax.get_xaxis_transform(),
            color=INK_SECONDARY,
            ha="center",
            va="top",
        )
        for label, _, colour in FUELS:
            ax.plot(
                month,
                days.loc[month.index, f"co2e {label} (t)"],
                color=colour,
                linewidth=1.5,
                marker="o",
                markersize=4,
                label=label if month is months[0] else None,
            )
    ticked = (dates.day == 1) | (dates.day % DAY_TICKS == 0)
    ax.set_xticks(positions[ticked], dates.day[ticked])
    ax.set_xlim(-1, positions.iloc[-1] + 1)
    ax.set_ylabel("Contrail CO2e (t)", color=INK_SECONDARY)
    ax.set_title("Contrail CO2e per day and fuel", color=INK, loc="left")
    ax.legend(frameon=False, labelcolor=INK, fontsize="small", loc="upper right")
    style_axes(ax)
    return save(fig, f"{stem}_daily")


def plot_concentration(impact: pd.DataFrame, stem: str) -> Path:
    """Plot the share of the contrail warming by share of the flights, on Jet A-1.

    Parameters
    ----------
    impact
        A row per flight, from `read_impact`.
    stem
        Name of the run, for the file name.

    Returns
    -------
    pathlib.Path
        The PNG written.
    """
    flights, shares = impact_shares(impact["co2e (t)"])
    fig, ax = plt.subplots(figsize=(6, 5), layout="constrained")
    ax.plot(PERCENT * flights, PERCENT * shares, color=COLOURS["Jet A-1"], linewidth=2)
    ax.plot([0, PERCENT], [0, PERCENT], color=AXIS, linewidth=1, linestyle="--")
    ax.text(55, 45, "equal shares", color=INK_SECONDARY, fontsize="small", rotation=38)
    ax.set_xlabel("Flights, largest contrail warming first (%)", color=INK_SECONDARY)
    ax.set_ylabel("Share of the contrail warming (%)", color=INK_SECONDARY)
    ax.set_title(f"{len(impact)} flights on Jet A-1", color=INK, loc="left")
    ax.set_xlim(0, PERCENT)
    ax.set_ylim(0, PERCENT + 2)
    style_axes(ax)
    return save(fig, f"{stem}_concentration")


def plot_reduction(impact: pd.DataFrame, stem: str) -> Path:
    """Plot each flight's contrail CO2e change against its cruise nvPM number change.

    For 100 % SAF against Jet A-1, flights of at least ``MIN_CO2E_T`` of contrail CO2e.

    Parameters
    ----------
    impact
        A row per flight, from `read_impact`.
    stem
        Name of the run, for the file name.

    Returns
    -------
    pathlib.Path
        The PNG written.
    """
    flights = impact[impact["co2e (t)"] >= MIN_CO2E_T]
    nvpm = PERCENT * (
        flights["nvpm_ei_n cruise saf100 (kg-1)"] / flights["nvpm_ei_n cruise (kg-1)"] - 1
    )
    co2e = PERCENT * (flights["co2e saf100 (t)"] / flights["co2e (t)"] - 1)
    fig, ax = plt.subplots(figsize=(7, 5), layout="constrained")
    ax.axhline(0, color=AXIS, linewidth=1)
    ax.scatter(
        nvpm, co2e, s=MARKER_SIZE, color=COLOURS["100 % SAF"], edgecolor="white", linewidth=1
    )
    ax.set_xlabel("Change of the nvPM number in cruise (%)", color=INK_SECONDARY)
    ax.set_ylabel("Change of the contrail CO2e (%)", color=INK_SECONDARY)
    ax.set_title(
        f"100 % SAF against Jet A-1, {len(flights)} flights of at least {MIN_CO2E_T:g} t CO2e",
        color=INK,
        loc="left",
    )
    style_axes(ax)
    return save(fig, f"{stem}_saf_reduction")


def plot_targeting(flights: pd.DataFrame, usage: pd.DataFrame, stem: str) -> Path:
    """Plot the cumulative contrail benefit of 50 % SAF by SAF allocated, best flights first.

    Flights are ranked by benefit per tonne of SAF; those that lose bring the curve down at
    the end. A vertical line marks the SAF making ``SAF_USAGE_SHARE`` of all the fuel burnt,
    and a horizontal one what that SAF saves blended on every flight.

    Parameters
    ----------
    flights
        A row per flight, from `blend_benefit` for the 50 % blend.
    usage
        The ways of using that SAF, from `compare_usage`, the spread blend first.
    stem
        Name of the run, for the file name.

    Returns
    -------
    pathlib.Path
        The PNG written.
    """
    ranked = flights.sort_values("benefit per saf (t/t)", ascending=False)
    saf = np.concatenate([[0.0], ranked["saf (t)"].cumsum().to_numpy()])
    benefit = np.concatenate([[0.0], ranked["benefit (t)"].cumsum().to_numpy()])
    fig, ax = plt.subplots(figsize=(7, 5), layout="constrained")
    ax.plot(saf, benefit, color=COLOURS["50 % SAF"], linewidth=2)
    budget = usage["saf (t)"].iloc[0]
    ax.axvline(budget, color=INK_SECONDARY, linewidth=1, linestyle="--")
    ax.annotate(
        f"SAF {PERCENT * SAF_USAGE_SHARE:g} % of all fuel: {budget:.0f} t SAF, "
        f"{np.interp(budget, saf, benefit):.0f} t CO2e saved",
        (budget, 0),
        xytext=(6, 10),
        textcoords="offset points",
        color=INK_SECONDARY,
        fontsize="small",
    )
    spread = usage["co2e saved (t)"].iloc[0]
    ax.axhline(spread, color=INK_SECONDARY, linewidth=1, linestyle=":")
    ax.annotate(
        f"{usage.index[0]}: {spread:.0f} t CO2e saved",
        (saf[-1], spread),
        xytext=(-6, 6),
        textcoords="offset points",
        ha="right",
        color=INK_SECONDARY,
        fontsize="small",
    )
    ax.set_xlabel("SAF allocated, best flights first (t)", color=INK_SECONDARY)
    ax.set_ylabel("Contrail CO2e saved (t)", color=INK_SECONDARY)
    ax.set_title(
        f"50 % SAF blend, {len(flights)} flights ranked by benefit per tonne of SAF",
        color=INK,
        loc="left",
    )
    ax.set_xlim(0, saf[-1])
    ax.set_ylim(0, None)
    style_axes(ax)
    return save(fig, f"{stem}_saf50_targeting")


def plot_ef_change(impact: pd.DataFrame, stem: str) -> Path:
    """Plot the change of the contrail EF by share of the flights getting SAF, per blend.

    Each blend of ``TARGETED_BLENDS`` goes to the flights of best benefit per tonne of SAF,
    until the SAF of a ``SAF_USAGE_SHARE`` blend on every flight runs out; circles mark where
    the SAF makes each of ``BUDGET_SHARES`` of all the fuel, and a dotted line the
    ``SAF_USAGE_SHARE`` blend on every flight. The change is that of the EF of all the
    flights against Jet A-1, the same in percent as that of the contrail CO2e.

    Parameters
    ----------
    impact
        A row per flight, from `read_impact`.
    stem
        Name of the run, for the file name.

    Returns
    -------
    pathlib.Path
        The PNG written.
    """
    budget = usage_budget(impact)
    total = impact["co2e (t)"].sum()
    fig, ax = plt.subplots(figsize=(7, 5), layout="constrained")
    last = 0.0
    for (label, tag, colour), (_, share) in zip(FUELS[2:], TARGETED_BLENDS, strict=True):
        fuelled = best_flights(impact, tag, share, budget)
        flights = PERCENT * np.arange(len(fuelled) + 1) / len(impact)
        change = np.concatenate(
            [[0.0], -PERCENT * fuelled["benefit (t)"].cumsum().to_numpy() / total]
        )
        ax.plot(flights, change, color=colour, linewidth=2)
        last = max(last, flights[-1])
        saf = fuelled["saf (t)"].cumsum().to_numpy()
        marked = [
            int((saf <= budget * budget_share / SAF_USAGE_SHARE).sum())
            for budget_share in BUDGET_SHARES
        ]
        ax.scatter(
            flights[marked],
            change[marked],
            s=MARKER_SIZE,
            color=colour,
            edgecolor="white",
            zorder=3,
        )
        for budget_share, mark in zip(BUDGET_SHARES, marked, strict=True):
            ax.annotate(
                f"{PERCENT * budget_share:g} %",
                (flights[mark], change[mark]),
                xytext=(4, 4),
                textcoords="offset points",
                color=INK_SECONDARY,
                fontsize="x-small",
            )
        ax.annotate(
            f"{label}: {change[-1]:.1f} %, {len(fuelled)} flights",
            (flights[-1], change[-1]),
            xytext=(0, -10),
            textcoords="offset points",
            ha="right" if flights[-1] == last else "left",  # the longest has no room
            va="top",
            color=INK,
            fontsize="small",
        )
    spread = blend_benefit(impact, USAGE_BLEND, SAF_USAGE_SHARE)["benefit (t)"].sum()
    spread_change = -PERCENT * spread / total
    spread_label = f"{PERCENT * SAF_USAGE_SHARE:g} % SAF"
    ax.axhline(spread_change, color=COLOURS[spread_label], linewidth=2, linestyle=":")
    ax.annotate(
        f"{spread_label} on every flight: {spread_change:.1f} %",
        (1, spread_change),
        xycoords=ax.get_yaxis_transform(),
        xytext=(-6, -6),
        textcoords="offset points",
        ha="right",
        va="top",
        color=INK,
        fontsize="small",
    )
    ax.axhline(0, color=AXIS, linewidth=1)
    ax.set_xlim(0, (1 + MARGIN) * last)
    ax.margins(y=MARGIN)
    ax.set_xlabel(
        "Flights getting SAF, best benefit per tonne of SAF first (%)", color=INK_SECONDARY
    )
    ax.set_ylabel("Change of the contrail EF against Jet A-1 (%)", color=INK_SECONDARY)
    ax.set_title(
        f"Targeted SAF making {', '.join(f'{PERCENT * b:g}' for b in BUDGET_SHARES[:-1])} "
        f"and {PERCENT * BUDGET_SHARES[-1]:g} % of all the fuel, {len(impact)} flights",
        color=INK,
        loc="left",
    )
    style_axes(ax)
    return save(fig, f"{stem}_ef_change")


def plot_days(impact: pd.DataFrame, stem: str) -> Path:
    """Plot the contrail benefit of 50 % SAF by SAF allocated, on the best days or flights.

    Up to the SAF of a ``SAF_USAGE_SHARE`` blend on every flight, whose own benefit is a
    dotted line. A marker per day, the ``LABELLED_DAYS`` best named.

    Parameters
    ----------
    impact
        A row per flight, from `read_impact`.
    stem
        Name of the run, for the file name.

    Returns
    -------
    pathlib.Path
        The PNG written.
    """
    budget = usage_budget(impact)
    days = best_days(impact, SAF50, SAF50_SHARE, budget)
    flights = best_flights(impact, SAF50, SAF50_SHARE, budget)
    fig, ax = plt.subplots(figsize=(7, 5), layout="constrained")
    for ranked, colour, marker, label in (
        (flights, COLOURS["50 % SAF"], None, f"Best flights: {len(flights)}"),
        (days, DAYS_COLOUR, "o", f"Best days: {len(days)}, {days['flights'].sum()} flights"),
    ):
        saf = np.concatenate([[0.0], ranked["saf (t)"].cumsum().to_numpy()])
        saved = np.concatenate([[0.0], ranked["benefit (t)"].cumsum().to_numpy()])
        ax.plot(saf, saved, color=colour, linewidth=2, marker=marker, markevery=slice(1, None))
        ax.annotate(
            f"{label}, {saved[-1]:.0f} t",
            (saf[-1], saved[-1]),
            xytext=(0, 8),
            textcoords="offset points",
            ha="right",
            color=INK,
            fontsize="small",
        )
    totals = days[["saf (t)", "benefit (t)"]].cumsum().head(LABELLED_DAYS)
    for day, (saf_t, saved_t) in zip(totals.index, totals.to_numpy(), strict=True):
        ax.annotate(
            f"{pd.Timestamp(day):%-d %b}",
            (saf_t, saved_t),
            xytext=(6, -10),
            textcoords="offset points",
            color=INK_SECONDARY,
            fontsize="x-small",
        )
    spread = blend_benefit(impact, USAGE_BLEND, SAF_USAGE_SHARE)["benefit (t)"].sum()
    ax.axhline(spread, color=INK_SECONDARY, linewidth=1, linestyle=":")
    ax.annotate(
        f"{PERCENT * SAF_USAGE_SHARE:g} % blend on every flight: {spread:.0f} t",
        (budget, spread),
        xytext=(0, 5),
        textcoords="offset points",
        ha="right",
        color=INK_SECONDARY,
        fontsize="small",
    )
    ax.set_xlim(0, (1 + MARGIN / 2) * budget)
    ax.set_ylim(0, None)
    ax.set_xlabel(
        f"SAF allocated, up to {PERCENT * SAF_USAGE_SHARE:g} % of all the fuel (t)",
        color=INK_SECONDARY,
    )
    ax.set_ylabel("Contrail CO2e saved (t)", color=INK_SECONDARY)
    ax.set_title("50 % SAF on the best days or on the best flights", color=INK, loc="left")
    style_axes(ax)
    return save(fig, f"{stem}_saf50_days")


def plot_saf_supply(supplied: dict[str, pd.Series], stem: str) -> Path:
    """Plot the histograms of the SAF that targeting supplies per flight, day and week.

    Days and weeks without SAF are left out of the bars, and counted in the titles.

    Parameters
    ----------
    supplied
        From `saf_supplied`.
    stem
        Name of the run, for the file name.

    Returns
    -------
    pathlib.Path
        The PNG written.
    """
    fig, axes = plt.subplots(1, len(supplied), figsize=(12, 4.5), layout="constrained")
    days_in_week = pd.Series(week_of(supplied["day"].index)).value_counts()
    titles = {
        "flight": f"Per flight: {len(supplied['flight'])} flights",
        "day": f"Per day: {(supplied['day'] > 0).sum()} of {len(supplied['day'])} days",
        "week": f"Per week: {(supplied['week'] > 0).sum()} of {len(supplied['week'])} weeks, "
        f"{(days_in_week < DAYS_PER_WEEK).sum()} incomplete",
    }
    for ax, (period, saf) in zip(axes, supplied.items(), strict=True):
        width = SAF_BINS_T[period]
        bins = np.arange(0, saf.max() + width, width)
        ax.hist(saf[saf > 0], bins=bins, color=COLOURS["50 % SAF"], edgecolor="white")
        ax.set_xlim(0, bins[-1])
        for axis in (ax.xaxis, ax.yaxis):
            axis.set_major_locator(MaxNLocator(integer=True, steps=[1, 2, 5, 10]))
        ax.set_xlabel(f"SAF per {period} (t), bins of {width:g} t", color=INK_SECONDARY)
        ax.set_ylabel(f"Number of {period}s", color=INK_SECONDARY)
        ax.set_title(
            f"{titles[period]}\nLargest: {saf.max():.1f} t",
            color=INK,
            loc="left",
            fontsize="medium",
        )
        style_axes(ax)
    fig.suptitle(
        f"SAF supplied to the best flights as a 50 % blend, {supplied['flight'].sum():.0f} t",
        color=INK,
        x=0.01,
        ha="left",
    )
    return save(fig, f"{stem}_saf50_supply")


def plot_blend_changes(changes: pd.DataFrame, stem: str) -> Path:
    """Plot the change of the contrail EF, the nvPM emissions and the fuel with the blend.

    Parameters
    ----------
    changes
        From `blend_changes`.
    stem
        Name of the run, for the file name.

    Returns
    -------
    pathlib.Path
        The PNG written.
    """
    fig, ax = plt.subplots(figsize=(7, 5), layout="constrained")
    for label, colour in BLEND_VARIABLES:
        ax.plot(
            changes.index,
            changes[label],
            color=colour,
            linewidth=2,
            marker="o",
            markersize=6,
            markeredgecolor="white",
        )
        ax.annotate(
            f"{label}: {changes[label].iloc[-1]:.1f} %",
            (changes.index[-1], changes[label].iloc[-1]),
            xytext=(8, 0),
            textcoords="offset points",
            va="center",
            color=INK,
            fontsize="small",
        )
    ax.axhline(0, color=AXIS, linewidth=1)
    ax.set_xticks(changes.index)
    ax.set_xlim(0, PERCENT)
    ax.set_xlabel("SAF in the blend (%)", color=INK_SECONDARY)
    ax.set_ylabel("Change against Jet A-1 (%)", color=INK_SECONDARY)
    ax.set_title("Contrails, nvPM and fuel by SAF blend, all flights", color=INK, loc="left")
    style_axes(ax)
    return save(fig, f"{stem}_blend_changes")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the command line.

    Parameters
    ----------
    argv
        The arguments; those of the command line by default.

    Returns
    -------
    argparse.Namespace
        ``csv``, the CSVs of the run, and ``name``, its name in the figure files.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument(
        "csv",
        nargs="*",
        type=Path,
        help=f"CSVs of a run, read as one (default: {CSV_PATTERN} in the folder)",
    )
    parser.add_argument(
        "--folder",
        default=DEFAULT_FOLDER,
        help="subfolder of output/ to read without CSVs, such as scaled or scaled_meem "
        "(default: %(default)s)",
    )
    parser.add_argument(
        "--name",
        help="name of the run in the figure files (default: the stem of a single CSV, "
        "else the first and last days)",
    )
    args = parser.parse_args(argv)
    args.csv = args.csv or sorted((OUTPUT / args.folder).glob(CSV_PATTERN))
    if not args.csv:
        parser.error(f"no CSV given and none in {OUTPUT / args.folder} matches {CSV_PATTERN}")
    if len({path.resolve().parent for path in args.csv}) > 1:
        parser.error("the CSVs come from several folders: they hold the same flights")
    return args


def main(argv: list[str] | None = None) -> None:
    """Log the statistics of a run and save its figures.

    Parameters
    ----------
    argv
        The arguments; those of the command line by default.
    """
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    impact = pd.concat([read_impact(path) for path in args.csv], ignore_index=True)
    name = args.name or (
        args.csv[0].stem
        if len(args.csv) == 1
        else f"contrail_impact_{impact['day'].min()}_{impact['day'].max()}"
    )
    stem = f"{args.csv[0].resolve().parent.name}/{name}"
    days = daily_totals(impact)
    LOG.info(
        "%s: %d flights over %d days, %d with persistent contrails",
        ", ".join(path.name for path in args.csv),
        len(impact),
        len(days),
        (impact["ef (J)"] != 0).sum(),
    )
    LOG.info("Totals per month\n%s\n", month_totals(impact).round(2).to_string())
    LOG.info("Totals per fuel\n%s\n", fuel_totals(impact).round(2).to_string())
    changes = blend_changes(impact)
    LOG.info("Change against Jet A-1 (%%)\n%s\n", changes.round(2).to_string())
    LOG.info("Per day\n%s\n", days.round(2).to_string())
    LOG.info(
        "Per aircraft type, top %d\n%s\n",
        TOP_TYPES,
        type_totals(impact).head(TOP_TYPES).to_string(float_format="{:.3g}".format),
    )
    flights, shares = impact_shares(impact["co2e (t)"])
    for top in TOP_SHARES:
        LOG.info(
            "Top %g %% of the flights (%d): %.0f %% of the contrail warming on Jet A-1",
            PERCENT * top,
            round(top * len(impact)),
            PERCENT * np.interp(top, flights, shares),
        )
    benefit = blend_benefit(impact, SAF50, SAF50_SHARE)
    log_benefit(benefit)
    usage = compare_usage(impact)
    LOG.info(
        "SAF making %g %% of all the fuel, spread or targeted\n%s\n",
        PERCENT * SAF_USAGE_SHARE,
        usage.round(2).to_string(),
    )
    LOG.info(
        "Contrail ratios per month with that SAF budget\n%s\n",
        budget_ratios(impact).round(3).to_string(),
    )
    LOG.info(
        "The same SAF on every flight of the best days\n%s\n",
        compare_days(impact).round(2).to_string(),
    )
    LOG.info(
        "Best days for the 50 %% blend\n%s\n",
        best_days(impact, SAF50, SAF50_SHARE, usage_budget(impact)).round(2).to_string(),
    )
    supplied = saf_supplied(impact)
    LOG.info(
        "SAF supplied to the best flights as a 50 %% blend\n%s\n",
        supply_summary(supplied).round(2).to_string(),
    )
    for path in (
        plot_daily(days, stem),
        plot_concentration(impact, stem),
        plot_reduction(impact, stem),
        plot_targeting(benefit, usage, stem),
        plot_ef_change(impact, stem),
        plot_days(impact, stem),
        plot_saf_supply(supplied, stem),
        plot_blend_changes(changes, stem),
    ):
        LOG.info("Figure saved to %s", path)


if __name__ == "__main__":
    main()
