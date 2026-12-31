FROM quay.io/keycloak/keycloak:26.8.4@sha256:d6fa62cdbf02f731d58ecc23d26dc90d3696a7bd839d6452189ad19b454bb165
ENV KC_DB=postgres KC_HEALTH_ENABLED=true KC_METRICS_ENABLED=true
RUN /opt/keycloak/bin/kc.sh build
COPY --chown=1000:0 cykord-staging-realm.json /opt/keycloak/data/import/
COPY --chown=1000:0 start.sh /opt/keycloak/bin/staging.sh
ENV KC_HTTP_ENABLED=true KC_HTTP_PORT=8080 KC_HOSTNAME_STRICT=true \
    KC_PROXY_HEADERS=xforwarded KC_CACHE=local KC_DB_SCHEMA=keycloak \
    KC_DB_USERNAME=keycloak_app KC_DB_POOL_INITIAL_SIZE=1 KC_DB_POOL_MIN_SIZE=1 KC_DB_POOL_MAX_SIZE=5
EXPOSE 8080
ENTRYPOINT ["/bin/bash","/opt/keycloak/bin/staging.sh"]
