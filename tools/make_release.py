#!/usr/bin/env python3
"""Make the files of a release from a built missal folder.

    python3 tools/make_release.py --data out/missal --out dist

Writes: manifest.json and three packs (what the app downloads), sursumcorda.koplugin.zip (the app alone),
missal-full.zip (the app and all texts, for installing by USB). Same input, same bytes.
"""
import argparse, hashlib, json, os, re, sys, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = ROOT + "/plugin/sursumcorda.koplugin"
PAGE = "https://github.com/aaronhawkey/sursumcorda.koplugin/releases/latest"
PACKS = [("prayers", "Prayers and devotionals", ("prayers", "devotionals", "licences"), ("prayers", "devotionals")),
         ("calendar", "Latin Mass and Hours", ("mass", "hours"), ("mass", "hours")),
         ("chant", "Chant", ("chant",), ("chant",))]
NAME = re.compile(r"^(mass|hours|prayers|devotionals|chant|index|licences)/[\w./-]+\.(epub|png|json|txt)$", re.A)

def files_under(base, top):
    return sorted(os.path.relpath(os.path.join(d, f), base).replace(os.sep, "/") for d, _, fs in os.walk(f"{base}/{top}") for f in fs)

def write_zip(path, items):
    """items: (name in the zip, file). EPUB and PNG are compressed already."""
    with zipfile.ZipFile(path, "w") as z:
        for name, src in items:
            zi = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)); zi.external_attr = 0o644 << 16
            zi.compress_type = zipfile.ZIP_STORED if name.endswith((".png", ".epub")) else zipfile.ZIP_DEFLATED
            z.writestr(zi, open(src, "rb").read())

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=ROOT + "/out/missal"); ap.add_argument("--out", default=ROOT + "/dist")
    o = ap.parse_args()
    version = re.search(r'version = "([\d.]+)"', open(PLUGIN + "/_meta.lua").read())[1]
    if f'VERSION = "{version}"' not in open(PLUGIN + "/missalget.lua").read(): sys.exit("_meta.lua and missalget.lua give different versions")
    index = {n: json.load(open(f"{o.data}/index/{n}.json")) for n in ("mass", "hours", "prayers", "devotionals", "chant")}
    days = sorted(index["mass"]["days"])
    if sorted(index["hours"]["days"]) != days: sys.exit("Mass and Hours do not cover the same days")
    if not set(days) <= set(index["chant"]["days"]): sys.exit("The chant index does not cover all days: run build_chant.py")
    os.makedirs(o.out, exist_ok=True)
    manifest = {"schema": 1, "app": version, "page": PAGE, "from": days[0], "to": days[-1], "packs": []}
    full, seen = [], set()
    for pid, label, tops, indexes in PACKS:
        items = [(n, f"{ROOT if top == 'licences' else o.data}/{n}") for top in tops for n in files_under(ROOT if top == "licences" else o.data, top)]
        items += [(f"index/{i}.json", f"{o.data}/index/{i}.json") for i in indexes]      # last, see missalget.lua
        bad = [n for n, _ in items if not NAME.match(n) or ".." in n or len(n) > 200]
        if bad: sys.exit(f"unexpected files in the data folder: {bad[:5]}")
        path = f"{o.out}/missal-{pid}.zip"
        write_zip(path, items)
        data = open(path, "rb").read()
        manifest["packs"].append({"id": pid, "label": label, "file": os.path.basename(path), "size": len(data), "files": len(items),
                                  "sha256": hashlib.sha256(data).hexdigest()})
        full += items; seen |= {n for n, _ in items}
    # every file that an index names must be in a pack
    named = set(re.findall(r'"((?:mass|hours|prayers|devotionals|chant)/[^"]+\.(?:epub|png))"', json.dumps(index)))
    if named - seen: sys.exit(f"named in an index but not there: {sorted(named - seen)[:5]}")
    json.dump(manifest, open(f"{o.out}/manifest.json", "w"), indent=1)
    packs = f"{o.out}/packs.json"
    json.dump({p["id"]: p["sha256"] for p in manifest["packs"]}, open(packs, "w"))
    app = [(f"sursumcorda.koplugin/{n}", f"{PLUGIN}/{n}") for n in sorted(os.listdir(PLUGIN))] + [("sursumcorda.koplugin/LICENSE", ROOT + "/LICENSE")]
    write_zip(f"{o.out}/sursumcorda.koplugin.zip", app)
    write_zip(f"{o.out}/missal-full.zip", app + [("missal/" + n, s) for n, s in full] + [("missal/packs.json", packs), ("INSTALL.txt", ROOT + "/docs/INSTALL.txt")])
    os.remove(packs)
    print(json.dumps(manifest, indent=1))

if __name__ == "__main__": main()
