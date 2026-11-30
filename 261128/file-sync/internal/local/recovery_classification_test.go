package local

import (
	"database/sql"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"net/http/httputil"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"reflect"
	"slices"
	"strings"
	"sync/atomic"
	"testing"

	"github.com/kenobix/Claude_practice/261128/file-sync/internal/safefs"
	"golang.org/x/sys/unix"
)

func TestRecoveryCLI(t *testing.T) {
	binary := filepath.Join(t.TempDir(), "file-sync")
	build := exec.CommandContext(t.Context(), "go", "build", "-mod=readonly", "-o", binary, "./cmd/file-sync")
	build.Dir = "../.."
	if output, err := build.CombinedOutput(); err != nil {
		t.Fatalf("build CLI: %v\n%s", err, output)
	}

	for _, route := range []string{"ordinary", "accepted"} {
		for _, fault := range []string{"capacity", "conflict", "hash", "io", "db",
			"reedit_same", "reedit_removed", "reedit_directory", "reedit_reserved",
			"reedit_partial", "reedit_complete", "reedit_synced", "reedit_pressure", "reedit_corrupt"} {
			if route == "accepted" && fault == "capacity" {
				// The accepted-capacity routes already have dedicated coverage.
				continue
			}
			t.Run(route+"/"+fault, func(t *testing.T) {
				testRecoveryCLI(t, binary, route == "accepted", fault)
			})
		}
	}
}

func testRecoveryCLI(t *testing.T, binary string, accepted bool, fault string) {
	n := newNetworkLab(t)
	a, b := n.req(t, "A"), n.req(t, "B")
	p, pd := fixture(t, "P")
	q, qd := fixture(t, "Q")
	r, rd := fixture(t, "R")
	e, ed := fixture(t, "E")
	const separate = "separate"
	writeAt(t, n.a, separate, p)
	must(t, Sync(t.Context(), a))
	must(t, Sync(t.Context(), b))
	writeAt(t, n.a, notes, q)
	must(t, Sync(t.Context(), a))
	var selected resolution
	var acceptedConflictID string
	if accepted {
		must(t, os.Remove(filepath.Join(n.b, notes)))
		if err := Sync(t.Context(), b); !IsHold(err) {
			t.Fatalf("expected initial conflict: %v", err)
		}
		c := findConflict(n.status(t).Conflicts, notes)
		if c == nil || !c.Saved {
			t.Fatalf("missing saved conflict: %+v", c)
		}
		blocked := b
		blocked.Remote = reviewProxy(t, n, func(w http.ResponseWriter, req *http.Request) bool {
			if req.Method != http.MethodPost {
				return false
			}
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusInsufficientStorage)
			_, _ = fmt.Fprint(w, `{"error":"storage_limit"}`)
			return true
		})
		if err := Resolve(t.Context(), blocked, ResolveRequest{Path: notes, Generation: c.Generation, Revision: 2, Choice: "hub"}); !IsHold(err) || !storageFull(err) {
			t.Fatalf("expected a ready resolution: %v", err)
		}
	}
	killAtBoundary(t, n.lab, "p4-plan-committed", "FILE_SYNC_TEST_HUB="+n.addr)
	previous := n.status(t)
	initial := findPlan(t, previous, 2)
	if initial.Status != "pending" || initial.Resolution != accepted || initial.Target.Digest != qd {
		t.Fatalf("unexpected stopped plan: %+v", initial)
	}
	if accepted {
		c := findConflict(previous.Conflicts, notes)
		if c == nil || c.Resolution == nil || c.Resolution.State != "accepted" || c.Resolution.Receipt == nil {
			t.Fatalf("missing accepted receipt: %+v", c)
		}
		selected = *c.Resolution
		acceptedConflictID = c.ID
		assertFile(t, n.stage(""), selected.Selected.Copy, q, qd)
		assertResolutionReceipt(t, n, initial.ID, 1)
	}

	writeAt(t, n.b, notes, r)
	if strings.HasPrefix(fault, "reedit_") {
		checkRecoveryReedit(t, binary, n, a, b, initial, acceptedConflictID, fault)
		return
	}
	writeAt(t, n.a, separate, e)
	must(t, Sync(t.Context(), a))
	history, err := a.Remote.Manifest(t.Context())
	must(t, err)

	var release func()
	wantCode, diagnostic := 1, ""
	switch fault {
	case "capacity":
		// The pending plan accounts for both the 5-byte incoming candidate
		// and the old 3-byte preimage. Re-edit drops the unused preimage's
		// reservation, which leaves room only for separate's 3-byte backup.
		release = fillResolutionCopyBudget(t, n, 0)
		wantCode, diagnostic = 3, "conflict pending"
	case "conflict":
		wantCode, diagnostic = 3, "conflict pending"
	case "hash":
		release = fillResolutionCopyBudget(t, n, 0)
		defer release()
		name := initial.Incoming()
		if accepted {
			name = selected.Selected.Copy
		}
		writeAt(t, n.stage(""), name, []byte("wrong"))
		diagnostic = "SHA-256 mismatch"
	case "io":
		b.notify = func(ev event) error {
			if ev.plan.ID == initial.ID && ev.point == "incoming-written" {
				return unix.EIO
			}
			return nil
		}
		if err := Sync(t.Context(), b); !errors.Is(err, unix.EIO) || errors.Is(err, ErrConflict) {
			t.Fatalf("injected EIO lost its classification: %v", err)
		}
		must(t, os.Remove(n.stage(initial.Incoming())))
		diagnostic = "invalid hub response"
		if accepted {
			must(t, os.Remove(n.stage(selected.Selected.Copy)))
			diagnostic = "no such file or directory"
		}
	case "db":
		must(t, withDeleteEngine(t.Context(), n.lab, func(e *engine) error {
			return e.db.write(e.ctx, func(tx *sql.Tx) error {
				_, err := tx.ExecContext(e.ctx, `
CREATE TRIGGER reject_recovery BEFORE UPDATE ON plans
WHEN OLD.status='pending' AND NEW.status='conflict'
BEGIN SELECT RAISE(ABORT, 'injected recovery DB failure'); END`)
				return err
			})
		}))
		diagnostic = "injected recovery DB failure"
	}
	var posts atomic.Int32
	proxy := httputil.NewSingleHostReverseProxy(&url.URL{Scheme: "http", Host: n.addr})
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, req *http.Request) {
		if req.Method == http.MethodPost {
			posts.Add(1)
		}
		if fault == "io" && !accepted && req.URL.Path == "/v1/blobs/"+qd.Hash {
			w.Header().Set("Content-Type", "application/octet-stream")
			w.Header().Set("Content-Length", "5")
			_, _ = fmt.Fprint(w, "he")
			return
		}
		proxy.ServeHTTP(w, req)
	}))
	defer server.Close()
	invoke := func(code int, contains string) {
		t.Helper()
		cmd := exec.CommandContext(t.Context(), binary, "sync-once", "-volume", n.volume, "-root", "B", "-hub", server.Listener.Addr().String())
		cmd.Env = append(os.Environ(), "FILE_SYNC_TOKEN="+localTestToken(2))
		output, err := cmd.CombinedOutput()
		var exit *exec.ExitError
		if !errors.As(err, &exit) || exit.ExitCode() != code || !strings.Contains(string(output), contains) {
			t.Fatalf("exit %v, output %q, want %d and %q", err, output, code, contains)
		}
	}

	attempts := 1
	if fault == "capacity" {
		attempts = 2
	}
	for i := 0; i < attempts; i++ {
		invoke(wantCode, diagnostic)
		s := n.status(t)
		assertFile(t, n.b, notes, r, rd)
		revision, digest := int64(1), pd
		if accepted && fault == "conflict" {
			revision, digest = 2, qd
		}
		assertBase(t, s, notes, revision, digest)
		if wantCode == 3 {
			assertBase(t, s, separate, 2, ed)
			assertFile(t, n.b, separate, e, ed)
		} else {
			assertBase(t, s, separate, 1, pd)
			assertFile(t, n.b, separate, p, pd)
		}
		planCount := len(previous.Plans)
		if wantCode == 3 {
			planCount++ // The one completed plan for separate.
		}
		planIndex := slices.IndexFunc(s.Plans, func(p Plan) bool { return p.ID == initial.ID })
		if len(s.Plans) != planCount || planIndex < 0 || len(s.Outbox) != 0 {
			t.Fatalf("unexpected plans or outbox: %+v, %+v", s.Plans, s.Outbox)
		}
		current := s.Plans[planIndex]
		if current.Before != initial.Before || current.Target != initial.Target || current.BaseRevision != initial.BaseRevision {
			t.Fatalf("replaced stopped plan: %+v", current)
		}
		if fault == "capacity" {
			if s.Holds[notes] != "apply_pending" || current.Status != "conflict" || current.Settled || current.LocalReserved || current.Saved {
				t.Fatalf("invalid capacity hold: %+v, plan %+v", s.Holds, current)
			}
			assertFile(t, n.stage(""), current.Incoming(), q, qd)
		}
		if accepted {
			i := slices.IndexFunc(s.Conflicts, func(c Conflict) bool { return c.ID == acceptedConflictID })
			if i < 0 {
				t.Fatalf("lost original conflict %s: %+v", acceptedConflictID, s.Conflicts)
			}
			c := s.Conflicts[i]
			if c.Resolution == nil || !reflect.DeepEqual(c.Resolution.Receipt, selected.Receipt) || !reflect.DeepEqual(c.Resolution.Change, selected.Change) {
				t.Fatalf("lost accepted receipt: %+v", c)
			}
			if wantCode == 1 && (c.State == "resolved" || c.Resolution.State != "accepted" || s.Holds[notes] == "apply_pending") {
				t.Fatalf("incorrect success or capacity hold after failure: %+v", c)
			}
			assertResolutionReceipt(t, n, initial.ID, 1)
		}
	}

	if fault == "capacity" {
		release()
		invoke(3, "conflict pending")
		assertBase(t, n.status(t), notes, 1, pd)
	}
	if wantCode == 3 {
		final := n.status(t)
		reason := "apply_local_edit"
		if accepted {
			reason = "post_resolution_edit"
		}
		var active *Conflict
		for i := range final.Conflicts {
			if c := &final.Conflicts[i]; c.Path == notes && c.State != "resolved" {
				active = c
			}
		}
		if active == nil || !active.Saved || final.Holds[notes] != reason {
			t.Fatalf("wrong saved conflict: %+v, holds %v", active, final.Holds)
		}
		assertFile(t, n.stage(""), active.Local.Copy, r, rd)
		assertFile(t, n.stage(""), active.latest().Copy, q, qd)
	}

	end, err := a.Remote.Manifest(t.Context())
	must(t, err)
	totalReceipts := 4
	if accepted {
		totalReceipts++
	}
	assertSameHistory(t, n, history, end, totalReceipts)
	if posts.Load() != 0 {
		t.Fatalf("unexpected recovery POSTs: %d", posts.Load())
	}
}

func TestApplyHoldWithFailure(t *testing.T) {
	capacity := &applyCapacityError{safefs.ErrLimit}
	hold := resolutionHold(capacity)
	failure := errors.Join(hold, unix.EIO)
	if !IsHold(errors.Join(hold, nil)) || IsHold(failure) ||
		!errors.Is(failure, unix.EIO) || !errors.Is(failure, errApplyCapacity) ||
		applyCapacityReason(capacity) != "apply_pending" ||
		applyCapacityReason(errors.Join(capacity, unix.EIO)) != "" ||
		applyCapacityReason(errors.Join(errIncomingFiles, unix.EIO)) != "" ||
		applyStructureHold(errors.Join(safefs.ErrStructure, ErrHash)) ||
		!applyStructureHold(fmt.Errorf("observe: %w", safefs.ErrStructure)) {
		t.Fatalf("I/O and capacity classification: %v", failure)
	}
}
