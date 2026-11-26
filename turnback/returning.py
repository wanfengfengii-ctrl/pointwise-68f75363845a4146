from departure.receipts import DepartureReceipt, resolve_departure_replay
from departure.stamping import ExitStamp
from session.storage import PortDatabases, write_transaction
from turnback.conflicts import TurnbackConflict
from turnback.departure_ledger import TurnbackDepartureLedger
from turnback.permits import InvalidPermit, verify_turnback_permit


def register_turnback_departure(
    databases: PortDatabases, key: bytes, *,
    session_id: str, gate: str, request_id: str, permit: str,
) -> DepartureReceipt:
    # Redemption only needs the entry-port store plus the key: the permit is a
    # self-contained signed fact, so the original exit store may be unavailable.
    with databases.open_entry(writable=True) as connection:
        with write_transaction(connection):
            ledger = TurnbackDepartureLedger(connection)
            original = ledger.find_request(session_id, request_id)
            if original is not None:
                # Same request number with another gate/permit is a conflict;
                # identical parameters return the stored first execution.
                return resolve_departure_replay(original, gate, permit)

            try:
                claims = verify_turnback_permit(permit, key)
            except InvalidPermit as error:
                raise TurnbackConflict('invalid_turnback_permit') from error

            if claims.session_id != session_id:
                raise TurnbackConflict('wrong_permit_session')
            if claims.entrance != gate:
                raise TurnbackConflict('wrong_turnback_gate')

            if ledger.find_ticket(session_id, claims.ticket_id) is not None:
                raise TurnbackConflict('ticket_already_departed')

            sequence = ledger.next_sequence(session_id)
            stamp = ExitStamp(session_id, claims.ticket_id, gate, sequence)
            receipt = DepartureReceipt(request_id, stamp, permit)
            ledger.record_departure(receipt)
    return receipt
