"""Contract write operations."""

from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session

from epicevents.models import Client, Contract, Employee
from epicevents.permissions import require_owner, require_role


class ContractError(ValueError):
    """Invalid contract data."""


def validate_amounts(total, remaining):
    try:
        total, remaining = Decimal(str(total)), Decimal(str(remaining))
        if (
            not all(
                amount.is_finite()
                and 0 <= amount <= Decimal("9999999999.99")
                and amount == amount.quantize(Decimal("0.01"))
                for amount in (total, remaining)
            )
            or remaining > total
        ):
            raise ContractError("Invalid contract amounts.")
    except (InvalidOperation, ValueError, TypeError):
        raise ContractError("Invalid contract amounts.") from None
    return total, remaining


def create_contract(
    session: Session,
    actor: Employee,
    client_id: int,
    *,
    total_amount: Decimal,
    remaining_amount: Decimal,
    is_signed: bool = False,
) -> Contract:
    require_role(actor, "gestion")
    client = session.get(Client, client_id)
    if client is None:
        raise ContractError("Client not found.")
    total, remaining = validate_amounts(total_amount, remaining_amount)
    contract = Contract(
        client_id=client.id,
        sales_contact_id=client.sales_contact_id,
        total_amount=total,
        remaining_amount=remaining,
        is_signed=is_signed,
    )
    session.add(contract)
    session.flush()
    return contract


def update_contract(
    session: Session,
    actor: Employee,
    contract_id: int,
    *,
    total_amount: Decimal | None = None,
    remaining_amount: Decimal | None = None,
    is_signed: bool | None = None,
) -> Contract:
    require_role(actor, "gestion", "commercial")
    contract = session.get(Contract, contract_id)
    if contract is None:
        raise ContractError("Contract not found.")
    if actor.department.name == "commercial":
        require_owner(actor, contract.client.sales_contact_id, "commercial")
    total, remaining = validate_amounts(
        contract.total_amount if total_amount is None else total_amount,
        contract.remaining_amount if remaining_amount is None else remaining_amount,
    )
    contract.total_amount = total
    contract.remaining_amount = remaining
    if is_signed is not None:
        contract.is_signed = is_signed
    session.flush()
    return contract
