from admission.tickets import InvalidTicketProof, verify_ticket_proof
from departure.ledger import DepartureLedger
from session.storage import PortDatabases, write_transaction
from turnback.conflicts import TurnbackConflict
from turnback.grant_ledger import TurnbackGrantLedger
from turnback.grant_receipts import TurnbackGrantReceipt, resolve_grant_replay
from turnback.permits import build_turnback_permit


def grant_turnback(
    databases: PortDatabases, key: bytes, *,
    session_id: str, request_id: str, proof: str,
) -> TurnbackGrantReceipt:
    # All arbitration facts live in the exit store: normal departures and
    # grants share its write lock and uniqueness constraints.
    with databases.open_exit(writable=True) as connection:
        with write_transaction(connection):
            grants = TurnbackGrantLedger(connection)
            original = grants.find_request(session_id, request_id)
            if original is not None:
                return resolve_grant_replay(original, proof)

            try:
                ticket = verify_ticket_proof(proof, key)
            except InvalidTicketProof as error:
                raise TurnbackConflict('invalid_ticket_proof') from error
            if ticket.session_id != session_id:
                raise TurnbackConflict('wrong_ticket_session')

            departures = DepartureLedger(connection)
            if departures.find_exit(session_id, ticket.ticket_id) is not None:
                # The west port has already recorded the actual departure.
                raise TurnbackConflict('ticket_already_departed')
            if grants.find_ticket(session_id, ticket.ticket_id) is not None:
                # Every original ticket may be granted turnback exactly once.
                raise TurnbackConflict('turnback_already_granted')

            permit = build_turnback_permit(
                session_id=ticket.session_id,
                ticket_id=ticket.ticket_id,
                entrance=ticket.entrance,
                key=key,
            )
            receipt = TurnbackGrantReceipt(request_id, ticket.ticket_id, permit, proof)
            grants.record_grant(session_id, receipt)
    return receipt
