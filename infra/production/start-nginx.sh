#!/bin/sh
set -eu

case "$PUBLIC_HOST" in
  ''|*[!A-Za-z0-9.-]*) echo 'Invalid PUBLIC_HOST' >&2; exit 1 ;;
esac
case "$PUBLIC_HTTPS_PORT" in
  ''|*[!0-9]*) echo 'Invalid PUBLIC_HTTPS_PORT' >&2; exit 1 ;;
esac
case "$API_PROXY_READ_TIMEOUT" in
  ''|*[!0-9smhd]*) echo 'Invalid API_PROXY_READ_TIMEOUT' >&2; exit 1 ;;
esac
case "$ADMIN_CIDR" in
  ''|*[!0-9A-Fa-f:./]*) echo 'Invalid ADMIN_CIDR' >&2; exit 1 ;;
esac
if [ "$PUBLIC_HTTPS_PORT" = 443 ]; then
  expected="https://$PUBLIC_HOST"
else
  expected="https://$PUBLIC_HOST:$PUBLIC_HTTPS_PORT"
fi
[ "$PUBLIC_ORIGIN" = "$expected" ] || { echo 'PUBLIC_ORIGIN does not match the HTTPS host and port' >&2; exit 1; }

envsubst '${PUBLIC_HOST} ${PUBLIC_ORIGIN} ${PUBLIC_HTTPS_PORT} ${ADMIN_CIDR} ${API_PROXY_READ_TIMEOUT}' \
  < /etc/vibedebate/nginx.conf.template > /tmp/nginx.conf
exec nginx -c /tmp/nginx.conf -g 'daemon off;' "$@"
