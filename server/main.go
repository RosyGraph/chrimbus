package main

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"net/http"
	"os"
	"strconv"
	"time"

	"chrimbus/server/spec"
	_ "modernc.org/sqlite"
)

const defaultMaxQueuedPatterns = 5
const defaultMaxPatternBytes int64 = 64 << 20
const defaultPort = 8080
const defaultDBPath = "chrimbus.db"

var errPatternQueueFull = errors.New("pattern queue is full")

type serverConfig struct {
	publicGallery     bool
	apiKey            string
	piAPIKey          string
	maxQueuedPatterns int
	maxPatternBytes   int64
	port              int
	dbPath            string
	apiKeyPepper      []byte
	claimBaseURL      string
}

func serverConfigFromEnv() (serverConfig, error) {
	apiKey := os.Getenv("CHRIMBUS_API_KEY")
	piAPIKey := os.Getenv("CHRIMBUS_PI_API_KEY")
	if apiKey == "" || piAPIKey == "" {
		return serverConfig{}, errors.New("CHRIMBUS_API_KEY and CHRIMBUS_PI_API_KEY must both be set")
	}
	if apiKey == piAPIKey {
		return serverConfig{}, errors.New("CHRIMBUS_API_KEY and CHRIMBUS_PI_API_KEY must be different")
	}
	pepper := os.Getenv("CHRIMBUS_API_KEY_PEPPER")

	maxQueuedPatterns, err := maxQueuedPatternsFromEnv()
	if err != nil {
		return serverConfig{}, err
	}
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
		apiKey:            apiKey,
		piAPIKey:          piAPIKey,
		maxQueuedPatterns: maxQueuedPatterns,
		maxPatternBytes:   maxPatternBytes,
		port:              port,
		dbPath:            dbPath,
		apiKeyPepper:      []byte(pepper),
		claimBaseURL:      envOrDefault("CHRIMBUS_CLAIM_BASE_URL", "https://chrimbus.rosygraph.com/api/claim/"),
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

func openDB(path string) (*sql.DB, error) {
	db, err := sql.Open("sqlite", path)
	if err != nil {
		return nil, err
	}
	_, err = db.Exec(`
		CREATE TABLE IF NOT EXISTS patterns (
			id INTEGER PRIMARY KEY,
			animation TEXT NOT NULL,
			pi_claimed_at DATETIME
		)
	`)
	if err == nil {
		_, err = db.Exec(`CREATE TABLE IF NOT EXISTS api_users (
			id INTEGER PRIMARY KEY,
			username TEXT NOT NULL UNIQUE,
			key_salt BLOB NOT NULL,
			key_nonce BLOB NOT NULL,
			encrypted_key BLOB NOT NULL,
			claim_hash BLOB,
			claim_nonce BLOB,
			encrypted_claim BLOB,
			created_at INTEGER NOT NULL,
			claim_expires_at INTEGER,
			claimed_at INTEGER,
			revoked_at INTEGER
		)`)
	}
	if err != nil {
		db.Close()
		return nil, err
	}
	return db, nil
}

func savePattern(db *sql.DB, animation *spec.Animation, maxQueued int) error {
	encoded, err := json.Marshal(animation)
	if err != nil {
		return err
	}

	tx, err := db.Begin()
	if err != nil {
		return err
	}
	defer tx.Rollback()

	var queued int
	if err := tx.QueryRow("SELECT COUNT(*) FROM patterns WHERE pi_claimed_at IS NULL").Scan(&queued); err != nil {
		return err
	}
	if queued >= maxQueued {
		return errPatternQueueFull
	}
	if _, err := tx.Exec("INSERT INTO patterns (animation) VALUES (?)", string(encoded)); err != nil {
		return err
	}
	return tx.Commit()
}

func pattern(cfg serverConfig, db *sql.DB) http.HandlerFunc {
	return func(w http.ResponseWriter, req *http.Request) {
		reqKey := req.Header.Get("Authorization")
		if cfg.apiKey == "" || reqKey != "Bearer "+cfg.apiKey {
			w.WriteHeader(http.StatusUnauthorized)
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
		if err := savePattern(db, animation, cfg.maxQueuedPatterns); err != nil {
			if errors.Is(err, errPatternQueueFull) {
				http.Error(w, "pattern queue is full", http.StatusServiceUnavailable)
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

		tx, err := db.BeginTx(req.Context(), nil)
		if err != nil {
			http.Error(w, "failed to claim pattern", http.StatusInternalServerError)
			return
		}
		defer tx.Rollback()

		var animation string
		err = tx.QueryRowContext(req.Context(), `
			UPDATE patterns
			SET pi_claimed_at = CURRENT_TIMESTAMP
			WHERE id = (
				SELECT id FROM patterns
				WHERE pi_claimed_at IS NULL
				ORDER BY id
				LIMIT 1
			)
			AND pi_claimed_at IS NULL
			RETURNING animation
		`).Scan(&animation)
		if errors.Is(err, sql.ErrNoRows) {
			w.WriteHeader(http.StatusNoContent)
			return
		}
		if err != nil {
			http.Error(w, "failed to claim pattern", http.StatusInternalServerError)
			return
		}
		if err := tx.Commit(); err != nil {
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
