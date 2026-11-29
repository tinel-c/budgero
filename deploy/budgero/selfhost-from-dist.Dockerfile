# syntax=docker/dockerfile:1.6
# Go-only image build using a prebuilt frontend dist/ (for low-RAM hosts).

FROM --platform=$BUILDPLATFORM golang:1.26.11-alpine AS server-builder

WORKDIR /app

RUN apk add --no-cache git

COPY packages/server/go.mod packages/server/go.sum ./
RUN --mount=type=cache,target=/go/pkg/mod \
    go mod download

COPY packages/server/ ./
COPY packages/app/dist ./dist

ARG TARGETOS TARGETARCH
RUN --mount=type=cache,target=/go/pkg/mod \
    --mount=type=cache,target=/root/.cache/go-build \
    CGO_ENABLED=0 GOOS=$TARGETOS GOARCH=$TARGETARCH go build -trimpath -ldflags="-s -w" -o budgero ./cmd/selfhost

FROM alpine:3.24 AS runtime

RUN apk upgrade --no-cache && apk add --no-cache ca-certificates tzdata
RUN addgroup -g 1001 -S budgero && \
    adduser -S budgero -u 1001 -G budgero

WORKDIR /app
COPY --from=server-builder /app/budgero /app/budgero
RUN mkdir -p /data && chown -R budgero:budgero /data /app

ENV PORT=3001
ENV SELF_HOSTABLE=true
ENV DB_PATH=/data/budgero.db

USER budgero
EXPOSE 3001
VOLUME ["/data"]
ENTRYPOINT ["/app/budgero"]
CMD ["serve"]
