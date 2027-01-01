# The web app. Built from the repo root: `docker build -f apps/web/Dockerfile .`
FROM node:24-slim AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
COPY apps/web/package.json apps/web/
COPY packages/types/package.json packages/types/
RUN npm ci --no-audit --no-fund
COPY tsconfig.base.json ./
COPY packages packages
COPY apps/web apps/web
# The compose service that /api/* goes to. Next fixes it in the build.
ARG API_ORIGIN=http://api:3001
RUN API_ORIGIN=$API_ORIGIN npm run build -w apps/web

FROM node:24-slim
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build --chown=node /app/apps/web/.next/standalone ./
COPY --from=build --chown=node /app/apps/web/.next/static ./apps/web/.next/static
COPY --from=build --chown=node /app/apps/web/public ./apps/web/public
USER node
EXPOSE 3000
CMD ["node", "apps/web/server.js"]
