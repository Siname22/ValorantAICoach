# Multi-stage Dockerfile for Angular HUD Bento SPA
# Build Stage
ARG NODE_IMAGE=node:22.23.5-alpine
ARG NGINX_IMAGE=nginx:1.27-alpine
FROM ${NODE_IMAGE} AS builder

WORKDIR /app

COPY frontend/web/package.json frontend/web/package-lock.json ./
RUN node --version && npm --version && npm ci --no-audit --no-fund

COPY frontend/web ./
RUN npm run build && \
    if [ -d /app/dist/valorant-ai-coach-web/browser ]; then \
      cp -r /app/dist/valorant-ai-coach-web/browser /app/dist-final; \
    else \
      cp -r /app/dist/valorant-ai-coach-web /app/dist-final; \
    fi

# Production Stage with unprivileged Nginx
FROM ${NGINX_IMAGE}

# Remove default nginx website
RUN rm -rf /usr/share/nginx/html/* && \
    sed -i 's|pid        /run/nginx.pid;|pid /tmp/nginx.pid;|' /etc/nginx/nginx.conf && \
    chown -R nginx:nginx /var/cache/nginx /usr/share/nginx/html

COPY --chown=nginx:nginx --from=builder /app/dist-final /usr/share/nginx/html
COPY docker/nginx-spa.conf /etc/nginx/conf.d/default.conf

USER nginx

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD wget --quiet --tries=1 --spider http://127.0.0.1:8080/health || exit 1

CMD ["nginx", "-g", "daemon off;"]
