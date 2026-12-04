#!/usr/bin/env bash
# Builds the Linux release of NXC Card Builder on Ubuntu 22.04 in Docker, so that it starts on any Linux with glibc
# 2.35 or newer (a build on a rolling distribution needs that distribution's glibc). The app loads its display
# libraries (X11 or Wayland) when it starts, so it carries none. Built from the commit, not the working tree.
#   cardbuilder/packaging/build-linux.sh VERSION [COMMIT]
# Out: cardbuilder/target/linux/VERSION/NXC-Card-Builder-linux-VERSION.tar.gz. A version already built is refused.
# Needs Docker and a network connection (rustup and the crates are fetched in the container).
set -euo pipefail
usage() { echo "usage: cardbuilder/packaging/build-linux.sh VERSION [COMMIT]" >&2; exit 2; }
[[ $# -ge 1 && $# -le 2 && $1 != -* ]] || usage
version=$1
commit=${2:-HEAD}
die() { echo "build-linux: $*" >&2; exit 1; }
cd "$(dirname "$0")/.."
[[ $version =~ ^[0-9A-Za-z.+-]+$ ]] || die "not a version: $version"
[[ ! -e target/linux/$version ]] || die "already built: target/linux/$version (move it away first)"
toolchain=$(rustc --version | awk '{print $2}')
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
git -C .. archive --format=tar -o "$work/source.tar" "$commit" cardbuilder firmware/launcher_art.asm
cat > "$work/build.sh" <<'INSIDE'
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends build-essential ca-certificates curl > /dev/null
curl -sSf https://sh.rustup.rs | sh -s -- -y -q --profile minimal --default-toolchain "$TOOLCHAIN" > /dev/null
. "$HOME/.cargo/env"
mkdir /src && tar -C /src -xf /work/source.tar && cd /src/cardbuilder
cargo build --release --locked -q
install -m 755 target/release/nxc-cardbuilder /work/nxc-cardbuilder
INSIDE
docker run --rm -e TOOLCHAIN="$toolchain" -v "$work:/work" ubuntu:22.04 bash /work/build.sh
# nothing newer than Ubuntu 22.04's glibc, and no library beyond the C library's own
newest=$(objdump -T "$work/nxc-cardbuilder" | grep -o 'GLIBC_[0-9.]*' | sort -uV | tail -1)
[[ $(printf '%s\n' "$newest" GLIBC_2.35 | sort -V | tail -1) == GLIBC_2.35 ]] || die "needs $newest"
extra=$(objdump -p "$work/nxc-cardbuilder" | awk '/NEEDED/ {print $2}' \
  | grep -vE '^(libc|libm|libgcc_s|libdl|libpthread|librt|ld-linux-x86-64)\.so' || true)
[[ -z $extra ]] || die "links libraries it should load itself: $extra"
out=target/linux/$version
mkdir -p "$out/NXC Card Builder"
install -m 755 "$work/nxc-cardbuilder" "$out/NXC Card Builder/nxc-cardbuilder"
tar -C "$out" --owner=0 --group=0 -czf "$out/NXC-Card-Builder-linux-$version.tar.gz" "NXC Card Builder"
rm -rf -- "$out/NXC Card Builder"
echo "built from $(git -C .. rev-parse --short "$commit"), newest glibc symbol $newest"
sha256sum "$out/NXC-Card-Builder-linux-$version.tar.gz"
