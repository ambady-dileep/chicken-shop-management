"""{% asset 'css/app.css' %}: a static file URL that changes when the file changes.

Browsers, phones especially, keep old CSS and JavaScript. The "?v=" stamp makes
them fetch the new copy after every update.
"""

import os

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
def asset(path):
    url = static(path)
    found = finders.find(path)
    return f"{url}?v={int(os.path.getmtime(found))}" if found else url
