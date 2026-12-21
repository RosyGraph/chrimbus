package main

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"time"

	"chrimbus/server/spec"
	_ "modernc.org/sqlite"
)

const defaultMaxQueuedPatterns = 50
const maxSubmissionsPerHour = 5

var errSubmissionRateLimit = errors.New("submission rate limit exceeded")

func openDB(path string) (*sql.DB, error) {
	db, err := sql.Open("sqlite", path)
	if err != nil {
		return nil, err
	}
	if err := migrateDatabase(db); err != nil {
		_ = db.Close()
		return nil, err
	}
	return db, nil
}

func migrateDatabase(db *sql.DB) error {
	_, err := db.Exec(`
		CREATE TABLE IF NOT EXISTS patterns (
			id INTEGER PRIMARY KEY,
			animation TEXT NOT NULL,
			pi_claimed_at DATETIME,
			author TEXT,
			created_at INTEGER NOT NULL DEFAULT 0
		)
	`)
	if err == nil {
		err = ensurePatternColumn(db, "author", "TEXT")
	}
	if err == nil {
		err = ensurePatternColumn(db, "created_at", "INTEGER NOT NULL DEFAULT 0")
	}
	if err == nil {
		_, err = db.Exec(`CREATE TABLE IF NOT EXISTS provisional_patterns (
			pattern_id INTEGER PRIMARY KEY REFERENCES patterns(id),
			pi_claimed_at DATETIME
		)`)
	}
	if err == nil {
		_, err = db.Exec(`CREATE TABLE IF NOT EXISTS parade_patterns (
			pattern_id INTEGER PRIMARY KEY REFERENCES patterns(id),
			added_at INTEGER NOT NULL
		)`)
	}
	if err == nil {
		_, err = db.Exec(`INSERT OR IGNORE INTO provisional_patterns (pattern_id, pi_claimed_at)
			SELECT id, pi_claimed_at FROM patterns`)
	}
	if err == nil {
		_, err = db.Exec(`CREATE INDEX IF NOT EXISTS idx_patterns_author_created ON patterns(author, created_at)`)
	}
	if err == nil {
		_, err = db.Exec(`CREATE INDEX IF NOT EXISTS idx_provisional_claimed_id ON provisional_patterns(pi_claimed_at, pattern_id)`)
	}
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
	return err
}

func ensurePatternColumn(db *sql.DB, name, definition string) error {
	rows, err := db.Query("PRAGMA table_info(patterns)")
	if err != nil {
		return err
	}
	defer rows.Close()
	for rows.Next() {
		var cid, notnull, pk int
		var column, columnType string
		var defaultValue any
		if err := rows.Scan(&cid, &column, &columnType, &notnull, &defaultValue, &pk); err != nil {
			return err
		}
		if column == name {
			return rows.Close()
		}
	}
	if err := rows.Err(); err != nil {
		return err
	}
	if err := rows.Close(); err != nil {
		return err
	}
	_, err = db.Exec("ALTER TABLE patterns ADD COLUMN " + name + " " + definition)
	return err
}

func savePattern(db *sql.DB, animation *spec.Animation, author string, maxQueued int) error {
	encoded, err := json.Marshal(animation)
	if err != nil {
		return err
	}
	tx, err := db.Begin()
	if err != nil {
		return err
	}
	defer tx.Rollback()

	now := time.Now().UTC().Unix()
	result, err := tx.Exec("INSERT INTO patterns (animation, author, created_at) VALUES (?, ?, ?)", string(encoded), author, now)
	if err != nil {
		return err
	}
	var recent int
	if err := tx.QueryRow(`SELECT COUNT(*) FROM patterns WHERE author=? AND created_at>?`, author, now-3600).Scan(&recent); err != nil {
		return err
	}
	if recent > maxSubmissionsPerHour {
		return errSubmissionRateLimit
	}
	patternID, err := result.LastInsertId()
	if err != nil {
		return err
	}
	if _, err := tx.Exec("INSERT INTO provisional_patterns (pattern_id) VALUES (?)", patternID); err != nil {
		return err
	}
	var queued int
	if err := tx.QueryRow("SELECT COUNT(*) FROM provisional_patterns WHERE pi_claimed_at IS NULL").Scan(&queued); err != nil {
		return err
	}
	if queued > maxQueued {
		_, err = tx.Exec(`DELETE FROM provisional_patterns WHERE pattern_id = (
			SELECT q.pattern_id FROM provisional_patterns q JOIN patterns p ON p.id=q.pattern_id
			WHERE q.pi_claimed_at IS NULL
			ORDER BY (SELECT COUNT(*) FROM provisional_patterns q2 JOIN patterns p2 ON p2.id=q2.pattern_id
				WHERE q2.pi_claimed_at IS NULL AND p2.author IS p.author) DESC,
				p.created_at ASC, p.id ASC LIMIT 1
		)`)
		if err != nil {
			return err
		}
	}
	return tx.Commit()
}

func claimNextPattern(ctx context.Context, db *sql.DB) (string, error) {
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return "", err
	}
	defer tx.Rollback()

	var patternID int64
	err = tx.QueryRowContext(ctx, `
		UPDATE provisional_patterns
		SET pi_claimed_at = CURRENT_TIMESTAMP
		WHERE pattern_id = (
			SELECT pattern_id FROM provisional_patterns
			WHERE pi_claimed_at IS NULL
			ORDER BY pattern_id
			LIMIT 1
		)
		AND pi_claimed_at IS NULL
		RETURNING pattern_id
	`).Scan(&patternID)
	if err != nil {
		return "", err
	}
	if _, err := tx.ExecContext(ctx, `UPDATE patterns SET pi_claimed_at=CURRENT_TIMESTAMP WHERE id=?`, patternID); err != nil {
		return "", err
	}
	var animation string
	if err := tx.QueryRowContext(ctx, "SELECT animation FROM patterns WHERE id=?", patternID).Scan(&animation); err != nil {
		return "", err
	}
	if err := tx.Commit(); err != nil {
		return "", err
	}
	return animation, nil
}
