package main

import (
	"bytes"
	"database/sql"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestPatternPostAuth(t *testing.T) {
	tests := []struct {
		name   string
		auth   string
		status int
	}{
		{
			name:   "unauthorized",
			status: http.StatusUnauthorized,
		},
		{
			name:   "invalid key",
			auth:   "Bearer wrong",
			status: http.StatusUnauthorized,
		},
	}

	handler := pattern("secret", nil, defaultMaxQueuedPatterns)

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			req := httptest.NewRequest(http.MethodPost, "/pattern/", nil)
			req.Header.Set("Authorization", tt.auth)

			rec := httptest.NewRecorder()

			handler(rec, req)

			if rec.Code != tt.status {
				t.Fatalf("want %d, got %d", tt.status, rec.Code)
			}
		})
	}
}

func testPatternDB(t *testing.T) *sql.DB {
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

func TestPatternPostValidAnimation(t *testing.T) {
	db := testPatternDB(t)
	body := validAnimationBody(t)

	req := httptest.NewRequest(http.MethodPost, "/pattern/", bytes.NewReader(body))
	req.Header.Set("Authorization", "Bearer secret")
	rec := httptest.NewRecorder()

	pattern("secret", db, defaultMaxQueuedPatterns)(rec, req)

	if rec.Code != http.StatusCreated {
		t.Fatalf("want %d, got %d: %s", http.StatusCreated, rec.Code, rec.Body.String())
	}

	var count int
	if err := db.QueryRow("SELECT COUNT(*) FROM patterns").Scan(&count); err != nil {
		t.Fatal(err)
	}
	if count != 1 {
		t.Fatalf("want 1 saved pattern, got %d", count)
	}
	var saved string
	if err := db.QueryRow("SELECT animation FROM patterns LIMIT 1").Scan(&saved); err != nil {
		t.Fatal(err)
	}
	if saved != string(body) {
		t.Fatalf("saved animation doesn't match request body")
	}
}

func TestPatternPostRejectsWhenQueueIsFull(t *testing.T) {
	t.Setenv("CHRIMBUS_MAX_QUEUED_PATTERNS", "2")
	maxQueued, err := maxQueuedPatternsFromEnv()
	if err != nil {
		t.Fatal(err)
	}
	db := testPatternDB(t)
	for i := 0; i < maxQueued; i++ {
		if _, err := db.Exec("INSERT INTO patterns (animation) VALUES (?)", "{}"); err != nil {
			t.Fatal(err)
		}
	}

	req := httptest.NewRequest(http.MethodPost, "/pattern/", bytes.NewReader(validAnimationBody(t)))
	req.Header.Set("Authorization", "Bearer secret")
	rec := httptest.NewRecorder()

	pattern("secret", db, maxQueued)(rec, req)

	if rec.Code != http.StatusServiceUnavailable {
		t.Fatalf("want %d, got %d: %s", http.StatusServiceUnavailable, rec.Code, rec.Body.String())
	}
}
