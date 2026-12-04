#!/usr/bin/env bash
# Builds "NXC Card Builder.app" on the Mac mini, one app for Apple silicon and Intel, signs it with the Developer ID
# (hardened runtime, secure timestamp), notarises and staples it, checks Gatekeeper accepts it, and zips it for the
# release. Signed and notarised as OverSpec's Mac packages are (~/bin/overspec-release-mac.sh on the Mac mini): the
# same identity and the same notarytool keychain profile.
#   cardbuilder/packaging/build-mac.sh VERSION [--identity NAME] [--profile NAME] [--no-notarise]
# Run from a checkout of jattree/nxc (the build reads firmware/launcher_art.asm), on the Mac with its screen
# unlocked: notarytool cannot find the profile otherwise, and unlocking is Jon's. Never pass the App Store Connect key
# file to notarytool instead.
# Out: cardbuilder/target/mac/VERSION/NXC-Card-Builder-mac-VERSION.zip. A version already built is refused, never replaced.
set -euo pipefail
usage() { echo "usage: cardbuilder/packaging/build-mac.sh VERSION [--identity NAME] [--profile NAME] [--no-notarise]" >&2; exit 2; }
[[ $# -ge 1 && $1 != -* ]] || usage
version=$1; shift
identity="Developer ID Application: Hulofuse llc (LGEA525PX7)"
profile=overspec-notary
notarise=1
while [[ $# -gt 0 ]]; do
  case $1 in
    --identity) identity=${2:?}; shift 2 ;;
    --profile) profile=${2:?}; shift 2 ;;
    --no-notarise) notarise=; shift ;;
    *) usage ;;
  esac
done
die() { echo "build-mac: $*" >&2; exit 1; }
cd "$(dirname "$0")/.."
[[ $version =~ ^[0-9A-Za-z.+-]+$ ]] || die "not a version: $version"
[[ ! -e target/mac/$version ]] || die "already built: target/mac/$version (move it away first)"
bundle_id=com.fogjaw.nxc-cardbuilder
out=target/mac/$version
app="$out/NXC Card Builder.app"
exe="$app/Contents/MacOS/nxc-cardbuilder"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

# Preflight, before the build: the identity, the notary profile, and a test signature (a locked keychain shows here)
security find-identity -v -p codesigning | grep -qF "\"$identity\"" || die "signing identity not found: $identity"
if [[ -n $notarise ]]; then
  xcrun notarytool history --keychain-profile "$profile" < /dev/null > /dev/null \
    || die "notary profile $profile not usable: is the Mac's screen unlocked?"
fi
printf 'test' > "$work/signtest"
codesign --force --options runtime --timestamp --sign "$identity" "$work/signtest" < /dev/null \
  || die "test signing failed; if the keychain is locked, unlock it and run again"

rustup target add aarch64-apple-darwin x86_64-apple-darwin > /dev/null
cargo test --release
cargo build --release --target aarch64-apple-darwin
cargo build --release --target x86_64-apple-darwin

mkdir -p -- "$app/Contents/MacOS"
lipo -create -output "$exe" \
  target/aarch64-apple-darwin/release/nxc-cardbuilder target/x86_64-apple-darwin/release/nxc-cardbuilder
[[ $(lipo -archs "$exe") == *arm64* && $(lipo -archs "$exe") == *x86_64* ]] || die "the app is not for both kinds of Mac"
sed -e "s/@VERSION@/$version/g" -e "s/@BUNDLE_ID@/$bundle_id/g" packaging/Info.plist > "$app/Contents/Info.plist"

codesign --force --options runtime --timestamp --sign "$identity" "$app" < /dev/null
codesign --verify --deep --strict --verbose=2 "$app"
d=$(codesign -dvv "$app" 2>&1)
[[ $d == *"Authority=$identity"* && $d == *"(runtime)"* && $d == *"Timestamp="* ]] || die "bad signature: $d"

if [[ -n $notarise ]]; then
  ditto -c -k --keepParent "$app" "$work/notarise.zip"
  rc=0
  res=$(xcrun notarytool submit "$work/notarise.zip" --keychain-profile "$profile" --wait < /dev/null 2>&1) || rc=$?
  echo "$res"
  id=$(sed -n 's/^ *id: *//p' <<< "$res" | head -1)
  if [[ $rc -ne 0 || $res != *"status: Accepted"* ]]; then
    [[ -n $id ]] && xcrun notarytool log "$id" --keychain-profile "$profile" < /dev/null || true
    die "notarisation was not accepted"
  fi
  xcrun stapler staple "$app"
  xcrun stapler validate "$app"
  verdict=$(spctl --assess --type execute --verbose=2 "$app" 2>&1) || die "Gatekeeper rejects it: $verdict"
  [[ $verdict == *"Notarized Developer ID"* ]] || die "not accepted as notarised: $verdict"
  echo "$verdict"
fi

ditto -c -k --keepParent "$app" "$out/NXC-Card-Builder-mac-$version.zip"
shasum -a 256 "$out/NXC-Card-Builder-mac-$version.zip"
