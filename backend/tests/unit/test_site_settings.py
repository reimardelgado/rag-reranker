"""Per-site settings (T4, S6): registry keys, validators and precedence.

Scope ``site:<id>`` overrides ``global``, which overrides the code default.
``web_search.enabled`` can only restrict: with the global web search mode
``off`` a site can never turn it on.
"""
import sqlite3

import pytest

from backend import settings_store as ss

SITE_KEYS = (
    "site.display_name",
    "site.greeting",
    "site.suggestions",
    "site.tone",
    "site.theme",
    "chat.sources_display",
    "web_search.enabled",
    "rate_limit.per_minute",
)


CERAMICA = {
    "primary": "#6b2a1e", "on_primary": "#f2e6d6", "header_bg": "#d9b48f",
    "header_text": "#1e1712", "background": "#f2e6d6", "surface": "#e7ccae",
    "text": "#1e1712", "user_bubble": "#6b2a1e", "user_text": "#f2e6d6",
}


def store(tmp_path):
    return ss.SettingsStore(str(tmp_path / "settings.db"))


def rows(path, table):
    with sqlite3.connect(path) as conn:
        return conn.execute(f"SELECT * FROM {table}").fetchall()


def test_site_keys_are_registered_and_hot():
    for key in SITE_KEYS:
        assert key in ss.REGISTRY, key
        assert ss.REGISTRY[key].hot is True, key


def test_defaults_without_any_stored_value(tmp_path):
    cfg = store(tmp_path).effective_site_config("portal-a")
    assert cfg == {
        "site.display_name": "Asistente Íbero UJA",
        "site.greeting": ss.SITE_DEFAULTS["site.greeting"],
        "site.suggestions": [],
        "site.tone": "tu",
        "site.theme": {"preset": "ceramica", "colors": CERAMICA,
                       "logo_url": "", "position": "bottom-right"},
        "chat.sources_display": ss.SITE_DEFAULTS["chat.sources_display"],
        "web_search.enabled": True,
        "rate_limit.per_minute": 20,
    }


def test_defaults_are_not_shared_mutable_state(tmp_path):
    s = store(tmp_path)
    first = s.effective_site_config("portal-a")
    first["site.suggestions"].append("mutado")
    first["site.theme"]["colors"]["primary"] = "#000000"
    again = s.effective_site_config("portal-a")
    assert again["site.suggestions"] == []
    assert again["site.theme"]["colors"] == CERAMICA
    assert ss.PRESET_COLORS["ceramica"] == CERAMICA


def test_precedence_site_over_global_over_default(tmp_path):
    s = store(tmp_path)
    s.set("site.display_name", "Global", actor="a")
    s.set("site.tone", "usted", actor="a")
    s.set("site.display_name", "Portal A", actor="a", scope="site:portal-a")
    a = s.effective_site_config("portal-a")
    b = s.effective_site_config("portal-b")
    assert a["site.display_name"] == "Portal A"
    assert a["site.tone"] == "usted"  # inherited from global
    assert b["site.display_name"] == "Global"
    assert a["rate_limit.per_minute"] == 20  # code default


def test_invalid_stored_value_falls_back_to_next_level(tmp_path):
    s = store(tmp_path)
    s.set("site.tone", "usted", actor="a")
    s.set("site.tone", "tu", actor="a", scope="site:portal-a")
    with sqlite3.connect(tmp_path / "settings.db") as conn:
        conn.execute("UPDATE settings SET value_json='\"vos\"' WHERE scope='site:portal-a'")
    assert s.effective_site_config("portal-a")["site.tone"] == "usted"
    with sqlite3.connect(tmp_path / "settings.db") as conn:
        conn.execute("UPDATE settings SET value_json='no-json' WHERE scope='global'")
    assert s.effective_site_config("portal-a")["site.tone"] == "tu"


@pytest.mark.parametrize("site_value, global_value, global_mode, expected", [
    (None, None, None, True),
    (False, None, None, False),
    (True, False, None, True),   # a site may re-enable over a global *setting*
    (None, False, None, False),
    (True, None, "off", False),  # ...but never over the global mode off
    (None, None, "off", False),
    (True, None, "fallback", True),
    (True, None, "always", True),
    (False, None, "always", False),
])
def test_web_search_enabled_only_restricts(tmp_path, site_value, global_value, global_mode,
                                            expected):
    s = store(tmp_path)
    if site_value is not None:
        s.set("web_search.enabled", site_value, actor="a", scope="site:portal-a")
    if global_value is not None:
        s.set("web_search.enabled", global_value, actor="a")
    cfg = s.effective_site_config("portal-a", global_web_mode=global_mode)
    assert cfg["web_search.enabled"] is expected


@pytest.mark.parametrize("key, value, normalised", [
    ("site.display_name", "  Portal  ", "Portal"),
    ("site.display_name", "x" * 60, "x" * 60),
    ("site.greeting", "", ""),
    ("site.greeting", "h" * 300, "h" * 300),
    ("site.suggestions", [], []),
    ("site.suggestions", [" ¿Qué es un oppidum? ", "b", "c", "d"], ["¿Qué es un oppidum?", "b", "c", "d"]),
    ("site.suggestions", ["s" * 120], ["s" * 120]),
    ("site.tone", "USTED", "usted"),
    ("site.tone", "tu", "tu"),
    ("site.theme", {"primary": "#1E3A5F", "logo_url": "https://uja.es/logo.png", "position": "bottom-left"},
     {"preset": "ceramica", "colors": {"primary": "#1e3a5f"}, "logo_url": "https://uja.es/logo.png",
      "position": "bottom-left"}),
    ("site.theme", {"primary": "#123456"},
     {"preset": "ceramica", "colors": {"primary": "#123456"}, "logo_url": "", "position": "bottom-right"}),
    ("site.theme", {"preset": " Cuaderno "},
     {"preset": "cuaderno", "colors": {}, "logo_url": "", "position": "bottom-right"}),
    ("site.theme", {"preset": "habitual"},
     {"preset": "habitual", "colors": {}, "logo_url": "", "position": "bottom-right"}),
    ("site.theme", {"preset": "ceramica"},
     {"preset": "ceramica", "colors": {}, "logo_url": "", "position": "bottom-right"}),
    ("chat.sources_display", "List", "list"),
    ("chat.sources_display", "hidden", "hidden"),
    ("chat.sources_display", "collapsed", "collapsed"),
    ("web_search.enabled", False, False),
    ("rate_limit.per_minute", 1, 1),
    ("rate_limit.per_minute", 120, 120),
])
def test_validators_accept_and_normalise(tmp_path, key, value, normalised):
    s = store(tmp_path)
    s.set(key, value, actor="a", scope="site:portal-a")
    assert s.get(key, scope="site:portal-a") == normalised


@pytest.mark.parametrize("key, value", [
    ("site.display_name", ""),
    ("site.display_name", "   "),
    ("site.display_name", "x" * 61),
    ("site.display_name", 5),
    ("site.greeting", "h" * 301),
    ("site.greeting", None),
    ("site.suggestions", ["a", "b", "c", "d", "e"]),
    ("site.suggestions", ["s" * 121]),
    ("site.suggestions", [""]),
    ("site.suggestions", "una"),
    ("site.suggestions", [3]),
    ("site.tone", "vos"),
    ("site.theme", "azul"),
    ("site.theme", {"primary": "azul"}),
    ("site.theme", {"primary": "#12345"}),
    ("site.theme", {"colors": "azul"}),
    ("site.theme", {"colors": {"primary": "#12345"}}),
    ("site.theme", {"colors": {"primary": "#GGGGGG"}}),
    ("site.theme", {"colors": {"text": "black"}}),
    ("site.theme", {"colors": {"text": "#000"}}),
    ("site.theme", {"colors": {"text": 0}}),
    ("site.theme", {"colors": {"accent": "#000000"}}),
    ("site.theme", {"primary": "#123456", "colors": {"primary": "#654321"}}),
    ("site.theme", {"logo_url": "http://uja.es/logo.png"}),
    ("site.theme", {"logo_url": "javascript:alert(1)"}),
    ("site.theme", {"logo_url": "https://"}),
    ("site.theme", {"logo_url": "https://uja.es/a b.png"}),
    ("site.theme", {"position": "top-left"}),
    ("site.theme", {"color": "#123456"}),
    ("site.theme", {"preset": "oscuro"}),
    ("site.theme", {"preset": ""}),
    ("site.theme", {"preset": None}),
    ("site.theme", {"preset": "cerámica"}),
    ("chat.sources_display", "todo"),
    ("web_search.enabled", "true"),
    ("web_search.enabled", 1),
    ("rate_limit.per_minute", 0),
    ("rate_limit.per_minute", 121),
    ("rate_limit.per_minute", True),
    ("rate_limit.per_minute", "20"),
    ("rate_limit.per_minute", 2.5),
])
def test_validators_reject_and_leave_db_unchanged(tmp_path, key, value):
    s = store(tmp_path)
    s.set("site.tone", "usted", actor="a", scope="site:portal-a")
    path = str(tmp_path / "settings.db")
    before = (rows(path, "settings"), rows(path, "audit_log"))
    with pytest.raises(ss.InvalidSettingError) as excinfo:
        s.set(key, value, actor="a", scope="site:portal-a")
    assert key in str(excinfo.value)
    assert (rows(path, "settings"), rows(path, "audit_log")) == before


def test_site_setting_changes_are_audited_with_site_scope(tmp_path):
    s = store(tmp_path)
    s.set("site.greeting", "Hola", actor="admin", scope="site:portal-a")
    (row,) = s.list_audit(10)
    assert (row["actor"], row["scope"], row["key"], row["old_value"], row["new_value"]) == (
        "admin", "site:portal-a", "site.greeting", None, "Hola"
    )


def test_invalid_site_id_in_resolver_is_rejected(tmp_path):
    with pytest.raises(ss.InvalidSettingError):
        store(tmp_path).effective_site_config("a b")


def test_theme_presets_and_default():
    assert ss.THEME_PRESETS == ("ceramica", "cuaderno", "habitual")
    assert ss.SITE_DEFAULTS["site.theme"]["preset"] == "ceramica"


def test_theme_preset_per_site_override(tmp_path):
    s = store(tmp_path)
    s.set("site.theme", {"preset": "habitual"}, actor="a")
    s.set("site.theme", {"preset": "cuaderno", "position": "bottom-left"}, actor="a",
          scope="site:portal-a")
    assert s.effective_site_config("portal-a")["site.theme"]["preset"] == "cuaderno"
    assert s.effective_site_config("portal-a")["site.theme"]["position"] == "bottom-left"
    assert s.effective_site_config("portal-b")["site.theme"]["preset"] == "habitual"


def test_invalid_theme_preset_changes_nothing(tmp_path):
    s = store(tmp_path)
    s.set("site.theme", {"preset": "cuaderno"}, actor="a", scope="site:portal-a")
    path = str(tmp_path / "settings.db")
    before = (rows(path, "settings"), rows(path, "audit_log"))
    with pytest.raises(ss.InvalidSettingError) as excinfo:
        s.set("site.theme", {"preset": "neon"}, actor="a", scope="site:portal-a")
    assert "site.theme" in str(excinfo.value) and "ceramica" in str(excinfo.value)
    assert (rows(path, "settings"), rows(path, "audit_log")) == before
    assert s.effective_site_config("portal-a")["site.theme"]["preset"] == "cuaderno"


# ------------------------------------------------------------ theme colours


def test_every_preset_defines_all_colours_and_passes_aa():
    for preset in ss.THEME_PRESETS:
        palette = ss.PRESET_COLORS[preset]
        assert set(palette) == set(ss.COLOR_KEYS), preset
        for fg, bg in ss.CONTRAST_PAIRS:
            assert ss.contrast_ratio(palette[fg], palette[bg]) >= 4.5, (preset, fg, bg)


def test_contrast_ratio_reference_values():
    assert round(ss.contrast_ratio("#000000", "#FFFFFF"), 2) == 21.0
    assert ss.contrast_ratio("#777777", "#777777") == 1.0
    assert round(ss.contrast_ratio("#2563eb", "#ffffff"), 2) == 5.17


def test_valid_colour_override_is_merged_over_the_preset(tmp_path):
    s = store(tmp_path)
    colors = {
        "primary": "#004B87", "on_primary": "#FFFFFF", "header_bg": "#00213F",
        "header_text": "#F5F5F5", "background": "#FFFFFF", "surface": "#EEF2F7",
        "text": "#1A1A1A", "user_bubble": "#004B87", "user_text": "#FFFFFF",
    }
    s.set("site.theme", {"preset": "habitual", "colors": colors}, actor="a", scope="site:portal-a")
    stored = s.get("site.theme", scope="site:portal-a")
    assert stored["colors"] == {k: v.lower() for k, v in colors.items()}
    assert s.effective_site_config("portal-a")["site.theme"]["colors"] == stored["colors"]


def test_preset_fallback_fills_missing_colours(tmp_path):
    s = store(tmp_path)
    s.set("site.theme", {"preset": "cuaderno", "colors": {"surface": "#FFFFFF"}}, actor="a",
          scope="site:portal-a")
    assert s.get("site.theme", scope="site:portal-a")["colors"] == {"surface": "#ffffff"}
    colors = s.effective_site_config("portal-a")["site.theme"]["colors"]
    assert colors == {**ss.PRESET_COLORS["cuaderno"], "surface": "#ffffff"}
    # Switching preset keeps the override and takes the new preset's other defaults.
    s.set("site.theme", {"preset": "habitual", "colors": {"surface": "#FFFFFF"}}, actor="a",
          scope="site:portal-a")
    colors = s.effective_site_config("portal-a")["site.theme"]["colors"]
    assert colors == {**ss.PRESET_COLORS["habitual"], "surface": "#ffffff"}


def test_primary_alias_is_normalised_into_colors(tmp_path):
    s = store(tmp_path)
    s.set("site.theme", {"primary": "#1E3A5F"}, actor="a", scope="site:portal-a")
    stored = s.get("site.theme", scope="site:portal-a")
    assert "primary" not in stored
    assert stored["colors"] == {"primary": "#1e3a5f"}
    assert s.effective_site_config("portal-a")["site.theme"]["colors"]["primary"] == "#1e3a5f"
    # Alias and colors.primary may coexist when they agree.
    s.set("site.theme", {"primary": "#1E3A5F", "colors": {"primary": "#1e3a5f"}}, actor="a",
          scope="site:portal-b")
    assert s.get("site.theme", scope="site:portal-b")["colors"] == {"primary": "#1e3a5f"}


@pytest.mark.parametrize("preset, colors, pair, ratio", [
    # both members given
    ("ceramica", {"on_primary": "#777777", "primary": "#888888"}, "on_primary/primary", "1.26"),
    ("ceramica", {"header_text": "#FFFFFF", "header_bg": "#FFFF00"}, "header_text/header_bg", "1.07"),
    ("ceramica", {"text": "#999999", "background": "#FFFFFF"}, "text/background", "2.84"),
    ("ceramica", {"text": "#999999", "surface": "#FFFFFF", "background": "#000000"},
     "text/surface", "2.84"),
    ("ceramica", {"user_text": "#FFFFFF", "user_bubble": "#7FB2FF"}, "user_text/user_bubble", "2.16"),
    # one given, the other from the preset
    ("habitual", {"primary": "#7FB2FF"}, "on_primary/primary", "2.16"),
    ("habitual", {"header_bg": "#BBBBBB"}, "header_text/header_bg", "1.91"),
    ("habitual", {"background": "#555555"}, "text/background", "2.37"),
    ("cuaderno", {"text": "#AAAAAA"}, "text/background", "1.76"),
    ("ceramica", {"surface": "#4A3A30"}, "text/surface", "1.63"),
    ("habitual", {"user_text": "#CCCCCC"}, "user_text/user_bubble", "3.21"),
])
def test_each_failing_pair_is_rejected_with_no_change(tmp_path, preset, colors, pair, ratio):
    s = store(tmp_path)
    s.set("site.theme", {"preset": "habitual"}, actor="a", scope="site:portal-a")
    path = str(tmp_path / "settings.db")
    before = (rows(path, "settings"), rows(path, "audit_log"))
    with pytest.raises(ss.InvalidSettingError) as excinfo:
        s.set("site.theme", {"preset": preset, "colors": colors}, actor="a", scope="site:portal-a")
    message = str(excinfo.value)
    assert message.startswith("Valor inválido para site.theme: el par " + pair)
    assert f"contraste de {ratio}:1" in message and "4.5:1" in message
    assert (rows(path, "settings"), rows(path, "audit_log")) == before


def test_failing_ratio_is_never_rounded_up_to_the_threshold():
    # #767676 on white is 4.54:1 (passes); #777777 is 4.478:1 (fails, shown as 4.47).
    white = {"background": "#FFFFFF", "surface": "#FFFFFF"}
    ss.normalise("site.theme", {"preset": "habitual", "colors": {"text": "#767676", **white}})
    with pytest.raises(ss.InvalidSettingError) as excinfo:
        ss.normalise("site.theme", {"preset": "habitual", "colors": {"text": "#777777", **white}})
    assert "contraste de 4.47:1" in str(excinfo.value)


def test_pairs_untouched_by_the_override_are_not_checked():
    # Only primary changes; it is checked against on_primary but not against text.
    value = ss.normalise("site.theme", {"preset": "habitual", "colors": {"primary": "#000000"}})
    assert value["colors"] == {"primary": "#000000"}
