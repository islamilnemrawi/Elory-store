from pathlib import Path
import os

root = Path(os.environ["PROJECT_DIR"]).resolve()
relative = "app/src/main/java/com/pinky/dashboard/ui/PinkyViewModel.kt"
path = root / relative
if not path.is_file():
    raise SystemExit("Missing PinkyViewModel.kt for Phase 2 lint repair")

source = path.read_text(encoding="utf-8")
start = source.find("    private suspend fun syncRemainingSupabaseData(): List<String> {")
if start < 0:
    raise SystemExit("Could not locate syncRemainingSupabaseData()")
end = source.find("\n    }", start)
if end < 0:
    raise SystemExit("Could not locate syncRemainingSupabaseData() end")
method = source[start:end]

old_push = """            // Register the real Firebase token only after the staff session is ready.
            // Placeholder tokens are never written to production.
            try {
                when (EloryPushTokenRegistrar.registerCurrentToken(appContext)) {
                    com.pinky.dashboard.core.notification.PushRegistrationResult.REGISTERED,
                    com.pinky.dashboard.core.notification.PushRegistrationResult.ALREADY_REGISTERED ->
                        android.util.Log.i("EloryPush", "Device push registration is ready.")
                    else -> android.util.Log.w("EloryPush", "Push registration awaits Firebase configuration or a valid session.")
                }
            } catch (e: Exception) {
                android.util.Log.w("EloryPush", "Device push registration skipped: " + e.javaClass.simpleName)
            }"""
new_push = """        // Register the real Firebase token only after the staff session is ready.
        // Placeholder tokens are never written to production.
        try {
            when (EloryPushTokenRegistrar.registerCurrentToken(appContext)) {
                com.pinky.dashboard.core.notification.PushRegistrationResult.REGISTERED,
                com.pinky.dashboard.core.notification.PushRegistrationResult.ALREADY_REGISTERED ->
                    android.util.Log.i("EloryPush", "Device push registration is ready.")
                else -> android.util.Log.w("EloryPush", "Push registration awaits Firebase configuration or a valid session.")
            }
        } catch (e: Exception) {
            android.util.Log.w("EloryPush", "Device push registration skipped: " + e.javaClass.simpleName)
        }"""
if new_push not in method:
    if method.count(old_push) != 1:
        raise SystemExit("Expected Firebase registration indentation anchor missing or duplicated")
    method = method.replace(old_push, new_push, 1)

for old, new, label in [
    (
        'if (!response.isSuccessful) errors.add("الكوبونات: HTTP ${response.code()}")',
        '                if (!response.isSuccessful) errors.add("الكوبونات: HTTP ${response.code()}")',
        "coupon HTTP diagnostic"
    ),
    (
        '                                if (response.isSuccessful) {',
        '                if (response.isSuccessful) {',
        "coupon response branch"
    ),
    (
        'if (!response.isSuccessful) errors.add("الموظفون: HTTP ${response.code()}")',
        '                if (!response.isSuccessful) errors.add("الموظفون: HTTP ${response.code()}")',
        "staff HTTP diagnostic"
    ),
    (
        '                                if (response.isSuccessful) {',
        '                if (response.isSuccessful) {',
        "staff response branch"
    ),
]:
    if new in method:
        continue
    if method.count(old) != 1:
        raise SystemExit("Expected " + label + " anchor missing or duplicated")
    method = method.replace(old, new, 1)

updated = source[:start] + method + source[end:]
if updated != source:
    path.write_text(updated, encoding="utf-8")

checks = [
    "        // Register the real Firebase token only after the staff session is ready.",
    '                if (!response.isSuccessful) errors.add("الكوبونات: HTTP ${response.code()}")',
    '                if (!response.isSuccessful) errors.add("الموظفون: HTTP ${response.code()}")',
    "                if (response.isSuccessful) {",
    "EloryPushTokenRegistrar.registerCurrentToken(appContext)",
]
for marker in checks:
    if marker not in updated:
        raise SystemExit("Phase 2 lint repair verification failed: " + marker)
print("PASS: targeted syncRemainingSupabaseData indentation repair applied; Firebase and sync branches preserved.")
