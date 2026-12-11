#!/bin/bash
# Build the Nous Calendar Helper app bundle into build/.
# Rebuilds only when sources change: macOS ties the Calendar permission to the
# code signature, so an unnecessary rebuild would force re-granting access.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/helper/NousCalendarHelper"
APP="$ROOT/build/NousCalendarHelper.app"
HASH="$(cat "$SRC/main.swift" "$SRC/Info.plist" | shasum -a 256 | cut -d' ' -f1)"
STAMP="$APP/Contents/Resources/source.sha256"
if [[ "${1:-}" != "--force" && -f "$STAMP" && "$(cat "$STAMP")" == "$HASH" ]]; then
  echo "NousCalendarHelper.app is up to date ($APP)"
  exit 0
fi
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$SRC/Info.plist" "$APP/Contents/Info.plist"
swiftc -O -swift-version 5 "$SRC/main.swift" -o "$APP/Contents/MacOS/NousCalendarHelper"
echo "$HASH" > "$STAMP"
codesign --force --sign - "$APP" 2>/dev/null
echo "Built $APP"
echo "Note: a rebuilt helper may need Calendar access granted again (bin/nous cal setup)."
