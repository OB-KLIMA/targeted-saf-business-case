# Architecture

This document describes the high-level architecture of `targeted-saf`.
Read it first to find your way around the code. It explains *where things are*
and *why*, not *how* each function works: that belongs in docstrings.

Keep it short, and update it when you add, move or remove a top-level module.

## Bird's eye view

A research project that builds the business case for the targeted SAF service. Notebooks in
`notebooks/` carry the analysis; the reusable code they call lives in `src/targeted_saf/`.

```
piaf-datalake (weather, Eurocontrol flights) ──> targeted_saf ──> notebooks ──> business case
                                                  (pycontrails: contrail impact)
```

## Code map

| Path                    | Role                                                       |
| ----------------------- | ---------------------------------------------------------- |
| `src/targeted_saf/`    | The installable package.                                   |
| `src/targeted_saf/config.py` | Settings, read from the environment and `.env`.      |
| `notebooks/`            | The analysis behind the business case.                     |
| `scripts/eurocontrol_flights.py` | The notebook's contrail impact analysis over several days: a map per day in `plots/`, a CSV in `output/`, in a subfolder per version (`original`, `scaled`, with `_meem` for MEEM2). |
| `scripts/business_jets.py` | Aircraft parameters of business jets from the published specifications of `business_jet_specs.csv`, for `--scale-stand-ins`. |
| `scripts/contrail_stats.py` | Statistics of the CSVs of a run: totals per month, fuel, day and aircraft type, impact concentration, the flight-by-flight benefit of 50 % SAF, 5 % of all fuel as SAF spread or targeted, the change of contrails and nvPM with the blend, and six figures in the same subfolder of `plots/`. |
| `scripts/slurm/`        | Slurm job running the script on a batch of days.                  |
