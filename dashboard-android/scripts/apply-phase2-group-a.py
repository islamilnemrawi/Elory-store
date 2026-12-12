from pathlib import Path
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

# S2: only explicitly verified fulfillment/payment states can imply a successful online payment.
path = "app/src/main/java/com/pinky/dashboard/data/repository/RepositoriesImpl.kt"
def fix_payment_status(s):
    old = '''                            val unpaid = status in setOf("جاري الدفع", "payment pending", "pending payment")
                            when {
                                failed -> "FAILED"
                                status in setOf("تم التسليم", "delivered") || (online && !unpaid) -> "PAID"
                                else -> "PENDING"
                            }'''
    new = '''                            val confirmed = status in setOf(
                                "طلب جديد", "تم تأكيد الطلب", "قيد التجهيز", "جاري التجهيز",
                                "جاري التحضير", "جاري الشحن", "تم الشحن", "تم التسليم",
                                "new", "preparing", "shipped", "delivered"
                            )
                            when {
                                failed -> "FAILED"
                                status in setOf("تم التسليم", "delivered") -> "PAID"
                                online && confirmed -> "PAID"
                                else -> "PENDING"
                      }'''
    if new in s: return s
    if s.count(old) != 1: raise SystemExit("S2 payment-status mapping anchor missing or duplicated")
    return s.replace(old, new, 1)
edit(path, fix_payment_status, "S2 verified payment status")

# S3: transient refresh/profile failures must not erase the saved session.
def fix_auth_restore(s):
    old_refresh = '''                if (!SupabaseClient.performTokenRefresh()) {
                    clearLocalSession()
                    SupabaseClient.isSessionReady = true
                    return@withContext false
                }'''
    new_refresh = '''                if (!SupabaseClient.performTokenRefresh()) {
                    // A rejected refresh token is cleared by performTokenRefresh().
                    // If the refresh token remains, the failure was transient; keep it for retry.
                    if (SupabaseClient.refreshToken.isNullOrBlank()) {
                        clearLocalSession()
                    } else {
                        SupabaseClient.isAuthenticated = false
                        SupabaseClient.isSessionReady = true
                        _currentUser.value = null
                    }
                    SupabaseClient.isSessionReady = true
                    return@withContext false
                }'''
    if new_refresh not in s:
        if s.count(old_refresh) != 1: raise SystemExit("S3 token-refresh failure anchor missing or duplicated")
        s = s.replace(old_refresh, new_refresh, 1)
    old_profile = '''            val profileResult = loadAuthorizedStaffProfile(id, email)
            val user = profileResult.getOrElse {
                android.util.Log.w("EloryAuth", "Saved session rejected because its staff profile could not be verified.")
                clearLocalSession()
                SupabaseClient.isSessionReady = true
                return@withContext false
            }'''
    new_profile = '''            val profileResult = loadAuthorizedStaffProfile(id, email)
            val user = profileResult.getOrElse { error ->
                val message = error.message.orEmpty()
                val definitiveRejection = message.contains("HTTP 401") ||
                    message.contains("HTTP 403") ||
                    message.contains("غير مسجل كموظف نشط") ||
                    message.contains("غير نشط") ||
                    message.contains("دوره/صلاحياته غير معرّفة")
                android.util.Log.w("EloryAuth", "Saved session profile check failed (${if (definitiveRejection) "rejected" else "temporarily unavailable"}).")
                if (definitiveRejection) {
                    clearLocalSession()
                } else {
                    // Keep encrypted credentials so a timeout/5xx can be retried later.
                    SupabaseClient.isAuthenticated = false
                    _currentUser.value = null
                }
                SupabaseClient.isSessionReady = true
                return@withContext false
            }'''
    if new_profile not in s:
        if s.count(old_profile) != 1: raise SystemExit("S3 profile-verification failure anchor missing or duplicated")
        s = s.replace(old_profile, new_profile, 1)
    return s
edit(path, fix_auth_restore, "S3 auth recovery")

# H2: serialize fetch + local replacement across every OrderRepositoryImpl instance.
def serialize_order_sync(s):
    import_anchor = "import kotlinx.coroutines.withContext\n"
    if "import kotlinx.coroutines.sync.Mutex\n" not in s:
        if s.count(import_anchor) != 1: raise SystemExit("H2 coroutine import anchor missing or duplicated")
        s = s.replace(import_anchor, import_anchor + "import kotlinx.coroutines.sync.Mutex\nimport kotlinx.coroutines.sync.withLock\n", 1)
    class_anchor = "class OrderRepositoryImpl(\n    private val database: PinkyDatabase\n) : OrderRepository {\n"
    class_new = class_anchor + "    private companion object {\n        // Shared by all repository instances, including FCM and periodic-sync callers.\n        val orderSyncMutex = Mutex()\n    }\n\n"
    if class_new not in s:
        if s.count(class_anchor) != 1: raise SystemExit("H2 repository class anchor missing or duplicated")
        s = s.replace(class_anchor, class_new, 1)
    old = "    override suspend fun syncOrders(): Result<Unit> = withContext(Dispatchers.IO) {\n"
    new = "    override suspend fun syncOrders(): Result<Unit> = orderSyncMutex.withLock {\n        withContext(Dispatchers.IO) {\n"
    if new not in s:
        if s.count(old) != 1: raise SystemExit("H2 syncOrders signature missing or duplicated")
        s = s.replace(old, new, 1)
        closing = '''        } catch (e: Exception) {
            if (isNetworkException(e)) {
                android.util.Log.w("SupabaseSync", "syncOrders offline: ${e.message}")
            } else {
                android.util.Log.e("SupabaseError", "Table: orders | Operation: syncOrders | Exception: ${e.message}", e)
            }
            Result.failure(e)
        }
    }

    override suspend fun addOrder'''
        replaced = '''        } catch (e: Exception) {
            if (isNetworkException(e)) {
                android.util.Log.w("SupabaseSync", "syncOrders offline: ${e.message}")
            } else {
                android.util.Log.e("SupabaseError", "Table: orders | Operation: syncOrders | Exception: ${e.message}", e)
            }
            Result.failure(e)
        }
        }
    }

    override suspend fun addOrder'''
        if s.count(closing) != 1: raise SystemExit("H2 syncOrders closing anchor missing or duplicated")
        s = s.replace(closing, replaced, 1)
    return s
edit(path, serialize_order_sync, "H2 serialized order refresh")

# S5: prevent PII in the HTTP URL logger and diagnose staff profile by auth UID.
path = "app/src/main/java/com/pinky/dashboard/data/remote/SupabaseClient.kt"
def disable_url_logging(s):
    old = "level = if (BuildConfig.DEBUG) HttpLoggingInterceptor.Level.BASIC else HttpLoggingInterceptor.Level.NONE"
    new = "level = HttpLoggingInterceptor.Level.NONE"
    if new in s: return s
    if s.count(old) != 1: raise SystemExit("S5 HTTP logging configuration anchor missing or duplicated")
    return s.replace(old, new, 1)
edit(path, disable_url_logging, "S5 URL logging privacy")

path = "app/src/main/java/com/pinky/dashboard/ui/screens/health/HealthCheckScreen.kt"
def use_staff_uid(s):
    s = s.replace('                authLogs.add("البريد الإلكتروني للـ Owner/Staff: ${currentUser?.email ?: "مجهول"}")\n', '')
    old = '''                    val email = currentUser?.email ?: ""
                    val response = SupabaseClient.service.getStaffProfileByEmail("eq.$email")'''
    new = '''                    val userId = currentUser?.id.orEmpty()
                    if (userId.isBlank()) throw IllegalStateException("معرّف المستخدم غير متاح للتحقق من ملف الموظف.")
                    val response = SupabaseClient.service.getStaffProfileById("eq.$userId")'''
    if new not in s:
        if s.count(old) != 1: raise SystemExit("S5 health-check UID lookup anchor missing or duplicated")
        s = s.replace(old, new, 1)
    s = s.replace('staffLogs.add("خطأ: لم يتم العثور على ملف موظف مطابق للبريد الإلكتروني $email في قاعدة البيانات.")', 'staffLogs.add("خطأ: لم يتم العثور على ملف موظف مطابق لمعرّف الحساب في قاعدة البيانات.")')
    s = s.replace('operation = "getStaffProfileByEmail"', 'operation = "getStaffProfileById"')
    return s
edit(path, use_staff_uid, "S5 staff health check privacy")

# H6: surface failed destructive/status operations through the existing sync-error channel.
path = "app/src/main/java/com/pinky/dashboard/ui/PinkyViewModel.kt"
def report_mutation_errors(s):
    replacements = [
        ('''            productRepository.deleteProduct(productId)
''', '''            val result = productRepository.deleteProduct(productId)
            result.exceptionOrNull()?.let { error ->
                _syncError.value = "تعذر حذف المنتج: ${error.localizedMessage ?: "خطأ غير معروف"}"
            }
'''),
        ('''            productRepository.toggleProductActive(productId, isActive)
''', '''            val result = productRepository.toggleProductActive(productId, isActive)
            result.exceptionOrNull()?.let { error ->
                _syncError.value = "تعذر تحديث حالة المنتج: ${error.localizedMessage ?: "خطأ غير معروف"}"
            }
'''),
        ('''            categoryRepository.deleteCategory(categoryId)
''', '''            val result = categoryRepository.deleteCategory(categoryId)
            result.exceptionOrNull()?.let { error ->
                _syncError.value = "تعذر حذف القسم: ${error.localizedMessage ?: "خطأ غير معروف"}"
            }
'''),
    ]
    for old, new in replacements:
        if new not in s:
            if s.count(old) != 1: raise SystemExit("H6 mutation result anchor missing or duplicated: " + old.strip())
            s = s.replace(old, new, 1)
    return s
edit(path, report_mutation_errors, "H6 visible mutation errors")

print("PASS: Phase 2 group A source transformations applied (S2, S3, S5, H2, H6).")
