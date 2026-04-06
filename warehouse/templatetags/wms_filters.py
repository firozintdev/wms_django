"""Custom template filters used across WMS templates."""
from django import template

register = template.Library()

@register.filter
def dict_get(d, key):
    """Get value from a dict by key. Usage: {{ mydict|dict_get:key }}"""
    if isinstance(d, dict):
        return d.get(key, [])
    return []

@register.filter
def pallet_range(n):
    """Return range 1..n for iterating pallet rows. Usage: {% for i in qty|pallet_range %}"""
    try:
        return range(1, int(n) + 1)
    except (TypeError, ValueError):
        return range(0)

@register.filter
def subtract(value, arg):
    """Subtract arg from value."""
    try:
        return int(value) - int(arg)
    except (TypeError, ValueError):
        return value
