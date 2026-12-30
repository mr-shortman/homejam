#!/bin/bash
# Backs up a server that runs with Docker Compose to a restic repository: a fresh snapshot of the database, all music and covers,
# and the configuration. Setup and restoring: docs/server.md, "Backups".
# Needs RESTIC_REPOSITORY and RESTIC_PASSWORD_FILE. HOMEJAM_DATA is the folder that is mounted as /data (default: ./data),
# HOMEJAM_MEDIA the one with the audio, when it is another one.
set -euo pipefail
cd "$(dirname "$0")/.."
data=$(realpath "${HOMEJAM_DATA:-data}")
media=$(realpath "${HOMEJAM_MEDIA:-$data}")

docker compose exec -T homejam python -m homejam.backup
# The snapshot has to be the one of this server, and not of another folder.
if [[ -z $(find "$data/backups/latest.db" -mmin -10) ]]; then
  echo "$data/backups/latest.db is not new. Is HOMEJAM_DATA the folder of this server?" >&2
  exit 1
fi

# The snapshot comes first: songs that are added or deleted from here on are at most superfluous or missing files.
# The live database is left out because a copy of it while it is written to can be damaged.
config=()
for file in .env compose*.yaml; do
  [[ -f $file ]] && config+=("$PWD/$file")
done
folders=("$data") skip=()
if [[ $media != "$data" ]]; then
  # Only what belongs to Homejam, and not twice what is left in the data folder from before a move.
  for part in audio music uploads; do
    [[ -d $media/$part ]] && folders+=("$media/$part")
    skip+=(--exclude "$data/$part")
  done
fi
# The songs with readable names have no second file, so their folder belongs to it wherever it is.
library=""
if grep -q '^COMPOSE_FILE=.*compose\.library\.yaml' .env 2>/dev/null; then
  library=$(sed -n 's/^LIBRARY_FOLDER=//p' .env | tail -n 1 | tr -d "\"'")
fi
if [[ -n $library ]]; then
  library=$(realpath "$library")
  folders+=("$library")
  # A restore keeps the previous songs in this folder, see setup.sh and node_backup.py.
  old_library='before-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]-[0-9][0-9][0-9][0-9][0-9][0-9]'
  pattern=$(printf '%s' "$library" | sed 's/[][\\*?]/\\&/g')
  skip+=(--exclude "$pattern/$old_library")
fi
restic backup --tag homejam --exclude-caches \
  --exclude "$data/postgres" --exclude "$data/tmp" --exclude "$data/transfer" --exclude "$data/transfer-library" --exclude "$data/restore" --exclude "$data/before-*" --exclude "$data/restic-cache" --exclude "$data/homejam.db*" --exclude "$data/backups/homejam-*.db" "${skip[@]}" \
  "${folders[@]}" "${config[@]}"
