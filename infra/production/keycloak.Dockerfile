FROM python:3.12-slim AS realm
COPY frontend/infra/realm.json /local-realm.json
COPY infra/production/realm.py /realm.py
RUN python /realm.py

FROM quay.io/keycloak/keycloak:26.4.2
RUN /opt/keycloak/bin/kc.sh build --db=postgres --health-enabled=true
COPY --from=realm /vibedebate-realm.json /opt/keycloak/conf/vibedebate-realm.json
COPY frontend/keycloak-theme/copper /opt/keycloak/themes/copper
COPY infra/production/start-keycloak.sh /opt/keycloak/bin/start-vibedebate.sh
USER 1000:0
ENTRYPOINT ["/bin/bash", "/opt/keycloak/bin/start-vibedebate.sh"]
