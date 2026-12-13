package main

import (
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"net/http"
	"os"
	"strconv"

	"chrimbus/server/spec"
	_ "modernc.org/sqlite"
)

const defaultMaxQueuedPatterns = 5
const defaultMaxPatternBytes int64 = 64 << 20

var errPatternQueueFull = errors.New("pattern queue is full")

type serverConfig struct {
	apiKey            string
	maxQueuedPatterns int
	maxPatternBytes   int64
}

func serverConfigFromEnv() (serverConfig, error) {
	maxQueuedPatterns, err := maxQueuedPatternsFromEnv()
	if err != nil {
		return serverConfig{}, err
	}
	maxPatternBytes, err := maxPatternBytesFromEnv()
	if err != nil {
		return serverConfig{}, err
	}
	return serverConfig{
		apiKey:            os.Getenv("CHRIMBUS_API_KEY"),
		maxQueuedPatterns: maxQueuedPatterns,
		maxPatternBytes:   maxPatternBytes,
	}, nil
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

func openDB() (*sql.DB, error) {
	db, err := sql.Open("sqlite", "chrimbus.db")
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
		if reqKey != "Bearer "+cfg.apiKey {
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

func main() {
	cfg, err := serverConfigFromEnv()
	if err != nil {
		log.Fatal(err)
	}
	db, err := openDB()
	if err != nil {
		log.Fatal(err)
	}
	defer db.Close()

	mux := http.NewServeMux()

	mux.HandleFunc("POST /pattern/{$}", pattern(cfg, db))
	if err := http.ListenAndServe(":8080", mux); err != nil {
		log.Fatal(err)
	}
}
