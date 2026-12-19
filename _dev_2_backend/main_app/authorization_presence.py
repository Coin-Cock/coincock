"""Recent activity of distinct clients using the same authorization."""

ACTIVE_SECONDS = 120


class AuthorizationPresence:
    def __init__(self, db):
        self.db = db
        db.executescript("""
            CREATE TABLE IF NOT EXISTS authorization_clients (
                grant_id INTEGER NOT NULL REFERENCES authorizations(id) ON DELETE CASCADE,
                client_id TEXT NOT NULL,
                device TEXT NOT NULL,
                alias TEXT NOT NULL,
                is_primary INTEGER NOT NULL,
                ip TEXT NOT NULL,
                last_used_at INTEGER NOT NULL,
                PRIMARY KEY (grant_id, client_id)
            ) WITHOUT ROWID;
            CREATE INDEX IF NOT EXISTS authorization_clients_recent
                ON authorization_clients(last_used_at, grant_id);
            CREATE INDEX IF NOT EXISTS authorization_clients_by_client
                ON authorization_clients(client_id);
            CREATE TABLE IF NOT EXISTS authorization_client_connections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                grant_id INTEGER NOT NULL,
                client_id TEXT NOT NULL,
                FOREIGN KEY (grant_id, client_id) REFERENCES authorization_clients(grant_id, client_id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS authorization_client_connections_by_client
                ON authorization_client_connections(grant_id, client_id);
        """)

    def knows_client(self, client_id):
        return self.db.execute(
            "SELECT 1 FROM authorization_clients WHERE client_id=? LIMIT 1", (client_id,),
        ).fetchone() is not None

    def observe(self, grant_id, client_id, device, ip, now):
        self.db.execute("""
            INSERT INTO authorization_clients
                (grant_id, client_id, device, alias, is_primary, ip, last_used_at)
            VALUES (?, ?, ?, ?, NOT EXISTS (
                SELECT 1 FROM authorization_clients WHERE grant_id=?
            ), ?, ?)
            ON CONFLICT(grant_id, client_id) DO UPDATE SET
                device=excluded.device, ip=excluded.ip, last_used_at=excluded.last_used_at
        """, (grant_id, client_id, device, device[:32], grant_id, ip, now))

    def report(self, grant_id, client_id, device, ip, now, after):
        known = self.knows_client(client_id)
        self.observe(grant_id, client_id, device, ip, now)
        if not known:
            self.db.execute("""
                INSERT INTO authorization_client_connections (grant_id, client_id) VALUES (?, ?)
            """, (grant_id, client_id))
        latest = self.db.execute("SELECT COALESCE(MAX(id), 0) FROM authorization_client_connections").fetchone()[0]
        connections = [] if after is None else [dict(row) for row in self.db.execute("""
            SELECT events.grant_id, events.client_id, clients.device
            FROM authorization_client_connections AS events
            JOIN authorization_clients AS clients USING (grant_id, client_id)
            WHERE events.id>? AND events.client_id<>?
            ORDER BY events.id
        """, (after, client_id))]
        return {"shared": self.any_shared(now), "cursor": max(latest, after or 0), "connections": connections}

    def any_shared(self, now):
        return self.db.execute("""
            SELECT 1 FROM authorization_clients WHERE last_used_at>?
            GROUP BY grant_id HAVING COUNT(*)>1 LIMIT 1
        """, (now - ACTIVE_SECONDS,)).fetchone() is not None

    def is_shared(self, grant_id, now):
        return self.db.execute("""
            SELECT COUNT(*) FROM authorization_clients WHERE grant_id=? AND last_used_at>?
        """, (grant_id, now - ACTIVE_SECONDS)).fetchone()[0] > 1

    def active_clients(self, now):
        rows = self.db.execute("""
            SELECT clients.grant_id, clients.client_id, clients.device,
                   CASE WHEN clients.is_primary THEN grants.alias ELSE clients.alias END AS alias,
                   clients.ip, clients.last_used_at
            FROM authorization_clients AS clients
            JOIN authorizations AS grants ON grants.id=clients.grant_id
            WHERE clients.last_used_at>?
            ORDER BY clients.grant_id, clients.is_primary DESC, clients.client_id
        """, (now - ACTIVE_SECONDS,))
        clients = {}
        for row in rows:
            client = dict(row)
            clients.setdefault(client.pop("grant_id"), []).append(client)
        return clients

    def client(self, grant_id, client_id):
        row = self.db.execute("""
            SELECT clients.client_id, clients.device,
                   CASE WHEN clients.is_primary THEN grants.alias ELSE clients.alias END AS alias,
                   clients.ip, clients.last_used_at
            FROM authorization_clients AS clients
            JOIN authorizations AS grants ON grants.id=clients.grant_id
            WHERE clients.grant_id=? AND clients.client_id=?
        """, (grant_id, client_id)).fetchone()
        return dict(row) if row is not None else None

    def rename(self, grant_id, client_id, alias):
        row = self.db.execute("""
            SELECT is_primary FROM authorization_clients WHERE grant_id=? AND client_id=?
        """, (grant_id, client_id)).fetchone()
        if row is not None and not row["is_primary"]:
            self.db.execute("""
                UPDATE authorization_clients SET alias=? WHERE grant_id=? AND client_id=?
            """, (alias, grant_id, client_id))
        return row
