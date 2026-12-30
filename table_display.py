"""Consistent display precision for values in Streamlit tables."""

import math
import re
from numbers import Real

import pandas as pd
import streamlit as st


_NUMERIC_TEXT = re.compile(r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")
_POUNDS_PER_HOUR = re.compile(r"\blb\s*(?:[a-z]+\s*)?/\s*hr\b|lb_per_hr")
_TONS_PER_TIME = re.compile(r"tpd|tph|tons?\s*/\s*(?:day|hr)|tons?\s+per\s+(?:day|hour)")
_COMPOSITION_PERCENT = re.compile(r"\b(?:brix|pol|purity)\b|%\s*on\s*cane")
_SPECIFIC_GRAVITY = re.compile(r"\bspecific gravity\b")
_SPECIFIC_HEAT = re.compile(r"\bcp\b|\bspecific heat\b")
_WHOLE_NUMBER = re.compile(
    r"latent heat|\bh_?fg\b|\bgpm\b|\btemp(?:erature)?\b|°\s*[fc]\b|"
    r"heating surface|\b(?:cubic|cu)\s*ft\.?\s*/\s*hr\b|\bft[³3]\s*/\s*hr\b|"
    r"\bu(?:\s+(?:calc|dessin|design)\b|\s*\(|_\w+|$)"
)
_HEAT_DUTY = re.compile(r"heat duty|\bduty\b|heat load|\bheat\s*\([^)]*btu/hr")


def _precision(label):
    label = str(label).casefold()
    if _POUNDS_PER_HOUR.search(label):
        return 0
    if _TONS_PER_TIME.search(label):
        return 2
    if _COMPOSITION_PERCENT.search(label):
        return 2
    if _SPECIFIC_GRAVITY.search(label):
        return 2
    if _SPECIFIC_HEAT.search(label):
        return 2
    if _WHOLE_NUMBER.search(label):
        return 0
    if _HEAT_DUTY.search(label):
        return 2
    return None


def _number(value, places):
    if isinstance(value, bool):
        return value
    if isinstance(value, Real):
        number = float(value)
    elif isinstance(value, str) and _NUMERIC_TEXT.fullmatch(value.strip()):
        number = float(value.replace(",", ""))
    else:
        return value
    if not math.isfinite(number):
        return value
    if abs(number) < 0.5 * 10 ** -places:
        number = 0.0
    return f"{number:,.{places}f}"


def format_rate_table(df):
    """Format displayed measurements without changing the source DataFrame."""
    result = df.copy().astype(object)
    for column in result.columns:
        places = _precision(column)
        if places is not None:
            result[column] = result[column].map(lambda value: _number(value, places))

    for position, index in enumerate(result.index):
        places = _precision(index)
        if places is None and len(result.columns):
            places = _precision(result.iat[position, 0])
            columns = result.columns[1:]
        else:
            columns = result.columns
        if places is None:
            continue
        for column in columns:
            column_position = result.columns.get_loc(column)
            result.iat[position, column_position] = _number(
                result.iat[position, column_position], places
            )
    return result


def dataframe(df, **kwargs):
    formatted = format_rate_table(df)
    column_config = kwargs.get("column_config")
    if column_config:
        kwargs["column_config"] = {
            name: config for name, config in column_config.items()
            if _precision(name) is None
        }
    return st.dataframe(formatted, **kwargs)


def table(df, **kwargs):
    return st.table(format_rate_table(df), **kwargs)
