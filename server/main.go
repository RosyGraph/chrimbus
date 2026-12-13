package main

import (
	"database/sql"
	"encoding/json"
	"log"
	"net/http"
	"os"

	"chrimbus/server/spec"
	_ "modernc.org/sqlite"
)

func openDB() *sql.DB {
	db, err := sql.Open("sqlite", "chrimbus.db")
	if err != nil {
		log.Fatal(err)
	}
	_, err = db.Exec(`
		CREATE TABLE IF NOT EXISTS patterns (
			id INTEGER PRIMARY KEY,
			animation TEXT NOT NULL,
			pi_claimed_at DATETIME
		)
	`)
	if err != nil {
		log.Fatal(err)
	}
	return db
}

func savePattern(db *sql.DB, animation *spec.Animation) error {
	encoded, err := json.Marshal(animation)
	if err != nil {
		return err
	}
	_, err = db.Exec("INSERT INTO patterns (animation) VALUES (?)", string(encoded))
	return err
}

func pattern(apiKey string, db *sql.DB) http.HandlerFunc {
	return func(w http.ResponseWriter, req *http.Request) {
		reqKey := req.Header.Get("Authorization")
		if reqKey != "Bearer "+apiKey {
			w.WriteHeader(http.StatusUnauthorized)
			return
		}
		defer req.Body.Close()
		animation, err := spec.Parse(req.Body)
		if err != nil {
			http.Error(w, "failed to read body", http.StatusBadRequest)
			return
		}
		if err := savePattern(db, animation); err != nil {
			http.Error(w, "failed to save pattern", http.StatusInternalServerError)
			return
		}
		w.WriteHeader(http.StatusCreated)
	}
}

func main() {
	apiKey := os.Getenv("CHRIMBUS_API_KEY")
	db := openDB()
	defer db.Close()

	mux := http.NewServeMux()

	mux.HandleFunc("POST /pattern/{$}", pattern(apiKey, db))
	if err := http.ListenAndServe(":8080", mux); err != nil {
		log.Fatal(err)
	}
}
