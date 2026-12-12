#!/usr/bin/env bash
set -euo pipefail
qa_home="$(mktemp -d)"
trap 'rm -rf "$qa_home"' EXIT
mkdir "$qa_home/client-fixture"
export HOME="$qa_home" USERPROFILE="$qa_home" SHELL=/bin/bash
for pass in 1 2; do
  export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# MagnetAPI verified wizard prerequisites
set -eu
umask 077
if [ "$(uname -s)" = Linux ] && { ! command -v curl >/dev/null 2>&1 || { ! command -v sha256sum >/dev/null 2>&1 && ! command -v shasum >/dev/null 2>&1; } || { [ ! -s /etc/ssl/certs/ca-certificates.crt ] && [ ! -s /etc/pki/tls/certs/ca-bundle.crt ] && [ ! -s /etc/ssl/cert.pem ]; }; }; then
  mw_pkg_admin() {
    if [ "$(id -u)" = 0 ]; then "$@"
    elif command -v sudo >/dev/null 2>&1; then sudo -- "$@"
    elif command -v doas >/dev/null 2>&1; then doas "$@"
    else printf '%s\n' 'The system needs administrator approval to install download tools.' >&2; return 1; fi
  }
  if command -v apt-get >/dev/null 2>&1; then mw_pkg_admin apt-get update && mw_pkg_admin apt-get install -y --no-install-recommends ca-certificates curl coreutils
  elif command -v dnf >/dev/null 2>&1; then mw_pkg_admin dnf -y install ca-certificates curl coreutils
  elif command -v yum >/dev/null 2>&1; then mw_pkg_admin yum -y install ca-certificates curl coreutils
  elif command -v apk >/dev/null 2>&1; then mw_pkg_admin apk add ca-certificates curl coreutils
  elif command -v pacman >/dev/null 2>&1; then mw_pkg_admin pacman -S --needed --noconfirm ca-certificates curl coreutils
  elif command -v zypper >/dev/null 2>&1; then mw_pkg_admin zypper --non-interactive install ca-certificates curl coreutils
  else printf '%s\n' 'No supported package manager was found for this Linux distribution.' >&2; exit 1; fi
fi
mw_boot="$(mktemp -d)"; trap 'rm -rf -- "$mw_boot"' EXIT
curl --fail --show-error --silent --location --proto '=https' --proto-redir '=https' --retry 2 --max-time 90 'https://codexapi.pro/downloads/magnetapi-wizard-tools-c8dd2a99fc361e.sh' -o "$mw_boot/dependencies.sh"
if command -v sha256sum >/dev/null 2>&1; then mw_sum="$(sha256sum "$mw_boot/dependencies.sh")"; else mw_sum="$(shasum -a 256 "$mw_boot/dependencies.sh")"; fi
[ "${mw_sum%% *}" = 'c8dd2a99fc361e1bd28ce7150f08b8922673f9a0bd232e97902e73d7d5f6fdbe' ] || { printf '%s\n' 'Wizard dependency download failed verification.' >&2; exit 1; }
. "$mw_boot/dependencies.sh" 'codexclaude' 'macos'
rm -rf -- "$mw_boot"; trap - EXIT

  [ "$(node --version)" = v24.24.0 ]
  mkdir -p "$qa_home/client-fixture"
  printf '%s\n' '{"name":"magnet-wizard-probe","version":"1.0.0","bin":{"wizard-probe":"probe.js"}}' > "$qa_home/client-fixture/package.json"
  printf '%s\n' '#!/usr/bin/env node' 'console.log(process.arch)' > "$qa_home/client-fixture/probe.js"
  npm install -g "$qa_home/client-fixture" --install-links --no-fund --no-audit
  actual="$(/bin/bash --noprofile --norc -c 'PATH=/usr/bin:/bin; . "$HOME/.profile"; wizard-probe')"
  case "$(uname -m):$actual" in arm64:arm64|x86_64:x64) ;; *) echo "Wrong fresh-shell architecture $actual"; exit 1;; esac
  printf 'Wizard macOS %s pass %s succeeded.\n' "$actual" "$pass"
done
