package local

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"slices"

	"github.com/kenobix/Claude_practice/261128/file-sync/internal/protocol"
	"github.com/kenobix/Claude_practice/261128/file-sync/internal/safefs"
)

type ConflictCandidate struct {
	Kind     string `json:"kind"`
	Revision int64  `json:"revision"`
	safefs.Digest
	Copy    string `json:"stage_file,omitempty"`
	Saved   bool   `json:"saved"`
	Failure string `json:"reason,omitempty"`
	Source  string `json:"source_path,omitempty"`
}

type Conflict struct {
	ID               string              `json:"id,omitempty"`
	Path             string              `json:"path"`
	Generation       string              `json:"hub_generation"`
	Reason           string              `json:"reason"`
	State            string              `json:"state"`
	Saved            bool                `json:"saved"`
	Base             ConflictCandidate   `json:"baseline"`
	Local            ConflictCandidate   `json:"detected_local"`
	Hub              []ConflictCandidate `json:"hub_candidates"`
	Edits            []ConflictCandidate `json:"later_local_edits,omitempty"`
	Rejected         *protocol.Change    `json:"rejected_change,omitempty"`
	Resolution       *resolution         `json:"resolution,omitempty"`
	PriorResolutions []resolution        `json:"prior_resolutions,omitempty"`
}

func candidateOf(d safefs.Digest, revision int64, absent string) ConflictCandidate {
	if d.Hash != "" {
		return ConflictCandidate{Kind: "file", Revision: revision, Digest: d}
	}
	return ConflictCandidate{Kind: absent, Revision: revision, Saved: true}
}

func baseCandidate(b Base) ConflictCandidate {
	if b.Revision == 0 {
		return candidateOf(b.Digest, 0, "unregistered")
	}
	return candidateOf(b.Digest, b.Revision, "deleted")
}

func hubCandidate(e protocol.Entry) ConflictCandidate {
	return baseCandidate(Base{Revision: e.Revision, Digest: digestOf(e)})
}

func localCandidate(path string, s safefs.Snapshot, b Base) ConflictCandidate {
	if s.Dirs[path] {
		return candidateOf(safefs.Digest{}, 0, "directory")
	}
	kind := "unregistered"
	if b.Revision != 0 {
		kind = "deleted"
	}
	return candidateOf(s.Files[path], 0, kind)
}

func (c *Conflict) latest() *ConflictCandidate { return &c.Hub[len(c.Hub)-1] }

func (c *Conflict) updateSaved() {
	c.Saved = c.Local.Saved
	for _, values := range [][]ConflictCandidate{c.Hub, c.Edits} {
		for _, v := range values {
			c.Saved = c.Saved && v.Saved
		}
	}
}

func (s *stateDB) conflicts(ctx context.Context, activeOnly bool) ([]Conflict, error) {
	query := "SELECT id,path,active,data FROM conflicts"
	if activeOnly {
		query += " WHERE active=1"
	}
	rows, err := s.conn.QueryContext(ctx, query+" ORDER BY path,id")
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var result []Conflict
	for rows.Next() {
		var c Conflict
		var active bool
		var id, path string
		var data []byte
		if err := rows.Scan(&id, &path, &active, &data); err != nil {
			return nil, err
		}
		if len(result) >= planLimit || json.Unmarshal(data, &c) != nil || c.ID != id || c.Path != path ||
			!protocol.IsHex(id, 32) || !protocol.IsHex(c.Generation, 32) || safefs.Validate(path) != nil || len(c.Hub) == 0 ||
			active != (c.State != "resolved") {
			return nil, errors.New("invalid persisted conflict")
		}
		result = append(result, c)
	}
	return result, rows.Err()
}

func putConflict(ctx context.Context, tx *sql.Tx, c *Conflict) error {
	data, err := json.Marshal(c)
	if err != nil {
		return err
	}
	return mutateOne(ctx, tx, `
INSERT INTO conflicts SELECT ?,?,?,? WHERE EXISTS(SELECT 1 FROM conflicts WHERE id=?)
OR (SELECT count(*) FROM conflicts)<?
ON CONFLICT(id) DO UPDATE SET active=excluded.active,data=excluded.data`,
		c.ID, c.Path, c.State != "resolved", data, c.ID, planLimit)
}

func (n *networkSync) writeConflict(c *Conflict) error {
	c.updateSaved()
	reason := c.Reason
	if r := c.Resolution; r != nil {
		switch {
		case r.State == "ready" && r.WaitingForCapacity:
			reason = "resolution_capacity"
		case r.State == "accepted" && r.ApplyCapacityReason != "":
			reason = r.ApplyCapacityReason
		}
	}
	return n.db.write(n.ctx, func(tx *sql.Tx) error {
		if err := putConflict(n.ctx, tx, c); err != nil {
			return err
		}
		return putHold(n.ctx, tx, c.Path, reason)
	})
}

func (n *networkSync) makeConflict(path, reason string, base Base, local ConflictCandidate, hub protocol.Entry, rejected *Outgoing) (*Conflict, error) {
	id, err := newID()
	if err != nil {
		return nil, err
	}
	c := &Conflict{ID: id, Path: path, Generation: n.reg.Generation, Reason: reason,
		State: "pending", Base: baseCandidate(base), Local: local, Hub: []ConflictCandidate{hubCandidate(hub)}}
	if rejected != nil {
		c.Rejected = &rejected.Change
	}
	if err := n.writeConflict(c); err != nil {
		return nil, err
	}
	return c, nil
}

func (n *networkSync) updateHubCandidate(c *Conflict, e protocol.Entry) error {
	previous, current := c.latest(), hubCandidate(e)
	switch {
	case previous.Revision > current.Revision ||
		(previous.Revision == current.Revision && (previous.Digest != current.Digest || previous.Kind != current.Kind)):
		return fmt.Errorf("hub candidate regressed or disagrees for %q", c.Path)
	case previous.Revision == current.Revision:
		return nil
	case len(c.Hub) >= protocol.MaxReceipts+1:
		return safefs.ErrLimit
	}
	c.Hub = append(c.Hub, current)
	return n.writeConflict(c)
}

// Missing or unreadable candidates keep the conflict pending. Storage and DB
// errors while creating a copy stop the current run.
func (n *networkSync) saveCandidates(c *Conflict, rejected *Outgoing) error {
	if rejected == nil && c.Rejected != nil && !c.Local.Saved {
		items, err := n.db.outbox(n.ctx)
		if err != nil {
			return err
		}
		for _, item := range items {
			if item.Change.Operation == c.Rejected.Operation {
				rejected = &item
				break
			}
		}
	}
	if err := n.saveCandidate(c, &c.Local, n.destination, rejected); err != nil {
		return err
	}
	for i := range c.Edits {
		if err := n.saveCandidate(c, &c.Edits[i], n.destination, nil); err != nil {
			return err
		}
	}
	for i := range c.Hub {
		if err := n.saveCandidate(c, &c.Hub[i], nil, nil); err != nil {
			return err
		}
	}
	return nil
}

func (n *networkSync) saveCandidate(c *Conflict, v *ConflictCandidate, from *safefs.Dir, rejected *Outgoing) error {
	if v.Saved {
		return nil
	}
	path := c.Path
	if v.Source != "" {
		path = v.Source
	}
	if v.Copy == "" {
		if from != nil && rejected == nil && v.Failure == candidateChanged {
			matches, err := sourceMatches(from, path, v.Digest)
			if err != nil || !matches {
				return err
			}
		}
		plans, err := n.db.plans(n.ctx)
		if err != nil {
			return err
		}
		count, used, err := n.db.usage(n.ctx, plans)
		if err != nil {
			return err
		}
		if err := checkCopyBudget(count+1, used+v.Size); err != nil {
			v.Failure = "copy_budget"
			return n.writeConflict(c)
		}
		id, err := newID()
		if err != nil {
			return err
		}
		v.Copy = id + ".candidate"
		if err := n.db.write(n.ctx, func(tx *sql.Tx) error {
			if _, err := tx.ExecContext(n.ctx, "INSERT INTO saved_copies VALUES (?,?)", v.Copy, v.Size); err != nil {
				return err
			}
			return putConflict(n.ctx, tx, c)
		}); err != nil {
			return err
		}
	}
	e := n.engine
	p := Plan{Path: path, Saved: v.Failure == "retained_copy_unverified"}
	if from == nil {
		e.fetch = func(want safefs.Digest) ([]byte, error) {
			data, err := n.fetch(want)
			if err != nil {
				return nil, &unavailableCandidate{err}
			}
			return data, nil
		}
	} else if rejected != nil && rejected.digest() == v.Digest {
		// A rejected send may be the only copy of the detection-time bytes.
		e.fetch = func(want safefs.Digest) ([]byte, error) {
			return n.readSaved(rejected.name(), want)
		}
		from = nil
	}
	stage, err := e.acquire(p, v.Copy, v.Digest, from)
	if err != nil {
		var unavailable *unavailableCandidate
		switch {
		case errors.As(err, &unavailable):
			v.Failure = "blob_unavailable"
		case candidateSourceChanged(err):
			return n.markCandidateUnavailable(c, v)
		default:
			return err
		}
		return n.writeConflict(c)
	}
	defer stage.close()
	if err := stage.syncClose(); err != nil {
		return err
	}
	if err := n.db.manager.Stage.Sync(); err != nil {
		return err
	}
	v.Saved, v.Failure = true, ""
	return n.writeConflict(c)
}

func (n *networkSync) markCandidateUnavailable(c *Conflict, v *ConflictCandidate) error {
	stage := n.db.manager.Stage
	_, _, err := stage.Info(v.Copy)
	if err == nil {
		// Keep partial bytes and their reservation until the original
		// source is available and the prefix can be verified.
		if v.Failure == candidateChanged {
			return nil
		}
		v.Failure = candidateChanged
		return n.writeConflict(c)
	}
	if !missing(err) {
		return err
	}
	if err := stage.Sync(); err != nil {
		return err
	}
	name := v.Copy
	v.Copy, v.Failure = "", candidateChanged
	c.updateSaved()
	return n.db.write(n.ctx, func(tx *sql.Tx) error {
		if err := mutateOne(n.ctx, tx, "DELETE FROM saved_copies WHERE name=?", name); err != nil {
			return err
		}
		return putConflict(n.ctx, tx, c)
	})
}

type unavailableCandidate struct{ error }

func findConflict(conflicts []Conflict, path string) *Conflict {
	i := slices.IndexFunc(conflicts, func(c Conflict) bool { return c.Path == path })
	if i < 0 {
		return nil
	}
	return &conflicts[i]
}

func (n *networkSync) handleApplyHold(failure error) error {
	h, held := failure.(*applyHold)
	if !held {
		return failure
	}
	p := h.plan
	base, err := n.db.lookup(n.ctx, p.Path)
	if err != nil {
		return err
	}
	id, err := newID()
	if err != nil {
		return err
	}
	c := &Conflict{ID: id, Path: p.Path, Generation: n.reg.Generation, Reason: "apply_local_edit", State: "pending",
		Base: baseCandidate(base)}
	if err := n.useApplyCandidates(c, h, base); err != nil {
		return err
	}
	c.updateSaved()
	if err := n.db.write(n.ctx, func(tx *sql.Tx) error {
		if err := putConflict(n.ctx, tx, c); err != nil {
			return err
		}
		if err := putHold(n.ctx, tx, c.Path, c.Reason); err != nil {
			return err
		}
		return settleApplyConflict(n.ctx, tx, h)
	}); err != nil {
		return err
	}
	return n.saveCandidates(c, nil)
}

func (n *networkSync) useApplyCandidates(c *Conflict, h *applyHold, base Base) error {
	p := h.plan
	absent := "deleted"
	if base.Revision == 0 {
		absent = "unregistered"
	}
	c.Local = candidateOf(p.Local, 0, absent)
	remote := baseCandidate(p.Target)
	if remote.Hash != "" {
		remote.Copy, remote.Saved = p.Incoming(), true
	}
	c.Hub = []ConflictCandidate{remote}
	if c.Local.Hash != "" {
		c.Local.Copy, c.Local.Saved = p.LocalCopy(), true
		if h.localUnavailable {
			c.Local.Saved, c.Local.Failure = false, candidateChanged
			if !h.localPartial {
				c.Local.Copy = ""
			}
		}
	}
	s, err := n.scan()
	if err != nil {
		return err
	}
	_, err = c.noteLocalEdit(localCandidate(c.Path, s, base))
	return err
}

func (c *Conflict) noteLocalEdit(current ConflictCandidate) (bool, error) {
	same := func(v ConflictCandidate) bool { return v.Kind == current.Kind && v.Digest == current.Digest }
	if same(c.Local) || slices.ContainsFunc(c.Edits, same) {
		return false, nil
	}
	if len(c.Edits) >= planLimit {
		return false, safefs.ErrLimit
	}
	c.Edits = append(c.Edits, current)
	return true, nil
}

func settleApplyConflict(ctx context.Context, tx *sql.Tx, h *applyHold) error {
	p := h.plan
	if h.localPartial {
		// Transfer ownership of the existing reservation to the conflict.
		// A later retry uses the same file name and the same reserved size.
		if _, err := tx.ExecContext(ctx, "INSERT INTO saved_copies VALUES (?,?)", p.LocalCopy(), p.Local.Size); err != nil {
			return err
		}
	}
	return mutateOne(ctx, tx, "UPDATE plans SET settled=1, local_reserved=? WHERE id=? AND status='conflict' AND settled=0",
		p.LocalReserved && !h.localUnavailable, p.ID)
}

func (n *networkSync) verifyRetained(c *Conflict) error {
	candidates := []*ConflictCandidate{&c.Local}
	for i := range c.Hub {
		candidates = append(candidates, &c.Hub[i])
	}
	for i := range c.Edits {
		candidates = append(candidates, &c.Edits[i])
	}
	for _, v := range candidates {
		if v.Hash == "" {
			continue
		}
		d, _, err := n.db.manager.Stage.ReadPrivate(v.Copy, nil)
		if err == nil && d == v.Digest {
			continue
		}
		if err == nil {
			err = ErrHash
		}
		v.Saved, v.Failure = false, "retained_copy_unverified"
		return errors.Join(fmt.Errorf("retained candidate %q: %w", v.Copy, err), n.writeConflict(c))
	}
	return nil
}
