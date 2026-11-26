import json
from sqlite3 import Connection

from turnback.grant_receipts import TurnbackGrantReceipt


def initialize_turnback_grants(connection: Connection) -> None:
    # Grants live in the exit-port store so that a normal departure and a grant
    # arbitrate through the same write transaction, and the exit desk can reject
    # a permitted ticket without reading the entry store.
    connection.execute('''
        CREATE TABLE IF NOT EXISTS turnback_grants (
            session_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            ticket_id TEXT NOT NULL,
            proof TEXT NOT NULL,
            receipt TEXT NOT NULL,
            PRIMARY KEY (session_id, request_id),
            UNIQUE (session_id, ticket_id)
        )
    ''')


def _receipt(row) -> TurnbackGrantReceipt:
    return TurnbackGrantReceipt.from_dict(json.loads(row['receipt']), row['proof'])


class TurnbackGrantLedger:
    def __init__(self, connection: Connection):
        self.connection = connection

    def find_request(self, session_id: str, request_id: str) -> TurnbackGrantReceipt | None:
        row = self.connection.execute('''
            SELECT proof, receipt FROM turnback_grants
            WHERE session_id = ? AND request_id = ?
        ''', (session_id, request_id)).fetchone()
        return None if row is None else _receipt(row)

    def find_ticket(self, session_id: str, ticket_id: str) -> TurnbackGrantReceipt | None:
        row = self.connection.execute('''
            SELECT proof, receipt FROM turnback_grants
            WHERE session_id = ? AND ticket_id = ?
        ''', (session_id, ticket_id)).fetchone()
        return None if row is None else _receipt(row)

    def record_grant(self, session_id: str, receipt: TurnbackGrantReceipt) -> None:
        self.connection.execute('''
            INSERT INTO turnback_grants (session_id, request_id, ticket_id, proof, receipt)
            VALUES (?, ?, ?, ?, ?)
        ''', (
            session_id, receipt.request_id, receipt.ticket_id, receipt.presented_proof,
            json.dumps(receipt.as_dict(), separators=(',', ':')),
        ))
