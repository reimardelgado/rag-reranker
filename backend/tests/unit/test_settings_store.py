import sqlite3
import threading

import pytest

from backend import settings_store as ss


def store(tmp_path, name="settings.db"):
    return ss.SettingsStore(str(tmp_path / name))


def rows(path, table):
    with sqlite3.connect(path) as conn:
        return conn.execute(f"SELECT * FROM {table}").fetchall()


def test_round_trip_and_unset_is_none(tmp_path):
    s = store(tmp_path)
    assert s.get("web_search.mode") is None
    assert s.effective("web_search.mode") is None
    assert s.set("web_search.mode", "always", actor="admin-token") is True
    assert s.set("web_search.shadow", False, actor="admin-token") is True
    assert s.get("web_search.mode") == "always"
    assert s.get("web_search.shadow") is False
    assert s.effective("web_search.mode") == "always"
    assert s.effective("web_search.shadow") is False


def test_values_are_normalised(tmp_path):
    s = store(tmp_path)
    s.set("web_search.mode", "  OFF ", actor="admin-token")
    assert s.get("web_search.mode") == "off"


def test_registry_knows_hot_web_search_keys():
    assert ss.REGISTRY["web_search.mode"].hot is True
    assert ss.REGISTRY["web_search.shadow"].hot is True


@pytest.mark.parametrize(
    "key, value, error",
    [
        ("web_search.mode", "nunca", ss.InvalidSettingError),
        ("web_search.mode", 3, ss.InvalidSettingError),
        ("web_search.shadow", "true", ss.InvalidSettingError),
        ("web_search.shadow", 1, ss.InvalidSettingError),
        ("web_search.unknown", "x", ss.UnknownSettingError),
    ],
)
def test_rejection_leaves_data_and_audit_unchanged(tmp_path, key, value, error):
    s = store(tmp_path)
    s.set("web_search.mode", "off", actor="admin-token")
    s.set("web_search.shadow", True, actor="admin-token")
    path = str(tmp_path / "settings.db")
    before = (rows(path, "settings"), rows(path, "audit_log"))
    with pytest.raises(error) as excinfo:
        s.set(key, value, actor="admin-token")
    assert key in str(excinfo.value)
    assert (rows(path, "settings"), rows(path, "audit_log")) == before
    assert s.get("web_search.mode") == "off" and s.get("web_search.shadow") is True


def test_unknown_key_on_read_is_rejected(tmp_path):
    with pytest.raises(ss.UnknownSettingError):
        store(tmp_path).get("nada")


@pytest.mark.parametrize("scope", ["", "site:", "Global", "site:a b", "sitio:1"])
def test_invalid_scope_is_rejected(tmp_path, scope):
    s = store(tmp_path)
    with pytest.raises(ss.InvalidSettingError):
        s.set("web_search.mode", "off", actor="admin-token", scope=scope)
    assert s.list_audit(10) == []


def test_site_scope_is_independent_of_global(tmp_path):
    s = store(tmp_path)
    s.set("web_search.mode", "off", actor="admin-token", scope="site:portal-1")
    assert s.get("web_search.mode", scope="site:portal-1") == "off"
    assert s.get("web_search.mode") is None
    assert s.effective("web_search.mode") is None


def test_audit_row_content(tmp_path):
    s = store(tmp_path)
    s.set("web_search.mode", "off", actor="admin-token")
    s.set("web_search.mode", "always", actor="otro")
    audit = s.list_audit(10)
    assert len(audit) == 2
    newest, oldest = audit
    assert (newest["actor"], newest["scope"], newest["key"]) == ("otro", "global", "web_search.mode")
    assert (newest["old_value"], newest["new_value"]) == ("off", "always")
    assert (oldest["old_value"], oldest["new_value"]) == (None, "off")
    assert newest["id"] > oldest["id"] and newest["at"]
    assert len(s.list_audit(1)) == 1
    stored = rows(str(tmp_path / "settings.db"), "settings")
    assert [(r[0], r[1], r[2], r[4]) for r in stored] == [("global", "web_search.mode", '"always"', "otro")]


def test_noop_set_writes_no_audit_row(tmp_path):
    s = store(tmp_path)
    assert s.set("web_search.shadow", True, actor="admin-token") is True
    assert s.set("web_search.shadow", True, actor="admin-token") is False
    s.set("web_search.mode", "fallback", actor="admin-token")
    assert s.set("web_search.mode", "FALLBACK", actor="admin-token") is False
    assert len(s.list_audit(10)) == 2


def test_persists_across_instances_and_schema_is_idempotent(tmp_path):
    store(tmp_path).set("web_search.mode", "off", actor="admin-token")
    again = store(tmp_path)
    assert again.get("web_search.mode") == "off"
    assert rows(str(tmp_path / "settings.db"), "schema_version") == [(ss.SCHEMA_VERSION,)]


def test_schema_has_sites_table(tmp_path):
    store(tmp_path)
    assert ss.SCHEMA_VERSION == 3
    with sqlite3.connect(tmp_path / "settings.db") as conn:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(sites)")]
    assert cols == ["id", "name", "public_key", "allowed_origins", "enabled", "created_at"]


def test_v1_database_is_migrated_once_and_keeps_data(tmp_path):
    path = tmp_path / "settings.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE schema_version (version INTEGER NOT NULL)")
        conn.execute("INSERT INTO schema_version (version) VALUES (1)")
        conn.execute(
            "CREATE TABLE settings (scope TEXT NOT NULL, key TEXT NOT NULL, value_json TEXT NOT NULL, "
            "updated_at TEXT NOT NULL, updated_by TEXT NOT NULL, PRIMARY KEY (scope, key))"
        )
        conn.execute(
            "CREATE TABLE audit_log (id INTEGER PRIMARY KEY, at TEXT, actor TEXT, scope TEXT, "
            "key TEXT, old_value_json TEXT, new_value_json TEXT)"
        )
        conn.execute("INSERT INTO settings VALUES ('global', 'web_search.mode', '\"off\"', 'x', 'a')")
    for _ in range(2):  # idempotent
        s = ss.SettingsStore(str(path))
    assert s.get("web_search.mode") == "off"
    assert rows(str(path), "schema_version") == [(ss.SCHEMA_VERSION,)]
    assert rows(str(path), "sites") == []
    assert rows(str(path), "admin_users") == []
    assert rows(str(path), "admin_sessions") == []


def test_creates_missing_parent_directory(tmp_path):
    s = ss.SettingsStore(str(tmp_path / "a" / "b" / "settings.db"))
    s.set("web_search.mode", "off", actor="admin-token")
    assert (tmp_path / "a" / "b" / "settings.db").exists()


def test_unopenable_path_raises_unavailable(tmp_path):
    blocker = tmp_path / "no-es-un-directorio"
    blocker.write_text("x")
    with pytest.raises(ss.SettingsUnavailableError):
        ss.SettingsStore(str(blocker / "settings.db"))


def test_open_store_fails_safe(tmp_path, caplog):
    import logging

    blocker = tmp_path / "archivo"
    blocker.write_text("x")
    logger = logging.getLogger("test-settings")
    with caplog.at_level(logging.WARNING, logger="test-settings"):
        assert ss.open_store({"SETTINGS_DB_PATH": str(blocker / "s.db")}, logger) is None
    assert "settings" in caplog.text.lower()
    opened = ss.open_store({"SETTINGS_DB_PATH": str(tmp_path / "ok.db")}, logger)
    assert isinstance(opened, ss.SettingsStore)


def test_default_path():
    assert ss.settings_db_path({}) == "/app/data/settings.db"
    assert ss.settings_db_path({"SETTINGS_DB_PATH": " /x/y.db "}) == "/x/y.db"


def test_concurrent_writes_keep_audit_consistent(tmp_path):
    s = store(tmp_path)
    values = ["off", "fallback", "always"] * 10

    def write(value):
        s.set("web_search.mode", value, actor="admin-token")

    threads = [threading.Thread(target=write, args=(v,)) for v in values]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    audit = s.list_audit(100)
    # Every audit row chains from the previous one and the last one matches the stored value.
    chain = list(reversed(audit))
    for previous, current in zip(chain, chain[1:]):
        assert current["old_value"] == previous["new_value"]
    assert audit[0]["new_value"] == s.get("web_search.mode")


# ---------- multi-key writes (admin PATCH, T6a) ----------


def test_set_many_writes_all_keys_in_one_audited_transaction(tmp_path):
    s = store(tmp_path)
    changed = s.set_many({"site.tone": "USTED", "rate_limit.per_minute": 30}, actor="ana")
    assert sorted(changed) == ["rate_limit.per_minute", "site.tone"]
    assert (s.get("site.tone"), s.get("rate_limit.per_minute")) == ("usted", 30)
    assert {(a["actor"], a["key"]) for a in s.list_audit(10)} == {
        ("ana", "site.tone"), ("ana", "rate_limit.per_minute")}
    assert s.set_many({"site.tone": "usted"}, actor="ana") == []
    assert len(s.list_audit(10)) == 2


@pytest.mark.parametrize("changes", [
    {"site.tone": "usted", "rate_limit.per_minute": 999},
    {"site.tone": "usted", "no.existe": 1},
    {"site.tone": "usted", "site.theme": {"preset": "habitual", "colors": {"primary": "#7fb2ff"}}},
])
def test_set_many_rejection_stores_nothing(tmp_path, changes):
    s = store(tmp_path)
    with pytest.raises(ss.SettingsError):
        s.set_many(changes, actor="ana")
    assert rows(str(tmp_path / "settings.db"), "settings") == []
    assert s.list_audit(10) == []


def test_set_many_none_deletes_and_audits(tmp_path):
    s = store(tmp_path)
    s.set("site.tone", "usted", actor="a", scope="site:museo")
    assert s.set_many({"site.tone": None, "site.greeting": None}, actor="ana", scope="site:museo") == ["site.tone"]
    assert s.get("site.tone", scope="site:museo") is None
    latest = s.list_audit(1)[0]
    assert (latest["old_value"], latest["new_value"], latest["actor"]) == ("usted", None, "ana")


def test_validate_changes_restricts_keys(tmp_path):
    with pytest.raises(ss.InvalidSettingError) as exc:
        ss.validate_changes({"web_search.mode": "off"}, allowed=ss.SITE_DEFAULTS)
    assert "web_search.mode" in str(exc.value)
    with pytest.raises(ss.InvalidSettingError):
        ss.validate_changes(["site.tone"])


def test_stored_values_skip_invalid_rows(tmp_path):
    s = store(tmp_path)
    s.set("site.tone", "usted", actor="a")
    s.set("site.greeting", "Hola", actor="a")
    with sqlite3.connect(tmp_path / "settings.db") as conn:
        conn.execute("UPDATE settings SET value_json='no-json' WHERE key='site.greeting'")
    assert s.stored_values("global") == {"site.tone": "usted"}
    assert s.stored_values("site:museo") == {}


def test_list_audit_offset_and_scope(tmp_path):
    s = store(tmp_path)
    s.set("site.tone", "usted", actor="a")
    s.set("site.tone", "tu", actor="a", scope="site:museo")
    s.set("site.tone", "tu", actor="a")
    assert [a["new_value"] for a in s.list_audit(10, offset=1)] == ["tu", "usted"]
    assert [a["scope"] for a in s.list_audit(10, scope="site:museo")] == ["site:museo"]
    assert s.list_audit(1, offset=0, scope="global")[0]["new_value"] == "tu"


def test_corrupt_stored_json_falls_back_to_env(tmp_path):
    """A hand-edited, non-JSON value must not break startup (S10)."""
    import sqlite3 as _sqlite3

    db = tmp_path / "s.db"
    store = ss.SettingsStore(str(db))
    store.set("web_search.mode", "always", actor="a")
    conn = _sqlite3.connect(db)
    conn.execute("UPDATE settings SET value_json='always'")
    conn.commit()
    conn.close()
    assert store.effective("web_search.mode") is None
