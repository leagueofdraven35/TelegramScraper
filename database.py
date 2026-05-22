import sqlite3
import os
from datetime import datetime
from collections import defaultdict

DB_PATH = os.path.join(os.path.dirname(__file__), "members.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


_CREATE_MEMBERS = """
    CREATE TABLE IF NOT EXISTS members (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER NOT NULL UNIQUE,
        username    TEXT,
        first_name  TEXT,
        last_name   TEXT,
        phone       TEXT,
        source_groups TEXT,
        source_type TEXT DEFAULT 'member_list',
        scraped_at  TEXT
    )
"""

_CREATE_LOGS = """
    CREATE TABLE IF NOT EXISTS scrape_logs (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        group_name    TEXT,
        scraped_count INTEGER,
        total_members INTEGER,
        log_type      TEXT,
        timestamp     TEXT
    )
"""

_CREATE_ADDED_MEMBERS = """
    CREATE TABLE IF NOT EXISTS added_members (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id     INTEGER NOT NULL,
        group_id    INTEGER NOT NULL,
        group_name  TEXT,
        status      TEXT DEFAULT 'success',
        added_at    TEXT,
        UNIQUE(user_id, group_id)
    )
"""


def _get_columns(conn, table):
    c = conn.cursor()
    c.execute(f"PRAGMA table_info({table})")
    return [row[1] for row in c.fetchall()]


def _migrate_old_schema(conn):
    print("[DB] Eski şema tespit edildi, migration başlıyor...")
    c = conn.cursor()

    c.execute("""
        SELECT user_id, username, first_name, last_name, phone,
               source_group, source_type, scraped_at
        FROM members
        ORDER BY user_id, id
    """)
    old_rows = c.fetchall()

    users = defaultdict(list)
    for row in old_rows:
        users[row[0]].append(row)

    c.execute("DROP TABLE IF EXISTS _members_new")
    c.execute("""
        CREATE TABLE _members_new (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL UNIQUE,
            username    TEXT,
            first_name  TEXT,
            last_name   TEXT,
            phone       TEXT,
            source_groups TEXT,
            source_type TEXT DEFAULT 'member_list',
            scraped_at  TEXT
        )
    """)

    for uid, rows in users.items():
        groups = []
        for row in rows:
            grp = row[5]
            if grp and grp not in groups:
                groups.append(grp)

        username   = next((r[1] for r in rows if r[1]), None)
        first_name = next((r[2] for r in rows if r[2]), None)
        last_name  = next((r[3] for r in rows if r[3]), None)
        phone      = next((r[4] for r in rows if r[4]), None)
        src_types  = [r[6] for r in rows]
        source_type = "member_list" if "member_list" in src_types else (src_types[0] if src_types else "message_scan")
        dates = [r[7] for r in rows if r[7]]
        scraped_at = max(dates) if dates else datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        c.execute("""
            INSERT INTO _members_new
                (user_id, username, first_name, last_name, phone, source_groups, source_type, scraped_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (uid, username, first_name, last_name, phone,
              ", ".join(groups), source_type, scraped_at))

    c.execute("DROP TABLE members")
    c.execute("ALTER TABLE _members_new RENAME TO members")
    conn.commit()
    print(f"[DB] Migration tamamlandı: {len(users)} kullanıcı.")


def init_db():
    conn = get_connection()
    cols = _get_columns(conn, "members")

    if not cols:
        conn.execute(_CREATE_MEMBERS)
    elif "source_group" in cols and "source_groups" not in cols:
        _migrate_old_schema(conn)

    conn.execute(_CREATE_LOGS)
    conn.execute(_CREATE_ADDED_MEMBERS)
    conn.commit()
    conn.close()


def upsert_member(user_id, username, first_name, last_name, phone,
                  source_group, source_type="member_list"):
    conn = get_connection()
    c = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    c.execute(
        "SELECT source_groups, source_type FROM members WHERE user_id = ?",
        (user_id,)
    )
    existing = c.fetchone()

    if existing:
        existing_groups_str = existing["source_groups"] or ""
        groups = [g.strip() for g in existing_groups_str.split(",") if g.strip()]
        if source_group and source_group not in groups:
            groups.append(source_group)
        new_groups = ", ".join(groups)

        prev_type = existing["source_type"]
        new_type = "member_list" if prev_type == "member_list" else source_type

        c.execute("""
            UPDATE members SET
                username      = COALESCE(?, username),
                first_name    = COALESCE(?, first_name),
                last_name     = COALESCE(?, last_name),
                phone         = COALESCE(?, phone),
                source_groups = ?,
                source_type   = ?,
                scraped_at    = ?
            WHERE user_id = ?
        """, (username, first_name, last_name, phone,
              new_groups, new_type, now, user_id))
    else:
        c.execute("""
            INSERT INTO members
                (user_id, username, first_name, last_name, phone, source_groups, source_type, scraped_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (user_id, username, first_name, last_name, phone,
              source_group or "", source_type, now))

    conn.commit()
    conn.close()


def add_log(group_name, scraped_count, total_members, log_type):
    conn = get_connection()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("""
        INSERT INTO scrape_logs (group_name, scraped_count, total_members, log_type, timestamp)
        VALUES (?, ?, ?, ?, ?)
    """, (group_name, scraped_count, total_members, log_type, now))
    conn.commit()
    conn.close()


def get_all_members(search=None):
    conn = get_connection()
    c = conn.cursor()
    if search:
        q = f"%{search}%"
        c.execute("""
            SELECT * FROM members
            WHERE lower(username)   LIKE lower(?)
               OR lower(first_name) LIKE lower(?)
               OR lower(last_name)  LIKE lower(?)
               OR CAST(user_id AS TEXT) LIKE ?
            ORDER BY scraped_at DESC
        """, (q, q, q, q))
    else:
        c.execute("SELECT * FROM members ORDER BY scraped_at DESC")
    rows = c.fetchall()
    conn.close()
    return rows


def get_unique_members(search=None):
    return get_all_members(search)


def get_member_count():
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM members")
    count = c.fetchone()[0]
    conn.close()
    return count
def get_members_by_group(group_name):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT * FROM members
        WHERE source_groups = ?
           OR source_groups LIKE ?
           OR source_groups LIKE ?
           OR source_groups LIKE ?
        ORDER BY scraped_at DESC
    """, (group_name, group_name + ", %", "%, " + group_name, "%, " + group_name + ", %"))
    rows = c.fetchall()
    conn.close()
    return rows


def get_all_source_groups():
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT DISTINCT source_groups FROM members")
    rows = c.fetchall()
    conn.close()
    
    groups = set()
    for row in rows:
        val = row["source_groups"]
        if val:
            for g in val.split(","):
                g = g.strip()
                if g:
                    groups.add(g)
    return sorted(list(groups))


def get_unique_member_count():
    return get_member_count()


def get_recent_logs(limit=50):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM scrape_logs ORDER BY id DESC LIMIT ?", (limit,))
    rows = c.fetchall()
    conn.close()
    return rows


def export_to_csv(filepath):
    import csv
    members = get_all_members()
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["#", "user_id", "username", "first_name", "last_name",
                         "phone", "source_groups", "source_type", "scraped_at"])
        for i, m in enumerate(members, 1):
            writer.writerow([i, m["user_id"], m["username"], m["first_name"],
                             m["last_name"], m["phone"], m["source_groups"],
                             m["source_type"], m["scraped_at"]])
    return len(members)


def add_added_member(user_id, group_id, group_name, status="success"):
    conn = get_connection()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        conn.execute("""
            INSERT OR REPLACE INTO added_members (user_id, group_id, group_name, status, added_at)
            VALUES (?, ?, ?, ?, ?)
        """, (user_id, group_id, group_name, status, now))
        conn.commit()
    except Exception as e:
        print(f"[DB] Error in add_added_member: {e}")
    finally:
        conn.close()


def get_added_member_ids(group_id):
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT user_id FROM added_members WHERE group_id = ?", (group_id,))
        rows = c.fetchall()
        return {row["user_id"] for row in rows}
    except Exception as e:
        print(f"[DB] Error in get_added_member_ids: {e}")
        return set()
    finally:
        conn.close()

