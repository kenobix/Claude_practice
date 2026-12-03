# Source this file from Bash after creating LAB_TMP with mktemp -d.
if [[ ! ${LAB_TMP:-} =~ ^/tmp/system-verification-261201\.[[:alnum:]]+$ ||
      ! -d $LAB_TMP || -L $LAB_TMP || ! -O $LAB_TMP ]]; then
    printf '%s\n' 'Set LAB_TMP to a private directory created with mktemp -d /tmp/system-verification-261201.XXXXXXXX' >&2
    return 1
fi

lab_g1="$HOME/.local/share/claude-practice/g1/261201"
export JAVA_HOME="$lab_g1/jdk-21.0.13.1+2"
export TLA_JAR="$lab_g1/tla-1.8.0/tla2tools.jar"
export GOROOT="$lab_g1/go-1.27.4"
export GOTOOLCHAIN=local GOENV=off GOWORK=off GOFLAGS=
export GOPROXY=off GOSUMDB=off
export GOCACHE="$LAB_TMP/go-cache" GOMODCACHE="$LAB_TMP/go-mod-cache"
export TMPDIR="$LAB_TMP/tmp" TZ=Asia/Tokyo
export PATH="$JAVA_HOME/bin:$GOROOT/bin:$PATH"
export DB_SHA=e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa
unset lab_g1

if [[ ! -x $JAVA_HOME/bin/java || ! -x $GOROOT/bin/go || ! -r $TLA_JAR ]]; then
    printf '%s\n' 'The pinned G1 Java, TLA+ JAR, or Go installation is missing' >&2
    return 1
fi
if ! printf '%s  %s\n' df7cef5d37bcca879817424c001696e07fd094d68a72690449af3045fd972469 "$TLA_JAR" |
    sha256sum --check --status; then
    printf '%s\n' 'The TLA+ JAR does not match the G1 SHA-256' >&2
    return 1
fi
mkdir -p -- "$GOCACHE" "$GOMODCACHE" "$TMPDIR"
