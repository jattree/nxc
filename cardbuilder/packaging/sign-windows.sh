#!/usr/bin/env bash
# Signs NXC Card Builder for Windows with the code signing certificate on the USB token, as OverSpec's
# release/sign-windows.sh does (this is that script, with the card builder's name and web address in the signature).
#   cardbuilder/packaging/sign-windows.sh OUTDIR "NXC Card Builder.exe"
# The file is signed, timestamped and verified, then put in OUTDIR under its own name. Nothing is overwritten, and
# nothing is put there unless it verified.
# Nobody is asked anything. osslsigncode reads the token's PIN itself, from the file its owner made once for OverSpec
# and only its owner can read: $OVERSPEC_CODESIGN_PIN, or ~/.config/overspec-release/codesign-pin. The PIN is never on
# a command line, in the environment or in what this prints. A wrong PIN costs one of the token's few tries, so the
# first file that fails stops the run.
# Needs osslsigncode, OpenSC, libp11 (its engine, or its provider since OpenSSL 4, which has no engines), and the smart card
# service (systemctl start pcscd.socket).
set -euo pipefail
umask 077
module=/usr/lib/opensc-pkcs11.so
engine=/usr/lib/engines-3/pkcs11.so provider=/usr/lib/ossl-modules/pkcs11prov.so
label='Artella Software Inc'
token='pkcs11:token=Artella%20Software%20Inc;id=%00%01'
publisher='YELLOWBRICK LEARNING'
stamp=http://timestamp.sectigo.com
certificates=http://crt.sectigo.com
root_sha256='7E:76:26:0A:E6:9A:55:D3:F0:60:B0:FD:18:B2:A8:C0:14:43:C8:7B:60:79:10:30:C9:FA:0B:05:85:10:1A:38'
pin=${OVERSPEC_CODESIGN_PIN:-$HOME/.config/overspec-release/codesign-pin}
fail() { echo "sign-windows: $*" >&2; exit 1; }
shown() { sed 's/^/  /' "$1" >&2; }

[[ $# -ge 2 ]] || { echo "usage: cardbuilder/packaging/sign-windows.sh OUTDIR FILE.exe..." >&2; exit 2; }
out=$1; shift
declare -A named=()
for file in "$@"; do
  name=$(basename -- "$file")
  [[ -f $file ]] || fail "no such file: $file"
  [[ -z ${named[$name]:-} ]] || fail "two files are named $name"
  named[$name]=1
  [[ ! -e $out/$name && ! -L $out/$name ]] || fail "already there: $out/$name"
done
[[ -s $pin ]] || fail "the token's PIN file is not there: $pin (its owner makes it, once)"
[[ $(stat -c %a -- "$pin") == [46]00 ]] || fail "the PIN file must be its owner's alone: chmod 600 $pin"
slots=$(pkcs11-tool --module "$module" --list-slots 2> /dev/null) || fail "the smart card service does not answer: systemctl start pcscd.socket"
grep -Eq "token label[[:space:]]*: ${label}[[:space:]]*\$" <<< "$slots" || fail "the code signing token is not plugged in"
if [[ -e $engine ]] && osslsigncode sign --help 2>&1 | grep -q -e '^-engine '; then via=(-engine "$engine" -login)
elif [[ -e $provider ]]; then via=(-provider "$provider")   # it logs in to the token when the key is asked for
else fail "libp11 is not installed: neither $engine nor $provider is there"
fi
tries=$(pkcs15-tool --list-pins 2> /dev/null | awk '!n && /Tries left/ {n = $NF} END {print n}') || tries=
[[ -z $tries || $tries -ge 3 ]] || fail "the token's PIN has $tries tries left: not signing"

mkdir -p -- "$out"
work=$(mktemp -d -- "$out/.signing.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT

# Sectigo's issuing certificate goes into each signature; its root, known by its fingerprint, is what a signature
# is checked against (this PC's own list of roots does not have it).
curl -fsS --max-time 60 "$certificates/SectigoPublicCodeSigningCAR36.crt" -o "$work/issuer.der"
openssl x509 -inform DER -in "$work/issuer.der" -out "$work/issuer.pem"
curl -fsS --max-time 60 "$certificates/SectigoPublicCodeSigningRootR46.p7c" -o "$work/root.p7c"
openssl pkcs7 -inform DER -in "$work/root.p7c" -print_certs | openssl x509 -out "$work/root.pem"
found=$(openssl x509 -in "$work/root.pem" -noout -fingerprint -sha256)
[[ ${found#*=} == "$root_sha256" ]] || fail "Sectigo's root certificate is not the one expected"
openssl verify -CAfile "$work/root.pem" "$work/issuer.pem" > /dev/null || fail "Sectigo's issuing certificate does not chain to its root"

for file in "$@"; do
  name=$(basename -- "$file")
  osslsigncode sign "${via[@]}" -pkcs11module "$module" \
    -pkcs11cert "$token;type=cert" -key "$token;type=private" -readpass "$pin" \
    -ac "$work/issuer.pem" -h sha256 -n "NXC Card Builder" -i "https://github.com/jattree/nxc" -ts "$stamp" \
    -in "$file" -out "$work/$name" > "$work/sign.log" 2>&1 || { shown "$work/sign.log"; fail "$name was not signed: stopped there"; }
done
for file in "$@"; do
  name=$(basename -- "$file")
  osslsigncode verify -CAfile "$work/root.pem" -TSA-CAfile /etc/ssl/certs/ca-certificates.crt \
    -in "$work/$name" > "$work/verify.log" 2>&1 || { shown "$work/verify.log"; fail "$name's signature does not verify"; }
  grep -q 'Signature verification: ok' "$work/verify.log" || { shown "$work/verify.log"; fail "$name's signature does not verify"; }
  grep -q "$publisher" "$work/verify.log" || fail "$name is not signed by $publisher"
done
for file in "$@"; do
  name=$(basename -- "$file")
  chmod 755 "$work/$name"
  ln -- "$work/$name" "$out/$name"
  echo "signed and verified: $out/$name"
done
