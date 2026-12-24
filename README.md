# Christmas Draw Drum

A Python/Streamlit raffle app with participant photos, a horizontal 3D-style spinning drum, a central selection frame, winner history, and automatic exclusion from later draws.

## Requirements
- Python 3.10 or newer
- pip

## Run locally

```bash
cd christmas_draw_app
python -m venv .venv
# macOS/Linux:
source .venv/bin/activate
# Windows PowerShell:
# .venv\Scripts\Activate.ps1

pip install -r requirements.txt
streamlit run app.py
```

Streamlit will print a local URL, usually http://localhost:8501.

## How to use
Choose **English** or **Norsk bokmål** from **Language / Språk** at the top right, beside the app title. English is the default. Changing the language keeps participants, winner history, and the current draw intact. During a spin, the drum keeps its starting language so the animation is not restarted.

1. Open the **Participants** tab and add each name with an optional photo.
2. Open **Draw**, grab the drum with your mouse, drag up or down, and release to spin. Touch-screen swipes also work. Alternatively, click **SPIN THE DRUM**.
3. Names and photos roll vertically around the curved cylinder, with metallic end caps and depth shading. The drum follows your drag, then spins in your release direction. Release speed is measured over the last 120 milliseconds. Stronger releases generally produce more turns and longer spins (1.8–3.5 seconds), with smooth deceleration. Button spins vary slightly in strength and duration. The app independently selects an eligible participant in Python; dragging does not change anyone's winning chance.
4. When the drum stops, the winner is centred in the gold frame. A compact winner card, highlighted winning row, and page-wide confetti announce the winner. The confirmation button is hidden during the spin. Confetti plays once per draw, respects reduced-motion preferences, and does not block the controls. After the result is revealed, click **Confirm winner and remove from next draw**.
5. The winner is saved in **Winner history** and is excluded from future draws.
6. Use **Reset participant eligibility** only when starting a new raffle.

## Data and privacy
- Participants, active status, and winners are stored in `christmas_draw.db` (SQLite).
- Uploaded photos are stored in the local `photos/` directory.
- Keep the database and photos directory together when moving or backing up the app.
- This starter app is designed for local use. For multiple users accessing it over the internet, add authentication and deploy it on a trusted host.

## Notes
- The wheel shuffles its display order when the eligible roster changes. The winner is selected independently using Python's `secrets.choice`, backed by the operating system's randomness source. Every active participant has an equal chance; confirmed winners remain excluded.
- A spin's timing is generated once and kept in session state, so interface updates do not change its duration or select a new winner.
- The fixed selection frame is at the centre of the drum. The chosen participant's row aligns with it when the animation ends. Small groups repeat around the cylinder for a continuous surface; each active participant still has exactly one entry in the server-side draw.
- Confirm the winner only after the animation has finished.

## Code structure
- `app.py`: Streamlit interface, session state, and draw flow.
- `database.py`: `DrawDatabase` handles SQLite storage, participant photos, eligibility, and winner history.
- `presentation.py`: Drum and celebration HTML, app styles, image data URIs, and page-wide confetti.
- `spin.py`: Release-strength-based timing and the final rotation that aligns the winner with the central selection frame.
- `translations.py`: English and Norwegian Bokmål text, including drum messages and winner titles.
- `wheel_component/index.html`: Connects drum drag, resizing, and animation events to Streamlit.

## Recovery
Keep all the Python modules and the `wheel_component` directory together. Participant records, photos, and winner history are not part of the source code: restore `christmas_draw.db` and `photos/` from a backup if they were deleted.

## Regression tests
```bash
python -m unittest discover -s tests -v
```
The wheel's JavaScript and component bridge can also be exercised with Node.js's built-in runner (Node.js is not needed to run the app):
```bash
node --test tests/test_wheel.js
```
