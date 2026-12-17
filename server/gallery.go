package main

import (
	"database/sql"
	"encoding/json"
	"errors"
	"net/http"
	"strconv"
)

const galleryPageSize = 50

type galleryItem struct {
	ID      int64 `json:"id"`
	Claimed bool  `json:"claimed"`
}

type galleryPage struct {
	Items []galleryItem `json:"items"`
	Next  int64         `json:"next,omitempty"`
}

// Install these routes only when the host chooses to publish submissions.
// The web player can run on a different origin. Never enable CORS on /pattern.
func registerGallery(mux *http.ServeMux, db *sql.DB) {
	public := func(h http.HandlerFunc) http.HandlerFunc {
		return func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Access-Control-Allow-Origin", "*")
			w.Header().Set("Cache-Control", "no-store")
			w.Header().Set("Content-Type", "application/json")
			w.Header().Set("X-Content-Type-Options", "nosniff")
			h(w, r)
		}
	}

	mux.HandleFunc("GET /gallery", public(func(w http.ResponseWriter, r *http.Request) {
		// Keep the list lightweight even for multi-megabyte animations. Use an
		// exclusive ID cursor so new submissions don't shift page boundaries.
		query := "SELECT id, pi_claimed_at IS NOT NULL FROM patterns"
		var args []any
		if value := r.URL.Query().Get("before"); value != "" {
			before, err := strconv.ParseInt(value, 10, 64)
			if err != nil || before <= 0 {
				w.WriteHeader(http.StatusBadRequest)
				return
			}
			query += " WHERE id < ?"
			args = append(args, before)
		}
		query += " ORDER BY id DESC LIMIT ?"
		rows, err := db.QueryContext(r.Context(), query, append(args, galleryPageSize+1)...)
		if err != nil {
			w.WriteHeader(http.StatusInternalServerError)
			return
		}
		defer rows.Close()
		page := galleryPage{Items: []galleryItem{}}
		for rows.Next() {
			if len(page.Items) == galleryPageSize {
				page.Next = page.Items[galleryPageSize-1].ID
				break
			}
			var item galleryItem
			if err := rows.Scan(&item.ID, &item.Claimed); err != nil {
				w.WriteHeader(http.StatusInternalServerError)
				return
			}
			page.Items = append(page.Items, item)
		}
		if rows.Err() != nil {
			w.WriteHeader(http.StatusInternalServerError)
			return
		}
		_ = json.NewEncoder(w).Encode(page)
	}))

	mux.HandleFunc("GET /gallery/{id}", public(func(w http.ResponseWriter, r *http.Request) {
		id, err := strconv.ParseInt(r.PathValue("id"), 10, 64)
		if err != nil || id <= 0 {
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		var data []byte
		err = db.QueryRowContext(r.Context(), "SELECT animation FROM patterns WHERE id = ?", id).Scan(&data)
		if errors.Is(err, sql.ErrNoRows) {
			w.WriteHeader(http.StatusNotFound)
			return
		}
		if err != nil {
			w.WriteHeader(http.StatusInternalServerError)
			return
		}
		_, _ = w.Write(data)
	}))
}
