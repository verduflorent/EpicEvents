"""Interactive presentation layer built on the existing Click commands."""

from dataclasses import dataclass

import click
from rich.console import Console
from rich.panel import Panel
from rich.text import Text


@dataclass(frozen=True)
class Preview:
    command: str
    values: tuple[tuple[str, object], ...] = ()


@dataclass(frozen=True)
class Action:
    label: str
    command: str
    fields: tuple[str, ...] = ()
    roles: tuple[str, ...] = ()
    values: tuple[tuple[str, object], ...] = ()
    previews: tuple[Preview, ...] = ()


MANAGEMENT = ("gestion",)
SALES = ("commercial",)
SUPPORT = ("support",)
MANAGEMENT_SALES = MANAGEMENT + SALES
MANAGEMENT_SUPPORT = MANAGEMENT + SUPPORT

CLIENT_FIELDS = ("name", "email", "phone", "company")
EVENT_FIELDS = ("name", "start", "end", "location", "attendees", "notes")

SECTIONS = {
    "Clients": (
        Action("List clients", "client-list"),
        Action(
            "Client details",
            "client-show",
            ("client_id",),
            previews=(Preview("client-list"),),
        ),
        Action(
            "Clients without a commercial",
            "client-list",
            roles=MANAGEMENT,
            values=(("unassigned", True),),
        ),
        Action(
            "Assign or transfer a client",
            "client-assign",
            ("client_id", "sales_id"),
            MANAGEMENT,
            previews=(
                Preview("client-list"),
                Preview("employee-list", (("department", "commercial"),)),
            ),
        ),
        Action("Create client", "client-create", CLIENT_FIELDS, SALES),
        Action(
            "Update client",
            "client-update",
            ("client_id",) + CLIENT_FIELDS,
            SALES,
            previews=(Preview("client-list"),),
        ),
    ),
    "Contracts": (
        Action("List contracts", "contract-list"),
        Action(
            "Contract details",
            "contract-show",
            ("contract_id",),
            previews=(Preview("contract-list"),),
        ),
        Action(
            "Create contract",
            "contract-create",
            ("client_id", "total", "remaining", "signed"),
            MANAGEMENT,
            previews=(Preview("client-list"),),
        ),
        Action(
            "Update contract amounts",
            "contract-update",
            ("contract_id", "total", "remaining"),
            MANAGEMENT_SALES,
            previews=(Preview("contract-list"),),
        ),
        Action(
            "Sign contract",
            "contract-update",
            ("contract_id",),
            MANAGEMENT_SALES,
            (("signed", True),),
            (Preview("contract-list"),),
        ),
        Action(
            "Mark contract unsigned",
            "contract-update",
            ("contract_id",),
            MANAGEMENT_SALES,
            (("signed", False),),
            (Preview("contract-list"),),
        ),
        Action(
            "Unsigned contracts",
            "contract-list",
            roles=SALES,
            values=(("unsigned", True),),
        ),
        Action(
            "Unpaid contracts",
            "contract-list",
            roles=SALES,
            values=(("unpaid", True),),
        ),
    ),
    "Events": (
        Action("List events", "event-list"),
        Action(
            "Event details",
            "event-show",
            ("event_id",),
            previews=(Preview("event-list"),),
        ),
        Action(
            "Create event",
            "event-create",
            ("contract_id",) + EVENT_FIELDS,
            SALES,
            previews=(Preview("contract-list"),),
        ),
        Action(
            "Update event details",
            "event-update",
            ("event_id",) + EVENT_FIELDS,
            MANAGEMENT_SUPPORT,
            previews=(Preview("event-list"),),
        ),
        Action(
            "Events without support",
            "event-list",
            roles=MANAGEMENT,
            values=(("unassigned", True),),
        ),
        Action(
            "Assign support",
            "event-update",
            ("event_id", "support_id"),
            MANAGEMENT,
            previews=(
                Preview("event-list"),
                Preview("employee-list", (("department", "support"),)),
            ),
        ),
        Action(
            "Remove support assignment",
            "event-update",
            ("event_id",),
            MANAGEMENT,
            values=(("unassign", True),),
            previews=(Preview("event-list"),),
        ),
        Action(
            "My assigned events",
            "event-list",
            roles=SUPPORT,
            values=(("assigned_to_me", True),),
        ),
    ),
    "Collaborators": (
        Action("List collaborators", "employee-list", roles=MANAGEMENT),
        Action(
            "Create collaborator",
            "employee-create",
            ("name", "email", "department"),
            MANAGEMENT,
        ),
        Action(
            "Update collaborator",
            "employee-update",
            ("employee_id", "name", "email", "department"),
            MANAGEMENT,
            previews=(Preview("employee-list"),),
        ),
        Action(
            "Delete collaborator",
            "employee-delete",
            ("employee_id",),
            MANAGEMENT,
            previews=(Preview("employee-list"),),
        ),
    ),
}

LABELS = {
    "client_id": "Client ID",
    "contract_id": "Contract ID",
    "event_id": "Event ID",
    "employee_id": "Collaborator ID",
    "sales_id": "New commercial ID",
    "support_id": "Support collaborator ID",
    "name": "Name",
    "email": "Email",
    "phone": "Phone",
    "company": "Company",
    "total": "Total amount",
    "remaining": "Remaining amount",
    "department": "Department (gestion/commercial/support)",
    "signed": "Already signed?",
    "start": "Start (UTC, YYYY-MM-DDTHH:MM:SS)",
    "end": "End (UTC, YYYY-MM-DDTHH:MM:SS)",
    "location": "Location",
    "attendees": "Number of attendees",
    "notes": "Notes",
}


def _available(section, role):
    return [
        action
        for action in SECTIONS[section]
        if not action.roles or role in action.roles
    ]


def _choose(title, labels, back):
    lines = [f"{index}. {label}" for index, label in enumerate(labels, 1)]
    lines.append(f"0. {back}")
    Console().print(
        Panel(
            Text("\n".join(lines)), title=Text(title), border_style="cyan", expand=False
        )
    )
    return click.prompt("Choice", type=click.IntRange(0, len(labels)))


def _command(ctx, name):
    """Retrieve a registered command rather than duplicating business logic."""
    return ctx.parent.command.get_command(ctx.parent, name)


def _ask(ctx, command, name):
    param = next(param for param in command.params if param.name == name)
    label = LABELS[name]
    if name == "signed":
        return click.confirm(label, default=False)
    if param.required or command.name == "login":
        return click.prompt(label, type=param.type)

    hint = "blank to keep" if command.name.endswith("-update") else "optional"
    if name == "notes" and command.name == "event-update":
        hint += ", - to clear"
    while True:
        raw = click.prompt(f"{label} ({hint})", default="", show_default=False)
        if not raw:
            return None
        if name == "notes" and command.name == "event-update" and raw == "-":
            return ""
        try:
            return param.type.convert(raw, param, ctx)
        except click.BadParameter as error:
            click.echo(f"Invalid value: {error.format_message()}")


def _execute(ctx, action):
    """Use Click's command callback and default values for every menu action."""
    try:
        for preview in action.previews:
            # List callbacks return False when no record can be selected.
            if (
                ctx.invoke(_command(ctx, preview.command), **dict(preview.values))
                is False
            ):
                return
        command = _command(ctx, action.command)
        values = dict(action.values)
        for name in action.fields:
            values[name] = _ask(ctx, command, name)
        if action.command.endswith("-update") and not action.values:
            changed = any(
                values.get(param.name) is not None
                for param in command.params
                if isinstance(param, click.Option)
            )
            if not changed:
                click.echo("No changes requested.")
                return
        ctx.invoke(command, **values)
    except click.Abort:
        click.echo("Action cancelled.")
    except click.ClickException as error:
        # Existing callbacks already sanitize technical and permission errors.
        error.show()


def run_menu(ctx, identity):
    """Navigate while resolving the current session and role on each iteration."""
    section = None
    try:
        while True:
            account = identity()
            if account is None:
                section = None
                if _choose("Epic Events CRM", ["Login"], "Exit") == 0:
                    break
                _execute(ctx, Action("Login", "login", ("email",)))
                continue

            name, role = account
            heading = f"Epic Events | {name} ({role})"
            available_sections = [item for item in SECTIONS if _available(item, role)]
            if section not in available_sections:
                section = None

            if section is None:
                labels = available_sections + ["Logout"]
                choice = _choose(heading, labels, "Exit (keep session)")
                if choice == 0:
                    break
                selected = labels[choice - 1]
                if selected == "Logout":
                    _execute(ctx, Action("Logout", "logout"))
                else:
                    section = selected
            else:
                actions = _available(section, role)
                choice = _choose(
                    f"{heading} | {section}",
                    [action.label for action in actions],
                    "Back",
                )
                if choice == 0:
                    section = None
                else:
                    _execute(ctx, actions[choice - 1])
    except click.Abort:
        pass
    click.echo("Menu closed.")
