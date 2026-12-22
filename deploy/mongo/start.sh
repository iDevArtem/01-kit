#!/bin/bash
set -euo pipefail
umask 077
cd /data/db
check() {
    mongosh --quiet --norc --host localhost --tls --tlsCAFile keys/ca.pem /opt/kit/setup.js
}
if [[ $1 == health ]]; then
    [[ -f /tmp/kit-ready && -f keys/complete ]]
    export KIT_HEALTH=1
    check
    exit
fi
fail() { echo "MongoDB initialization stopped: $1" >&2; exit 1; }
[[ $KIT_DATABASE =~ ^[a-z][a-z0-9_]{2,48}$ && ! $KIT_DATABASE =~ ^(local|admin|config|kit_development|test_.*)$ ]] || fail database
[[ $KIT_MONGO_HOST =~ ^[a-z][a-z0-9-]{1,60}[a-z0-9]$ && $KIT_MONGO_HOST != localhost ]] || fail hostname
rm -f /tmp/kit-ready
# Lock the directory itself. Never bootstrap inside an unrecognized MongoDB volume.
exec 9<.
flock -n 9 || fail 'volume in use'
if [[ ! -e keys ]]; then
    [[ -z $(ls -A .) ]] || fail 'unknown data'
    for client in api worker; do
        [[ -z $(ls -A /clients/$client) ]] || fail 'existing client credentials'
    done
    mkdir initializing
    echo "$KIT_DATABASE $KIT_MONGO_HOST" > initializing/identity
    for user in admin api worker; do openssl rand -hex 32 > initializing/$user; done
    openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -x509 -days 3650 \
        -subj "/CN=$KIT_MONGO_HOST CA" -addext 'basicConstraints=critical,CA:TRUE' \
        -addext 'keyUsage=critical,keyCertSign,cRLSign' -keyout initializing/ca.key -out initializing/ca.pem
    touch initializing/pending
    mv initializing keys
fi
[[ $(<keys/identity) == "$KIT_DATABASE $KIT_MONGO_HOST" ]] || fail 'volume identity'
[[ -s keys/ca.key ]] || fail 'CA key missing'
for user in admin api worker; do
    grep -qxE '[a-f0-9]{64}' "keys/$user" || fail 'missing or invalid credential'
done
if [[ -e keys/complete ]]; then
    [[ -s WiredTiger && -s keys/server.pem && ! -e keys/pending ]] || fail 'incomplete volume'
    openssl x509 -in keys/server.pem -noout || fail 'invalid certificate'
elif [[ ! -e keys/pending ]]; then
    fail 'unknown initialization state'
fi
openssl x509 -in keys/ca.pem -checkend 2592000 -noout >/dev/null || fail 'CA expiry'
if [[ ! -e keys/server.pem ]] || ! openssl x509 -in keys/server.pem -checkend 2592000 -noout >/dev/null; then
    openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
        -subj "/O=Kit/OU=$KIT_MONGO_HOST/CN=$KIT_MONGO_HOST" \
        -addext "subjectAltName=DNS:$KIT_MONGO_HOST,DNS:localhost,IP:127.0.0.1" \
        -addext 'extendedKeyUsage=serverAuth,clientAuth' \
        -keyout keys/new.key -out keys/new.csr
    openssl x509 -req -days 365 -in keys/new.csr -CA keys/ca.pem -CAkey keys/ca.key \
        -copy_extensions copy -out keys/new.crt
    cat keys/new.crt keys/new.key > keys/new.pem
    mv keys/new.pem keys/server.pem
    rm keys/new.crt keys/new.key keys/new.csr
fi
openssl verify -CAfile keys/ca.pem -verify_hostname "$KIT_MONGO_HOST" keys/server.pem
mongod --dbpath /data/db --bind_ip_all --replSet kit --auth --clusterAuthMode x509 \
    --tlsMode requireTLS --tlsCAFile keys/ca.pem --tlsCertificateKeyFile keys/server.pem \
    --tlsAllowConnectionsWithoutCertificates --nounixsocket &
pid=$!
stop() { kill -TERM "$pid" 2>/dev/null || true; wait "$pid" || true; }
trap stop EXIT
trap 'exit 0' TERM INT
for attempt in {1..60}; do
    kill -0 "$pid" || fail mongod
    if (echo > /dev/tcp/127.0.0.1/27017) 2>/dev/null; then break; fi
    sleep 1
done
check
for user in api worker; do
    for file in ca.pem "$user" identity; do
        dest="/clients/$user/$file"
        if [[ ! -e $dest && ! -e keys/complete ]]; then
            install -m 0440 "keys/$file" "$dest"
        fi
        cmp -s "keys/$file" "$dest" || fail 'client volume mismatch'
    done
done
if [[ -e keys/pending ]]; then mv keys/pending keys/complete; fi
touch /tmp/kit-ready
echo 'MongoDB primary and service accounts ready'
wait "$pid"
