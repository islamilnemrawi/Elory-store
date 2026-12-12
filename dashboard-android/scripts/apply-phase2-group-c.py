from pathlib import Path
import json
import os

ROOT = Path(os.environ["PROJECT_DIR"]).resolve()

def edit(relative, transform, label):
    path = ROOT / relative
    if not path.is_file():
        raise SystemExit(f"Missing source for {label}: {relative}")
    source = path.read_text(encoding="utf-8")
    updated = transform(source)
    if updated != source:
        path.write_text(updated, encoding="utf-8")
    return updated

# D1: stay on Apache POI 5.x / Java 11 and move to the reviewed patched dependency line.
def upgrade_poi(source):
    old, new = 'poi = "5.2.5"', 'poi = "5.5.1"'
    if new in source:
        return source
    if source.count(old) != 1:
        raise SystemExit("D1 POI version anchor missing or duplicated")
    return source.replace(old, new, 1)
edit("gradle/libs.versions.toml", upgrade_poi, "D1 Apache POI dependency")

# C2: remove only the reviewed no-op npm build alias; never replace an unknown script.
def remove_fake_build(source):
    try:
        data = json.loads(source)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"C2 package.json is invalid JSON: {exc}")
    scripts = data.get("scripts", {})
    if "build" not in scripts:
        return source
    expected = r'node -e "console.log(\"Elory Dashboard validated\")"'
    if scripts.get("build") != expected:
        raise SystemExit("C2 build script differs from the reviewed no-op; refusing to replace an unknown command")
    del scripts["build"]
    if not scripts:
        data.pop("scripts", None)
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"
edit("package.json", remove_fake_build, "C2 misleading npm command")

# C3: document the authenticated Cloudflare R2 Media Worker path used by the build pipeline.
def correct_storage_docs(source):
    old = "Images uploaded from the product editor are compressed to WebP and uploaded to the existing Supabase Storage product bucket; the returned public URL is saved with the product."
    new = "Images uploaded from the product editor are compressed to WebP and uploaded to Cloudflare R2 through the authenticated Elory Media Worker; the returned public URL is saved with the product. Supabase stores the product metadata and image URL, not the image binary."
    if new in source:
        return source
    if source.count(old) != 1:
        raise SystemExit("C3 image-storage documentation anchor missing or duplicated")
    return source.replace(old, new, 1)
edit("README.md", correct_storage_docs, "C3 R2 storage documentation")

print("PASS: Phase 2 group C source transformations applied (D1, C2, C3).")
