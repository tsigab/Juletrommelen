import math
import secrets
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from database import DrawDatabase
from presentation import APP_STYLES, image_data_uri, wheel_html, winner_celebration_html, winner_confetti_html
from spin import MAX_RELEASE_SPEED, create_spin_plan
from translations import LANGUAGES, WINNER_TITLES, translate

APP_DIR = Path(__file__).parent
database = DrawDatabase(APP_DIR / "christmas_draw.db", APP_DIR / "photos")

st.set_page_config(
    page_title=translate("page_title", st.session_state.get("language", "en")),
    page_icon="🎄", layout="wide",
)

header_title, header_language = st.columns([4, 1], vertical_alignment="center")
with header_language:
    language = st.selectbox(
        "Language / Språk", options=list(LANGUAGES),
        format_func=LANGUAGES.__getitem__, key="language",
    )


def t(key, **values):
    return translate(key, language, **values)


draw_wheel = components.declare_component("draw_wheel", path=str(APP_DIR / "wheel_component"))
database.initialize()
st.markdown(APP_STYLES, unsafe_allow_html=True)

with header_title:
    st.title(t("app_title"))
    st.caption(t("app_caption"))

tab_draw, tab_people, tab_history = st.tabs([t("tab_draw"), t("tab_people"), t("tab_history")])

active = database.get_participants()
if "pending_winner_id" not in st.session_state:
    st.session_state.pending_winner_id = None
if "spin_key" not in st.session_state:
    st.session_state.spin_key = 0
if "pending_winner_title" not in st.session_state:
    st.session_state.pending_winner_title = None
if "spin_completed" not in st.session_state:
    st.session_state.spin_completed = False
if "spin_gesture" not in st.session_state:
    st.session_state.spin_gesture = None
if "spin_language" not in st.session_state:
    st.session_state.spin_language = language
if "announced_spin_key" not in st.session_state:
    st.session_state.announced_spin_key = None
if "spin_plan" not in st.session_state:
    st.session_state.spin_plan = None

wheel_people = st.session_state.get("wheel_people")
pending_id = st.session_state.pending_winner_id
# Keep the wheel order fixed from the start of a drag through the winner reveal.
if wheel_people is None or (
    not pending_id and {p["id"] for p in wheel_people} != {p["id"] for p in active}
):
    wheel_people = [dict(p) for p in active]
    if not pending_id:
        secrets.SystemRandom().shuffle(wheel_people)
    st.session_state.wheel_people = wheel_people


def start_draw(gesture=None):
    winner = secrets.choice(active)
    st.session_state.pending_winner_id = winner["id"]
    st.session_state.pending_winner_title = secrets.choice(list(WINNER_TITLES))
    target_index = next(i for i, p in enumerate(wheel_people) if p["id"] == winner["id"])
    st.session_state.spin_plan = create_spin_plan(
        len(wheel_people), target_index, gesture,
        variation=secrets.randbelow(1001) / 1000 - 0.5,
        button_strength=0.4 + secrets.randbelow(301) / 1000,
    )
    st.session_state.spin_completed = False
    st.session_state.spin_gesture = gesture
    st.session_state.spin_language = language
    st.session_state.spin_key += 1
    st.rerun()


with tab_draw:
    left, right = st.columns([2.2, 1], gap="large")
    with left:
        # Preserve the wheel HTML while spinning, even when the interface language changes.
        wheel_language = st.session_state.spin_language if pending_id and not st.session_state.spin_completed else language
        wheel_event = draw_wheel(
            html=wheel_html(
                wheel_people, pending_id, st.session_state.spin_key,
                bool(pending_id) and not st.session_state.spin_completed,
                st.session_state.spin_gesture if pending_id else None,
                language=wheel_language,
                spin_plan=st.session_state.spin_plan if pending_id else None,
            ),
            spin_key=st.session_state.spin_key,
            title=t("wheel_title"),
            key="draw_wheel",
            default=None,
        )
        if isinstance(wheel_event, dict) and wheel_event.get("spinKey") == st.session_state.spin_key:
            if wheel_event.get("type") == "wheel.complete" and pending_id:
                st.session_state.spin_completed = True
            elif wheel_event.get("type") == "wheel.start" and not pending_id and active:
                rotation = wheel_event.get("rotation")
                velocity = wheel_event.get("velocity")
                if all(
                    isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
                    for value in (rotation, velocity)
                ):
                    start_draw({
                        "rotation": rotation % math.tau,
                        "velocity": max(-MAX_RELEASE_SPEED, min(MAX_RELEASE_SPEED, velocity)),
                    })
                else:
                    st.error(t("spin_error"))
    with right:
        st.subheader(t("ready_to_draw"))
        st.metric(t("eligible"), len(active))
        if not active:
            st.info(t("add_to_start"))
        elif pending_id:
            p = next((p for p in active if p["id"] == pending_id), None)
            if st.session_state.spin_completed:
                st.success(t("wheel_stopped"))
            else:
                st.info(t("wheel_spinning"))
            if p and st.session_state.spin_completed:
                photo_uri = image_data_uri(p["photo_path"])
                title_key = WINNER_TITLES[st.session_state.pending_winner_title or "Christmas Star"]
                st.iframe(
                    winner_celebration_html(p["name"], photo_uri, t(title_key), language=language),
                    height="content",
                )
                if st.session_state.announced_spin_key != st.session_state.spin_key:
                    st.html(winner_confetti_html(st.session_state.spin_key))
                    st.session_state.announced_spin_key = st.session_state.spin_key
                st.caption(t("celebration_caption"))
                if st.button(t("confirm_winner"), key="confirm_winner", type="primary", use_container_width=True):
                    database.confirm_winner(p)
                    st.session_state.pending_winner_id = None
                    st.session_state.pending_winner_title = None
                    st.session_state.spin_completed = False
                    st.session_state.spin_gesture = None
                    st.session_state.spin_plan = None
                    st.session_state.spin_key += 1
                    st.rerun()
            if st.button(t("cancel_draw"), key="cancel_draw", use_container_width=True):
                st.session_state.pending_winner_id = None
                st.session_state.pending_winner_title = None
                st.session_state.spin_completed = False
                st.session_state.spin_gesture = None
                st.session_state.spin_plan = None
                st.session_state.spin_key += 1
                st.rerun()
        else:
            if st.button(t("spin_wheel"), key="spin_wheel", type="primary", use_container_width=True, disabled=len(active)==0):
                start_draw()
            st.info(t("drag_instructions"))
            st.caption(t("draw_explanation"))
        st.divider()
        st.caption(t("screen_tip"))

with tab_people:
    st.subheader(t("register_participant"))
    with st.form("add_participant_form", clear_on_submit=True):
        name = st.text_input(t("participant_name"), placeholder=t("name_placeholder"), key="participant_name")
        photo = st.file_uploader(t("photo_optional"), type=["png", "jpg", "jpeg", "webp"], key="participant_photo")
        submitted = st.form_submit_button(t("add_participant"), type="primary")
        if submitted:
            ok, message = database.add_participant(name, photo, language=language)
            (st.success if ok else st.error)(message)
            if ok:
                st.rerun()

    st.subheader(t("eligible_count", count=len(active)))
    if active:
        cols = st.columns(3)
        for i, p in enumerate(active):
            with cols[i % 3]:
                with st.container(border=True):
                    uri = image_data_uri(p["photo_path"])
                    if uri:
                        st.image(uri, width=120)
                    else:
                        st.markdown("### 👤")
                    st.markdown(f"**{p['name']}**")
                    if st.button(t("remove"), key=f"remove_{p['id']}"):
                        database.remove_participant(p["id"])
                        st.rerun()
    else:
        st.info(t("no_participants"))

    st.divider()
    with st.expander(t("reset_expander")):
        st.warning(t("reset_warning"))
        confirm_reset = st.checkbox(t("reset_acknowledgement"), key="confirm_reset")
        if st.button(t("reset_eligibility"), key="reset_eligibility", disabled=not confirm_reset):
            database.reset_eligibility()
            st.session_state.pending_winner_id = None
            st.session_state.pending_winner_title = None
            st.session_state.spin_completed = False
            st.session_state.spin_gesture = None
            st.session_state.spin_plan = None
            st.session_state.spin_key += 1
            st.rerun()

with tab_history:
    st.subheader(t("previous_winners"))
    winners = database.get_winners()
    if winners:
        for w in winners:
            with st.container(border=True):
                c1, c2 = st.columns([1, 4])
                with c1:
                    uri = image_data_uri(w["photo_path"])
                    if uri:
                        st.image(uri, width=90)
                    else:
                        st.markdown("### 🏆")
                with c2:
                    st.markdown(f"**{w['participant_name']}**")
                    st.caption(t("drawn_at", date=w["drawn_at"]))
                    participant = database.get_participant(w["participant_id"])
                    if participant is None:
                        st.caption(t("participant_missing"))
                    elif participant["active"]:
                        st.caption(t("already_participating"))
                    elif st.button(t("return_participant"), key=f"return_winner_{w['id']}"):
                        database.restore_participant(w["participant_id"])
                        st.success(t("participant_returned", name=w["participant_name"]))
                        st.rerun()
        if st.button(t("clear_history"), key="clear_history", type="secondary"):
            database.clear_winner_history()
            st.rerun()
    else:
        st.info(t("no_winners"))
