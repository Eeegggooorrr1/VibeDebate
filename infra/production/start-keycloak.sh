#!/bin/bash
set -eu
mkdir -p /opt/keycloak/data/import
cp /opt/keycloak/conf/vibedebate-realm.json /opt/keycloak/data/import/
exec /opt/keycloak/bin/kc.sh start --optimized --import-realm
