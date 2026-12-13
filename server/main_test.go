package main

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"

	"chrimbus/server/spec"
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

	handler := pattern("secret")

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

func TestPatternPostValidAnimation(t *testing.T) {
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
	if _, err := spec.Parse(bytes.NewReader(body)); err != nil {
		t.Fatalf("spec.Parse rejected valid animation: %v", err)
	}

	req := httptest.NewRequest(http.MethodPost, "/pattern/", bytes.NewReader(body))
	req.Header.Set("Authorization", "Bearer secret")
	rec := httptest.NewRecorder()

	pattern("secret")(rec, req)

	if rec.Code != http.StatusCreated {
		t.Fatalf("want %d, got %d: %s", http.StatusCreated, rec.Code, rec.Body.String())
	}

}
