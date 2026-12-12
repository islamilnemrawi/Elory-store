from pathlib import Path
import os

root = Path(os.environ["PROJECT_DIR"]).resolve()
path = root / "app/src/main/java/com/pinky/dashboard/ui/PinkyViewModel.kt"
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

coupon_old = """                val response = SupabaseClient.service.getCoupons()
if (!response.isSuccessful) errors.add("الكوبونات: HTTP ${response.code()}")
                                if (response.isSuccessful) {"""
coupon_new = """                val response = SupabaseClient.service.getCoupons()
                if (!response.isSuccessful) errors.add("الكوبونات: HTTP ${response.code()}")
                if (response.isSuccessful) {"""
if coupon_new not in method:
    if method.count(coupon_old) != 1:
        raise SystemExit("Coupon response indentation anchor missing or duplicated")
    method = method.replace(coupon_old, coupon_new, 1)

staff_old = """                val response = SupabaseClient.service.getStaffProfiles()
if (!response.isSuccessful) errors.add("الموظفون: HTTP ${response.code()}")
                                if (response.isSuccessful) {"""
staff_new = """                val response = SupabaseClient.service.getStaffProfiles()
                if (!response.isSuccessful) errors.add("الموظفون: HTTP ${response.code()}")
                if (response.isSuccessful) {"""
if staff_new not in method:
    if method.count(staff_old) != 1:
        raise SystemExit("Staff response indentation anchor missing or duplicated")
    method = method.replace(staff_old, staff_new, 1)

updated = source[:start] + method + source[end:]
if updated != source:
    path.write_text(updated, encoding="utf-8")

for marker in (
    "        // Register the real Firebase token only after the staff session is ready.",
    "EloryPushTokenRegistrar.registerCurrentToken(appContext)",
    '                if (!response.isSuccessful) errors.add("الكوبونات: HTTP ${response.code()}")',
    '                if (!response.isSuccessful) errors.add("الموظفون: HTTP ${response.code()}")',
):
    if marker not in updated:
        raise SystemExit("Phase 2 lint repair verification failed: " + marker)
if updated.count("if (response.isSuccessful) {") < 2:
    raise SystemExit("Phase 2 lint repair verification failed: expected coupon/staff branches")
print("PASS: targeted syncRemainingSupabaseData indentation repair applied; existing Firebase and sync logic preserved.")
