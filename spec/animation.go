package spec

import (
	_ "embed"
	"encoding/json"
	"io"

	"github.com/google/jsonschema-go/jsonschema"
)

//go:embed animation.schema.json
var animationSchema []byte

type Pixel [3]uint8

type Animation struct {
	Version int       `json:"version"`
	FPS     int       `json:"fps"`
	Frames  [][]Pixel `json:"frames"`
}

func Parse(r io.Reader) (*Animation, error) {
	var schema jsonschema.Schema
	if err := json.Unmarshal(animationSchema, &schema); err != nil {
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

	var animation Animation
	if err := json.Unmarshal(raw, &animation); err != nil {
		return nil, err
	}
	return &animation, nil
}
