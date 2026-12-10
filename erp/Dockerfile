# Imagen del ERP: Odoo Community + módulos propios.
# Se construye una sola vez en CI y la misma imagen se promueve dev -> test -> prod.
# Etiqueta fechada = build reproducible. Dependabot propone las nuevas fechas (parches).
FROM odoo:19.0-20261203

ARG ERP_VERSION=0.0.0-local
ARG GIT_SHA=unknown
LABEL org.opencontainers.image.title="p-erp" \
      org.opencontainers.image.description="CRM/ERP basado en Odoo Community" \
      org.opencontainers.image.version="${ERP_VERSION}" \
      org.opencontainers.image.revision="${GIT_SHA}" \
      org.opencontainers.image.licenses="LGPL-3.0"

USER root
COPY requirements.txt /tmp/requirements.txt
RUN if grep -qvE '^\s*(#|$)' /tmp/requirements.txt; then \
        pip3 install --no-cache-dir --break-system-packages -r /tmp/requirements.txt; \
    fi && rm /tmp/requirements.txt

COPY docker/erp-entrypoint.sh docker/render_config.py /usr/local/bin/
COPY config/ /etc/odoo/templates/
COPY addons/ /mnt/extra-addons/
RUN chmod 0755 /usr/local/bin/erp-entrypoint.sh /usr/local/bin/render_config.py \
    && chown -R odoo:odoo /mnt/extra-addons \
    && echo "${ERP_VERSION}" > /etc/odoo/ERP_VERSION \
    && odoo --version > /etc/odoo/ODOO_BASE

USER odoo
ENV ERP_ENV=dev \
    ODOO_RC=/tmp/odoo.conf \
    ERP_VERSION=${ERP_VERSION}

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=5 \
    CMD python3 -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8069/web/health', timeout=4).status == 200 else 1)"

ENTRYPOINT ["/usr/local/bin/erp-entrypoint.sh"]
CMD ["odoo"]
