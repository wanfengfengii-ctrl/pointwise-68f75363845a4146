from dataclasses import dataclass

from turnback.conflicts import TurnbackConflict


@dataclass(frozen=True)
class TurnbackGrantReceipt:
    """The successful ``POST /turnbacks`` result.

    ``presented_proof`` is retained for same-number replay comparison but is
    deliberately absent from :meth:`as_dict`.
    """

    request_id: str
    ticket_id: str
    permit: str
    presented_proof: str

    def as_dict(self) -> dict:
        return {
            'request_id': self.request_id,
            'ticket_id': self.ticket_id,
            'permit': self.permit,
        }

    @classmethod
    def from_dict(cls, value: dict, proof: str) -> 'TurnbackGrantReceipt':
        return cls(value['request_id'], value['ticket_id'], value['permit'], proof)


def resolve_grant_replay(
    receipt: TurnbackGrantReceipt, proof: str,
) -> TurnbackGrantReceipt:
    if proof != receipt.presented_proof:
        raise TurnbackConflict('turnback_request_conflict')
    return receipt
