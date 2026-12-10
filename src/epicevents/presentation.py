"""Terminal presentation helpers."""

import click
from rich.console import Console
from rich.table import Table
from rich.text import Text


def show_table(title, columns, rows):
    """Render literal data without interpreting user-provided Rich markup."""
    table = Table(title=title, header_style="bold cyan", expand=True)
    for column in columns:
        table.add_column(column, overflow="fold")
    for row in rows:
        table.add_row(*(Text(str(value)) for value in row))
    Console().print(table)


def success(message):
    Console().print(Text(message, style="green"))


def detail(title, fields):
    show_table(title, ("Field", "Value"), fields)


class TerminalError(click.ClickException):
    """Display application errors on stderr with literal text."""

    def show(self, file=None):
        Console(file=file or click.get_text_stream("stderr")).print(
            Text(f"Error: {self.format_message()}", style="bold red")
        )
