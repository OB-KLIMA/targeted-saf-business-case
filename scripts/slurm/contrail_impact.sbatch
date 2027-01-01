#!/bin/bash
# Contrail impact of the flights leaving Le Bourget over a batch of days.
# Submit from the repository root with the first day and the number of days:
#   sbatch --job-name=contrails-20250111 scripts/slurm/contrail_impact.sbatch 2025-01-11 10
# More options go to the script as they are, such as --scale-stand-ins or --unterstrasser;
# --folder-suffix keeps the results of an earlier run, whose days would be skipped.
# The job mostly waits for ERA5, hence one CPU. Each date of ERA5 is deleted once the batch is
# done with it: run batches that share a date one after the other (--dependency=afterany).
# The maps go to plots/original_meem/, the results to
# output/original_meem/contrail_impact_LFPB_<first day>_<days>d.csv (other subfolders with these
# options), the log to output/slurm/, which Slurm does not create: mkdir -p output/slurm.
#SBATCH --job-name=contrails
#SBATCH --partition=slow
#SBATCH --cpus-per-task=1
#SBATCH --mem=12G
#SBATCH --time=4-00:00:00
#SBATCH --output=output/slurm/%x-%j.log

set -euo pipefail
if [[ $# -lt 2 ]]; then
    echo "usage: sbatch scripts/slurm/contrail_impact.sbatch <first day YYYY-MM-DD> <days> [options]" >&2
    exit 2
fi
cd "${SLURM_SUBMIT_DIR}"
uv run --frozen python scripts/eurocontrol_flights.py --start "$1" --days "$2" --drop-weather "${@:3}"
