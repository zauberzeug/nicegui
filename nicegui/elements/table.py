from typing import TYPE_CHECKING, Any, Literal, Self

from .. import helpers, optional_features
from ..defaults import DEFAULT_PROP, resolve_defaults
from ..element import Element
from ..events import (
    GenericEventArguments,
    Handler,
    TableSelectionEventArguments,
    ValueChangeEventArguments,
    handle_event,
)
from ..logging import log
from .mixins.filter_element import FilterElement

optional_features.try_register('pandas')
if TYPE_CHECKING:
    import pandas as pd

optional_features.try_register('polars')
if TYPE_CHECKING:
    import polars as pl


class Table(FilterElement, component='table.js'):

    @resolve_defaults
    def __init__(self,
                 *,
                 rows: list[dict],
                 columns: list[dict] | None = None,
                 column_defaults: dict | None = None,
                 row_key: str = DEFAULT_PROP | 'id',
                 title: str | None = DEFAULT_PROP | None,
                 selection: Literal[None, 'single', 'multiple'] = DEFAULT_PROP | None,
                 pagination: int | dict | None = None,
                 pagination_controls: bool | None = None,
                 on_select: Handler[TableSelectionEventArguments] | None = None,
                 on_pagination_change: Handler[ValueChangeEventArguments[dict]] | None = None,
                 ) -> None:
        """Table

        A table based on Quasar's `QTable <https://quasar.dev/vue-components/table>`_ component.
        Updates can be pushed to the table by updating the ``rows`` or ``columns`` properties.

        If ``selection`` is "single" or "multiple", then a ``selected`` property is accessible containing the selected rows.

        Note:
        Cells in ``rows`` must not contain lists because they can cause the browser to crash.
        To display complex data structures, convert them to strings first (e.g., using ``str()`` or custom formatting).

        :param rows: list of row objects
        :param columns: list of column objects (defaults to the columns of the first row *since version 2.0.0*)
        :param column_defaults: optional default column properties, *added in version 2.0.0*
        :param row_key: name of the column containing unique data identifying the row (default: "id")
        :param title: title of the table
        :param selection: selection type ("single" or "multiple"; default: ``None``)
        :param pagination: a dictionary correlating to a pagination object or number of rows per page (``None`` hides the pagination unless ``pagination_controls`` is ``True``, 0 means "infinite"; default: ``None``).
        :param pagination_controls: whether to show the pagination controls (default: ``None`` which shows them if ``pagination`` is provided, *added in version 4.0.0*)
        :param on_select: callback which is invoked when the selection changes
        :param on_pagination_change: callback which is invoked when the pagination changes
        """
        super().__init__()

        if columns is None:
            first_row = rows[0] if rows else {}
            columns = [{'name': key, 'label': str(key).upper(), 'field': key, 'sortable': True} for key in first_row]

        self._column_defaults = column_defaults
        self._use_columns_from_df = False
        self._props['columns'] = self._normalize_columns(columns)
        self._props['rows'] = rows
        self._props['row-key'] = row_key
        self._props.set_optional('title', title)
        self._has_pagination = pagination is not None
        self.pagination_controls = pagination_controls
        self._props['pagination'] = pagination if isinstance(pagination, dict) else {'rowsPerPage': pagination or 0}
        self._props['selection'] = selection or 'none'
        self._props['selected'] = []
        self._props['fullscreen'] = False
        self._selection_handlers = [on_select] if on_select else []
        self._pagination_change_handlers = [on_pagination_change] if on_pagination_change else []

        def handle_selection(e: GenericEventArguments) -> None:
            if e.args['added']:
                if self.selection == 'single':
                    self.selected.clear()
                self.selected.extend(e.args['rows'])
            else:
                self.selected = [row for row in self.selected if row[self.row_key] not in e.args['keys']]
            arguments = TableSelectionEventArguments(sender=self, client=self.client, selection=self.selected)
            for handler in self._selection_handlers:
                handle_event(handler, arguments)
        self.on('selection', handle_selection, ['added', 'rows', 'keys'])

        def handle_pagination_change(e: GenericEventArguments) -> None:
            previous_value = self.pagination
            # NOTE: Quasar emits update:pagination on mount with the pagination it was mounted with,
            # so a rowsNumber the server has set in the meantime has to survive it,
            # and using the setter here would show the controls on every default table
            pagination = dict(e.args)
            if (server_rows_number := self._props['pagination'].get('rowsNumber')) is not None:
                pagination['rowsNumber'] = server_rows_number
            self._props['pagination'] = pagination
            arguments = ValueChangeEventArguments(sender=self, client=self.client,
                                                  value=self.pagination, previous_value=previous_value)
            for handler in self._pagination_change_handlers:
                handle_event(handler, arguments)
        self.on('update:pagination', handle_pagination_change)
        self.on('update:fullscreen', lambda e: self.set_fullscreen(e.args))

    def _to_dict(self) -> dict[str, Any]:
        # scan rows for lists and add slot templates if needed
        for column in self._props['columns']:
            field = column.get('field')
            name = column.get('name')
            if not field or not name or {'body', 'body-cell', f'body-cell-{name}'} & self.slots.keys():
                continue
            for row in self._props['rows']:
                value = row.get(field)
                if isinstance(value, (list, set, tuple)):
                    log.warning(
                        f'Found list in column "{name}": {value}.\n'
                        'Unless there is a slot template, table rows must not contain lists or the browser will crash.\n'
                        'NiceGUI is intervening by adding a slot template to display the list as comma-separated values.'
                    )
                    self.add_slot(f'body-cell-{name}', '''
                        <q-td :props="props">
                            {{ Array.isArray(props.value) ? props.value.join(', ') : props.value }}
                        </q-td>
                    ''')
                    break

        return super()._to_dict()

    def _render_markdown(self) -> str:
        def to_cell(value: Any) -> str:
            return '<br>'.join(str(value).splitlines()).replace('|', '\\|')

        lines = []
        if title := self._props.get('title'):
            lines.append(f'**{title}**')
            lines.append('')
        if columns := self._props.get('columns', []):
            headers = [to_cell(col.get('label', col.get('name', ''))) for col in columns]
            lines.append('| ' + ' | '.join(headers) + ' |')
            lines.append('| ' + ' | '.join('---' for _ in columns) + ' |')
            for row in self._props.get('rows', []):
                cells = [to_cell(row.get(col.get('field', col.get('name', '')), '')) for col in columns]
                lines.append('| ' + ' | '.join(cells) + ' |')
        return '\n'.join(lines)

    def _displayed_contents(self, *, only_visible: bool) -> list:
        return [*super()._displayed_contents(only_visible=only_visible), self._props.get('title')]

    def on_select(self, callback: Handler[TableSelectionEventArguments]) -> Self:
        """Add a callback to be invoked when the selection changes."""
        self._selection_handlers.append(callback)
        return self

    def on_pagination_change(self, callback: Handler[ValueChangeEventArguments[dict]]) -> Self:
        """Add a callback to be invoked when the pagination changes."""
        self._pagination_change_handlers.append(callback)
        return self

    def _normalize_columns(self, columns: list[dict]) -> list[dict]:
        return [{**self._column_defaults, **column} for column in columns] if self._column_defaults else columns

    @classmethod
    def from_pandas(cls,
                    df: 'pd.DataFrame', *,
                    columns: list[dict] | None = None,
                    column_defaults: dict | None = None,
                    row_key: str = 'id',
                    title: str | None = None,
                    selection: Literal['single', 'multiple'] | None = None,
                    pagination: int | dict | None = None,
                    pagination_controls: bool | None = None,
                    on_select: Handler[TableSelectionEventArguments] | None = None,
                    on_pagination_change: Handler[ValueChangeEventArguments[dict]] | None = None,
                    ) -> Self:
        """Create a table from a Pandas DataFrame.

        Note:
        If the DataFrame contains non-serializable columns of type ``datetime64[ns]``, ``timedelta64[ns]``, ``complex128``, ``period[M]`` or ``interval``,
        they will be converted to strings, also if they are categorical like the result of ``pd.cut``.
        Column labels other than strings and numbers (e.g. timestamps from a pivot table) are converted to strings as well
        and become the field names of the columns.
        To use a different conversion, convert the DataFrame manually before passing it to this method.
        See `issue 1698 <https://github.com/zauberzeug/nicegui/issues/1698>`_ for more information.

        *Added in version 2.0.0*

        *Since version 3.12.0:*
        Any DataFrame index other than an unnamed ``RangeIndex`` is auto-included as column(s).
        An index level with the same name as a column is left out.
        Use ``df.rename_axis(...)`` to include the level under a different name.
        Pass ``df.reset_index(drop=True)`` to drop the index instead.

        :param df: Pandas DataFrame
        :param columns: list of column objects (defaults to the columns of the dataframe)
        :param column_defaults: optional default column properties
        :param row_key: name of the column containing unique data identifying the row (default: "id")
        :param title: title of the table
        :param selection: selection type ("single" or "multiple"; default: ``None``)
        :param pagination: a dictionary correlating to a pagination object or number of rows per page (``None`` hides the pagination unless ``pagination_controls`` is ``True``, 0 means "infinite"; default: ``None``).
        :param pagination_controls: whether to show the pagination controls (default: ``None`` which shows them if ``pagination`` is provided, *added in version 4.0.0*)
        :param on_select: callback which is invoked when the selection changes
        :param on_pagination_change: callback which is invoked when the pagination changes (*added in version 4.0.0*)
        :return: table element
        """
        rows, columns_from_df = cls._pandas_df_to_rows_and_columns(df)
        table = cls(
            rows=rows,
            columns=columns or columns_from_df,
            column_defaults=column_defaults,
            row_key=row_key,
            title=title,
            selection=selection,
            pagination=pagination,
            pagination_controls=pagination_controls,
            on_select=on_select,
            on_pagination_change=on_pagination_change,
        )
        table._use_columns_from_df = columns is None
        return table

    @classmethod
    def from_polars(cls,
                    df: 'pl.DataFrame', *,
                    columns: list[dict] | None = None,
                    column_defaults: dict | None = None,
                    row_key: str = 'id',
                    title: str | None = None,
                    selection: Literal['single', 'multiple'] | None = None,
                    pagination: int | dict | None = None,
                    pagination_controls: bool | None = None,
                    on_select: Handler[TableSelectionEventArguments] | None = None,
                    on_pagination_change: Handler[ValueChangeEventArguments[dict]] | None = None,
                    ) -> Self:
        """Create a table from a Polars DataFrame.

        Note:
        If the DataFrame contains values which cannot be serialized to JSON
        (like ``Binary`` or ``Duration`` values, also nested inside lists, arrays and structs, or integers beyond 64 bits),
        they will be converted to strings, while serializable values are kept as they are.
        To use a different conversion, convert the DataFrame manually before passing it to this method.

        *Added in version 2.7.0*

        :param df: Polars DataFrame
        :param columns: list of column objects (defaults to the columns of the dataframe)
        :param column_defaults: optional default column properties
        :param row_key: name of the column containing unique data identifying the row (default: "id")
        :param title: title of the table
        :param selection: selection type ("single" or "multiple"; default: ``None``)
        :param pagination: a dictionary correlating to a pagination object or number of rows per page (``None`` hides the pagination unless ``pagination_controls`` is ``True``, 0 means "infinite"; default: ``None``).
        :param pagination_controls: whether to show the pagination controls (default: ``None`` which shows them if ``pagination`` is provided, *added in version 4.0.0*)
        :param on_select: callback which is invoked when the selection changes
        :param on_pagination_change: callback which is invoked when the pagination changes (*added in version 4.0.0*)
        :return: table element
        """
        rows, columns_from_df = cls._polars_df_to_rows_and_columns(df)
        table = cls(
            rows=rows,
            columns=columns or columns_from_df,
            column_defaults=column_defaults,
            row_key=row_key,
            title=title,
            selection=selection,
            pagination=pagination,
            pagination_controls=pagination_controls,
            on_select=on_select,
            on_pagination_change=on_pagination_change,
        )
        table._use_columns_from_df = columns is None
        return table

    def update_from_pandas(self,
                           df: 'pd.DataFrame', *,
                           clear_selection: bool = True,
                           columns: list[dict] | None = None,
                           column_defaults: dict | None = None) -> None:
        """Update the table from a Pandas DataFrame.

        See ``from_pandas()`` for more information about the conversion of non-serializable columns.

        If ``columns`` is not provided and the columns had been inferred from a DataFrame,
        the columns will be updated to match the new DataFrame.

        :param df: Pandas DataFrame
        :param clear_selection: whether to clear the selection (default: True)
        :param columns: list of column objects (defaults to the columns of the dataframe)
        :param column_defaults: optional default column properties (fills in missing values of existing columns, see ``column_defaults``)
        """
        rows, columns_from_df = self._pandas_df_to_rows_and_columns(df)
        self._update_table(rows, columns_from_df, clear_selection, columns, column_defaults)

    def update_from_polars(self,
                           df: 'pl.DataFrame', *,
                           clear_selection: bool = True,
                           columns: list[dict] | None = None,
                           column_defaults: dict | None = None) -> None:
        """Update the table from a Polars DataFrame.

        See ``from_polars()`` for more information about the conversion of non-serializable columns.

        :param df: Polars DataFrame
        :param clear_selection: whether to clear the selection (default: True)
        :param columns: list of column objects (defaults to the columns of the dataframe)
        :param column_defaults: optional default column properties (fills in missing values of existing columns, see ``column_defaults``)
        """
        rows, columns_from_df = self._polars_df_to_rows_and_columns(df)
        self._update_table(rows, columns_from_df, clear_selection, columns, column_defaults)

    def _update_table(self,
                      rows: list[dict],
                      columns_from_df: list[dict],
                      clear_selection: bool,
                      columns: list[dict] | None,
                      column_defaults: dict | None) -> None:
        """Helper function to update the table."""
        self.rows[:] = rows
        if column_defaults is not None:
            self._column_defaults = column_defaults
        if columns or self._use_columns_from_df:
            self.columns[:] = self._normalize_columns(columns or columns_from_df)
        elif column_defaults is not None:
            self.columns[:] = self._normalize_columns(self.columns)
        if clear_selection:
            self._clear_selection()

    @staticmethod
    def _pandas_df_to_rows_and_columns(df: 'pd.DataFrame') -> tuple[list[dict], list[dict]]:
        rows, columns, labels = helpers.pandas_to_records(df)
        return rows, [{'name': col, 'label': label, 'field': col} for col, label in zip(columns, labels, strict=True)]

    @staticmethod
    def _polars_df_to_rows_and_columns(df: 'pl.DataFrame') -> tuple[list[dict], list[dict]]:
        rows, columns = helpers.polars_to_records(df)
        return rows, [{'name': col, 'label': col, 'field': col} for col in columns]

    @property
    def rows(self) -> list[dict]:
        """List of rows.

        Replacing or editing this list leaves the selection untouched,
        because the rows may only be one page or a filtered part of the data.
        Use ``update_rows`` to replace the rows and clear or keep the selection explicitly.
        """
        return self._props['rows']

    @rows.setter
    def rows(self, value: list[dict]) -> None:
        self._props['rows'] = value

    @property
    def columns(self) -> list[dict]:
        """List of columns."""
        return self._props['columns']

    @columns.setter
    def columns(self, value: list[dict]) -> None:
        columns = self._normalize_columns(value)
        if self._props['columns'] != columns:
            self._props['columns'] = columns

    @property
    def column_defaults(self) -> dict | None:
        """Default column properties.

        Defaults fill in missing values, but never replace existing ones, including those from previous defaults.
        To apply different defaults, set this property and assign the original column definitions to ``columns`` again.
        """
        return self._column_defaults

    @column_defaults.setter
    def column_defaults(self, value: dict | None) -> None:
        self._column_defaults = value
        self.columns = self.columns  # re-normalize columns

    @property
    def row_key(self) -> str:
        """Name of the column containing unique data identifying the row."""
        return self._props['row-key']

    @row_key.setter
    def row_key(self, value: str) -> None:
        self._props['row-key'] = value

    @property
    def selected(self) -> list[dict]:
        """List of selected rows.

        The selection can hold rows that are not part of ``rows`` right now,
        for example after switching to another page of a server-side paginated table
        or after assigning a filtered subset of the rows.
        Use ``update_rows`` if replacing the rows should clear the selection.
        """
        return self._props['selected']

    @selected.setter
    def selected(self, value: list[dict]) -> None:
        self._props['selected'] = value

    @property
    def selection(self) -> Literal[None, 'single', 'multiple']:
        """Selection type.

        *Added in version 2.11.0*
        """
        return None if self._props['selection'] == 'none' else self._props['selection']

    @selection.setter
    def selection(self, value: Literal[None, 'single', 'multiple']) -> None:
        self._props['selection'] = value or 'none'

    def set_selection(self, value: Literal[None, 'single', 'multiple']) -> Self:
        """Set the selection type.

        *Added in version 2.11.0*
        """
        self.selection = value
        return self

    @property
    def pagination(self) -> dict:
        """Pagination object (assigning shows the pagination controls unless ``pagination_controls`` is set)."""
        return self._props['pagination']

    @pagination.setter
    def pagination(self, value: dict) -> None:
        self._props['pagination'] = value
        self._has_pagination = True
        if self._pagination_controls is None:
            self._props['hide-pagination'] = False

    @property
    def pagination_controls(self) -> bool | None:
        """Whether the pagination controls are shown (``None``: shown if the table has pagination)."""
        return self._pagination_controls

    @pagination_controls.setter
    def pagination_controls(self, value: bool | None) -> None:
        self._pagination_controls = value
        self._props['hide-pagination'] = not self._has_pagination if value is None else not value

    @property
    def is_fullscreen(self) -> bool:
        """Whether the table is in fullscreen mode."""
        return self._props['fullscreen']

    @is_fullscreen.setter
    def is_fullscreen(self, value: bool) -> None:
        """Set fullscreen mode."""
        self._props['fullscreen'] = value

    def set_fullscreen(self, value: bool) -> Self:
        """Set fullscreen mode."""
        self.is_fullscreen = value
        return self

    def toggle_fullscreen(self) -> Self:
        """Toggle fullscreen mode."""
        self.is_fullscreen = not self.is_fullscreen
        return self

    def add_rows(self, rows: list[dict]) -> None:
        """Add rows to the table."""
        self.rows.extend(rows)

    def add_row(self, row: dict) -> None:
        """Add a single row to the table."""
        self.add_rows([row])

    def remove_rows(self, rows: list[dict]) -> None:
        """Remove rows from the table."""
        keys = [row[self.row_key] for row in rows]
        self.rows[:] = [row for row in self.rows if row[self.row_key] not in keys]
        self.selected[:] = [row for row in self.selected if row[self.row_key] not in keys]

    def remove_row(self, row: dict) -> None:
        """Remove a single row from the table."""
        self.remove_rows([row])

    def update_rows(self, rows: list[dict], *, clear_selection: bool = True) -> None:
        """Replace the rows of the table.

        :param rows: new list of rows
        :param clear_selection: whether to clear the selection (default: True)
        """
        self.rows[:] = rows
        if clear_selection:
            self._clear_selection()

    def _clear_selection(self) -> None:
        if self.selected is self.rows:
            self.selected = []  # clearing a shared list, e.g. after selecting all rows, would remove the rows as well
        else:
            self.selected.clear()

    async def get_filtered_sorted_rows(self, *, timeout: float = 1) -> list[dict]:
        """Asynchronously return the filtered and sorted rows of the table."""
        return await self.get_computed_prop('filteredSortedRows', timeout=timeout)

    async def get_computed_rows(self, *, timeout: float = 1) -> list[dict]:
        """Asynchronously return the computed rows of the table."""
        return await self.get_computed_prop('computedRows', timeout=timeout)

    async def get_computed_rows_number(self, *, timeout: float = 1) -> int:
        """Asynchronously return the number of computed rows of the table."""
        return await self.get_computed_prop('computedRowsNumber', timeout=timeout)

    class row(Element):

        def __init__(self) -> None:
            """Row Element

            This element is based on Quasar's `QTr <https://quasar.dev/vue-components/table#qtr-api>`_ component.
            """
            super().__init__('q-tr')

    class header(Element, default_classes='nicegui-table-header'):

        def __init__(self, column_name: str | None = None) -> None:
            """Header Element

            This element is based on Quasar's `QTh <https://quasar.dev/vue-components/table#qth-api>`_ component.

            :param column_name: corresponding column to access alignment and other properties (*added in version 3.5.0*)
            """
            super().__init__('q-th')
            if column_name is not None:
                self._props[':props'] = 'props'
                self._props['key'] = column_name

    class cell(Element):

        def __init__(self, column_name: str | None = None) -> None:
            """Cell Element

            This element is based on Quasar's `QTd <https://quasar.dev/vue-components/table#qtd-api>`_ component.

            :param column_name: corresponding column to access alignment and other properties (*added in version 3.5.0*)
            """
            super().__init__('q-td')
            if column_name is not None:
                self._props[':props'] = 'props'
                self._props['key'] = column_name
