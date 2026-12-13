package main

import (
	"database/sql"
	"encoding/json"
	"testing"
)

func testServerConfig(apiKey string) serverConfig {
	return serverConfig{
		apiKey:            apiKey,
		maxQueuedPatterns: defaultMaxQueuedPatterns,
		maxPatternBytes:   defaultMaxPatternBytes,
	}
}

func testPatternDB(t *testing.T) *sql.DB {
	t.Helper()
	db, err := sql.Open("sqlite", ":memory:")
	if err != nil {
		t.Fatal(err)
	}
	db.SetMaxOpenConns(1)
	t.Cleanup(func() { db.Close() })
	_, err = db.Exec(`CREATE TABLE patterns (
		id INTEGER PRIMARY KEY,
		animation TEXT NOT NULL,
		pi_claimed_at DATETIME
	)`)
	if err != nil {
		t.Fatal(err)
	}
	return db
}

func validAnimationBody(t *testing.T) []byte {
	t.Helper()
	frame := make([][]int, 250)
	for i := range frame {
		frame[i] = []int{0, 0, 0}
	}
	animation := struct {
		Version int       `json:"version"`
		FPS     int       `json:"fps"`
		Frames  [][][]int `json:"frames"`
	}{
		Version: 1,
		FPS:     1,
		Frames:  [][][]int{frame},
	}
	body, err := json.Marshal(animation)
	if err != nil {
		t.Fatal(err)
	}
	return body
}
