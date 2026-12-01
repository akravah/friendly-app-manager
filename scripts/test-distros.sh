#!/bin/sh
# Runs Friendly App Manager against real Fedora, Arch and openSUSE systems in Docker:
# scan, list, preview an uninstall as a normal user, then really uninstall a small package as root
# and check it is gone. Needs Docker. Nothing on your own system is touched.
#
#   scripts/test-distros.sh                 # all three
#   scripts/test-distros.sh fedora arch     # only some
#
# If Docker Hub is blocked for you, point the images somewhere else:
#   FAM_FEDORA_IMAGE=quay.io/fedora/fedora:latest scripts/test-distros.sh fedora
set -eu

here=$(cd "$(dirname "$0")/.." && pwd)
FEDORA=${FAM_FEDORA_IMAGE:-fedora:latest}
ARCH=${FAM_ARCH_IMAGE:-archlinux:latest}
SUSE=${FAM_SUSE_IMAGE:-opensuse/tumbleweed:latest}
failed=0

check() {  # name image setup-command package-query
    name=$1 image=$2 setup=$3 query=$4
    echo "=== $name ($image)"
    id=$(docker run -d -v "$here":/src:ro "$image" sleep infinity)
    trap 'docker rm -f "$id" >/dev/null 2>&1' EXIT
    if ! docker exec "$id" sh -c "$setup" >/tmp/fam-setup.log 2>&1; then
        echo "  setup failed:"; tail -5 /tmp/fam-setup.log; failed=1; docker rm -f "$id" >/dev/null; return
    fi
    docker exec "$id" sh -c 'id tester >/dev/null 2>&1 || useradd -m tester'
    run='export PYTHONPATH=/src/src XDG_CACHE_HOME=/tmp/fam PYTHONDONTWRITEBYTECODE=1; cd /tmp'
    # as a normal user: scan, find the app, preview the uninstall
    if docker exec -u tester "$id" sh -c "$run; HOME=/home/tester python3 -m friendly_app_manager scan >/dev/null &&
        HOME=/home/tester python3 -m friendly_app_manager list --tab apps | grep -qi htop &&
        HOME=/home/tester python3 -m friendly_app_manager uninstall htop --dry-run | grep -q 'will be uninstalled'"; then
        echo "  ok: scan, list, preview as a normal user"
    else
        echo "  FAILED: scan/list/preview"; failed=1
    fi
    # the system must refuse to touch its own base
    if docker exec -u tester "$id" sh -c "$run; HOME=/home/tester python3 -m friendly_app_manager uninstall bash --dry-run 2>&1 | grep -q 'base system'"; then
        echo "  ok: the base system is locked"
    else
        echo "  FAILED: bash was not locked"; failed=1
    fi
    # as root (so no password prompt): really remove it
    if docker exec "$id" sh -c "$run; HOME=/root python3 -m friendly_app_manager scan >/dev/null &&
        HOME=/root python3 -m friendly_app_manager uninstall htop --yes >/dev/null && ! $query htop >/dev/null 2>&1"; then
        echo "  ok: real uninstall"
    else
        echo "  FAILED: real uninstall"; failed=1
    fi
    docker rm -f "$id" >/dev/null; trap - EXIT
}

sel=${*:-fedora arch suse}
for d in $sel; do
    case $d in
        fedora) check fedora "$FEDORA" "dnf install -y -q htop python3 util-linux" "rpm -q" ;;
        arch)   check arch "$ARCH" "pacman -Sy --noconfirm --needed htop python shadow" "pacman -Q" ;;
        suse)   check opensuse "$SUSE" "zypper --non-interactive -q install htop python3 shadow" "rpm -q" ;;
        *) echo "unknown: $d (use fedora, arch or suse)"; failed=1 ;;
    esac
done
[ "$failed" -eq 0 ] && echo "All good." || { echo "Something failed."; exit 1; }
