package local

import (
	"crypto/sha256"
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
)

func checkRecoveryReedit(t *testing.T, binary string, n networkLab, a, b NetworkRequest, initial Plan, acceptedID, fault string) {
	t.Helper()
	p, pd := fixture(t, "P")
	q, qd := fixture(t, "Q")
	r, rd := fixture(t, "R")
	e, ed := fixture(t, "E")
	const separate = "separate"
	var accepted *resolution
	spare := int64(0) // The ordinary plan releases its unused 3-byte backup.
	if initial.Resolution {
		spare = 3
		accepted = resolutionByID(t, n, acceptedID)
	}
	release := fillResolutionCopyBudget(t, n, spare)
	var posts atomic.Int32
	proxy := httputil.NewSingleHostReverseProxy(&url.URL{Scheme: "http", Host: n.addr})
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, req *http.Request) {
		if req.Method == http.MethodPost {
			posts.Add(1)
		}
		proxy.ServeHTTP(w, req)
	}))
	defer server.Close()
	invoke := func(code int, diagnostic string) {
		t.Helper()
		cmd := exec.CommandContext(t.Context(), binary, "sync-once", "-volume", n.volume, "-root", "B",
			"-hub", server.Listener.Addr().String())
		cmd.Env = append(os.Environ(), "FILE_SYNC_TOKEN="+localTestToken(2))
		output, err := cmd.CombinedOutput()
		var exit *exec.ExitError
		if !errors.As(err, &exit) || exit.ExitCode() != code || !strings.Contains(string(output), diagnostic) {
			t.Fatalf("exit %v, output %q, want %d and %q", err, output, code, diagnostic)
		}
	}
	invoke(3, "conflict pending")
	waiting := n.status(t)
	stopped := recoveryPlan(t, waiting, initial.ID)
	if waiting.Holds[notes] != "apply_pending" || stopped.Local != rd || stopped.LocalReserved || stopped.Settled {
		t.Fatalf("expected an unreserved copy hold: %v, %+v", waiting.Holds, stopped)
	}
	assertBase(t, waiting, notes, 1, pd)
	assertFile(t, n.stage(""), stopped.Incoming(), q, qd)

	kind, newer := "file", []byte("newer")
	switch fault {
	case "reedit_removed", "reedit_directory":
		must(t, os.Remove(filepath.Join(n.b, notes)))
		kind = "deleted"
		if fault == "reedit_directory" {
			kind = "directory"
			must(t, os.Mkdir(filepath.Join(n.b, notes), 0700))
		}
	case "reedit_pressure":
		newer = []byte("longer edit")
		writeAt(t, n.b, notes, newer)
	default:
		writeAt(t, n.b, notes, newer)
	}
	if fault != "reedit_pressure" && fault != "reedit_corrupt" {
		release()
	}
	switch fault {
	case "reedit_reserved", "reedit_partial", "reedit_complete", "reedit_synced":
		// Materialize the persisted boundary before, during or after
		// the local write, with no final saved flag.
		must(t, withDeleteEngine(t.Context(), n.lab, func(e *engine) error {
			stopped.LocalReserved = true
			stopped.Saved = fault == "reedit_synced"
			return e.db.update(e.ctx, stopped)
		}))
		switch fault {
		case "reedit_partial":
			writeAt(t, n.stage(""), stopped.LocalCopy(), r[:2])
		case "reedit_complete", "reedit_synced":
			writeAt(t, n.stage(""), stopped.LocalCopy(), r)
		}
	case "reedit_corrupt":
		writeAt(t, n.stage(""), stopped.Incoming(), []byte("wrong"))
	}
	writeAt(t, n.a, separate, e)
	must(t, Sync(t.Context(), a))
	history, err := a.Remote.Manifest(t.Context())
	must(t, err)

	active := func() (*Conflict, Status) {
		t.Helper()
		s := n.status(t)
		i := slices.IndexFunc(s.Conflicts, func(c Conflict) bool { return c.Path == notes && c.State == "pending" })
		if i < 0 {
			t.Fatalf("missing pending conflict: %+v", s.Conflicts)
		}
		return &s.Conflicts[i], s
	}
	checkHistory := func() {
		t.Helper()
		after, err := a.Remote.Manifest(t.Context())
		must(t, err)
		if posts.Load() != 0 || !reflect.DeepEqual(history, after) {
			t.Fatalf("recovery sent POST or changed the manifest: %d, %#v, %#v", posts.Load(), history, after)
		}
		total := 4
		if hubPaths(history)[notes].Revision == 3 {
			total++
		}
		if initial.Resolution {
			total++
			if got := resolutionByID(t, n, acceptedID); !reflect.DeepEqual(got.Receipt, accepted.Receipt) ||
				!reflect.DeepEqual(got.Change, accepted.Change) {
				t.Fatalf("accepted result changed: %+v", got)
			}
			assertResolutionReceipt(t, n, initial.ID, 1)
		}
		assertSameHistory(t, n, history, after, total)
	}
	if fault == "reedit_corrupt" {
		invoke(1, "SHA-256 mismatch")
		s := n.status(t)
		assertFile(t, n.b, notes, newer, digestBytes(newer))
		assertFile(t, n.b, separate, p, pd)
		assertBase(t, s, notes, 1, pd)
		assertBase(t, s, separate, 1, pd)
		if s.Holds[notes] != "apply_pending" || recoveryPlan(t, s, initial.ID) != stopped {
			t.Fatalf("hard failure changed held state: %+v", s)
		}
		checkHistory()
		return
	}

	verify := func() *Conflict {
		t.Helper()
		c, s := active()
		revision, base, reason := int64(1), pd, "apply_local_edit"
		if initial.Resolution {
			revision, base, reason = 2, qd, "post_resolution_edit"
			if r := resolutionByID(t, n, acceptedID); r.State != "complete" {
				t.Fatalf("accepted operation remained in progress: %+v", r)
			}
		}
		assertBase(t, s, notes, revision, base)
		assertBase(t, s, separate, 2, ed)
		assertFile(t, n.b, separate, e, ed)
		assertFile(t, n.stage(""), stopped.Incoming(), q, qd)
		if c.Reason != reason || s.Holds[notes] != reason || len(s.Plans) != len(waiting.Plans)+1 || len(s.Outbox) != 0 {
			t.Fatalf("unexpected conflict, plan or outbox: %+v, %+v", c, s)
		}
		got := recoveryPlan(t, s, initial.ID)
		complete := fault == "reedit_complete" || fault == "reedit_synced"
		if !got.Settled || got.Status != "conflict" || got.Target != initial.Target || got.Local != rd ||
			got.BaseRevision != initial.BaseRevision || got.LocalReserved != complete || got.Saved != complete {
			t.Fatalf("unexpected settled plan %+v", got)
		}
		must(t, withDeleteEngine(t.Context(), n.lab, func(e *engine) error {
			var count int
			if err := e.db.conn.QueryRowContext(e.ctx, "SELECT count(*) FROM saved_copies WHERE name=?",
				stopped.LocalCopy()).Scan(&count); err != nil {
				return err
			}
			want := 0
			if fault == "reedit_partial" {
				want = 1
			}
			if count != want {
				return fmt.Errorf("old candidate reservation count: got %d, want %d", count, want)
			}
			return nil
		}))
		if c.Hub[0].Copy != stopped.Incoming() || !c.Hub[0].Saved || c.Local.Digest != rd || c.Local.Saved != complete ||
			c.Saved != complete || len(c.Edits) != 1 || c.Edits[0].Kind != kind {
			t.Fatalf("unexpected candidate set: %+v", c)
		}
		if !complete && c.Local.Failure != candidateChanged {
			t.Fatalf("missing old candidate reason: %+v", c.Local)
		}
		switch fault {
		case "reedit_partial":
			if c.Local.Copy != stopped.LocalCopy() {
				t.Fatalf("partial copy identity changed: %+v", c.Local)
			}
			assertFile(t, n.stage(""), c.Local.Copy, r[:2], digestBytes(r[:2]))
		case "reedit_complete", "reedit_synced":
			assertFile(t, n.stage(""), stopped.LocalCopy(), r, rd)
			if c.Local.Copy != stopped.LocalCopy() {
				t.Fatalf("allocated a second copy of the saved edit: %+v", c.Local)
			}
		default:
			if c.Local.Copy != "" {
				t.Fatalf("missing old content still has a reservation: %+v", c.Local)
			}
			if _, err := os.Stat(n.stage(stopped.LocalCopy())); !errors.Is(err, os.ErrNotExist) {
				t.Fatalf("unexpected stage for unavailable candidate: %v", err)
			}
		}
		switch kind {
		case "file":
			assertFile(t, n.b, notes, newer, digestBytes(newer))
			if fault == "reedit_pressure" {
				if c.Edits[0].Saved || c.Edits[0].Failure != "copy_budget" || c.Edits[0].Copy != "" {
					t.Fatalf("expected current copy budget hold: %+v", c.Edits[0])
				}
			} else {
				if !c.Edits[0].Saved {
					t.Fatalf("new content not preserved: %+v", c.Edits[0])
				}
				assertFile(t, n.stage(""), c.Edits[0].Copy, newer, digestBytes(newer))
			}
		case "directory":
			info, err := os.Stat(filepath.Join(n.b, notes))
			must(t, err)
			if !info.IsDir() {
				t.Fatal("directory was replaced")
			}
		case "deleted":
			if _, err := os.Stat(filepath.Join(n.b, notes)); !errors.Is(err, os.ErrNotExist) {
				t.Fatalf("deleted leaf was replaced: %v", err)
			}
		}
		checkHistory()
		return c
	}
	invoke(3, "conflict pending")
	first := verify()
	invoke(3, "conflict pending")
	if second := verify(); !reflect.DeepEqual(first, second) {
		t.Fatalf("retry changed unchanged conflict: %+v -> %+v", first, second)
	}
	switch fault {
	case "reedit_same":
		err := Resolve(t.Context(), b, ResolveRequest{Path: notes, Generation: first.Generation, Revision: 2, Choice: "hub"})
		if !IsHold(err) || !strings.Contains(err.Error(), "candidate preservation incomplete") {
			t.Fatalf("resolved an unavailable candidate: %v", err)
		}
		checkHistory()
	case "reedit_partial":
		writeAt(t, n.b, notes, r)
		invoke(3, "conflict pending")
		c, _ := active()
		if !c.Saved || c.Local.Copy != first.Local.Copy || c.Edits[0] != first.Edits[0] {
			t.Fatalf("did not recover the original partial reservation: %+v", c)
		}
		assertFile(t, n.stage(""), c.Local.Copy, r, rd)
		checkHistory()
	case "reedit_pressure":
		release()
		writeAt(t, n.b, notes, []byte("x"))
		writeAt(t, n.a, notes, p)
		must(t, Sync(t.Context(), a))
		history, err = a.Remote.Manifest(t.Context())
		must(t, err)
		invoke(3, "conflict pending")
		c, _ := active()
		if len(c.Edits) != 2 || c.Edits[0].Saved || c.Edits[0].Failure != candidateChanged || c.Edits[0].Copy != "" ||
			!c.Edits[1].Saved || c.latest().Revision != 3 || c.Hub[0] != first.Hub[0] {
			t.Fatalf("lost an edit or earlier hub candidate: %+v", c)
		}
		assertFile(t, n.stage(""), c.Edits[1].Copy, []byte("x"), digestBytes([]byte("x")))
		assertFile(t, n.stage(""), c.latest().Copy, p, pd)
		checkHistory()
	}
}

func recoveryPlan(t *testing.T, s Status, id string) Plan {
	t.Helper()
	i := slices.IndexFunc(s.Plans, func(p Plan) bool { return p.ID == id })
	if i < 0 {
		t.Fatalf("missing plan %s", id)
	}
	return s.Plans[i]
}

func resolutionByID(t *testing.T, n networkLab, id string) *resolution {
	t.Helper()
	s := n.status(t)
	i := slices.IndexFunc(s.Conflicts, func(c Conflict) bool { return c.ID == id })
	if i < 0 || s.Conflicts[i].Resolution == nil || s.Conflicts[i].Resolution.Receipt == nil {
		t.Fatalf("missing accepted resolution %s: %+v", id, s.Conflicts)
	}
	return s.Conflicts[i].Resolution
}

func digestBytes(body []byte) safefs.Digest {
	return safefs.Digest{Hash: fmt.Sprintf("%x", sha256.Sum256(body)), Size: int64(len(body))}
}
