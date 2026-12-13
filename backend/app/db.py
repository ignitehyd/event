import json
import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings

_SQLITE_LOCK = threading.RLock()


class DatabaseManager:
    """Unified database adapter for Supabase PostgreSQL (prod) and SQLite (local dev/tests)."""

    def __init__(self) -> None:
        self.use_sqlite = settings.USE_SQLITE
        self.sqlite_path = os.getenv("SQLITE_DB_PATH", "ignite_hyd_dev.db")
        self._pg_pool = None
        self._pg_pool_lock = threading.Lock()
        self._pg_sem = threading.BoundedSemaphore(4)
        if self.use_sqlite:
            self._init_sqlite()

    def _init_sqlite(self) -> None:
        with _SQLITE_LOCK:
            conn = sqlite3.connect(self.sqlite_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            self._create_sqlite_schema(conn)
            self._ensure_sqlite_schema(conn)
            self._seed_sqlite_defaults(conn)
            conn.commit()
            conn.close()

    def _ensure_sqlite_schema(self, conn: sqlite3.Connection) -> None:
        event_columns = {row["name"] for row in conn.execute("PRAGMA table_info(events)")}
        if "setup_confirmed" not in event_columns:
            conn.execute("ALTER TABLE events ADD COLUMN setup_confirmed INTEGER NOT NULL DEFAULT 0")
            setting = conn.execute(
                "SELECT value FROM system_settings WHERE key = 'event_setup_confirmed'"
            ).fetchone()
            if setting:
                try:
                    confirmed = bool(json.loads(setting["value"]).get("confirmed", False))
                except (TypeError, ValueError):
                    confirmed = False
                conn.execute("UPDATE events SET setup_confirmed = ?", (1 if confirmed else 0,))
        if "food_validation_enabled" not in event_columns:
            conn.execute("ALTER TABLE events ADD COLUMN food_validation_enabled INTEGER NOT NULL DEFAULT 1")

        ticket_columns = {row["name"] for row in conn.execute("PRAGMA table_info(tickets)")}
        if "food_claimed" not in ticket_columns:
            conn.execute("ALTER TABLE tickets ADD COLUMN food_claimed INTEGER NOT NULL DEFAULT 0")

        booking_columns = {row["name"] for row in conn.execute("PRAGMA table_info(bookings)")}
        if "email_guest_token_hash" not in booking_columns:
            conn.execute("ALTER TABLE bookings ADD COLUMN email_guest_token_hash TEXT")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS food_checkins (
                id TEXT PRIMARY KEY,
                ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
                event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                validated_by TEXT,
                method TEXT NOT NULL CHECK (method IN ('QR', 'MANUAL')),
                counter TEXT,
                notes TEXT,
                claimed_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS finance_settlements (
                id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL REFERENCES events(id) ON DELETE RESTRICT,
                amount REAL NOT NULL CHECK (amount > 0),
                currency TEXT NOT NULL DEFAULT 'INR',
                settlement_date TEXT NOT NULL,
                reference TEXT NOT NULL,
                notes TEXT,
                created_by TEXT REFERENCES staff_profiles(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                reversed_at TEXT,
                reversed_by TEXT REFERENCES staff_profiles(id) ON DELETE SET NULL,
                reversal_reason TEXT,
                UNIQUE (event_id, reference),
                CHECK (
                    (reversed_at IS NULL AND reversed_by IS NULL AND reversal_reason IS NULL)
                    OR (reversed_at IS NOT NULL AND reversed_by IS NOT NULL AND reversal_reason IS NOT NULL)
                )
            )
            """
        )
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_tickets_booking_unique ON tickets(booking_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_bookings_event_created ON bookings(event_id, created_at DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_gate_checkins_event_scanned ON gate_checkins(event_id, scanned_at DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_food_checkins_event_claimed ON food_checkins(event_id, claimed_at DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_payments_booking_status ON payments(booking_id, status)")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_finance_settlements_event_date ON finance_settlements(event_id, settlement_date DESC, created_at DESC)"
        )

    def _create_sqlite_schema(self, conn: sqlite3.Connection) -> None:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS staff_profiles (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                phone TEXT,
                pin_hash TEXT,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS roles (
                id TEXT PRIMARY KEY,
                name TEXT UNIQUE NOT NULL,
                description TEXT
            );
            CREATE TABLE IF NOT EXISTS user_roles (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES staff_profiles(id) ON DELETE CASCADE,
                role_id TEXT NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, role_id)
            );
            CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                slug TEXT UNIQUE NOT NULL,
                subtitle TEXT,
                description TEXT,
                venue TEXT NOT NULL,
                venue_address TEXT,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                booking_open_at TEXT NOT NULL,
                booking_close_at TEXT NOT NULL,
                total_capacity INTEGER NOT NULL,
                logo_url TEXT,
                banner_url TEXT,
                allow_online INTEGER NOT NULL DEFAULT 1,
                allow_offline INTEGER NOT NULL DEFAULT 1,
                gate_validation_enabled INTEGER NOT NULL DEFAULT 1,
                food_validation_enabled INTEGER NOT NULL DEFAULT 1,
                setup_confirmed INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'PUBLISHED',
                created_by TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS event_managers (
                id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES staff_profiles(id) ON DELETE CASCADE,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(event_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS event_staff_assignments (
                id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES staff_profiles(id) ON DELETE CASCADE,
                role_name TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(event_id, user_id, role_name)
            );
            CREATE TABLE IF NOT EXISTS ticket_categories (
                id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                code TEXT NOT NULL,
                name TEXT NOT NULL,
                description TEXT,
                perks TEXT NOT NULL DEFAULT '[]',
                display_order INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(event_id, code)
            );
            CREATE TABLE IF NOT EXISTS ticket_tiers (
                id TEXT PRIMARY KEY,
                category_id TEXT NOT NULL REFERENCES ticket_categories(id) ON DELETE CASCADE,
                code TEXT NOT NULL,
                name TEXT NOT NULL,
                description TEXT,
                admits_count INTEGER NOT NULL,
                max_per_order INTEGER NOT NULL DEFAULT 10,
                display_order INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(category_id, code)
            );
            CREATE TABLE IF NOT EXISTS tier_pricing_phases (
                id TEXT PRIMARY KEY,
                tier_id TEXT NOT NULL REFERENCES ticket_tiers(id) ON DELETE CASCADE,
                phase_type TEXT NOT NULL,
                price REAL NOT NULL,
                currency TEXT NOT NULL DEFAULT 'INR',
                is_enabled INTEGER NOT NULL DEFAULT 1,
                quota_limit INTEGER,
                sold_count INTEGER NOT NULL DEFAULT 0,
                starts_at TEXT,
                ends_at TEXT,
                access_code_hash TEXT,
                updated_by TEXT,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(tier_id, phase_type)
            );
            CREATE TABLE IF NOT EXISTS price_change_audit (
                id TEXT PRIMARY KEY,
                pricing_phase_id TEXT NOT NULL REFERENCES tier_pricing_phases(id) ON DELETE CASCADE,
                changed_by TEXT,
                old_price REAL,
                new_price REAL,
                old_enabled INTEGER,
                new_enabled INTEGER,
                reason TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS email_otp_verifications (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL,
                otp_hash TEXT NOT NULL,
                purpose TEXT NOT NULL DEFAULT 'BOOKING_CHECKOUT',
                attempts INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 5,
                expires_at TEXT NOT NULL,
                verified_at TEXT,
                verification_token_hash TEXT UNIQUE,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS bookings (
                id TEXT PRIMARY KEY,
                booking_ref TEXT UNIQUE NOT NULL,
                event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                buyer_name TEXT NOT NULL,
                buyer_email TEXT NOT NULL,
                buyer_phone TEXT NOT NULL,
                email_verified_at TEXT,
                subtotal_amount REAL NOT NULL,
                convenience_fee REAL NOT NULL DEFAULT 0,
                total_amount REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING_PAYMENT',
                payment_method TEXT NOT NULL DEFAULT 'ONLINE',
                guest_token_hash TEXT NOT NULL,
                email_guest_token_hash TEXT,
                created_by_staff_id TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS booking_items (
                id TEXT PRIMARY KEY,
                booking_id TEXT NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
                tier_id TEXT NOT NULL REFERENCES ticket_tiers(id),
                pricing_phase_id TEXT NOT NULL REFERENCES tier_pricing_phases(id),
                unit_price REAL NOT NULL,
                quantity INTEGER NOT NULL,
                line_total REAL NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS payments (
                id TEXT PRIMARY KEY,
                booking_id TEXT NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
                gateway TEXT NOT NULL DEFAULT 'RAZORPAY',
                razorpay_order_id TEXT UNIQUE,
                razorpay_payment_id TEXT UNIQUE,
                razorpay_signature TEXT,
                amount REAL NOT NULL,
                currency TEXT NOT NULL DEFAULT 'INR',
                status TEXT NOT NULL DEFAULT 'CREATED',
                idempotency_key TEXT UNIQUE,
                raw_response TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS tickets (
                id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                booking_id TEXT NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
                booking_item_id TEXT,
                tier_id TEXT NOT NULL REFERENCES ticket_tiers(id),
                ticket_code TEXT NOT NULL,
                qr_token TEXT UNIQUE NOT NULL,
                admits_total INTEGER NOT NULL,
                admits_used INTEGER NOT NULL DEFAULT 0,
                food_claimed INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'ISSUED',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(event_id, ticket_code),
                UNIQUE(booking_id)
            );
            CREATE TABLE IF NOT EXISTS gate_checkins (
                id TEXT PRIMARY KEY,
                ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
                event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                headcount_entered INTEGER NOT NULL,
                validated_by TEXT,
                method TEXT NOT NULL,
                gate_location TEXT,
                notes TEXT,
                scanned_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS food_checkins (
                id TEXT PRIMARY KEY,
                ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
                event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                validated_by TEXT,
                method TEXT NOT NULL,
                counter TEXT,
                notes TEXT,
                claimed_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS email_outbox (
                id TEXT PRIMARY KEY,
                booking_id TEXT,
                recipient_email TEXT NOT NULL,
                template_name TEXT NOT NULL,
                subject TEXT NOT NULL,
                payload TEXT NOT NULL DEFAULT '{}',
                status TEXT NOT NULL DEFAULT 'PENDING',
                attempts INTEGER NOT NULL DEFAULT 0,
                last_error TEXT,
                sent_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS system_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_by TEXT,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS audit_logs (
                id TEXT PRIMARY KEY,
                actor_id TEXT,
                action TEXT NOT NULL,
                entity_type TEXT NOT NULL,
                entity_id TEXT,
                metadata TEXT NOT NULL DEFAULT '{}',
                ip_address TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS support_requests (
                id TEXT PRIMARY KEY,
                ticket_number TEXT UNIQUE NOT NULL,
                requester_name TEXT NOT NULL,
                requester_email TEXT NOT NULL,
                requester_phone TEXT,
                booking_ref TEXT,
                category TEXT NOT NULL DEFAULT 'OTHER',
                subject TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'OPEN',
                admin_response TEXT,
                resolved_by TEXT,
                resolved_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

    def _seed_sqlite_defaults(self, conn: sqlite3.Connection) -> None:
        roles = [
            ("SUPER_ADMIN", "Full platform owner"),
            ("ADMIN", "Event & operations administrator"),
            ("EVENT_MANAGER", "Scoped event manager"),
            ("OFFLINE_COLLECTOR", "Authorized offline cash ticket collector"),
            ("GATE_STAFF", "Gate scanner operator"),
            ("FOOD_STAFF", "Food redemption operator"),
        ]
        for rname, rdesc in roles:
            conn.execute(
                "INSERT OR IGNORE INTO roles (id, name, description) VALUES (?, ?, ?)",
                (str(uuid.uuid4()), rname, rdesc),
            )

        defaults = {
            "convenience_fee": json.dumps({"enabled": True, "type": "PERCENTAGE", "value": 2.5}),
            "early_bird_global": json.dumps({"enabled": True, "require_access_code": False}),
            "event_setup_confirmed": json.dumps({"confirmed": False}),
            "branding": json.dumps({"site_name": "IGNITE.HYD", "tagline": "ENHANCE THE EXTRAORDINARY .", "tech_partner": "Rudvay Tech"}),
        }
        for k, v in defaults.items():
            conn.execute(
                "INSERT OR IGNORE INTO system_settings (key, value) VALUES (?, ?)",
                (k, v),
            )

        event_id = "11111111-1111-4111-8111-111111111111"
        conn.execute(
            """
            INSERT OR IGNORE INTO events (
                id, title, slug, subtitle, description, venue, venue_address,
                start_time, end_time, booking_open_at, booking_close_at,
                total_capacity, logo_url, banner_url, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                "IGNITE.HYD 2027",
                "ignite-hyd-nye",
                "Dec 31st • Hyderabad's Biggest New Year's Eve Experience",
                "Ring in the New Year with electrifying live DJ sets, immersive stage production, curated VIP lounges, and midnight pyrotechnics. Enhance The Extraordinary.",
                "Hyderabad Grand Arena, HITEC City",
                "HITEC City Main Road, Madhapur, Hyderabad, Telangana 500081",
                "2026-12-31T19:00:00+05:30",
                "2027-01-01T01:30:00+05:30",
                "2026-12-01T00:00:00+05:30",
                "2026-12-31T23:30:00+05:30",
                5000,
                "/images/ignite-hyd-logo.jpg",
                "/images/ignite-hyd-logo.jpg",
                "PUBLISHED",
            ),
        )

        cats = [
            (
                "22222222-2222-4222-8222-222222222201",
                event_id,
                "VIP",
                "VIP Experience",
                "Elevated front-of-stage lounge access, priority express entry lane, and dedicated hospitality.",
                json.dumps(["Priority Express Gate Entry", "Elevated Front-Stage VIP Zone", "Dedicated Bar & Lounge Access"]),
                1,
            ),
            (
                "22222222-2222-4222-8222-222222222202",
                event_id,
                "STANDARD",
                "Standard Arena",
                "Full access to the main festival arena, live DJ stage, food court, and midnight countdown.",
                json.dumps(["Main Arena & Stage Access", "Midnight Countdown & Visual Show", "Food & Beverage Arena Access"]),
                2,
            ),
        ]
        for c in cats:
            conn.execute(
                "INSERT OR IGNORE INTO ticket_categories (id, event_id, code, name, description, perks, display_order) VALUES (?, ?, ?, ?, ?, ?, ?)",
                c,
            )

        tiers = [
            ("33333333-3333-4333-8333-333333333101", "22222222-2222-4222-8222-222222222201", "SINGLE", "VIP Single Pass", "Admits 1 guest to VIP Zone", 1, 10, 1),
            ("33333333-3333-4333-8333-333333333102", "22222222-2222-4222-8222-222222222201", "COUPLE", "VIP Couple Pass", "Admits 2 guests (1 Master QR)", 2, 5, 2),
            ("33333333-3333-4333-8333-333333333103", "22222222-2222-4222-8222-222222222201", "GROUP_5", "VIP Group of 5", "Admits 5 guests (1 Master QR)", 5, 3, 3),
            ("33333333-3333-4333-8333-333333333201", "22222222-2222-4222-8222-222222222202", "SINGLE", "Standard Single Pass", "Admits 1 guest to Main Arena", 1, 10, 1),
            ("33333333-3333-4333-8333-333333333202", "22222222-2222-4222-8222-222222222202", "COUPLE", "Standard Couple Pass", "Admits 2 guests (1 Master QR)", 2, 5, 2),
            ("33333333-3333-4333-8333-333333333203", "22222222-2222-4222-8222-222222222202", "GROUP_5", "Standard Group of 5", "Admits 5 guests (1 Master QR)", 5, 3, 3),
        ]
        for t in tiers:
            conn.execute(
                "INSERT OR IGNORE INTO ticket_tiers (id, category_id, code, name, description, admits_count, max_per_order, display_order) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                t,
            )

        phases = [
            ("44444444-4444-4444-8444-444444440101", "33333333-3333-4333-8333-333333333101", "EARLY_BIRD", 2499.00, 1, 200),
            ("44444444-4444-4444-8444-444444440102", "33333333-3333-4333-8333-333333333101", "FIXED", 3499.00, 1, None),
            ("44444444-4444-4444-8444-444444440103", "33333333-3333-4333-8333-333333333102", "EARLY_BIRD", 4499.00, 1, 150),
            ("44444444-4444-4444-8444-444444440104", "33333333-3333-4333-8333-333333333102", "FIXED", 5999.00, 1, None),
            ("44444444-4444-4444-8444-444444440105", "33333333-3333-4333-8333-333333333103", "EARLY_BIRD", 10999.00, 1, 50),
            ("44444444-4444-4444-8444-444444440106", "33333333-3333-4333-8333-333333333103", "FIXED", 14999.00, 1, None),
            ("44444444-4444-4444-8444-444444440201", "33333333-3333-4333-8333-333333333201", "EARLY_BIRD", 999.00, 1, 500),
            ("44444444-4444-4444-8444-444444440202", "33333333-3333-4333-8333-333333333201", "FIXED", 1499.00, 1, None),
            ("44444444-4444-4444-8444-444444440203", "33333333-3333-4333-8333-333333333202", "EARLY_BIRD", 1799.00, 1, 300),
            ("44444444-4444-4444-8444-444444440204", "33333333-3333-4333-8333-333333333202", "FIXED", 2699.00, 1, None),
            ("44444444-4444-4444-8444-444444440205", "33333333-3333-4333-8333-333333333203", "EARLY_BIRD", 4299.00, 1, 100),
            ("44444444-4444-4444-8444-444444440206", "33333333-3333-4333-8333-333333333203", "FIXED", 6499.00, 1, None),
        ]
        for p in phases:
            conn.execute(
                "INSERT OR IGNORE INTO tier_pricing_phases (id, tier_id, phase_type, price, is_enabled, quota_limit) VALUES (?, ?, ?, ?, ?, ?)",
                p,
            )

    def _get_pg_pool(self):
        if self._pg_pool is None:
            with self._pg_pool_lock:
                if self._pg_pool is None:
                    import psycopg2.extras
                    import psycopg2.pool

                    if not settings.DATABASE_URL:
                        raise RuntimeError("DATABASE_URL is not configured.")
                    self._pg_pool = psycopg2.pool.ThreadedConnectionPool(
                        minconn=1,
                        maxconn=4,
                        dsn=settings.DATABASE_URL,
                        cursor_factory=psycopg2.extras.RealDictCursor,
                        connect_timeout=10,
                        keepalives=1,
                        keepalives_idle=30,
                        keepalives_interval=10,
                        keepalives_count=5,
                    )
        return self._pg_pool

    def warmup_pool(self) -> None:
        if not self.use_sqlite and settings.DATABASE_URL:
            self._get_pg_pool()

    def _get_pg_conn(self, autocommit: bool = False):
        pool = self._get_pg_pool()
        conn = pool.getconn()
        if conn.closed:
            pool.putconn(conn, close=True)
            conn = pool.getconn()
        if conn.autocommit != autocommit:
            conn.autocommit = autocommit
        return conn

    def _adapt_sql(self, sql: str) -> str:
        if self.use_sqlite:
            return sql.replace("%s", "?")
        return sql

    @contextmanager
    def connection(self):
        if self.use_sqlite:
            with _SQLITE_LOCK:
                conn = sqlite3.connect(self.sqlite_path, check_same_thread=False)
                conn.row_factory = sqlite3.Row
                conn.execute("PRAGMA foreign_keys = ON;")
                try:
                    yield conn
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
                finally:
                    conn.close()
        else:
            import psycopg2

            if not self._pg_sem.acquire(timeout=15):
                raise RuntimeError("Timed out waiting for a database connection.")
            pool = self._get_pg_pool()
            conn = None
            broken = False
            try:
                conn = self._get_pg_conn(autocommit=False)
                yield conn
                conn.commit()
            except (psycopg2.OperationalError, psycopg2.InterfaceError):
                broken = True
                if conn is not None and not conn.closed:
                    try:
                        conn.rollback()
                    except Exception:
                        pass
                raise
            except Exception:
                if conn is not None and not conn.closed:
                    conn.rollback()
                raise
            finally:
                try:
                    if conn is not None:
                        pool.putconn(conn, close=bool(broken or conn.closed))
                finally:
                    self._pg_sem.release()

    @contextmanager
    def read_connection(self):
        if self.use_sqlite:
            with self.connection() as conn:
                yield conn
        else:
            import psycopg2

            if not self._pg_sem.acquire(timeout=15):
                raise RuntimeError("Timed out waiting for a database connection.")
            pool = self._get_pg_pool()
            conn = None
            broken = False
            try:
                conn = self._get_pg_conn(autocommit=True)
                yield conn
            except (psycopg2.OperationalError, psycopg2.InterfaceError):
                broken = True
                raise
            finally:
                try:
                    if conn is not None:
                        if not broken and not conn.closed:
                            try:
                                conn.autocommit = False
                            except Exception:
                                broken = True
                        pool.putconn(conn, close=bool(broken or conn.closed))
                finally:
                    self._pg_sem.release()

    def query_all(self, conn: Any, sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
        q = self._adapt_sql(sql)
        cur = conn.cursor()
        cur.execute(q, params)
        rows = cur.fetchall()
        return [dict(r) for r in rows]

    def query_one(self, conn: Any, sql: str, params: Tuple[Any, ...] = ()) -> Optional[Dict[str, Any]]:
        q = self._adapt_sql(sql)
        cur = conn.cursor()
        cur.execute(q, params)
        row = cur.fetchone()
        return dict(row) if row else None

    def fetch_all(self, sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
        for attempt in range(2):
            try:
                with self.read_connection() as conn:
                    return self.query_all(conn, sql, params)
            except Exception as exc:
                if attempt == 0 and not self.use_sqlite and exc.__class__.__name__ in ("OperationalError", "InterfaceError"):
                    continue
                raise

    def fetch_one(self, sql: str, params: Tuple[Any, ...] = ()) -> Optional[Dict[str, Any]]:
        for attempt in range(2):
            try:
                with self.read_connection() as conn:
                    return self.query_one(conn, sql, params)
            except Exception as exc:
                if attempt == 0 and not self.use_sqlite and exc.__class__.__name__ in ("OperationalError", "InterfaceError"):
                    continue
                raise

    def execute(self, sql: str, params: Tuple[Any, ...] = ()) -> int:
        q = self._adapt_sql(sql)
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute(q, params)
            return cur.rowcount

    def execute_returning_one(self, sql: str, params: Tuple[Any, ...] = ()) -> Optional[Dict[str, Any]]:
        q = self._adapt_sql(sql)
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute(q, params)
            row = cur.fetchone()
            return dict(row) if row else None


db = DatabaseManager()
