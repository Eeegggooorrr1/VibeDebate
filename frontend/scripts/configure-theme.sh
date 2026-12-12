#!/bin/sh
set -eu
kcadm() {
  if [ -n "${KCADM_CONFIG:-}" ]; then
    /opt/keycloak/bin/kcadm.sh "$@" --config "$KCADM_CONFIG"
  else
    /opt/keycloak/bin/kcadm.sh "$@"
  fi
}

attempt=0
until kcadm config credentials --server http://keycloak:8080 --realm master --user "$THEME_ADMIN" --password "$THEME_PASSWORD" >/dev/null 2>&1; do
  attempt=$((attempt + 1))
  if [ "$attempt" -ge 60 ]; then
    echo "Keycloak theme setup failed: check realm admin credentials." >&2
    exit 1
  fi
  sleep 2
done
kcadm update realms/vibedebate -s loginTheme=copper -s internationalizationEnabled=true -s 'supportedLocales=["ru","en"]' -s defaultLocale=ru

flow=$(kcadm get realms/vibedebate --fields registrationFlow --format csv --noquotes)
executions="authentication/flows/$flow/executions"
rows=$(kcadm get "$executions" -r vibedebate --fields providerId,id,priority,requirement --format csv --noquotes)
while IFS=, read -r provider execution priority requirement; do
  if [ "$provider" = registration-terms-and-conditions ]; then
    if [ "$requirement" != REQUIRED ]; then
      kcadm update "$executions" -r vibedebate -n -s "id=$execution" -s "priority=$priority" -s requirement=REQUIRED
    fi
    echo "VibeDebate login theme and registration agreement configured."
    exit 0
  fi
done <<EOF
$rows
EOF
echo "The Keycloak registration flow is missing the Terms and Conditions execution." >&2
exit 1
