//go:build linux

package engine

import (
	"encoding/binary"
	"fmt"
	"os"

	"github.com/kenobix/Claude_practice/261118/kv-engine/internal/record"
)

// emitEarlyAck runs at the real WriteAt entry checkpoint, before any file bytes
// are written. This test-only hook changes the child response, not DB.update.
func emitEarlyAck(file *crashLog, encoded []byte) error {
	if os.Getenv("SVL_ACK_RECOVERY") != "1" {
		return nil
	}
	if len(encoded) < record.HeaderSize {
		return fmt.Errorf("early ack: missing record header")
	}
	// The fixed revision's record.Encode stores the sequence at bytes 4–11.
	sequence := binary.LittleEndian.Uint64(encoded[4:12])
	return file.events.Encode(crashEvent{Event: "ack", Sequence: sequence})
}
