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

# U1: centralize the existing Egyptian WhatsApp phone formatting.
path = "app/src/main/java/com/pinky/dashboard/core/util/Formatters.kt"
def add_phone_normalizer(s):
    marker = "object Formatters {\n"
    fn = '''object Formatters {
    /** Normalize Egyptian mobile numbers for WhatsApp links without changing stored customer data. */
    fun normalizeEgyptianWhatsAppPhone(value: String): String {
        val digits = value.filter(Char::isDigit)
        return if (digits.startsWith("01")) "2$digits" else digits
    }
'''
    if "fun normalizeEgyptianWhatsAppPhone" in s:
        return s
    if s.count(marker) != 1:
        raise SystemExit("U1 Formatters insertion anchor missing or duplicated")
    return s.replace(marker, fn, 1)
edit(path, add_phone_normalizer, "U1 shared phone formatting")

for path, old, new, label in [
    (
        "app/src/main/java/com/pinky/dashboard/ui/screens/orders/OrderDetailDialog.kt",
        '''                                                val cleanPhone = order.customerPhone.replace("+", "").replace(" ", "")
                                                val formatted = if (cleanPhone.startsWith("01")) "2$cleanPhone" else cleanPhone''',
        '''                                                val formatted = Formatters.normalizeEgyptianWhatsAppPhone(order.customerPhone)''',
        "order phone normalization"
    ),
    (
        "app/src/main/java/com/pinky/dashboard/ui/screens/customers/CustomersScreen.kt",
        '''                                    val clean = customer.phone.replace("+", "").replace(" ", "")
                                    val phone = if (clean.startsWith("01")) "2$clean" else clean''',
        '''                                    val phone = Formatters.normalizeEgyptianWhatsAppPhone(customer.phone)''',
        "customer phone normalization"
    ),
]:
    def replace_call(s, old=old, new=new, label=label):
        if new in s:
            return s
        if s.count(old) != 1:
            raise SystemExit(f"U1 {label} anchor missing or duplicated")
        return s.replace(old, new, 1)
    edit(path, replace_call, "U1 " + label)

# H4/H5: robust CSV, bounded CSV/XLSX inputs and O(1) product matching.
path = "app/src/main/java/com/pinky/dashboard/ui/screens/products/ProductsScreen.kt"
def improve_import(s):
    if "private fun parseCsvContent(rawContent: String)" in s and "MAX_IMPORT_FILE_BYTES" in s and "existingCodeMatch" in s:
        return s

    start = s.find("fun parseCsvStream(inputStream: InputStream): List<List<String>> {")
    end = s.find("\nfun handleFileSelected(", start)
    if start < 0 or end < 0:
        raise SystemExit("H4 CSV parser section boundaries not found")

    new_block = r'''private const val MAX_IMPORT_FILE_BYTES = 20 * 1024 * 1024
private const val MAX_IMPORT_DATA_ROWS = 10_000

private fun readImportBytes(inputStream: InputStream): ByteArray {
    inputStream.use { input ->
        val output = java.io.ByteArrayOutputStream()
        val buffer = ByteArray(8 * 1024)
        var total = 0
        while (true) {
            val count = input.read(buffer)
            if (count < 0) break
            total += count
            require(total <= MAX_IMPORT_FILE_BYTES) {
                "حجم الملف أكبر من الحد المسموح (20 ميجابايت)."
            }
            output.write(buffer, 0, count)
        }
        return output.toByteArray()
    }
}

private fun parseCsvContent(rawContent: String): List<List<String>> {
    val content = rawContent.removePrefix("\uFEFF")
    if (content.isEmpty()) return emptyList()
    val rows = mutableListOf<List<String>>()
    val row = mutableListOf<String>()
    val field = StringBuilder()
    var inQuotes = false
    var afterQuote = false
    var fieldWasQuoted = false
    var i = 0

    fun appendField() {
        row.add(if (fieldWasQuoted) field.toString() else field.toString().trim())
        field.setLength(0)
        fieldWasQuoted = false
        afterQuote = false
    }

    fun appendRow() {
        val quotedFieldWasPresent = fieldWasQuoted
        appendField()
        if (row.size > 1 || row.any { it.isNotBlank() } || quotedFieldWasPresent) {
            require(rows.size < MAX_IMPORT_DATA_ROWS + 1) {
                "الملف يحتوي على أكثر من 10,000 صف بيانات. قسّم الملف إلى ملفات أصغر ثم أعد المحاولة."
            }
            rows.add(row.toList())
        }
        row.clear()
    }

    while (i < content.length) {
        val char = content[i]
        if (inQuotes) {
            when (char) {
                '"' -> {
                    if (i + 1 < content.length && content[i + 1] == '"') {
                        field.append('"')
                        i++
                    } else {
                        inQuotes = false
                        afterQuote = true
                    }
                }
                '\r' -> {
                    field.append('\n')
                    if (i + 1 < content.length && content[i + 1] == '\n') i++
                }
                else -> field.append(char)
            }
        } else {
            when {
                afterQuote && char == ',' -> appendField()
                afterQuote && (char == '\n' || char == '\r') -> {
                    appendRow()
                    if (char == '\r' && i + 1 < content.length && content[i + 1] == '\n') i++
                }
                afterQuote && char.isWhitespace() -> Unit
                afterQuote -> throw IllegalArgumentException("تنسيق CSV غير صالح: يوجد نص بعد إغلاق علامات الاقتباس.")
                char == '"' && field.isEmpty() -> {
                    inQuotes = true
                    fieldWasQuoted = true
                }
                char == '"' -> throw IllegalArgumentException("تنسيق CSV غير صالح: علامة اقتباس في موضع غير صحيح.")
                char == ',' -> appendField()
                char == '\n' || char == '\r' -> {
                    appendRow()
                    if (char == '\r' && i + 1 < content.length && content[i + 1] == '\n') i++
                }
                else -> field.append(char)
            }
        }
        i++
    }

    require(!inQuotes) { "تنسيق CSV غير صالح: علامات الاقتباس غير مكتملة." }
    if (field.isNotEmpty() || row.isNotEmpty() || afterQuote || fieldWasQuoted) appendRow()
    return rows
}

fun parseCsvStream(inputStream: InputStream): List<List<String>> =
    parseCsvContent(String(readImportBytes(inputStream), Charsets.UTF_8))

fun parseCsvLine(line: String): List<String> =
    parseCsvContent(line).firstOrNull().orEmpty()
'''
    s = s[:start] + new_block + s[end:]

    excel_old = '''fun parseExcelStream(inputStream: InputStream): List<List<String>> {
    val result = mutableListOf<List<String>>()
    val workbook = WorkbookFactory.create(inputStream)
    val sheet = workbook.getSheetAt(0)
    for (r in 0..sheet.lastRowNum) {
        val row = sheet.getRow(r) ?: continue
        val rowList = mutableListOf<String>()
        for (c in 0 until row.lastCellNum) {
            val cell = row.getCell(c)
            rowList.add(getCellValueAsString(cell))
        }
        result.add(rowList)
    }
    workbook.close()
    return result
}'''
    excel_new = '''fun parseExcelStream(inputStream: InputStream): List<List<String>> {
    val result = mutableListOf<List<String>>()
    val workbook = WorkbookFactory.create(inputStream)
    try {
        val sheet = workbook.getSheetAt(0)
        require(sheet.lastRowNum <= MAX_IMPORT_DATA_ROWS) {
            "الملف يحتوي على أكثر من 10,000 صف بيانات. قسّم الملف إلى ملفات أصغر ثم أعد المحاولة."
        }
        for (r in 0..sheet.lastRowNum) {
            val row = sheet.getRow(r) ?: continue
            val rowList = mutableListOf<String>()
            for (c in 0 until row.lastCellNum) {
                val cell = row.getCell(c)
                rowList.add(getCellValueAsString(cell))
            }
            result.add(rowList)
        }
    } finally {
        workbook.close()
    }
    return result
}'''
    if excel_new not in s:
        if s.count(excel_old) != 1:
            raise SystemExit("H5 XLSX row-limit anchor missing or duplicated")
        s = s.replace(excel_old, excel_new, 1)

    old_open = '''        val inputStream: InputStream? = context.contentResolver.openInputStream(uri)
        if (inputStream == null) {
            onError("تعذر فتح الملف المختار.")
            return
        }
        val name = getFileName(context, uri).lowercase()
        val rawRows = if (name.endsWith(".csv")) {
            parseCsvStream(inputStream)
        } else {
            parseExcelStream(inputStream)
        }
'''
    new_open = '''        val inputStream: InputStream? = context.contentResolver.openInputStream(uri)
        if (inputStream == null) {
            onError("تعذر فتح الملف المختار.")
            return
        }
        val name = getFileName(context, uri).lowercase()
        val fileBytes = readImportBytes(inputStream)
        val rawRows = if (name.endsWith(".csv")) {
            parseCsvContent(String(fileBytes, Charsets.UTF_8))
        } else {
            parseExcelStream(java.io.ByteArrayInputStream(fileBytes))
        }
        if (rawRows.size > MAX_IMPORT_DATA_ROWS + 1) {
            onError("الملف يحتوي على أكثر من 10,000 صف بيانات. قسّم الملف إلى ملفات أصغر ثم أعد المحاولة.")
            return
        }
'''
    if new_open not in s:
        if s.count(old_open) != 1:
            raise SystemExit("H5 bounded input stream anchor missing or duplicated")
        s = s.replace(old_open, new_open, 1)

    loop_anchor = "        for (i in 1 until rawRows.size) {\n"
    maps = '''        // Build duplicate indexes once instead of scanning every current product per imported row.
        val existingByCode = existingProducts
            .filter { !it.internalCode.isNullOrBlank() }
            .groupBy { it.internalCode!!.trim().lowercase(java.util.Locale.ROOT) }
            .mapValues { (_, matches) -> matches.first() }
        val existingByName = existingProducts
            .groupBy { it.name.trim().lowercase(java.util.Locale.ROOT) }
            .mapValues { (_, matches) -> matches.first() }

'''
    if maps.strip() not in s:
        if s.count(loop_anchor) != 1:
            raise SystemExit("H5 duplicate-index insertion anchor missing or duplicated")
        s = s.replace(loop_anchor, maps + loop_anchor, 1)

    old_find = '''            val existingByCode = if (!code.isNullOrBlank()) {
                existingProducts.find { it.internalCode?.equals(code, ignoreCase = true) == true }
            } else null
            val existingByName = existingProducts.find { it.name.equals(pName, ignoreCase = true) == true }
            val matched = existingByCode ?: existingByName'''
    new_find = '''            val existingCodeMatch = code?.trim()?.lowercase(java.util.Locale.ROOT)?.let(existingByCode::get)
            val existingNameMatch = existingByName[pName.trim().lowercase(java.util.Locale.ROOT)]
            val matched = existingCodeMatch ?: existingNameMatch'''
    if new_find not in s:
        if s.count(old_find) != 1:
            raise SystemExit("H5 per-row product scan anchor missing or duplicated")
        s = s.replace(old_find, new_find, 1)
    return s

edit(path, improve_import, "H4 CSV parsing and H5 bounded indexed product import")

test_path = ROOT / "app/src/test/java/com/pinky/dashboard/ProductsCsvImportTest.kt"
test_source = r'''package com.pinky.dashboard

import com.pinky.dashboard.core.util.Formatters
import com.pinky.dashboard.ui.screens.products.parseCsvStream
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test
import java.io.ByteArrayInputStream

class ProductsCsvImportTest {
    @Test
    fun parsesCommasEscapedQuotesAndQuotedNewlines() {
        val csv = "Name,Description\r\n\"Product, one\",\"line 1\r\nline 2\"\r\n\"Product \"\"two\"\"\",Simple"
        val rows = parseCsvStream(ByteArrayInputStream(csv.toByteArray(Charsets.UTF_8)))
        assertEquals(
            listOf(
                listOf("Name", "Description"),
                listOf("Product, one", "line 1\nline 2"),
                listOf("Product \"two\"", "Simple")
            ),
            rows
        )
    }

    @Test
    fun normalizesEgyptianMobileNumbersForWhatsApp() {
        assertEquals("201012345678", Formatters.normalizeEgyptianWhatsAppPhone("+20 10-1234-5678"))
        assertEquals("201012345678", Formatters.normalizeEgyptianWhatsAppPhone("01012345678"))
    }

    @Test
    fun rejectsMoreThanTenThousandCsvDataRows() {
        val csv = buildString {
            append("name\n")
            repeat(10_001) { append("product\n") }
        }
        assertThrows(IllegalArgumentException::class.java) {
            parseCsvStream(ByteArrayInputStream(csv.toByteArray(Charsets.UTF_8)))
        }
    }

    @Test
    fun rejectsUnclosedQuotedField() {
        val csv = "name,description\n\"Product,Missing close"
        assertThrows(IllegalArgumentException::class.java) {
            parseCsvStream(ByteArrayInputStream(csv.toByteArray(Charsets.UTF_8)))
        }
    }
}
'''
if test_path.exists():
    existing = test_path.read_text(encoding="utf-8")
    if "class ProductsCsvImportTest" not in existing:
        raise SystemExit("H4/H5 test target exists with different content")
else:
    test_path.parent.mkdir(parents=True, exist_ok=True)
    test_path.write_text(test_source, encoding="utf-8")

print("PASS: Phase 2 group B source transformations applied (U1, H4, H5).")
