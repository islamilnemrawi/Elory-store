#!/usr/bin/env python3
"""Apply the narrowly scoped AndroidX Fragment dependency required by Activity Result APIs."""
from pathlib import Path
import os

root = Path(os.environ["PROJECT_DIR"])
catalog = root / "gradle/libs.versions.toml"
app_gradle = root / "app/build.gradle.kts"

catalog_text = catalog.read_text(encoding="utf-8")
app_text = app_gradle.read_text(encoding="utf-8")

version_marker = 'fragment = "1.9.1"'
if version_marker not in catalog_text:
    anchor = 'activityCompose = "1.10.1"'
    if catalog_text.count(anchor) != 1:
        raise SystemExit("Expected exactly one activityCompose version anchor; refusing ambiguous edit.")
    catalog_text = catalog_text.replace(anchor, anchor + "\\n" + version_marker, 1)

library_marker = 'androidx-fragment = { group = "androidx.fragment", name = "fragment", version.ref = "fragment" }'
if library_marker not in catalog_text:
    anchor = 'androidx-activity-compose = { group = "androidx.activity", name = "activity-compose", version.ref = "activityCompose" }'
    if catalog_text.count(anchor) != 1:
        raise SystemExit("Expected exactly one activity-compose catalog entry; refusing ambiguous edit.")
    catalog_text = catalog_text.replace(anchor, anchor + "\\n" + library_marker, 1)

dependency_marker = '  implementation(libs.androidx.fragment)'
if dependency_marker not in app_text:
    anchor = '  implementation(libs.androidx.activity.compose)'
    if app_text.count(anchor) != 1:
        raise SystemExit("Expected exactly one activity-compose dependency; refusing ambiguous edit.")
    app_text = app_text.replace(anchor, anchor + "\\n" + dependency_marker, 1)

catalog.write_text(catalog_text, encoding="utf-8")
app_gradle.write_text(app_text, encoding="utf-8")

if catalog_text.count(version_marker) != 1 or catalog_text.count(library_marker) != 1:
    raise SystemExit("Fragment version-catalog verification failed.")
if app_text.count(dependency_marker) != 1:
    raise SystemExit("Fragment app dependency verification failed.")
print("PASS: AndroidX Fragment 1.9.1 is explicitly resolved for Activity Result API compatibility.")
