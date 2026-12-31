"""Conversion of Pandas and Polars DataFrames into records for table-like elements."""
import itertools
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from .. import json
from .warnings import warn_once

if TYPE_CHECKING:
    import pandas as pd
    import polars as pl


def _decode(value: Any) -> Any:
    """Decode bytes, but keep any other value."""
    return value.decode('utf-8', errors='backslashreplace') if isinstance(value, bytes) else value


def _to_serializable(value: Any) -> Any:
    """Convert only those parts of a value to strings which the JSON serializer rejects."""
    # bytes and timedeltas are never serializable, so there is no need to ask the serializer
    if isinstance(value, bytes):
        return _decode(value)
    if isinstance(value, timedelta):
        return str(value)
    # ask the JSON serializer itself instead of listing the types it cannot handle,
    # so that odd values like nested binary data or integers beyond 64 bits are covered as well
    try:
        json.dumps(value)
        return value
    except (TypeError, ValueError):
        if isinstance(value, dict):
            return {key: _to_serializable(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [_to_serializable(item) for item in value]
        return str(value)  # format like a plain object column


def pandas_to_records(df: 'pd.DataFrame') -> tuple[list[dict], list[Any], list[Any]]:
    """Convert a Pandas DataFrame into records, the corresponding column keys and the original column labels.

    Column labels which compare equal as values or strings are numbered to get unique keys (e.g. "a_0" and "a_1"),
    while the labels keep the original names.
    Column labels other than strings and numbers (like timestamps from a pivot table) are converted to strings.
    Columns which cannot be serialized to JSON (datetimes, timedeltas, complex numbers,
    objects, periods and intervals) are converted to strings.
    Categorical columns of such values (like the result of ``pd.cut``) get their categories converted instead.
    Values in the remaining columns which cannot be serialized to JSON (like intervals or timedeltas
    in mixed object categories) are converted to strings, while serializable values are kept as they are.
    """
    import numpy as np  # pylint: disable=import-outside-toplevel
    import pandas as pd  # pylint: disable=import-outside-toplevel

    if isinstance(df.columns, pd.MultiIndex):
        raise ValueError('MultiIndex columns are not supported. '
                         'You can convert them to strings using something like '
                         '`df.columns = ["_".join(col) for col in df.columns.values]`.')

    if not isinstance(df.index, pd.RangeIndex) or df.index.name is not None:
        # leave out index levels named like a column, whatever their values are, so that the field names stay stable
        column_names = set(df.columns)
        is_repeated = [name is not None and name in column_names for name in df.index.names]
        df = df.set_flags(allows_duplicate_labels=True)  # otherwise Pandas might reject the next line
        df = df.reset_index(allow_duplicates=True)  # puts the index levels in front of the columns
        df = df.loc[:, [not repeated for repeated in is_repeated] + [True] * (len(df.columns) - len(is_repeated))]

    # labels like timestamps cannot be JSON keys and booleans would become "true" instead of the field name "True";
    # formatting them together as an index makes pandas drop midnight times like it does for values,
    # e.g. "2024-01-01" for a pivot table over dates
    is_plain = [isinstance(label, (str, int, float)) and not isinstance(label, bool) and not pd.isna(label)
                for label in df.columns]
    special: pd.Index = pd.Index([label for label, plain in zip(df.columns, is_plain, strict=True) if not plain],
                                 tupleize_cols=False)
    try:
        strings: pd.Index = special.astype(str)
    except UnicodeDecodeError:  # bytes labels which are not valid UTF-8
        special = pd.Index([_decode(label) for label in special], tupleize_cols=False)
        strings = special.astype(str)
    formatted = iter(strings.where(strings.notna(), special.map(str)))  # NaT and NaN become "NaT" and "nan"
    # object dtype keeps e.g. an int label next to a float label exact instead of coercing both to float
    labels: pd.Index = pd.Index([label if plain else next(formatted)
                                 for label, plain in zip(df.columns, is_plain, strict=True)], dtype=object)
    df = df.set_axis(labels, axis=1)
    names = labels.map(str)  # labels like 1 and '1' differ in Pandas but collide as JSON keys
    is_duplicate = labels.duplicated(keep=False) | names.duplicated(keep=False)
    if is_duplicate.any():
        taken = set(names)

        def unique_key(label: Any) -> str:
            key = next(f'{label}_{i}' for i in itertools.count() if f'{label}_{i}' not in taken)
            taken.add(key)
            return key

        df = df.set_axis([unique_key(label) if duplicate else label
                          for label, duplicate in zip(labels, is_duplicate, strict=True)], axis=1)
        duplicate_labels = sorted(set(names[is_duplicate]))
        warn_once(f'The Pandas DataFrame has duplicate column names {duplicate_labels}. '
                  'Their field names are numbered to keep them unique, while the column labels stay unchanged.')

    def is_unserializable_dtype(dtype) -> bool:
        return (pd.api.types.is_datetime64_any_dtype(dtype) or
                pd.api.types.is_timedelta64_dtype(dtype) or
                pd.api.types.is_complex_dtype(dtype) or
                isinstance(dtype, (pd.PeriodDtype, pd.IntervalDtype)))

    def is_special_dtype(dtype) -> bool:
        return is_unserializable_dtype(dtype) or pd.api.types.is_object_dtype(dtype)

    def is_special_categorical_dtype(dtype) -> bool:
        return isinstance(dtype, pd.CategoricalDtype) and is_unserializable_dtype(dtype.categories.dtype)

    safe_extension_dtypes = (pd.StringDtype, pd.BooleanDtype, pd.Float32Dtype, pd.Float64Dtype,
                             pd.Int8Dtype, pd.Int16Dtype, pd.Int32Dtype, pd.Int64Dtype,
                             pd.UInt8Dtype, pd.UInt16Dtype, pd.UInt32Dtype, pd.UInt64Dtype)

    def is_safe_dtype(dtype) -> bool:
        # these dtypes only produce values the JSON serializer always accepts,
        # so ordinary tables do not pay for checking every value
        if isinstance(dtype, pd.CategoricalDtype):
            categories = list(dtype.categories)
            return _to_serializable(categories) is categories  # checks every category once instead of every value
        return isinstance(dtype, safe_extension_dtypes) or (isinstance(dtype, np.dtype) and dtype.kind in 'iufb')

    special_cols = df.columns[df.dtypes.apply(is_special_dtype)]
    special_categorical_cols = df.columns[df.dtypes.apply(is_special_categorical_dtype)]
    if not special_cols.empty or not special_categorical_cols.empty:
        df = df.copy()
        try:
            df[special_cols] = df[special_cols].astype(str)
        except UnicodeDecodeError:  # raised for bytes which are not valid UTF-8
            for column in special_cols:
                if df[column].dtype.kind != 'O':
                    continue
                # dtype=object keeps pandas from inferring a dtype for the result,
                # which would e.g. turn [1, None] into '1.0' instead of '1'
                df[column] = pd.Series([_decode(value) for value in df[column]], index=df.index, dtype=object)
            df[special_cols] = df[special_cols].astype(str)
        for col in special_categorical_cols:
            # converting the categories rather than the values keeps their format if values are missing
            df[col] = df[col].cat.rename_categories(list(df[col].cat.categories.astype(str)))

    records = df.to_dict('records')
    converted = set(special_cols) | set(special_categorical_cols)
    for name, dtype in df.dtypes.items():
        if name not in converted and not is_safe_dtype(dtype):
            # checking all values at once is much cheaper than checking each value on its own
            values = [record[name] for record in records]
            serializable = _to_serializable(values)
            if serializable is not values:
                for record, value in zip(records, serializable, strict=True):
                    record[name] = value
    return records, list(df.columns), list(labels)


def polars_to_records(df: 'pl.DataFrame') -> tuple[list[dict], list[str]]:
    """Convert a Polars DataFrame into records and the corresponding column labels.

    Values which cannot be serialized to JSON (like binary or duration values,
    also nested inside lists, arrays and structs, or integers beyond 64 bits)
    are converted to strings, while serializable values are kept as they are.
    """
    import polars as pl  # pylint: disable=import-outside-toplevel

    # these dtypes only produce values the JSON serializer always accepts,
    # so ordinary tables do not pay for checking every value
    safe_dtypes = (pl.Int8, pl.Int16, pl.Int32, pl.Int64, pl.UInt8, pl.UInt16, pl.UInt32, pl.UInt64,
                   pl.Float32, pl.Float64, pl.Boolean, pl.String,
                   pl.Date, pl.Datetime, pl.Categorical, pl.Enum, pl.Null)
    rows = df.to_dicts()
    for name, dtype in df.schema.items():
        if dtype not in safe_dtypes:
            # checking all values at once is much cheaper than checking each value on its own
            values = [row[name] for row in rows]
            serializable = _to_serializable(values)
            if serializable is not values:
                for row, value in zip(rows, serializable, strict=True):
                    row[name] = value
    return rows, list(df.columns)
