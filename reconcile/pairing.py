from dataclasses import dataclass

from admission.receipts import AdmissionReceipt
from departure.receipts import DepartureReceipt
from reconcile.evidence import SessionEvidence


@dataclass(frozen=True)
class PairedVisit:
    admission: AdmissionReceipt
    departure: DepartureReceipt


@dataclass(frozen=True)
class Reconciliation:
    session_id: str
    paired: tuple[PairedVisit, ...]
    pending: tuple[str, ...]


def pair_by_ticket(evidence: SessionEvidence) -> Reconciliation:
    # Actual departures come from both port stores.  Valid flows claim a ticket
    # at most once; setdefault keeps merging deterministic if both stores hold
    # a row for the same passage.
    departures = {}
    for receipt in evidence.departures:
        key = (receipt.stamp.session_id, receipt.stamp.ticket_id)
        departures.setdefault(key, receipt)
    paired = []
    pending = []
    for admission in sorted(evidence.admissions, key=lambda receipt: receipt.ticket.entry_sequence):
        ticket = admission.ticket
        departure = departures.get((evidence.session_id, ticket.ticket_id))
        eligible_gates = {ticket.exit, ticket.entrance}
        if departure is None or departure.stamp.exit not in eligible_gates:
            pending.append(ticket.ticket_id)
        else:
            paired.append(PairedVisit(admission, departure))
    return Reconciliation(evidence.session_id, tuple(paired), tuple(pending))
