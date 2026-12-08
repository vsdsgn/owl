#!/bin/sh
# OWL local install/update for macOS/Linux from a trusted checkout.
# Never runs remote shell scripts or replaces an unrelated owl binary.
set -eu
start=no
case "${1:-}" in
  '') ;;
  --start) start=yes; shift ;;
  --help|-h)
    printf '%s\n' 'Usage: sh install.sh [--start]' \
      'Installs OWL in a private venv; --start opens the free local-transfer wizard.' \
      'Requires Python 3.11+ with venv/pip. Package dependencies may be downloaded.' \
      'No OWL account, API key or model call is required.'
    exit 0 ;;
  *) printf '%s\n' 'Usage: sh install.sh [--start]' >&2; exit 2 ;;
esac
if [ "$#" -ne 0 ]; then
  printf '%s\n' 'Usage: sh install.sh [--start]' >&2
  exit 2
fi
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
python=${OWL_PYTHON:-python3}
root=${OWL_INSTALL_ROOT:-"$HOME/.local/share/owl"}
bin=${OWL_BIN_DIR:-"$HOME/.local/bin"}
wheel=${OWL_WHEEL:-}
wheelhouse=${OWL_WHEELHOUSE:-}
# A release bundle contains exactly one OWL wheel alongside this installer.
if [ -z "$wheel" ] && [ ! -f "$here/pyproject.toml" ]; then
  for candidate in "$here"/open_work_ledger_bootstrap-*.whl; do
    [ -f "$candidate" ] || continue
    if [ -n "$wheel" ]; then
      printf '%s\n' 'Multiple OWL wheels; set OWL_WHEEL explicitly.' >&2
      exit 2
    fi
    wheel=$candidate
  done
  if [ -z "$wheel" ]; then
    printf '%s\n' 'No local OWL wheel or source checkout found.' >&2
    exit 2
  fi
  if [ -z "$wheelhouse" ]; then
    for dependency in "$here"/wheelhouse/*.whl; do
      [ -f "$dependency" ] || continue
      wheelhouse="$here/wheelhouse"
      break
    done
  fi
fi
if [ -n "$wheelhouse" ] && { [ ! -d "$wheelhouse" ] || [ -L "$wheelhouse" ]; }; then
  printf '%s\n' 'OWL_WHEELHOUSE must be a local directory.' >&2
  exit 2
fi
if [ -n "$wheel" ]; then
  case "$wheel" in *.whl) ;; *) printf '%s\n' 'OWL_WHEEL must be a local wheel.' >&2; exit 2;; esac
  if [ ! -f "$wheel" ] || [ -L "$wheel" ]; then
    printf '%s\n' 'OWL_WHEEL must be an existing regular local file.' >&2
    exit 2
  fi
fi
if ! command -v "$python" >/dev/null 2>&1; then
  printf '%s\n' "Python 3.11+ required. Set OWL_PYTHON to its executable." >&2
  exit 2
fi
if ! "$python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
  printf '%s\n' 'Python 3.11+ required. Set OWL_PYTHON to a supported executable.' >&2
  exit 2
fi
if ! "$python" -c 'import venv, ensurepip' 2>/dev/null; then
  printf '%s\n' 'Python venv/pip support is missing. Install your Python venv package, then retry.' >&2
  exit 2
fi
mkdir -p "$root" "$bin"
chmod 700 "$root"
"$python" -m venv "$root/venv"
package=${wheel:-"$here"}
# Local review builds can share a version; pip --upgrade alone skips them.
if [ -n "$wheel" ]; then set -- --force-reinstall; else set --; fi
if [ -n "$wheelhouse" ]; then
  "$root/venv/bin/python" -m pip install --no-index --find-links "$wheelhouse" --upgrade "$@" "$package[secure]"
else
  "$root/venv/bin/python" -m pip install --upgrade "$@" "$package[secure]"
fi
target="$root/venv/bin/owl"
link="$bin/owl"
if [ -L "$link" ]; then
  existing=$(readlink "$link")
  if [ "$existing" != "$target" ]; then
    printf '%s\n' "Existing owl symlink preserved: $link -> $existing"
    printf '%s\n' "Use this executable: $target"
    if [ "$start" = yes ]; then exec "$target"; fi
    exit 0
  fi
elif [ -e "$link" ]; then
  printf '%s\n' "Existing binary preserved: $link"
  printf '%s\n' "Use this executable: $target"
  if [ "$start" = yes ]; then exec "$target"; fi
  exit 0
else
  ln -s "$target" "$link"
fi
printf '%s\n' "OWL installed/updated at $target"
printf '%s\n' "Run: $link"
printf '%s\n' "If owl is not found, add $bin to PATH."
printf '%s\n' 'Press Enter in OWL for a free transfer; no model or API key is required.'
if [ "$start" = yes ]; then exec "$target"; fi
