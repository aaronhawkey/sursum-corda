# Building and testing

Formats are in [SPEC.md](SPEC.md). The built texts are not in git; they are in the releases.

## A new year, or a new release

Needs perl with CGI.pm (`libcgi-pm-perl`), python3 with Pillow, and for the chant gregorio and lualatex (packages: top of `builder/build_chant.py`).

    git clone https://github.com/DivinumOfficium/divinum-officium ~/divinum-officium
    git clone https://github.com/bbloomf/jgabc ~/jgabc
    F=2028-01-01; T=2028-12-31
    python3 builder/build_mass.py  --from $F --to $T --out out --do ~/divinum-officium
    python3 builder/build_hours.py --from $F --to $T --out out/missal --do ~/divinum-officium
    python3 builder/build_prayers.py
    python3 builder/build_chant.py --out out --from $F --to $T
    python3 tools/make_release.py            # writes dist/

Start from an empty `out/` and begin the range in December, so that people who update early keep the rest of the year.
The first release was built from Divinum Officium commit 12e1f4aa. Building again picks up the corrections made there since.

Raise the version in `_meta.lua` and in `missalget.lua` when the app itself changes. Then publish a release holding every file of `dist/`.
The app reads `manifest.json` of the **latest** release, so each release must hold all the files.

## Tests

    export KOREADER=~/koreader/lib/koreader       # KOReader for Linux, unpacked; also needs Xvfb, xdotool, ImageMagick
    tests/plugin/run_unit.sh                      # logic, and the checks on downloads
    tests/plugin/smoke.sh                         # the screens, in a real KOReader with made-up texts
    tests/plugin/download.sh dist                 # first start, broken connections, damaged files
    python3 tests/newmass/test_newmass.py         # new Mass readings, with invented pages
    python3 tests/test_mass.py                    # built texts against Divinum Officium; also test_hours, test_prayers, test_chant

`tools/shot.sh OUT.png FILE.epub [PAGE_TURNS]` shows how KOReader draws a page.

## The new Mass readings

They are under copyright. Never put them in this repository, its tests, its releases or on a server. `newmass.lua` fetches each user's own copy from the bishops' site, says it is KOReader, keeps the copyright notice, and stops when the site refuses.
