# web image (docs/architecture.md §2): build the React app with Node, serve it with Caddy,
# which also proxies /api and /media to the backend and handles HTTPS.
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM caddy:2
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
