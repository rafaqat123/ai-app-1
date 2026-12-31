"""The screens. Start them with: streamlit run ui/streamlit_app.py"""

import os

import httpx
import streamlit as st

API = os.environ.get("API_URL", "http://127.0.0.1:8000")

NABZ = {
    "size": ["large", "moderate", "small"],
    "strength": ["strong", "moderate", "weak"],
    "speed": ["fast", "moderate", "slow"],
    "consistency": ["hard", "moderate", "soft"],
    "fullness": ["full", "moderate", "empty"],
    "warmth": ["hot", "moderate", "cold"],
    "interval": ["short", "moderate", "long"],
    "regularity": ["regular", "irregular"],
    "rhythm": ["normal", "abnormal"],
}


def call(method: str, path: str, **options):
    """Call the backend, and show the reason on screen if it fails."""
    try:
        response = httpx.request(method, API + path, timeout=2500, **options)
    except httpx.HTTPError:
        st.error("The backend is not answering. Start it with: uvicorn app.main:app")
        st.stop()
    if response.is_success:
        return response.json()
    detail = response.json().get("detail", "Unknown error") if response.content else "Unknown error"
    if isinstance(detail, list):
        detail = "  \n".join(f"{item['loc'][-1]}: {item['msg']}" for item in detail)
    st.error(detail)
    return None


def bullets(title: str, items: list[str]):
    if items:
        st.markdown(f"**{title}**")
        for item in items:
            st.markdown(f"- {item}")


@st.cache_data(show_spinner=False)
def page_picture(folder: str, page: int) -> bytes | None:
    try:
        response = httpx.get(f"{API}/books/{folder}/pages/{page}", timeout=30)
    except httpx.HTTPError:
        return None
    return response.content if response.is_success else None


def where(passage: dict) -> str:
    pages = " and ".join(str(page) for page in passage["pages"])
    return f"{passage['book']}, page {pages}"


def show_passages(passages: list[dict], key: str, numbered: bool = False):
    """Book text with the page beside it, because the typed text may contain mistakes."""
    if any(not p["checked"] for p in passages):
        st.warning(
            "This text was typed from a scan and no Urdu reader has checked it. "
            "Do not use a dose from it. Always compare with the page."
        )
    for number, p in enumerate(passages, 1):
        label = f"{number}. " if numbered else ""
        with st.expander(f"{label}{p['english']}: {p['section']} ({where(p)})"):
            if p["risky"]:
                st.error("Mentions: " + ", ".join(p["risky"]) + ".")
            if p["hard_to_read"]:
                st.warning("The scan is blurred here, so mistakes are more likely.")
            # st.text shows the words as they are and never reads them as formatting.
            with st.container(key=f"urdu-{key}-{number}"):
                st.text(p["text"])
            if st.checkbox("Show the page", key=f"page-{key}-{number}"):
                for page in p["pages"]:
                    picture = page_picture(p["folder"], page)
                    if picture:
                        st.image(picture, caption=f"{p['book']}, page {page}")
                    else:
                        st.write(f"There is no picture of page {page}.")


def show_result(saved: dict, key: str):
    result = saved["result"]
    st.subheader(f"Case {saved['id']}")
    st.caption(f"{saved['provider']} · {saved['model']} · {saved['created_at']}")
    show = st.error if saved["checks"]["urgent"] else st.warning
    for warning in result["warnings"]:
        show(warning)

    if saved["checks"]["urgent"]:
        st.write("The LLM was not asked, because a fixed safety rule applies.")
        return
    for note in saved["checks"]["notes"]:
        st.warning(note)

    st.markdown("#### Possible diagnoses")
    for item in result["diagnoses"]:
        with st.container(border=True):
            st.markdown(f"**{item['unani_term']}** ({item['modern_equivalent']})")
            st.caption(f"Likelihood: {item['likelihood']}")
            bullets("Findings for", item["findings_for"])
            bullets("Findings against", item["findings_against"])
            passages = saved["checks"].get("passages", [])
            sources = [f"{n} ({where(passages[n - 1])})" for n in item.get("sources", [])]
            if sources:
                st.caption("Book passages the LLM cites: " + ", ".join(sources))
            else:
                st.caption("The LLM cites no book passage for this.")

    st.markdown("#### Suggested remedies")
    for item in result["remedies"]:
        st.markdown(f"- **{item['name']}** ({item['kind']}): {item['reason']}")
    if not result["remedies"]:
        st.write("Prescription empty.")
    if saved["checks"]["blocked"]:
        with st.expander(f"Blocked by the safety rules ({len(saved['checks']['blocked'])})"):
            st.caption("Do not use these. The LLM can invent remedies that do not exist.")
            for item in saved["checks"]["blocked"]:
                st.markdown(f"- **{item['name']}**: {' '.join(item['reasons'])}")
    bullets("Diet", result["diet_advice"])
    bullets("Parhez (things to avoid)", result["things_to_avoid"])
    bullets("Missing information", result["missing_information"])
    if saved["checks"].get("passages"):
        st.markdown("#### From your books")
        show_passages(saved["checks"]["passages"], key, numbered=True)


st.set_page_config(page_title="Unani Tibb support", layout="centered")
# Urdu reads from right to left and needs more space between lines.
st.html(
    "<style>[class*='st-key-urdu-'] * {direction: rtl; text-align: right; line-height: 2.1;"
    " font-family: 'Noto Nastaliq Urdu', 'Jameel Noori Nastaleeq', 'Segoe UI', sans-serif;"
    " font-size: 1.05rem}</style>"
)
st.title("Unani Tibb clinical support")
st.error("Test version. Use invented cases only, never a real patient.")

info = call("GET", "/providers")
if info is None:
    st.stop()
danger_signs = call("GET", "/danger-signs") or {}
providers = {p["name"]: p for p in info["providers"]}


def provider_label(name: str) -> str:
    p = providers[name]
    place = "sample" if name == "demo" else "local" if p["local"] else "cloud"
    return f"{name} ({place}, {p['model']})" + ("" if p["ready"] else " - no API key")


new_tab, saved_tab, books_tab = st.tabs(["New case", "Saved cases", "Books"])

with new_tab:
    chosen = st.selectbox(
        "LLM", list(providers), index=list(providers).index(info["default"]),
        format_func=provider_label,
    )
    with st.form("case"):
        st.markdown("#### Patient")
        a, b, c, d = st.columns(4)
        age = a.number_input("Age (years)", 0.0, 120.0, value=None, step=1.0)
        sex = b.selectbox("Sex", ["female", "male"], index=None)
        weight = c.number_input("Weight (kg)", 0.5, 400.0, value=None, step=1.0)
        pregnancy = d.selectbox(
            "Pregnancy",
            [
                "no", "pregnant", "recently gave birth", "breastfeeding", "unknown",
                "not applicable",
            ],
            index=None,
        )
        allergies = st.text_input("Allergies (write none if none)")
        medicines = st.text_input("Current medicines (write none if none)")
        organs = st.text_input("Kidney or liver disease (write none if none)")

        st.markdown("#### Vital signs")
        a, b, c, d = st.columns(4)
        pulse = a.number_input("Pulse (per minute)", 20, 300, value=None)
        temperature = b.number_input("Temperature (°C)", 25.0, 45.0, value=None, step=0.1)
        systolic = c.number_input("BP upper", 40, 300, value=None)
        diastolic = d.number_input("BP lower", 20, 200, value=None)

        st.markdown("#### Symptoms")
        complaint = st.text_input("Main complaint")
        duration = st.text_input("How long")
        others = st.text_area("Other symptoms and history")

        st.markdown("#### Danger signs")
        signs = st.multiselect(
            "Select every sign that is present", list(danger_signs), format_func=danger_signs.get
        )
        asked = st.checkbox("I checked for every sign in this list")

        with st.expander("Nabz and Unani assessment (optional)"):
            columns = st.columns(3)
            nabz = {}
            for i, (name, choices) in enumerate(NABZ.items()):
                nabz[name] = columns[i % 3].selectbox(
                    name.capitalize(), ["", *choices],
                    format_func=lambda value: value or "not examined",
                )
            mizaj = st.text_input("Mizaj")
            excretion = st.text_input("Baul and baraz (urine and stool)")
            habits = st.text_input("Sleep and diet")

        invented = st.checkbox("This is an invented case, not a real patient")
        submitted = st.form_submit_button("Analyse case", type="primary")

    if submitted:
        st.session_state.pop("result", None)
        required = [
            age, sex, weight, pregnancy, allergies, medicines, organs,
            pulse, temperature, systolic, diastolic, complaint, duration,
        ]
        if any(value is None or value == "" for value in required):
            st.error("Fill in every field outside the optional section.")
        elif not asked:
            st.error("Check for the danger signs, then tick the box below the list.")
        elif not invented:
            st.error("Confirm that this is an invented case.")
        else:
            case = {
                "age_years": age, "sex": sex, "weight_kg": weight, "pregnancy": pregnancy,
                "pulse_bpm": pulse, "temperature_c": temperature,
                "systolic": systolic, "diastolic": diastolic,
                "main_complaint": complaint, "duration": duration, "other_symptoms": others,
                "danger_signs": signs,
                "allergies": allergies, "current_medicines": medicines,
                "kidney_or_liver_disease": organs, "nabz": nabz, "mizaj": mizaj,
                "urine_and_stool": excretion, "sleep_and_diet": habits,
            }
            with st.spinner("Working. A local LLM can take a few minutes."):
                saved = call(
                    "POST", "/cases",
                    json={"case": case, "invented_case": True, "provider": chosen},
                )
            if saved:
                st.session_state["result"] = saved
    # Kept here, because opening a page picture runs this whole file again.
    if "result" in st.session_state:
        show_result(st.session_state["result"], "new")

with saved_tab:
    cases = call("GET", "/cases") or []
    if not cases:
        st.write("No cases yet.")
    else:
        picked = st.selectbox(
            "Case", cases,
            format_func=lambda c: f"{c['id']}: {c['case']['main_complaint']} ({c['provider']})",
        )
        show_result(picked, "saved")
        with st.expander("What was entered"):
            st.json(picked["case"])

with books_tab:
    chapters = call("GET", "/books") or []
    if not chapters:
        st.write("No books loaded. See 'Load the books' in the README.")
    else:
        question = st.text_input("Search the books, in English or Urdu")
        if question:
            found = call("GET", "/books/search", params={"q": question})
            if found:
                show_passages(found, "search")
            elif found is not None:
                st.write("Nothing in the loaded chapters is close enough.")
        st.markdown("**Loaded chapters**")
        for chapter in chapters:
            first, last = chapter["pages"][0], chapter["pages"][-1]
            st.markdown(f"- {chapter['english']}: {chapter['book']}, pages {first} to {last}")
