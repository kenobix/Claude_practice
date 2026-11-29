package local

import (
	"database/sql"
	"errors"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"reflect"
	"sync/atomic"
	"testing"

	"github.com/kenobix/Claude_practice/261128/file-sync/internal/safefs"
)

func TestAcceptedResolutionCapacity(t *testing.T) {
	for _, name := range []string{
		"before_plan", "pending_after_sigkill", "directory_count", "copy_budget",
		"hub_advanced", "local_reedit", "another_resolution", "invalid_candidate", "reedit_copy_budget",
	} {
		t.Run(name, func(t *testing.T) {
			n := newNetworkLab(t)
			a, b := n.req(t, "A"), n.req(t, "B")
			p, pd := fixture(t, "P")
			q, qd := fixture(t, "Q")
			r, rd := fixture(t, "R")
			separateBody, separateDigest := r, rd
			const separate, other = "separate", "z-other"
			path := notes
			if name == "directory_count" {
				path = "folder/item"
			}
			writeAt(t, n.a, path, p)
			writeAt(t, n.a, separate, p)
			if name == "another_resolution" {
				writeAt(t, n.a, other, p)
			}
			must(t, Sync(t.Context(), a))
			must(t, Sync(t.Context(), b))
			must(t, os.Remove(filepath.Join(n.b, path)))
			if name == "directory_count" {
				must(t, os.Remove(filepath.Join(n.b, "folder")))
			}
			writeAt(t, n.a, path, q)
			if name == "another_resolution" {
				writeAt(t, n.a, other, q)
				writeAt(t, n.b, other, r)
			}
			must(t, Sync(t.Context(), a))
			if err := Sync(t.Context(), b); !errors.Is(err, ErrConflict) {
				t.Fatalf("expected delete versus edit conflict: %v", err)
			}
			initial := n.status(t)
			c := findConflict(initial.Conflicts, path)
			if c == nil || !c.Saved || c.latest().Digest != qd {
				t.Fatalf("missing saved conflict: %+v", c)
			}
			choice := ResolveRequest{Path: path, Generation: c.Generation, Revision: 2, Choice: "hub"}
			restart := name == "pending_after_sigkill" || name == "reedit_copy_budget"
			if restart || name == "another_resolution" {
				rejected := reviewProxy(t, n, func(w http.ResponseWriter, req *http.Request) bool {
					if req.Method != http.MethodPost {
						return false
					}
					w.Header().Set("Content-Type", "application/json")
					w.WriteHeader(http.StatusInsufficientStorage)
					_, _ = fmt.Fprint(w, `{"error":"storage_limit"}`)
					return true
				})
				held := b
				held.Remote = rejected
				first := choice
				if !restart {
					first.Path = other
				}
				if err := Resolve(t.Context(), held, first); !storageFull(err) {
					t.Fatalf("expected pre-acceptance rejection: %v", err)
				}
				if restart {
					killAtBoundary(t, n.lab, "p4-plan-committed", "FILE_SYNC_TEST_HUB="+n.addr)
				}
			}

			reason := "incoming_file_limit"
			var freeSpace func()
			switch name {
			case "directory_count":
				reason = "incoming_directory_limit"
				for i := 0; i < safefs.MaxDirs-1; i++ {
					must(t, os.Mkdir(filepath.Join(n.b, fmt.Sprintf("empty-%05d", i)), 0700))
				}
				freeSpace = func() { must(t, os.Remove(filepath.Join(n.b, "empty-00000"))) }
			case "copy_budget", "reedit_copy_budget":
				reason = "apply_pending"
				separateBody, separateDigest = fixture(t, "E")
				freeSpace = fillResolutionCopyBudget(t, n, pd.Size)
			default:
				count := safefs.MaxFiles - 1 // separate
				if name == "another_resolution" {
					count--
				}
				holdLocalFiles(t, n, count)
				freeSpace = func() { must(t, os.Remove(filepath.Join(n.b, "local-0000"))) }
			}

			if !restart {
				if err := Resolve(t.Context(), b, choice); !errors.Is(err, ErrConflict) {
					t.Fatalf("accepted resolve must report an isolated hold: %v", err)
				}
			}
			waiting := findConflict(n.status(t).Conflicts, path)
			if waiting == nil || waiting.Resolution == nil || waiting.Resolution.State != "accepted" ||
				waiting.Resolution.Receipt == nil || waiting.Resolution.Receipt.Entry.Revision != 2 {
				t.Fatalf("expected accepted receipt: %+v", waiting)
			}
			saved := *waiting.Resolution
			op := saved.Change.Operation
			assertResolutionReceipt(t, n, op, 1)
			assertFile(t, n.stage(""), saved.Selected.Copy, q, qd)
			assertAbsent(t, n.b, path)
			if name == "reedit_copy_budget" {
				writeAt(t, n.b, path, r)
			}
			var posts atomic.Int32
			b.Remote = reviewProxy(t, n, func(_ http.ResponseWriter, req *http.Request) bool {
				if req.Method == http.MethodPost {
					posts.Add(1)
				}
				return false
			})

			writeAt(t, n.a, separate, separateBody)
			must(t, Sync(t.Context(), a))
			if name == "hub_advanced" {
				writeAt(t, n.a, path, r)
				must(t, Sync(t.Context(), a))
			}
			history, err := a.Remote.Manifest(t.Context())
			must(t, err)
			checkHeld := func() {
				t.Helper()
				state := n.status(t)
				actual := findConflict(state.Conflicts, path)
				if state.Holds[path] != reason || actual == nil || actual.State != "resolving" ||
					actual.Resolution == nil || actual.Resolution.State != saved.State ||
					actual.Resolution.Change.Operation != op || actual.Resolution.Before != saved.Before ||
					actual.Resolution.Selected != saved.Selected || !reflect.DeepEqual(actual.Resolution.Receipt, saved.Receipt) {
					t.Fatalf("accepted resolution or capacity reason changed: %+v, reason=%q", actual, state.Holds[path])
				}
				var plan *Plan
				for i := range state.Plans {
					if state.Plans[i].ID == op {
						plan = &state.Plans[i]
					}
				}
				if restart {
					wantStatus := "pending"
					if name == "reedit_copy_budget" {
						wantStatus = "conflict"
					}
					if plan == nil || !plan.Resolution || plan.Status != wantStatus || plan.BaseRevision != 1 ||
						plan.Target != (Base{Revision: 2, Digest: qd}) {
						t.Fatalf("lost committed resolution plan: %+v", plan)
					}
					if name == "reedit_copy_budget" && (plan.Local != rd || plan.Saved || plan.LocalReserved) {
						t.Fatalf("saved or reserved a local copy despite capacity hold: %+v", plan)
					}
				} else if plan != nil {
					t.Fatalf("reserved plan despite capacity hold: %+v", plan)
				}
				assertBase(t, state, path, 1, pd)
				assertFile(t, n.stage(""), saved.Selected.Copy, q, qd)
				if name == "reedit_copy_budget" {
					assertFile(t, n.b, path, r, rd)
				} else {
					assertAbsent(t, n.b, path)
				}
				assertResolutionReceipt(t, n, op, 1)
			}
			if !restart {
				checkHeld()
			}
			for range 2 {
				if err := Sync(t.Context(), b); !errors.Is(err, ErrConflict) {
					t.Fatalf("accepted sync must report an isolated hold: %v", err)
				}
				checkHeld()
				assertFile(t, n.b, separate, separateBody, separateDigest)
				assertBase(t, n.status(t), separate, 2, separateDigest)
			}
			if name == "hub_advanced" {
				list, err := ListConflicts(t.Context(), b)
				must(t, err)
				current := findConflict(list, path)
				if current == nil || current.latest().Revision != 3 || current.latest().Digest != rd || !current.latest().Saved {
					t.Fatalf("latest candidate was not preserved: %+v", current)
				}
				assertFile(t, n.stage(""), current.latest().Copy, r, rd)
				checkHeld()
			}
			if name == "another_resolution" {
				done := findConflict(n.status(t).Conflicts, other)
				if done == nil || done.Resolution == nil || done.Resolution.State != "complete" || posts.Load() != 1 {
					t.Fatalf("independent ready resolution did not finish once: %+v, POSTs=%d", done, posts.Load())
				}
				assertFile(t, n.b, other, q, qd)
				assertBase(t, n.status(t), other, 2, qd)
			} else {
				end, err := a.Remote.Manifest(t.Context())
				must(t, err)
				if !reflect.DeepEqual(history, end) || posts.Load() != 0 {
					t.Fatalf("retry sent an accepted resolution: POSTs=%d", posts.Load())
				}
			}

			freeSpace()
			if name == "local_reedit" {
				writeAt(t, n.b, path, r)
			}
			if name == "invalid_candidate" {
				writeAt(t, n.stage(""), saved.Selected.Copy, r)
				if err := Sync(t.Context(), b); !errors.Is(err, ErrHash) || errors.Is(err, ErrConflict) {
					t.Fatalf("invalid retained body must stop the sync: %v", err)
				}
				assertBase(t, n.status(t), path, 1, pd)
				assertAbsent(t, n.b, path)
				assertResolutionReceipt(t, n, op, 1)
				return
			}
			err = Sync(t.Context(), b)
			if err != nil && !errors.Is(err, ErrConflict) {
				t.Fatalf("capacity recovery: %v", err)
			}
			final := n.status(t)
			assertResolutionReceipt(t, n, op, 1)
			assertFile(t, n.stage(""), saved.Selected.Copy, q, qd)
			completed := false
			for _, c := range final.Conflicts {
				if c.ID == waiting.ID {
					completed = c.State == "resolved" && c.Resolution != nil && c.Resolution.State == "complete" &&
						c.Resolution.Change.Operation == op && reflect.DeepEqual(c.Resolution.Receipt, saved.Receipt)
				}
			}
			if !completed {
				t.Fatalf("original resolution did not complete with its saved receipt: %+v", final.Conflicts)
			}
			if name == "local_reedit" || name == "reedit_copy_budget" {
				var next *Conflict
				for i := range final.Conflicts {
					if c := &final.Conflicts[i]; c.Path == path && c.State != "resolved" {
						next = c
					}
				}
				if next == nil || next.Reason != "post_resolution_edit" || !next.Saved || final.Holds[path] != next.Reason {
					t.Fatalf("re-edit did not become a new conflict: %+v, holds %v", next, final.Holds)
				}
				assertBase(t, final, path, 2, qd)
				assertFile(t, n.b, path, r, rd)
				assertFile(t, n.stage(""), next.Local.Copy, r, rd)
			} else {
				if _, present := final.Holds[path]; present {
					t.Fatalf("stale capacity hold: %q", final.Holds[path])
				}
				if name == "hub_advanced" {
					assertFile(t, n.b, path, r, rd)
					assertBase(t, final, path, 3, rd)
				} else {
					assertFile(t, n.b, path, q, qd)
					assertBase(t, final, path, 2, qd)
				}
			}
			if name != "another_resolution" && posts.Load() != 0 {
				t.Fatalf("accepted resolution was sent again: POSTs=%d", posts.Load())
			}
		})
	}
}

// Sparse artificial copies reserve the logical budget while leaving room for
// separate's replacement. Free only the artificial copies, keeping the conflict.
func fillResolutionCopyBudget(t *testing.T, n networkLab, spare int64) func() {
	t.Helper()
	var names []string
	must(t, withDeleteEngine(t.Context(), n.lab, func(e *engine) error {
		plans, err := e.db.plans(e.ctx)
		if err != nil {
			return err
		}
		_, used, err := e.db.usage(e.ctx, plans)
		if err != nil {
			return err
		}
		return e.db.write(e.ctx, func(tx *sql.Tx) error {
			for remaining := safefs.MaxManagedBytes - used - spare; remaining > 0; {
				name := fmt.Sprintf("%032x.candidate", len(names)+1)
				size := min(remaining, safefs.MaxSize)
				f, _, err := e.db.manager.Stage.Create(name)
				if err != nil {
					return err
				}
				if err := errors.Join(f.Truncate(size), f.Close()); err != nil {
					return err
				}
				if _, err := tx.Exec("INSERT INTO saved_copies VALUES (?,?)", name, size); err != nil {
					return err
				}
				names = append(names, name)
				remaining -= size
			}
			return nil
		})
	}))
	return func() {
		must(t, withDeleteEngine(t.Context(), n.lab, func(e *engine) error {
			return e.db.write(e.ctx, func(tx *sql.Tx) error {
				for _, name := range names {
					if err := os.Remove(n.stage(name)); err != nil {
						return err
					}
					if _, err := tx.Exec("DELETE FROM saved_copies WHERE name=?", name); err != nil {
						return err
					}
				}
				return nil
			})
		}))
	}
}
