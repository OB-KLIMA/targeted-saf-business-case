# Architecture

This document describes the high-level architecture of `targeted-saf`.
Read it first to find your way around the code. It explains *where things are*
and *why*, not *how* each function works: that belongs in docstrings.

Keep it short, and update it when you add, move or remove a top-level module.

## Bird's eye view

A research project that builds the business case for the targeted SAF service. The
analysis is in `scripts/`; the notebooks in `notebooks/` walk through it.

```
piaf-datalake (weather, Eurocontrol flights) ──> scripts ──> notebooks ──> business case
                                              (pycontrails: contrail impact)
```

## Code map

| Path                    | Role                                                       |
| ----------------------- | ---------------------------------------------------------- |
| `src/targeted_saf/`    | The installable package.                                   |
| `src/targeted_saf/config.py` | Settings, read from the environment and `.env`.      |
| `notebooks/`            | Walkthrough of the analysis, calling the scripts' functions. |
| `scripts/eurocontrol_flights.py` | The contrail impact analysis over several days: a map per day in `plots/`, a CSV in `output/`, in a subfolder per version (`original`, `scaled`, with `_meem` for MEEM2, `_unterstrasser` for `--unterstrasser`). |
| `scripts/business_jets.py` | Aircraft parameters of business jets from the published specifications of `business_jet_specs.csv`, for `--scale-stand-ins`. |
| `scripts/contrail_stats.py` | Statistics of the CSVs of a run: totals per month, fuel, day and aircraft type, contrail CO2e against CO2, per km and saved per tonne of SAF budget, impact concentration, the flight-by-flight benefit of 50 % SAF, 5 % of all fuel as SAF spread or targeted by flight or by day, the SAF targeting supplies per flight, day and week, the change of contrails and nvPM with the blend, and eight figures in the same subfolder of `plots/`. |
| `scripts/slurm/`        | Slurm job running the script on a batch of days.                  |
