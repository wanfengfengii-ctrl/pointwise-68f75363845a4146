import base64
from dataclasses import dataclass
import hmac
import json


PERMIT_KIND = 'qinghe-turnback-permit-v1'


class InvalidPermit(ValueError):
    pass


@dataclass(frozen=True)
class TurnbackPermit:
    session_id: str
    ticket_id: str
    entrance: str


def build_turnback_permit(*, session_id: str, ticket_id: str, entrance: str, key: bytes) -> str:
    claims = {
        'kind': PERMIT_KIND,
        'session_id': session_id,
        'ticket_id': ticket_id,
        'entrance': entrance,
    }
    raw = json.dumps(claims, sort_keys=True, separators=(',', ':')).encode('ascii')
    payload = base64.urlsafe_b64encode(raw)
    signature = hmac.digest(key, payload, 'sha256').hex()
    return f'{payload.decode("ascii")}.{signature}'


def verify_turnback_permit(permit: str, key: bytes) -> TurnbackPermit:
    try:
        payload, signature = permit.encode('ascii').split(b'.')
    except (ValueError, UnicodeEncodeError) as error:
        raise InvalidPermit('invalid_turnback_permit') from error

    expected = hmac.digest(key, payload, 'sha256').hex().encode('ascii')
    if not hmac.compare_digest(signature, expected):
        raise InvalidPermit('invalid_turnback_permit')
    try:
        raw = base64.b64decode(payload, altchars=b'-_', validate=True)
        claims = json.loads(raw)
        if not isinstance(claims, dict) or claims.get('kind') != PERMIT_KIND:
            raise InvalidPermit('invalid_turnback_permit')
        session_id = claims['session_id']
        ticket_id = claims['ticket_id']
        entrance = claims['entrance']
        if not all(isinstance(value, str) for value in (session_id, ticket_id, entrance)):
            raise InvalidPermit('invalid_turnback_permit')
    except (ValueError, TypeError, KeyError) as error:
        raise InvalidPermit('invalid_turnback_permit') from error
    return TurnbackPermit(session_id, ticket_id, entrance)
