# Oriel

Windows 11 on your Mac.

**[Download Oriel](https://gangdol2012.github.io/oriel-releases/)** · [all versions](https://github.com/gangdol2012/oriel-releases/releases)

## Requirements

- A Mac with Apple silicon (M1 or later)
- macOS 26 or later
- Windows 11 is downloaded from Microsoft during setup; activating it needs your own Windows license

## Install

Open `Oriel-<version>.dmg` and drag Oriel to Applications.

## Files in each release

- `Oriel-<version>.dmg`: the app, signed and notarized by Apple
- `Oriel-<version>-source.tar.gz`: source code of the open-source parts under the GPL, LGPL and similar licenses, as built for that version (QEMU with Oriel's changes, Samba and more; see Help > Open-Source Licenses in Oriel)
- `SHA256SUMS`: checksums of both

## The website

`site/` holds the download page at https://gangdol2012.github.io/oriel-releases/. It is built from this repository's releases by `site/build.py` and rebuilt by itself whenever a release is published, changed or removed, and once a day (`.github/workflows/site.yml`). To rebuild it by hand: `gh workflow run site.yml --repo gangdol2012/oriel-releases --ref main`. To look at it locally: `python3 site/build.py`, then open `_site/index.html`.
