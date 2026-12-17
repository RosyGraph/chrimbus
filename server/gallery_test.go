package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
)

func galleryGet(t *testing.T, mux http.Handler, url string, status int) *httptest.ResponseRecorder {
	t.Helper()
	response := httptest.NewRecorder()
	mux.ServeHTTP(response, httptest.NewRequest("GET", url, nil))
	if response.Code != status {
		t.Fatalf("GET %s got %d, want %d", url, response.Code, status)
	}
	return response
}

func TestGalleryIsOptIn(t *testing.T) {
	t.Setenv("CHRIMBUS_API_KEY", "post-only")
	t.Setenv("CHRIMBUS_PI_API_KEY", "pi-only")
	t.Setenv("CHRIMBUS_PUBLIC_GALLERY", "")
	cfg, err := serverConfigFromEnv()
	if err != nil {
		t.Fatal(err)
	}
	mux := routes(cfg, testPatternDB(t))
	galleryGet(t, mux, "/gallery", http.StatusNotFound)
	galleryGet(t, mux, "/gallery/1", http.StatusNotFound)
}

func TestGalleryPreviewDoesNotClaim(t *testing.T) {
	db := testPatternDB(t)
	cfg := testServerConfig("poster")
	cfg.publicGallery = true
	cfg.piAPIKey = "pi"
	mux := routes(cfg, db)
	body := validAnimationBody(t)
	if _, err := db.Exec("INSERT INTO patterns (animation) VALUES (?)", string(body)); err != nil {
		t.Fatal(err)
	}
	for _, url := range []string{"/gallery", "/gallery/1"} {
		res := galleryGet(t, mux, url, http.StatusOK)
		if res.Header().Get("Access-Control-Allow-Origin") != "*" {
			t.Fatal("Missing gallery CORS header")
		}
		if url == "/gallery/1" && res.Body.String() != string(body) {
			t.Fatal("Wrong animation")
		}
	}
	if res := galleryGet(t, mux, "/pattern", http.StatusUnauthorized); res.Header().Get("Access-Control-Allow-Origin") != "" {
		t.Fatal("Pi endpoint must stay private")
	}
	// The Pi must still receive the same animation, exactly once.
	for _, status := range []int{http.StatusOK, http.StatusNoContent} {
		req := httptest.NewRequest("GET", "/pattern", nil)
		req.Header.Set("Authorization", "Bearer pi")
		rec := httptest.NewRecorder()
		mux.ServeHTTP(rec, req)
		if rec.Code != status || (status == http.StatusOK && rec.Body.String() != string(body)) {
			t.Fatalf("Unexpected Pi response %d", rec.Code)
		}
	}
	page := galleryGet(t, mux, "/gallery", http.StatusOK)
	if page.Body.String() != "{\"items\":[{\"id\":1,\"claimed\":true}]}\n" {
		t.Fatal(page.Body.String())
	}
	galleryGet(t, mux, "/gallery/1", http.StatusOK)
	galleryGet(t, mux, "/gallery/2", http.StatusNotFound)
	galleryGet(t, mux, "/gallery/bad", http.StatusBadRequest)
	galleryGet(t, mux, "/gallery?before=-1", http.StatusBadRequest)
}

func TestGalleryCursor(t *testing.T) {
	db := testPatternDB(t)
	mux := routes(serverConfig{publicGallery: true}, db)
	get := func(url string) galleryPage {
		t.Helper()
		var page galleryPage
		if err := json.Unmarshal(galleryGet(t, mux, url, 200).Body.Bytes(), &page); err != nil {
			t.Fatal(err)
		}
		return page
	}
	if page := get("/gallery"); page.Items == nil || len(page.Items) != 0 || page.Next != 0 {
		t.Fatal(page)
	}
	for i := 0; i < galleryPageSize+1; i++ {
		if _, err := db.Exec("INSERT INTO patterns (animation) VALUES ('{}')"); err != nil {
			t.Fatal(err)
		}
	}
	page := get("/gallery")
	if len(page.Items) != galleryPageSize || page.Items[0].ID != galleryPageSize+1 || page.Next != 2 {
		t.Fatal(page)
	}
	if _, err := db.Exec("INSERT INTO patterns (animation) VALUES ('{}')"); err != nil {
		t.Fatal(err)
	}
	last := get("/gallery?before=2")
	if len(last.Items) != 1 || last.Items[0].ID != 1 || last.Next != 0 {
		t.Fatal(last)
	}
}
