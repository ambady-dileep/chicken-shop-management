from decimal import ROUND_HALF_UP, Decimal, InvalidOperation


def format_inr(value, places=2):
    """Group a number the Indian way: 125430 -> "1,25,430.00".

    The last three digits form one group, then every two digits after that.
    Returns "" for empty values and the value unchanged if it is not a number.
    """
    if value is None or value == "":
        return ""
    try:
        number = Decimal(str(value)).quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)
    except InvalidOperation:
        return value
    whole, _, fraction = f"{abs(number):.{places}f}".partition(".")
    groups = [whole[-3:]]
    head = whole[:-3]
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    sign = "-" if number < 0 else ""
    return sign + ",".join(groups) + (f".{fraction}" if places else "")
