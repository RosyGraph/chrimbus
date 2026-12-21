package main

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
	"log"
	"net/http"
	"os"
	"strconv"
	"time"

	"chrimbus/server/spec"
)

const defaultMaxPatternBytes int64 = 64 << 20
const defaultPort = 8080
const defaultDBPath = "chrimbus.db"

type serverConfig struct {
	publicGallery     bool
	apiKey            string // Retained for source compatibility; no longer authenticates submissions.
	piAPIKey          string
	maxQueuedPatterns int
	maxPatternBytes   int64
	port              int
	dbPath            string
	apiKeyPepper      []byte
	claimBaseURL      string
}

func serverConfigFromEnv() (serverConfig, error) {
	piAPIKey := os.Getenv("CHRIMBUS_PI_API_KEY")
	if piAPIKey == "" {
		return serverConfig{}, errors.New("CHRIMBUS_PI_API_KEY must be set")
	}
	pepper := os.Getenv("CHRIMBUS_API_KEY_PEPPER")

	maxPatternBytes, err := maxPatternBytesFromEnv()
	if err != nil {
		return serverConfig{}, err
	}
	port, err := portFromEnv()
	if err != nil {
		return serverConfig{}, err
	}
	dbPath := os.Getenv("CHRIMBUS_DB_PATH")
	if dbPath == "" {
		dbPath = defaultDBPath
	}
	return serverConfig{
		publicGallery:     os.Getenv("CHRIMBUS_PUBLIC_GALLERY") == "true",
		piAPIKey:          piAPIKey,
		maxQueuedPatterns: defaultMaxQueuedPatterns,
		maxPatternBytes:   maxPatternBytes,
		port:              port,
		dbPath:            dbPath,
		apiKeyPepper:      []byte(pepper),
		claimBaseURL:      envOrDefault("CHRIMBUS_CLAIM_BASE_URL", "https://api.chrimbus.rosygraph.com/claim/"),
	}, nil
}

func envOrDefault(name, fallback string) string {
	if value := os.Getenv(name); value != "" {
		return value
	}
	return fallback
}

func portFromEnv() (int, error) {
	value := os.Getenv("PORT")
	if value == "" {
		return defaultPort, nil
	}
	port, err := strconv.Atoi(value)
	if err != nil || port < 1 || port > 65535 {
		return 0, errors.New("PORT must be an integer from 1 to 65535")
	}
	return port, nil
}

func maxQueuedPatternsFromEnv() (int, error) {
	value := os.Getenv("CHRIMBUS_MAX_QUEUED_PATTERNS")
	if value == "" {
		return defaultMaxQueuedPatterns, nil
	}
	maxQueued, err := strconv.Atoi(value)
	if err != nil {
		return 0, fmt.Errorf("CHRIMBUS_MAX_QUEUED_PATTERNS must be a positive integer: %w", err)
	}
	if maxQueued <= 0 {
		return 0, errors.New("CHRIMBUS_MAX_QUEUED_PATTERNS must be a positive integer")
	}
	return maxQueued, nil
}

func maxPatternBytesFromEnv() (int64, error) {
	value := os.Getenv("CHRIMBUS_MAX_PATTERN_BYTES")
	if value == "" {
		return defaultMaxPatternBytes, nil
	}
	maxBytes, err := strconv.ParseInt(value, 10, 64)
	if err != nil {
		return 0, fmt.Errorf("CHRIMBUS_MAX_PATTERN_BYTES must be a positive integer: %w", err)
	}
	if maxBytes <= 0 {
		return 0, errors.New("CHRIMBUS_MAX_PATTERN_BYTES must be a positive integer")
	}
	return maxBytes, nil
}

func pattern(cfg serverConfig, db *sql.DB) http.HandlerFunc {
	return func(w http.ResponseWriter, req *http.Request) {
		if len(cfg.apiKeyPepper) < 32 {
			http.Error(w, "API key authentication is not configured", http.StatusServiceUnavailable)
			return
		}
		author, authErr := authenticateSubmitter(req.Context(), cfg, db, req.Header.Get("Authorization"))
		if authErr != nil {
			if errors.Is(authErr, errInvalidSubmitter) {
				http.Error(w, "unauthorized", http.StatusUnauthorized)
			} else {
				http.Error(w, "could not authenticate API key", http.StatusInternalServerError)
			}
			return
		}
		defer req.Body.Close()
		body := http.MaxBytesReader(w, req.Body, cfg.maxPatternBytes)
		animation, err := spec.Parse(body)
		if err != nil {
			var maxBytesErr *http.MaxBytesError
			if errors.As(err, &maxBytesErr) {
				http.Error(w, "pattern body too large", http.StatusRequestEntityTooLarge)
				return
			}
			http.Error(w, "failed to read body", http.StatusBadRequest)
			return
		}
		if err := savePattern(db, animation, author, cfg.maxQueuedPatterns); err != nil {
			if errors.Is(err, errSubmissionRateLimit) {
				http.Error(w, "submission rate limit exceeded", http.StatusTooManyRequests)
				return
			}
			http.Error(w, "failed to save pattern", http.StatusInternalServerError)
			return
		}
		w.WriteHeader(http.StatusCreated)
	}
}

func nextPattern(cfg serverConfig, db *sql.DB) http.HandlerFunc {
	return func(w http.ResponseWriter, req *http.Request) {
		if cfg.piAPIKey == "" || req.Header.Get("Authorization") != "Bearer "+cfg.piAPIKey {
			w.WriteHeader(http.StatusUnauthorized)
			return
		}

		animation, err := claimNextPattern(req.Context(), db)
		if errors.Is(err, sql.ErrNoRows) {
			w.WriteHeader(http.StatusNoContent)
			return
		}
		if err != nil {
			http.Error(w, "failed to claim pattern", http.StatusInternalServerError)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(animation))
	}
}

func health(db *sql.DB) http.HandlerFunc {
	return func(w http.ResponseWriter, req *http.Request) {
		ctx, cancel := context.WithTimeout(req.Context(), time.Second)
		defer cancel()
		if err := db.PingContext(ctx); err != nil {
			http.Error(w, "database unavailable", http.StatusServiceUnavailable)
			return
		}
		w.Header().Set("Content-Type", "text/plain; charset=utf-8")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte("ok\n"))
	}
}

func routes(cfg serverConfig, db *sql.DB) http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", health(db))
	mux.HandleFunc("GET /pattern", nextPattern(cfg, db))
	mux.HandleFunc("POST /pattern", pattern(cfg, db))
	registerUserRoutes(mux, cfg, db)
	if cfg.publicGallery {
		registerGallery(mux, db)
	}
	return mux
}

func main() {
	cfg, err := serverConfigFromEnv()
	if err != nil {
		log.Fatal(err)
	}
	db, err := openDB(cfg.dbPath)
	if err != nil {
		log.Fatal(err)
	}
	defer db.Close()

	server := &http.Server{
		Addr:              fmt.Sprintf(":%d", cfg.port),
		Handler:           routes(cfg, db),
		ReadHeaderTimeout: 5 * time.Second,
		IdleTimeout:       60 * time.Second,
	}
	log.Printf("listening on :%d", cfg.port)
	if err := server.ListenAndServe(); err != nil {
		log.Fatal(err)
	}
}
