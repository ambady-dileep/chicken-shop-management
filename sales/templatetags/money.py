from django import template

from sales.formatting import format_inr

register = template.Library()


@register.filter
def inr(value):
    """{{ amount|inr }} shows 125430 as 1,25,430.00."""
    return format_inr(value)
