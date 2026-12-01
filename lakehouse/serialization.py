import hashlib
import json


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), default=str) + "\n").encode()


def digest(payload):
    return hashlib.sha256(payload).hexdigest()
