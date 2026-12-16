FROM golang:1.26-alpine AS build

WORKDIR /src

COPY go.mod go.sum ./
RUN go mod download

COPY server ./server
COPY spec ./spec
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/chrimbus-server ./server

FROM scratch

COPY --from=build /out/chrimbus-server /chrimbus-server

EXPOSE 8080
ENTRYPOINT ["/chrimbus-server"]
