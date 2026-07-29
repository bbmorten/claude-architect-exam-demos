"""Audit log — mutable-default-argument bug."""
def append_event(name: str, payload: dict, log: list = []):
    # BUG: mutable default `log=[]` is shared across calls
    log.append({"name": name, "payload": payload})
    return log
