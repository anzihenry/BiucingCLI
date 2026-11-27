ARG BUILDER_IMAGE=golang:1.26.8-alpine
ARG RUNTIME_IMAGE=alpine:3.23.6

FROM ${BUILDER_IMAGE} AS builder
ARG GOPROXY=https://proxy.golang.org,direct
ARG GOSUMDB=sum.golang.org
WORKDIR /app
ENV GOPROXY=${GOPROXY}
ENV GOSUMDB=${GOSUMDB}
COPY go.mod go.sum ./
RUN go mod download
COPY . .
ARG TARGETARCH
RUN CGO_ENABLED=0 GOOS=linux GOARCH=${TARGETARCH:-amd64} go build -o /out/worker ./cmd/worker

FROM ${RUNTIME_IMAGE}
WORKDIR /app
COPY --from=builder /out/worker /usr/local/bin/worker
COPY configs ./configs
USER 65532:65532
CMD ["/usr/local/bin/worker"]
