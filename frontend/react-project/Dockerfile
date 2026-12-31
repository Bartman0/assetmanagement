# The production image: the web app built with Node, served by nginx together with the proxy to
# Django (docs/plan-react-upgrade.md, "Production layout"). nginx/ has the configuration.
# The API address is not baked in: the app calls the relative /api/v1/, so one image works for
# every environment.

# ---------- Build ----------
FROM node:26-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# ---------- Serve ----------
FROM nginx:1.30.9-alpine3.24
# openssl for the self-signed fallback certificate (nginx/40-tls-certificate.sh).
RUN apk add --no-cache openssl \
    && rm /etc/nginx/conf.d/default.conf \
    && mkdir -p /etc/nginx/snippets /etc/nginx/certs /var/www/acme /srv/static /srv/media
COPY nginx/default.conf /etc/nginx/conf.d/ams.conf
COPY nginx/django-proxy.conf nginx/security-headers.conf /etc/nginx/snippets/
COPY nginx/40-tls-certificate.sh /docker-entrypoint.d/
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80 443
