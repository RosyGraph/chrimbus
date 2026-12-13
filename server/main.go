package main

import (
	"database/sql"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net/http"
	"os"

	"github.com/google/jsonschema-go/jsonschema"
	_ "modernc.org/sqlite"
)

type Pattern struct {
	Version int         `json:"version"`
	FPS     int         `json:"fps"`
	Frames  [][][]uint8 `json:"frames"`
}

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

func parsePattern(r io.Reader) (*Pattern, error) {
	schemaBytes, err := os.ReadFile("spec/animation.schema.json")
	if os.IsNotExist(err) {
		schemaBytes, err = os.ReadFile("../spec/animation.schema.json")
	}
	if err != nil {
		return nil, err
	}

	var schema jsonschema.Schema
	if err := json.Unmarshal(schemaBytes, &schema); err != nil {
		return nil, err
	}

	resolved, err := schema.Resolve(nil)
	if err != nil {
		return nil, err
	}

	var raw json.RawMessage
	if err := json.NewDecoder(r).Decode(&raw); err != nil {
		return nil, err
	}
	var instance any
	if err := json.Unmarshal(raw, &instance); err != nil {
		return nil, err
	}
	if err := resolved.Validate(instance); err != nil {
		return nil, err
	}
	var p Pattern
	if err := json.Unmarshal(raw, &p); err != nil {
		return nil, err
	}
	return &p, nil
}

func pattern(apiKey string) http.HandlerFunc {
	return func(w http.ResponseWriter, req *http.Request) {
		reqKey := req.Header.Get("Authorization")
		if reqKey != "Bearer "+apiKey {
			w.WriteHeader(http.StatusUnauthorized)
			return
		}
		defer req.Body.Close()
		var p *Pattern
		p, err := parsePattern(req.Body)
		if err != nil {
			http.Error(w, "failed to read body", http.StatusBadRequest)
			return
		}
		fmt.Printf("pattern = %+v\n", p)
		w.WriteHeader(http.StatusCreated)
	}
}

func main() {
	apiKey := os.Getenv("CHRIMBUS_API_KEY")
	db := openDB()
	defer db.Close()

	mux := http.NewServeMux()

	mux.HandleFunc("POST /pattern/{$}", pattern(apiKey))
	if err := http.ListenAndServe(":8080", mux); err != nil {
		log.Fatal(err)
	}
}
