import json
from sqlite3 import Connection

from departure.receipts import DepartureReceipt


def initialize_turnback_departures(connection: Connection) -> None:
    # Actual departures handled at the original entrance are kept in the
    # entry-port store.  Every session has a single entrance gate, so its
    # sequence is that physical gate's own per-session sequence, independent
    # from the designated-exit gate sequence in the exit store.
    connection.execute('''
        CREATE TABLE IF NOT EXISTS turnback_departures (
            session_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            ticket_id TEXT NOT NULL,
            sequence INTEGER NOT NULL CHECK (sequence > 0),
            permit TEXT NOT NULL,
            receipt TEXT NOT NULL,
            PRIMARY KEY (session_id, request_id),
            UNIQUE (session_id, ticket_id),
            UNIQUE (session_id, sequence)
        )
    ''')


def _receipt(row) -> DepartureReceipt:
    return DepartureReceipt.from_dict(json.loads(row['receipt']), row['permit'])


class TurnbackDepartureLedger:
    def __init__(self, connection: Connection):
        self.connection = connection

    def find_request(self, session_id: str, request_id: str) -> DepartureReceipt | None:
        row = self.connection.execute('''
            SELECT permit, receipt FROM turnback_departures
            WHERE session_id = ? AND request_id = ?
        ''', (session_id, request_id)).fetchone()
        return None if row is None else _receipt(row)

    def find_ticket(self, session_id: str, ticket_id: str) -> DepartureReceipt | None:
        row = self.connection.execute('''
            SELECT permit, receipt FROM turnback_departures
            WHERE session_id = ? AND ticket_id = ?
        ''', (session_id, ticket_id)).fetchone()
        return None if row is None else _receipt(row)

    def next_sequence(self, session_id: str) -> int:
        row = self.connection.execute('''
            SELECT COALESCE(MAX(sequence), 0) + 1 AS next_sequence
            FROM turnback_departures WHERE session_id = ?
        ''', (session_id,)).fetchone()
        return row['next_sequence']

    def record_departure(self, receipt: DepartureReceipt) -> None:
        stamp = receipt.stamp
        self.connection.execute('''
            INSERT INTO turnback_departures
                (session_id, request_id, ticket_id, sequence, permit, receipt)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            stamp.session_id, receipt.request_id, stamp.ticket_id, stamp.exit_sequence,
            receipt.presented_proof, json.dumps(receipt.as_dict(), separators=(',', ':')),
        ))

    def list_departures(self, session_id: str) -> tuple[DepartureReceipt, ...]:
        rows = self.connection.execute('''
            SELECT permit, receipt FROM turnback_departures
            WHERE session_id = ? ORDER BY sequence
        ''', (session_id,))
        return tuple(_receipt(row) for row in rows)
