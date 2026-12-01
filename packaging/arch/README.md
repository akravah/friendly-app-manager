# Arch package

`PKGBUILD` builds the package from the tagged release on GitHub.

Build and install it yourself:

```sh
mkdir fam && cd fam
curl -LO https://raw.githubusercontent.com/akravah/friendly-app-manager/main/packaging/arch/PKGBUILD
makepkg -si
```

## For the maintainer: uploading to the AUR

The checksum in `PKGBUILD` is `SKIP` so the file in this repository always builds. The AUR wants a real one:

```sh
updpkgsums                       # fills in sha256sums from the release tarball
makepkg --printsrcinfo > .SRCINFO
```

Then push `PKGBUILD` and `.SRCINFO` to `ssh://aur@aur.archlinux.org/friendly-app-manager.git` (an AUR account with an SSH key is needed).
For a new version: raise `pkgver`, reset `pkgrel=1`, run the two commands again.
