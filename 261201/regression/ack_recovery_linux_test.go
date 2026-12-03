//go:build linux

package engine

import (
	"bytes"
	_ "embed"
	"encoding/json"
	"reflect"
	"testing"

	"github.com/kenobix/Claude_practice/261118/kv-engine/internal/record"
)

//go:embed ack_recovery_fixture.json
var ackRecoveryFixtureJSON []byte

type ackRecoveryAction struct {
	Action    string
	Sequence  uint64
	Operation string
	Key       string
	Value     string
	Point     string
}

type ackRecoveryFixture struct {
	SchemaVersion    int `json:"schema_version"`
	Actions          []ackRecoveryAction
	ExpectedPrefixes [][]uint64 `json:"expected_prefixes"`
	ActualPrefix     []uint64   `json:"actual_prefix"`
}

func loadAckRecoveryRequest(t *testing.T) (crashRequest, uint64) {
	t.Helper()
	var fixture ackRecoveryFixture
	if err := json.Unmarshal(ackRecoveryFixtureJSON, &fixture); err != nil {
		t.Fatalf("decode counterexample: %v", err)
	}
	steps := []string{"request", "early_ack", "stop", "restart"}
	if fixture.SchemaVersion != 1 || len(fixture.Actions) != len(steps) {
		t.Fatal("unexpected counterexample version or length")
	}
	for i, step := range steps {
		if fixture.Actions[i].Action != step {
			t.Fatalf("counterexample step %d: want %q, got %q", i, step, fixture.Actions[i].Action)
		}
	}
	request, earlyAck, stop := fixture.Actions[0], fixture.Actions[1], fixture.Actions[2]
	if request.Sequence != 1 || request.Key == "" || earlyAck.Sequence != request.Sequence ||
		stop.Point != "before_write" || !reflect.DeepEqual(fixture.ExpectedPrefixes, [][]uint64{{request.Sequence}}) ||
		fixture.ActualPrefix == nil || len(fixture.ActualPrefix) != 0 {
		t.Fatal("counterexample must lose the first observed sequence at before_write")
	}
	switch request.Operation {
	case "PUT":
		return crashRequest{Op: "put", Key: request.Key, Value: []byte(request.Value), Stop: stop.Point}, request.Sequence
	case "DELETE":
		return crashRequest{Op: "delete", Key: request.Key, Stop: stop.Point}, request.Sequence
	default:
		t.Fatalf("unexpected counterexample operation %q", request.Operation)
		return crashRequest{}, 0
	}
}

func TestAckRecovery(t *testing.T) {
	request, sequence := loadAckRecoveryRequest(t)
	dir := t.TempDir()
	initial := mustOpen(t, dir)
	if err := initial.Close(); err != nil {
		t.Fatal(err)
	}

	// This variable only enables the test-only mutation in the mutant checkout.
	t.Setenv("SVL_ACK_RECOVERY", "1")
	child := startCrashChild(t, dir)
	child.send(t, request)
	observed := make([]uint64, 0, 1)
	var history []crashRequest
	event := child.read(t)
	if event.Event == "ack" {
		if event.Sequence != sequence {
			t.Fatalf("unexpected acknowledgement: %+v", event)
		}
		observed = append(observed, event.Sequence)
		history = append(history, request)
		event = child.read(t)
	}
	if event.Event != "stopped" || event.Point != request.Stop {
		t.Fatalf("unexpected stop notification: %+v", event)
	}
	child.kill(t)
	t.Logf("ACK_RECOVERY_STOP: point=%s signal=SIGKILL observed=%v", request.Stop, observed)

	var diagnostics bytes.Buffer
	db, err := OpenWithOptions(dir, Options{Diagnostics: &diagnostics})
	if err != nil {
		t.Fatal(err)
	}
	defer func() {
		if err := db.Close(); err != nil {
			t.Error(err)
		}
	}()
	report, err := db.Inspect()
	if err != nil {
		t.Fatal(err)
	}
	got := recoveredModel(t, db, []string{request.Key})
	if report.LatestSequence != 0 || report.RecordCount != 0 ||
		report.LogBytes != record.FileHeaderSize || report.ValidBytes != record.FileHeaderSize ||
		len(got) != 0 || diagnostics.Len() != 0 {
		t.Fatalf("before-write stop changed the old prefix: report=%+v values=%v diagnostics=%q", report, got, diagnostics.String())
	}
	t.Logf("ACK_RECOVERY_REOPEN: sequence=%d value_present=%t", report.LatestSequence, len(got) > 0)

	if len(observed) != 0 && report.LatestSequence < observed[len(observed)-1] {
		t.Fatalf("ACK_PREFIX_MISSING: observed=%v recovered_sequence=%d", observed, report.LatestSequence)
	}
	if want := modelAfter(history); report.LatestSequence != uint64(len(observed)) || !reflect.DeepEqual(got, want) {
		t.Fatalf("unexpected recovered state: observed=%v sequence=%d got=%v want=%v", observed, report.LatestSequence, got, want)
	}
	t.Logf("ACK_RECOVERY_OK: observed=%v recovered_sequence=%d", observed, report.LatestSequence)
}
