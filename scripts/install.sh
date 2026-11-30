#!/bin/zsh
# Install this checkout as /Applications/Moss.app (fork), the copy to use every day: built
# (target/release), the running Moss quit and replaced, then opened. It opens the same notes as
# the preview (scripts/preview.sh): the saved preview library, or ~/Documents/Quiet.md, with the
# preview's list of top-level folders, so the sidebar is the same. Ad-hoc signed and known by its
# bundle id, so macOS keeps its calendar access from one install to the next. Only this app's
# own binary is stopped. Log: /tmp/moss.log
set -e
cd "$(dirname "$0")/.."
library="${QUIET_MD_HOME:-$(cat dist-preview/library-path 2>/dev/null || printf '%s' "$HOME/Documents/Quiet.md")}"
[ -n "$library" ] || { echo "install.sh: no library" >&2; exit 1; }
folders="$HOME/Library/Application Support/moss/preview-folders.json"
cargo build --release
app="/Applications/Moss.app"
bin="$app/Contents/MacOS/quiet_md"
pkill -f "^$bin" || true
sleep 1
stage=$(mktemp -d)
new="$stage/Moss.app"
mkdir -p "$new/Contents/MacOS" "$new/Contents/Resources"
iconset="$stage/app-icon.iconset"
mkdir -p "$iconset"
for s in 16 32 128 256 512; do
  sips -z $s $s assets/branding/app-icon.png --out "$iconset/icon_${s}x${s}.png" >/dev/null
  sips -z $((s * 2)) $((s * 2)) assets/branding/app-icon.png --out "$iconset/icon_${s}x${s}@2x.png" >/dev/null
done
cp assets/branding/mossy-16/mossy-16.png "$iconset/icon_16x16.png"
iconutil -c icns "$iconset" -o "$new/Contents/Resources/app-icon.icns"
cp assets/branding/app-icon.png "$new/Contents/Resources/app-icon.png"
cp LICENSE THIRD_PARTY.md "$new/Contents/Resources/"
cp target/release/quiet_md "$new/Contents/MacOS/quiet_md.bin"
printf '#!/bin/zsh\nexport QUIET_MD_HOME=%q\nexport QUIET_MD_FOLDERS=%q\nexec "${0:A:h}/quiet_md.bin" "$@"\n' "$library" "$folders" > "$new/Contents/MacOS/quiet_md"
chmod +x "$new/Contents/MacOS/quiet_md"
cat > "$new/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Moss</string>
  <key>CFBundleDisplayName</key><string>Moss</string>
  <key>CFBundleIdentifier</key><string>local.moss.app</string>
  <key>CFBundleExecutable</key><string>quiet_md</string>
  <key>CFBundleIconFile</key><string>app-icon.icns</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$(sed -n 's/^version = "\(.*\)"/\1/p' Cargo.toml | head -1)</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>NSDocumentsFolderUsageDescription</key><string>Moss keeps your notes in a folder in Documents.</string>
  <key>NSCalendarsFullAccessUsageDescription</key><string>Moss shows your Google and iCloud events in your schedule, and saves your changes back to them.</string>
  <key>NSCalendarsUsageDescription</key><string>Moss shows your Google and iCloud events in your schedule, and saves your changes back to them.</string>
  <key>CFBundleDocumentTypes</key><array><dict>
    <key>CFBundleTypeName</key><string>Markdown</string>
    <key>CFBundleTypeRole</key><string>Editor</string>
    <key>LSHandlerRank</key><string>Alternate</string>
    <key>LSItemContentTypes</key><array><string>net.daringfireball.markdown</string></array>
    <key>CFBundleTypeExtensions</key><array><string>md</string><string>markdown</string><string>mdown</string></array>
  </dict></array>
</dict></plist>
PLIST
codesign --force --sign - -r='designated => identifier "local.moss.app"' "$new" >/dev/null 2>&1 || true
rm -rf "$app"
ditto "$new" "$app"
rm -rf "$stage"
touch "$app"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$app" 2>/dev/null || true
# Opened through Launch Services, as itself: macOS asks for calendar access on its behalf.
: > /tmp/moss.log
open -n --stdout /tmp/moss.log --stderr /tmp/moss.log "$app"
sleep 2; pgrep -fl "^$bin" >/dev/null && echo "install.sh: Moss is installed in /Applications and running ($library)"
