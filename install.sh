#!/bin/sh
# Downloads claude-usage and runs its installer, which shows the change and asks first.
#   curl -fsSL https://raw.githubusercontent.com/aron98/claude-usage/main/install.sh | bash
# Options go to `claude-usage install`:   ... | bash -s -- --dry-run
set -eu

archive=${CLAUDE_USAGE_ARCHIVE:-https://github.com/aron98/claude-usage/archive/refs/heads/main.tar.gz}

fail() {
    echo "claude-usage: $1" >&2
    exit 1
}

# All in a function, so a download that breaks off halfway runs nothing.
main() {
    for tool in curl tar python3; do
        command -v "$tool" >/dev/null 2>&1 || fail "$tool is needed but was not found"
    done
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null ||
        fail "Python 3.9 or later is needed"

    folder=$(mktemp -d)
    trap 'rm -rf "$folder"' EXIT
    trap 'exit 130' INT TERM
    curl -fsSL "$archive" -o "$folder/archive.tar.gz" || fail "cannot download $archive"
    mkdir "$folder/source"
    tar -xzf "$folder/archive.tar.gz" -C "$folder/source" --strip-components=1

    # Standard input is this script when piped, so the question is asked on the terminal.
    if (: </dev/tty) 2>/dev/null; then
        python3 "$folder/source/bin/claude-usage" install "$@" </dev/tty
    else
        python3 "$folder/source/bin/claude-usage" install "$@" </dev/null ||
            fail "not installed. Without a terminal to ask on, add --yes: ... | bash -s -- --yes"
    fi
}

main "$@"
