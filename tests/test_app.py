import ast
import io
import json
import math
import mimetypes
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from string import Formatter
from unittest.mock import MagicMock, patch

import database
from presentation import image_data_uri, wheel_html, winner_celebration_html, winner_confetti_html
from spin import MAX_RELEASE_SPEED, create_spin_plan
from translations import LANGUAGES, TEXTS, WINNER_TITLES, translate


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class SessionState(dict):
    __getattr__ = dict.__getitem__
    __setattr__ = dict.__setitem__


class Rerun(Exception):
    pass


class AppTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.database = database.DrawDatabase(root / "draw.db", root / "photos")
        self.database.initialize()
        self.state = SessionState()

    def run_app(self, language="en", event=None, click=None, submit=None):
        self.state.language = language
        st = MagicMock()
        st.session_state = self.state
        st.selectbox.return_value = language
        st.tabs.return_value = [MagicMock(), MagicMock(), MagicMock()]
        st.columns.side_effect = lambda spec, **kw: [
            MagicMock() for _ in range(spec if isinstance(spec, int) else len(spec))
        ]
        st.button.side_effect = lambda label, **kw: (
            click == kw.get("key", label) and not kw.get("disabled", False)
        )
        st.form_submit_button.return_value = submit is not None
        st.text_input.return_value = submit or ""
        st.file_uploader.return_value = None
        st.checkbox.return_value = True
        st.rerun.side_effect = Rerun
        components = MagicMock()
        components.declare_component.return_value.return_value = event
        st.components.v1 = components
        modules = {
            "streamlit": st,
            "streamlit.components": st.components,
            "streamlit.components.v1": components,
        }
        with patch.dict(sys.modules, modules), patch.object(
            database, "DrawDatabase", return_value=self.database
        ):
            try:
                exec(
                    compile(APP_PATH.read_text(), str(APP_PATH), "exec"),
                    {"__file__": str(APP_PATH)},
                )
            except Rerun:
                pass
        return st, components.declare_component.return_value

    def test_translation_keys_and_placeholders_match(self):
        formatter = Formatter()
        for language in LANGUAGES:
            self.assertEqual(set(TEXTS["en"]), set(TEXTS[language]))
            for key, value in TEXTS[language].items():
                with self.subTest(language=language, key=key):
                    self.assertTrue(value.strip())
                    placeholders = lambda text: {
                        field for _, field, _, _ in formatter.parse(text) if field is not None
                    }
                    self.assertEqual(placeholders(TEXTS["en"][key]), placeholders(value))
        for filename in ("app.py", "database.py", "presentation.py"):
            source = ast.parse((APP_PATH.parent / filename).read_text())
            for node in ast.walk(source):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id in {"t", "translate"}
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                ):
                    self.assertIn(node.args[0].value, TEXTS["en"])
        for key in WINNER_TITLES.values():
            self.assertIn(key, TEXTS["en"])

    def test_language_selector_is_top_right_and_interface_is_translated(self):
        for language in LANGUAGES:
            with self.subTest(language=language):
                st, wheel = self.run_app(language)
                self.assertEqual(st.columns.call_args_list[0].args, ([4, 1],))
                st.selectbox.assert_called_once_with(
                    "Language / Språk", options=list(LANGUAGES),
                    format_func=LANGUAGES.__getitem__, key="language",
                )
                st.sidebar.selectbox.assert_not_called()
                st.title.assert_called_once_with(translate("app_title", language))
                st.tabs.assert_called_once_with([
                    translate(key, language) for key in ("tab_draw", "tab_people", "tab_history")
                ])
                self.assertEqual(
                    st.set_page_config.call_args.kwargs["page_title"], translate("page_title", language)
                )
                self.assertEqual(wheel.call_args.kwargs["title"], translate("wheel_title", language))
                st.iframe.assert_not_called()
                st.html.assert_not_called()

    def test_registration_messages_and_photos(self):
        for language in LANGUAGES:
            self.assertEqual(
                self.database.add_participant(" ", None, language),
                (False, translate("name_required", language)),
            )
            invalid = io.BytesIO(b"invalid")
            invalid.name = "photo.txt"
            self.assertEqual(
                self.database.add_participant("Name", invalid, language),
                (False, translate("invalid_photo", language)),
            )
            self.assertEqual(
                self.database.add_participant(" Øystein ", None, language),
                (True, translate("participant_added", language, name="Øystein")),
            )
        photo = io.BytesIO(b"photo bytes")
        photo.name = "photo.JPEG"
        self.database.add_participant("Ada", photo)
        participant = self.database.get_participants()[0]
        self.assertEqual(participant["name"], "Ada")
        self.assertEqual(Path(participant["photo_path"]).read_bytes(), b"photo bytes")
        with patch.object(mimetypes, "knownfiles", []):
            mimetypes.init(files=[])
            self.assertEqual(
                image_data_uri(participant["photo_path"]),
                "data:image/jpeg;base64,cGhvdG8gYnl0ZXM=",
            )
        self.assertEqual(image_data_uri(None), "")
        self.assertEqual(image_data_uri(Path(participant["photo_path"]).parent / "missing"), "")

    def test_spin_language_switch_and_delayed_reveal(self):
        self.database.add_participant("Øystein", None)
        self.database.add_participant("Ada", None)
        self.run_app(event={"type": "wheel.start", "spinKey": 0, "rotation": 1.2, "velocity": -0.03})
        selected = self.state.pending_winner_id
        title = self.state.pending_winner_title
        plan = dict(self.state.spin_plan)
        st, before = self.run_app()
        st.iframe.assert_not_called()
        st.html.assert_not_called()
        self.assertFalse(any(c.kwargs.get("key") == "confirm_winner" for c in st.button.call_args_list))
        st, after = self.run_app("nb")
        self.assertEqual(before.call_args.kwargs["html"], after.call_args.kwargs["html"])
        self.assertEqual(self.state.spin_plan, plan)
        self.assertEqual(self.state.pending_winner_id, selected)
        self.assertEqual(self.state.pending_winner_title, title)
        st.iframe.assert_not_called()
        st, _ = self.run_app("nb", event={"type": "wheel.complete", "spinKey": 1})
        st.iframe.assert_called_once()
        self.assertEqual(st.iframe.call_args.kwargs["height"], "content")
        self.assertIn(translate("winner_subtitle", "nb"), st.iframe.call_args.args[0])
        self.assertIn(json.dumps(translate(WINNER_TITLES[title], "nb")), st.iframe.call_args.args[0])
        st.html.assert_called_once_with(winner_confetti_html(1))
        self.assertTrue(any(c.kwargs.get("key") == "confirm_winner" for c in st.button.call_args_list))
        self.assertEqual(self.database.get_winners(), [])
        st, _ = self.run_app(event={"type": "wheel.complete", "spinKey": 1})
        st.html.assert_not_called()
        self.assertIn(translate("winner_subtitle"), st.iframe.call_args.args[0])
        self.run_app("nb", click="confirm_winner")
        self.assertIsNone(self.state.pending_winner_id)
        self.assertIsNone(self.state.spin_plan)
        self.assertFalse(self.database.get_participant(selected)["active"])
        self.assertEqual(self.database.get_winners()[0]["participant_id"], selected)
        st, _ = self.run_app(event={"type": "wheel.complete", "spinKey": 1})
        self.assertFalse(self.state.spin_completed)
        st.html.assert_not_called()

    def test_secure_selection_uses_all_and_only_active_participants(self):
        self.database.add_participant("Same name", None)
        self.database.add_participant("Same name", None)
        self.database.add_participant("Previous winner", None)
        previous = next(p for p in self.database.get_participants() if p["name"] == "Previous winner")
        self.database.confirm_winner(previous)
        eligible = self.database.get_participants()
        with patch("secrets.choice", side_effect=lambda items: items[-1]) as choice, patch(
            "secrets.randbelow", side_effect=[0, 300]
        ) as entropy, patch("secrets.SystemRandom.shuffle", side_effect=lambda items: items.reverse()) as shuffle:
            self.run_app(click="spin_wheel")
            self.assertEqual(
                [p["id"] for p in choice.call_args_list[0].args[0]],
                [p["id"] for p in eligible],
            )
            self.assertEqual(self.state.pending_winner_id, eligible[-1]["id"])
            self.assertNotEqual(self.state.pending_winner_id, previous["id"])
            self.assertEqual(
                [p["id"] for p in self.state.wheel_people],
                [p["id"] for p in reversed(eligible)],
            )
            self.assertEqual(
                self.state.spin_plan,
                create_spin_plan(len(eligible), 0, variation=-0.5, button_strength=0.7),
            )
            self.run_app("nb")
            self.assertEqual(choice.call_count, 2)
            self.assertEqual(entropy.call_count, 2)
            shuffle.assert_called_once()
            self.run_app(event={"type": "wheel.complete", "spinKey": 1})
            self.run_app(click="confirm_winner")
            self.run_app()
            self.assertEqual(shuffle.call_count, 2)
            self.assertEqual([p["id"] for p in self.state.wheel_people], [eligible[0]["id"]])

    def test_invalid_and_stale_gestures_cannot_start_a_draw(self):
        self.database.add_participant("Ada", None)
        self.run_app()
        for value in (None, "bad", True, float("nan"), float("inf")):
            with self.subTest(value=value):
                st, _ = self.run_app(
                    event={"type": "wheel.start", "spinKey": 0, "rotation": value, "velocity": 0.02}
                )
                st.error.assert_called_once()
                self.assertIsNone(self.state.pending_winner_id)
        self.run_app(event={"type": "wheel.start", "spinKey": 999, "rotation": 0, "velocity": 0.02})
        self.assertIsNone(self.state.pending_winner_id)
        st, _ = self.run_app(click="confirm_winner")
        self.assertEqual(self.database.get_winners(), [])
        st.iframe.assert_not_called()

    def test_confetti_plays_once_per_announcement_not_confirmation(self):
        for language in LANGUAGES:
            self.database.add_participant(f"Participant {language}", None)
        for language in LANGUAGES:
            self.run_app(language, click="spin_wheel")
            key = self.state.spin_key
            st, _ = self.run_app(language)
            st.html.assert_not_called()
            completion = {"type": "wheel.complete", "spinKey": key}
            st, _ = self.run_app(language, event=completion)
            st.html.assert_called_once_with(winner_confetti_html(key))
            st, _ = self.run_app(language, event=completion)
            st.html.assert_not_called()
            st, _ = self.run_app(language, click="confirm_winner")
            st.html.assert_not_called()
            st.balloons.assert_not_called()
        self.assertEqual(len(self.database.get_winners()), len(LANGUAGES))

    def test_registration_history_and_cancellation_actions(self):
        st, _ = self.run_app("nb", submit="")
        st.error.assert_called_once_with(translate("name_required", "nb"))
        st, _ = self.run_app("nb", submit="Øystein")
        st.success.assert_called_once_with(translate("participant_added", "nb", name="Øystein"))
        participant = self.database.get_participants()[0]
        self.database.confirm_winner(participant)
        winner = self.database.get_winners()[0]
        self.run_app("nb", click=f"return_winner_{winner['id']}")
        self.assertTrue(self.database.get_participant(participant["id"])["active"])
        self.run_app("nb", click=f"remove_{participant['id']}")
        self.assertFalse(self.database.get_participant(participant["id"])["active"])
        self.run_app("nb", click="reset_eligibility")
        self.assertTrue(self.database.get_participant(participant["id"])["active"])
        self.assertEqual(len(self.database.get_winners()), 1)
        self.run_app("nb", click="clear_history")
        self.assertEqual(self.database.get_winners(), [])
        self.run_app("nb", click="spin_wheel")
        self.assertEqual(self.state.spin_language, "nb")
        key = self.state.spin_key
        self.run_app("en", click="cancel_draw")
        self.assertIsNone(self.state.pending_winner_id)
        self.assertIsNone(self.state.spin_plan)
        self.assertGreater(self.state.spin_key, key)
        self.assertEqual(len(self.database.get_participants()), 1)

    def test_database_transactions_and_existing_schema_persist(self):
        self.database.add_participant("Ada", None)
        ada = self.database.get_participants()[0]
        self.database.confirm_winner(ada)
        reopened = database.DrawDatabase(self.database.db_path, self.database.photo_dir)
        reopened.initialize()
        self.assertEqual(len(reopened.get_winners()), 1)
        self.assertFalse(reopened.get_participants())
        self.assertEqual(len(reopened.get_participants(False)), 1)
        reopened.clear_winner_history()
        reopened.restore_participant(ada["id"])
        with closing(sqlite3.connect(reopened.db_path)) as con, con:
            con.execute(
                "CREATE TRIGGER reject_update BEFORE UPDATE OF active ON participants "
                "BEGIN SELECT RAISE(ABORT, 'test failure'); END"
            )
        with self.assertRaises(sqlite3.IntegrityError):
            reopened.confirm_winner(ada)
        self.assertEqual(reopened.get_winners(), [])
        self.assertTrue(reopened.get_participant(ada["id"])["active"])
        with reopened._connect() as con:
            con.execute("SELECT 1")
        with self.assertRaises(sqlite3.ProgrammingError):
            con.execute("SELECT 1")

    def test_presentation_is_compact_localized_and_nonblocking(self):
        card = winner_celebration_html("A long participant name", "", "Christmas Star")
        self.assertIn("display:flex", card)
        self.assertIn("height:68px", card)
        self.assertIn("overflow-wrap:anywhere", card)
        self.assertNotIn('id="confetti"', card)
        confetti = winner_confetti_html(42)
        self.assertIn('id="winner-confetti-42"', confetti)
        self.assertIn("position:fixed;inset:0", confetti)
        self.assertIn("pointer-events:none", confetti)
        self.assertIn("prefers-reduced-motion:reduce", confetti)
        self.assertEqual(confetti.count("<i "), 100)
        self.assertNotIn("infinite", confetti)
        self.assertNotIn("<script", confetti)
        for language in LANGUAGES:
            self.assertIn(translate("wheel_ready", language), wheel_html([], language=language))
            for key in WINNER_TITLES.values():
                title = translate(key, language)
                html = winner_celebration_html("Øystein", "", title, language=language)
                self.assertIn(translate("winner_subtitle", language), html)
                self.assertIn(json.dumps(title), html)


class SpinTests(unittest.TestCase):
    def test_stronger_releases_spin_longer_in_both_directions(self):
        for direction in (-1, 1):
            plans = [
                create_spin_plan(7, 3, {"rotation": 1.2, "velocity": direction * speed})
                for speed in (0.0001, 0.005, 0.01, 0.02, MAX_RELEASE_SPEED)
            ]
            durations = [p["duration"] for p in plans]
            distances = [abs(p["end_rotation"] - p["rotation"]) for p in plans]
            self.assertEqual(durations, sorted(durations))
            self.assertEqual(distances, sorted(distances))
            self.assertGreater(durations[-1] - durations[0], 1500)
            for plan, distance in zip(plans, distances):
                self.assertTrue(1800 <= plan["duration"] <= 3500)
                self.assertGreater(3 * distance / plan["duration"], 0.02)
                self.assertGreater(direction * (plan["end_rotation"] - plan["rotation"]), 0)

    def test_every_winner_aligns_with_the_pointer(self):
        for count in (1, 2, 3, 7, 30):
            for target in range(count):
                for rotation in (-10000, 0, 1.2, 10000):
                    for speed in (-0.04, -0.001, 0.001, 0.04):
                        plan = create_spin_plan(count, target, {"rotation": rotation, "velocity": speed})
                        midpoint = plan["end_rotation"] + (target + 0.5) * math.tau / count
                        self.assertAlmostEqual(math.sin(midpoint), 0, places=10)
                        self.assertAlmostEqual(math.cos(midpoint), 1, places=10)
                        self.assertGreaterEqual(
                            abs(plan["end_rotation"] - plan["rotation"]), 2 * math.tau
                        )

    def test_smooth_deceleration_and_stable_plans(self):
        args = (7, 2, {"rotation": 1.2, "velocity": -0.03})
        plan = create_spin_plan(*args)
        self.assertEqual(plan, create_spin_plan(*args))
        distance = plan["end_rotation"] - plan["rotation"]
        positions = [
            plan["rotation"] + distance * (1 - (1 - i / 100) ** 3) for i in range(101)
        ]
        steps = [abs(b - a) for a, b in zip(positions, positions[1:])]
        self.assertEqual(steps, sorted(steps, reverse=True))
        self.assertAlmostEqual(positions[-1], plan["end_rotation"])
        self.assertTrue(all(plan["end_rotation"] <= p <= plan["rotation"] for p in positions))
        self.assertLess(steps[-1], steps[0] / 1000)
        self.assertNotEqual(
            create_spin_plan(7, 2, variation=-0.5), create_spin_plan(7, 2, variation=0.5)
        )
        self.assertLess(
            create_spin_plan(7, 2, button_strength=0.4)["duration"],
            create_spin_plan(7, 2, button_strength=0.7)["duration"],
        )
        for count, target in ((0, 0), (3, -1), (3, 3)):
            with self.assertRaises(ValueError):
                create_spin_plan(count, target)


if __name__ == "__main__":
    unittest.main()
