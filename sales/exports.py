from decimal import Decimal
from io import BytesIO

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# (heading, Excel number format, column width)
COLUMNS = (
    ("Date", "dd-mm-yyyy", 13),
    ("Time", "h:mm AM/PM", 11),
    ("Weight (kg)", "0.000", 14),
    ("Price per kg (₹)", "0.00", 17),
    ("Total amount (₹)", "0.00", 18),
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
