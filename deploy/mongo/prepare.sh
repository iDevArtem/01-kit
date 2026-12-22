#!/bin/bash
# Dockerfile applications mount host directories. Never expose the DB volume to this job.
set -euo pipefail
umask 077
cd /exports
fail() { echo "Shared directory preparation stopped: $1" >&2; exit 1; }
[[ $KIT_MONGO_HOST =~ ^[a-z][a-z0-9-]{1,60}[a-z0-9]$ ]] || fail hostname
[[ $(stat -c %u .) == 0 && ! $(find . -maxdepth 0 -perm /022) ]] || fail 'unsafe parent'
exec 9<.
flock -n 9 || fail 'directory in use'
for role in api worker; do
    src=/clients/$role
    [[ $(<"$src/identity") == "$KIT_DATABASE $KIT_MONGO_HOST" ]] || fail 'wrong credential volume'
    if [[ ! -e $role && ! -L $role ]]; then
        # Publish only complete sets. The application UID can read but cannot replace them.
        tmp=$(mktemp -d "./.$role.XXXXXXXX")
        for file in identity ca.pem "$role"; do
            [[ -s $src/$file && ! -L $src/$file ]] || fail 'invalid credential'
            install -m 0440 "$src/$file" "$tmp/$file"
        done
        chmod 0750 "$tmp"
        mv -T "$tmp" "$role"
    fi
    [[ -d $role && ! -L $role && $(stat -c %u:%g:%a "$role") == 0:10001:750 ]] || fail "$role directory"
    for file in identity ca.pem "$role"; do
        dest=$role/$file
        [[ -f $dest && ! -L $dest && $(stat -c %u:%g:%a "$dest") == 0:10001:440 ]] || fail "$role permissions"
        cmp -s "$src/$file" "$dest" || fail "$role credential mismatch"
    done
done
if [[ ! -e objects && ! -L objects ]]; then
    mkdir objects
    chown 10001:10001 objects
fi
[[ -d objects && ! -L objects && $(stat -c %u:%g:%a objects) == 10001:10001:700 ]] || fail 'objects directory'
echo 'Application directories ready'
