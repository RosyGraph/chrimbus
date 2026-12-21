package main

import (
	"context"
	"crypto/aes"
	"crypto/cipher"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"database/sql"
	"encoding/base64"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/url"
	"regexp"
	"strconv"
	"strings"
	"time"
)

const userClaimTTL = 24 * time.Hour

var validUsername = regexp.MustCompile(`^[A-Za-z0-9_.@-]{1,64}$`)

var errInvalidSubmitter = errors.New("invalid submitter API key")

func deriveUserEncryptionKey(pepper, salt []byte) []byte {
	mac := hmac.New(sha256.New, pepper)
	_, _ = mac.Write(salt)
	return mac.Sum(nil)
}

func encryptSecret(pepper, salt, plaintext []byte) (nonce, ciphertext []byte, err error) {
	block, err := aes.NewCipher(deriveUserEncryptionKey(pepper, salt))
	if err != nil {
		return nil, nil, err
	}
	aead, err := cipher.NewGCM(block)
	if err != nil {
		return nil, nil, err
	}
	nonce = make([]byte, aead.NonceSize())
	if _, err := rand.Read(nonce); err != nil {
		return nil, nil, err
	}
	return nonce, aead.Seal(nil, nonce, plaintext, nil), nil
}

func decryptSecret(pepper, salt, nonce, ciphertext []byte) ([]byte, error) {
	block, err := aes.NewCipher(deriveUserEncryptionKey(pepper, salt))
	if err != nil {
		return nil, err
	}
	aead, err := cipher.NewGCM(block)
	if err != nil {
		return nil, err
	}
	return aead.Open(nil, nonce, ciphertext, nil)
}

func randomSecret() (string, error) {
	value := make([]byte, 32)
	if _, err := rand.Read(value); err != nil {
		return "", err
	}
	return base64.RawURLEncoding.EncodeToString(value), nil
}

func claimTokenHash(token string) []byte {
	sum := sha256.Sum256([]byte(token))
	return sum[:]
}

func userAdminAuthorized(cfg serverConfig, req *http.Request) bool {
	return cfg.piAPIKey != "" && hmac.Equal([]byte(req.Header.Get("Authorization")), []byte("Bearer "+cfg.piAPIKey))
}

func userAdminAuth(cfg serverConfig, w http.ResponseWriter, req *http.Request) bool {
	if userAdminAuthorized(cfg, req) {
		return true
	}
	http.Error(w, "unauthorized", http.StatusUnauthorized)
	return false
}

func authenticateSubmitter(ctx context.Context, cfg serverConfig, db *sql.DB, authorization string) (string, error) {
	if !strings.HasPrefix(authorization, "Bearer ") || len(authorization) <= len("Bearer ") {
		return "", errInvalidSubmitter
	}
	if db == nil || len(cfg.apiKeyPepper) < 32 {
		return "", errors.New("API key authentication is not configured")
	}
	provided := []byte(strings.TrimPrefix(authorization, "Bearer "))
	rows, err := db.QueryContext(ctx, `SELECT username,key_salt,key_nonce,encrypted_key FROM api_users
		WHERE claimed_at IS NOT NULL AND revoked_at IS NULL`)
	if err != nil {
		return "", err
	}
	defer rows.Close()
	for rows.Next() {
		var username string
		var salt, nonce, encrypted []byte
		if err := rows.Scan(&username, &salt, &nonce, &encrypted); err != nil {
			return "", err
		}
		key, err := decryptSecret(cfg.apiKeyPepper, salt, nonce, encrypted)
		if err != nil {
			return "", err
		}
		if hmac.Equal(provided, key) {
			return username, nil
		}
	}
	if err := rows.Err(); err != nil {
		return "", err
	}
	return "", errInvalidSubmitter
}

func registerUserRoutes(mux *http.ServeMux, cfg serverConfig, db *sql.DB) {
	mux.HandleFunc("GET /admin/users", func(w http.ResponseWriter, req *http.Request) {
		if !userAdminAuth(cfg, w, req) {
			return
		}
		listAPIUsers(w, req, cfg, db)
	})
	mux.HandleFunc("POST /admin/users", func(w http.ResponseWriter, req *http.Request) {
		if !userAdminAuth(cfg, w, req) {
			return
		}
		createAPIUser(w, req, cfg, db)
	})
	mux.HandleFunc("DELETE /admin/users/{id}", func(w http.ResponseWriter, req *http.Request) {
		if !userAdminAuth(cfg, w, req) {
			return
		}
		revokeAPIUser(w, req, db)
	})
	mux.HandleFunc("POST /claim/{token}", func(w http.ResponseWriter, req *http.Request) {
		claimAPIKey(w, req, cfg, db)
	})
}

func createAPIUser(w http.ResponseWriter, req *http.Request, cfg serverConfig, db *sql.DB) {
	if len(cfg.apiKeyPepper) < 32 {
		http.Error(w, "API key issuance is not configured", http.StatusServiceUnavailable)
		return
	}
	defer req.Body.Close()
	var input struct {
		Username string `json:"username"`
	}
	decoder := json.NewDecoder(http.MaxBytesReader(w, req.Body, 4096))
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(&input); err != nil {
		http.Error(w, "invalid JSON request", http.StatusBadRequest)
		return
	}
	input.Username = strings.TrimSpace(input.Username)
	if !validUsername.MatchString(input.Username) {
		http.Error(w, "invalid username", http.StatusBadRequest)
		return
	}
	apiKey, err := randomSecret()
	if err != nil {
		http.Error(w, "could not generate API key", http.StatusInternalServerError)
		return
	}
	claimToken, err := randomSecret()
	if err != nil {
		http.Error(w, "could not generate claim link", http.StatusInternalServerError)
		return
	}
	salt := make([]byte, 32)
	if _, err := rand.Read(salt); err != nil {
		http.Error(w, "could not generate encryption salt", http.StatusInternalServerError)
		return
	}
	keyNonce, encryptedKey, err := encryptSecret(cfg.apiKeyPepper, salt, []byte(apiKey))
	if err != nil {
		http.Error(w, "could not encrypt API key", http.StatusInternalServerError)
		return
	}
	claimNonce, encryptedClaim, err := encryptSecret(cfg.apiKeyPepper, salt, []byte(claimToken))
	if err != nil {
		http.Error(w, "could not encrypt claim link", http.StatusInternalServerError)
		return
	}
	now := time.Now().UTC()
	_, err = db.ExecContext(req.Context(), `INSERT INTO api_users
		(username,key_salt,key_nonce,encrypted_key,claim_hash,claim_nonce,encrypted_claim,created_at,claim_expires_at)
		VALUES (?,?,?,?,?,?,?,?,?)`, input.Username, salt, keyNonce, encryptedKey, claimTokenHash(claimToken), claimNonce, encryptedClaim, now.Unix(), now.Add(userClaimTTL).Unix())
	if err != nil {
		if strings.Contains(strings.ToLower(err.Error()), "unique") {
			http.Error(w, "username already exists", http.StatusConflict)
			return
		}
		http.Error(w, "could not create API user", http.StatusInternalServerError)
		return
	}
	claimURL := strings.TrimRight(cfg.claimBaseURL, "/") + "/" + url.PathEscape(claimToken)
	writeJSON(w, http.StatusCreated, map[string]any{
		"username":   input.Username,
		"claim_url":  claimURL,
		"expires_at": now.Add(userClaimTTL).Unix(),
	})
}

func listAPIUsers(w http.ResponseWriter, req *http.Request, cfg serverConfig, db *sql.DB) {
	if len(cfg.apiKeyPepper) < 32 {
		http.Error(w, "API key issuance is not configured", http.StatusServiceUnavailable)
		return
	}
	rows, err := db.QueryContext(req.Context(), `SELECT id,username,created_at,claim_expires_at,claimed_at,
		key_salt,claim_nonce,encrypted_claim FROM api_users ORDER BY username COLLATE NOCASE,id`)
	if err != nil {
		http.Error(w, "could not list API users", http.StatusInternalServerError)
		return
	}
	defer rows.Close()
	type apiUser struct {
		ID        int64  `json:"id"`
		Username  string `json:"username"`
		CreatedAt int64  `json:"created_at"`
		Claimed   bool   `json:"claimed,omitempty"`
		ClaimURL  string `json:"claim_url,omitempty"`
		ExpiresAt int64  `json:"expires_at,omitempty"`
		Expired   bool   `json:"expired,omitempty"`
	}
	users := make([]apiUser, 0)
	now := time.Now().UTC().Unix()
	for rows.Next() {
		var user apiUser
		var claimedAt sql.NullInt64
		var expiresAt sql.NullInt64
		var salt, nonce, encryptedClaim []byte
		if err := rows.Scan(&user.ID, &user.Username, &user.CreatedAt, &expiresAt, &claimedAt, &salt, &nonce, &encryptedClaim); err != nil {
			http.Error(w, "could not read API users", http.StatusInternalServerError)
			return
		}
		if claimedAt.Valid {
			user.Claimed = true
		} else if expiresAt.Valid && expiresAt.Int64 >= now {
			token, err := decryptSecret(cfg.apiKeyPepper, salt, nonce, encryptedClaim)
			if err != nil {
				http.Error(w, "could not decrypt claim link", http.StatusInternalServerError)
				return
			}
			user.ClaimURL = strings.TrimRight(cfg.claimBaseURL, "/") + "/" + url.PathEscape(string(token))
			user.ExpiresAt = expiresAt.Int64
		} else {
			user.Expired = true
		}
		users = append(users, user)
	}
	if err := rows.Err(); err != nil {
		http.Error(w, "could not read API users", http.StatusInternalServerError)
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"users": users})
}

func revokeAPIUser(w http.ResponseWriter, req *http.Request, db *sql.DB) {
	id, err := strconv.ParseInt(req.PathValue("id"), 10, 64)
	if err != nil || id <= 0 {
		http.Error(w, "invalid user ID", http.StatusBadRequest)
		return
	}
	result, err := db.ExecContext(req.Context(), "DELETE FROM api_users WHERE id=?", id)
	if err != nil {
		http.Error(w, "could not revoke API user", http.StatusInternalServerError)
		return
	}
	changed, err := result.RowsAffected()
	if err != nil || changed == 0 {
		http.Error(w, "user not found", http.StatusNotFound)
		return
	}
	writeJSON(w, http.StatusOK, map[string]bool{"deleted": true})
}

func claimAPIKey(w http.ResponseWriter, req *http.Request, cfg serverConfig, db *sql.DB) {
	if len(cfg.apiKeyPepper) < 32 {
		http.Error(w, "API key issuance is not configured", http.StatusServiceUnavailable)
		return
	}
	token := req.PathValue("token")
	if len(token) < 40 || len(token) > 60 {
		http.NotFound(w, req)
		return
	}
	tx, err := db.BeginTx(req.Context(), nil)
	if err != nil {
		http.Error(w, "could not claim API key", http.StatusInternalServerError)
		return
	}
	defer tx.Rollback()
	var id int64
	var salt, keyNonce, encryptedKey []byte
	var expiresAt int64
	err = tx.QueryRowContext(req.Context(), `SELECT id,key_salt,key_nonce,encrypted_key,claim_expires_at FROM api_users
		WHERE claim_hash=? AND claimed_at IS NULL AND claim_expires_at>=?`, claimTokenHash(token), time.Now().UTC().Unix()).Scan(&id, &salt, &keyNonce, &encryptedKey, &expiresAt)
	if errors.Is(err, sql.ErrNoRows) {
		http.NotFound(w, req)
		return
	}
	if err != nil {
		http.Error(w, "could not claim API key", http.StatusInternalServerError)
		return
	}
	key, err := decryptSecret(cfg.apiKeyPepper, salt, keyNonce, encryptedKey)
	if err != nil {
		http.Error(w, "could not decrypt API key", http.StatusInternalServerError)
		return
	}
	result, err := tx.ExecContext(req.Context(), `UPDATE api_users SET claimed_at=?,claim_hash=NULL,claim_nonce=NULL,encrypted_claim=NULL
		WHERE id=? AND claimed_at IS NULL AND claim_expires_at>=?`, time.Now().UTC().Unix(), id, time.Now().UTC().Unix())
	if err != nil {
		http.Error(w, "could not claim API key", http.StatusInternalServerError)
		return
	}
	changed, err := result.RowsAffected()
	if err != nil || changed != 1 {
		http.NotFound(w, req)
		return
	}
	if err := tx.Commit(); err != nil {
		http.Error(w, "could not claim API key", http.StatusInternalServerError)
		return
	}
	w.Header().Set("Content-Type", "text/plain; charset=utf-8")
	w.Header().Set("Cache-Control", "no-store, max-age=0")
	w.Header().Set("Pragma", "no-cache")
	w.Header().Set("Referrer-Policy", "no-referrer")
	w.Header().Set("X-Content-Type-Options", "nosniff")
	w.WriteHeader(http.StatusOK)
	_, _ = io.WriteString(w, string(key))
}

func writeJSON(w http.ResponseWriter, status int, value any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(value)
}
