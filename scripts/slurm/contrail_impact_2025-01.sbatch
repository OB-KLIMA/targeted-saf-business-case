#!/bin/bash
# Contrail impact of the flights leaving Le Bourget, 1 to 10 January 2025.
# Submit from the repository root: sbatch scripts/slurm/contrail_impact_2025-01.sbatch
# The job mostly waits for the Copernicus Climate Data Store, hence one CPU on the default
# partition. Its log goes to output/, the maps to plots/, the results to
# output/contrail_impact_LFPB_20250101_10d.csv.
#SBATCH --job-name=contrails-2025-01
#SBATCH --partition=slow
#SBATCH --cpus-per-task=1
#SBATCH --mem=12G
#SBATCH --time=4-00:00:00
#SBATCH --output=output/slurm-%x-%j.log

set -euo pipefail
cd "${SLURM_SUBMIT_DIR}"
uv run --frozen python scripts/eurocontrol_flights.py --start 2025-01-01 --days 10 --drop-weather
