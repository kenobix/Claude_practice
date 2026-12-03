#!/usr/bin/env bash
set -euo pipefail

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
source "$script_dir/lab-env.sh"

if [[ $# != 1 || ! $1 =~ ^[[:alnum:]][[:alnum:]_-]*$ ]]; then
    printf '%s\n' 'Usage: bash checkout-db.sh CHECKOUT_NAME' >&2
    exit 2
fi
checkout="$LAB_TMP/$1"
common_dir=$(git -C "$script_dir" rev-parse --path-format=absolute --git-common-dir)
mkdir -- "$checkout"
git init -q --template= "$checkout"
printf '%s\n' "$common_dir/objects" > "$checkout/.git/objects/info/alternates"
git -C "$checkout" -c core.hooksPath=/dev/null sparse-checkout set 261118/kv-engine
git -C "$checkout" -c core.hooksPath=/dev/null checkout --quiet --detach "$DB_SHA"
test "$(git -C "$checkout" rev-parse HEAD)" = "$DB_SHA"
test -z "$(git -C "$checkout" status --porcelain)"
printf '%s\n' "$checkout/261118/kv-engine"
