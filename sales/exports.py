from decimal import Decimal
from io import BytesIO

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Indian grouping in Excel: 1,25,430.00 and 1,23,45,678.00. Excel formats allow only
# two size rules, so this one is right up to ₹99,99,99,999.99 (just under 100 crore).
INR_FORMAT = r"[>=10000000]##\,##\,##\,##0.00;[>=100000]##\,##\,##0.00;##,##0.00"
INR_FORMAT_LIMIT = 10**9


def inr_number_format(value):
    """The Excel format for an amount. Huge amounts get one sized to their digits."""
    if value is None or abs(value) < INR_FORMAT_LIMIT:
        return INR_FORMAT
    digits = len(str(int(abs(value))))
    groups = ["##0"]
    for _ in range((digits - 3 + 1) // 2):
        groups.insert(0, "##")
    return "\\,".join(groups) + ".00"

# (heading, Excel number format, column width)
COLUMNS = (
    ("Date", "dd-mm-yyyy", 13),
    ("Time", "h:mm AM/PM", 11),
    ("Weight (kg)", "0.000", 14),
    ("Price per kg (₹)", INR_FORMAT, 17),
    ("Total amount (₹)", INR_FORMAT, 18),
)


def build_ledger_workbook(sales):
    """Return an .xlsx file of the given sales, oldest first, ending in a totals row.

    The caller must pass sales already limited to one shop. Cells hold real
    dates, times and numbers, so Excel can sort and add them.
    """
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Sales ledger")
    sheet.freeze_panes = "A2"
    for letter, (_, _, width) in zip("ABCDE", COLUMNS):
        sheet.column_dimensions[letter].width = width

    def row(values, bold=False):
        cells = []
        for value, (_, number_format, _) in zip(values, COLUMNS):
            cell = WriteOnlyCell(sheet, value=value)
            if isinstance(value, str):
                cell.alignment = Alignment(horizontal="left")
            elif number_format == INR_FORMAT:
                cell.number_format = inr_number_format(value)
            else:
                cell.number_format = number_format
            if bold:
                cell.font = Font(bold=True)
            cells.append(cell)
        return cells

    sheet.append(row([heading for heading, _, _ in COLUMNS], bold=True))

    total_weight = total_amount = Decimal("0")
    for sale in sales.order_by("sold_at", "pk").iterator(chunk_size=2000):
        sold_at = timezone.localtime(sale.sold_at)
        sheet.append(
            row(
                [
                    sold_at.date(),
                    sold_at.time().replace(microsecond=0),
                    sale.weight_kg,
                    sale.price_per_kg,
                    sale.total_amount,
                ]
            )
        )
        total_weight += sale.weight_kg
        total_amount += sale.total_amount

    # Plain values, not formulas, so phone previews show them too.
    sheet.append(row(["Total", None, total_weight, None, total_amount], bold=True))

    file = BytesIO()
    workbook.save(file)
    file.seek(0)
    return file
