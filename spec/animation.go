package spec

import (
	_ "embed"
	"encoding/json"
	"io"
	"sync"

	"github.com/google/jsonschema-go/jsonschema"
)

//go:embed animation.schema.json
var animationSchema []byte

var (
	resolveSchemaOnce sync.Once
	resolvedSchema    *jsonschema.Resolved
	resolveSchemaErr  error
)

type Pixel [3]uint8

type Animation struct {
	Version int       `json:"version"`
	FPS     int       `json:"fps"`
	Frames  [][]Pixel `json:"frames"`
}

func getResolvedSchema() (*jsonschema.Resolved, error) {
	resolveSchemaOnce.Do(func() {
		var schema jsonschema.Schema
		if err := json.Unmarshal(animationSchema, &schema); err != nil {
			resolveSchemaErr = err
			return
		}
		resolvedSchema, resolveSchemaErr = schema.Resolve(nil)
	})
	return resolvedSchema, resolveSchemaErr
}

func Parse(r io.Reader) (*Animation, error) {
	resolved, err := getResolvedSchema()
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

	var animation Animation
	if err := json.Unmarshal(raw, &animation); err != nil {
		return nil, err
	}
	return &animation, nil
}
