FROM node:24-alpine AS base
ENV NEXT_TELEMETRY_DISABLED=1

FROM base AS deps
WORKDIR /build
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY packages/ui/package.json packages/ui/
COPY packages/design-tokens/package.json packages/design-tokens/
COPY packages/api-client/package.json packages/api-client/
COPY apps/web/package.json apps/web/
RUN --mount=type=cache,target=/pnpm/store \
    npm install -g --no-audit --no-fund "$(node -p 'require("./package.json").packageManager')" \
    && pnpm install --frozen-lockfile --store-dir /pnpm/store

FROM deps AS builder
COPY packages/ packages/
COPY product.json ./
COPY apps/web/ apps/web/
ARG NEXT_PUBLIC_API_ORIGIN
RUN --network=none pnpm build

FROM base AS web
WORKDIR /app
ENV NODE_ENV=production HOSTNAME=0.0.0.0 PORT=3000
COPY --from=builder /build/apps/web/.next/standalone/ ./
COPY --from=builder /build/apps/web/.next/static/ apps/web/.next/static/
RUN mkdir -p apps/web/.next/cache && chown node:node apps/web/.next/cache
USER node
EXPOSE 3000
HEALTHCHECK --interval=20s --timeout=5s --start-period=15s \
    CMD ["node", "-e", "fetch('http://127.0.0.1:3000/').then(r=>process.exit(r.status===200?0:1))"]
CMD ["node", "apps/web/server.js"]
