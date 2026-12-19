"""Clear TOTP enrollment state within the caller's authorization transaction."""


def clear_two_step(db):
    # Before the first TOTP request, the enrollment schema has not been initialized.
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='two_step_settings'").fetchone() is None:
        return False
    removed = db.execute("DELETE FROM two_step_settings").rowcount
    pending = db.execute("DELETE FROM two_step_setups").rowcount
    db.execute("DELETE FROM two_step_verifications")
    return bool(removed or pending)
