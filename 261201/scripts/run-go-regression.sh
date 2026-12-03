#!/usr/bin/env bash
set -euo pipefail

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
source "$script_dir/lab-env.sh"
unset SVL_ACK_RECOVERY

if [[ $# != 1 || $1 != normal && $1 != mutant ]]; then
    printf '%s\n' 'Usage: bash run-go-regression.sh normal|mutant' >&2
    exit 2
fi
variant=$1
lab_dir=$(dirname -- "$script_dir")
run_dir="$LAB_TMP/v4-$variant"
mkdir -- "$run_dir"
checkout=$(bash "$script_dir/checkout-db.sh" "db-v4-$variant")
cd -- "$checkout"
git rev-parse HEAD > "$run_dir/db.sha"
test "$(cat "$run_dir/db.sha")" = "$DB_SHA"
test "$(go env GOVERSION)" = go1.27.4
{
    go version
    printf 'GOTOOLCHAIN=%s\n' "$GOTOOLCHAIN"
    findmnt -T "$checkout" -no FSTYPE
} > "$run_dir/environment.log"
cp -- "$lab_dir/regression/ack_recovery_linux_test.go" internal/engine/
cp -- "$lab_dir/fixtures/early-ack.json" internal/engine/ack_recovery_fixture.json
inputs=(go.mod internal/engine/{disk_linux.go,crash_linux_test.go,ack_recovery_linux_test.go,ack_recovery_fixture.json})
baseline=(go test ./internal/engine ./internal/recovery)

if [[ $variant == mutant ]]; then
    cp -- "$lab_dir/regression/early_ack_linux_test.go" internal/engine/
    inputs+=(internal/engine/early_ack_linux_test.go)
    baseline+=(-skip '^TestAckRecovery$')
    python3 - <<'PY'
from pathlib import Path

path = Path("internal/engine/crash_linux_test.go")
source = path.read_text()
checkpoint = '\tif f.point == "before_write" {\n\t\tf.pause(f.point)\n\t}'
mutated = '''\tif f.point == "before_write" {
		if err := emitEarlyAck(f, p); err != nil {
			return 0, err
		}
		f.pause(f.point)
	}'''
if source.count(checkpoint) != 1:
    raise SystemExit("The fixed pre-write checkpoint did not match")
path.write_text(source.replace(checkpoint, mutated))
PY
fi

git status --porcelain --untracked-files=all > "$run_dir/checkout.status"
git diff --no-ext-diff -- internal/engine/crash_linux_test.go > "$run_dir/child-hook.diff"
git diff --exit-code -- internal/engine/disk_linux.go
sha256sum -- "${inputs[@]}" > "$run_dir/inputs.sha256"

target=(go test -json ./internal/engine -run '^TestAckRecovery$' -count=1)
{
    printf '%q ' "${target[@]}"
    printf '\n'
    printf '%q ' "${baseline[@]}"
    printf '\n'
} > "$run_dir/commands.txt"

status=0
/usr/bin/time -f 'elapsed=%es peak_rss_kib=%M' -o "$run_dir/target.time" \
    "${target[@]}" > "$run_dir/target.jsonl" 2> "$run_dir/target.stderr" || status=$?
printf '%s\n' "$status" > "$run_dir/target.exit"

status=0
/usr/bin/time -f 'elapsed=%es peak_rss_kib=%M' -o "$run_dir/baseline.time" \
    "${baseline[@]}" > "$run_dir/baseline.stdout" 2> "$run_dir/baseline.stderr" || status=$?
printf '%s\n' "$status" > "$run_dir/baseline.exit"

python3 "$script_dir/check-go-regression.py" "$variant" "$run_dir" | tee "$run_dir/verdict.txt"
test "$status" = 0
for package in engine recovery; do
    if ! grep -Eq "^ok[[:space:]]+github\.com/kenobix/Claude_practice/261118/kv-engine/internal/$package[[:space:]]" "$run_dir/baseline.stdout"; then
        printf 'Missing successful baseline package: %s\n' "$package" >&2
        exit 1
    fi
done
printf 'baseline: engine/recovery passed; exit=%s\n' "$status" | tee -a "$run_dir/verdict.txt"
sha256sum --check --status "$run_dir/inputs.sha256"
git status --porcelain --untracked-files=all | cmp - "$run_dir/checkout.status"
