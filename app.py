import streamlit as st
import core

st.set_page_config(page_title="StudyLM", page_icon="📓", layout="wide")
st.title("📓 StudyLM – your notebook, powered by Groq")

# ---- API key: Streamlit secrets first, else sidebar ----
key = st.secrets.get("GROQ_API_KEY", "") if hasattr(st, "secrets") else ""
with st.sidebar:
    st.header("1. Setup")
    if not key:
        key = st.text_input("Groq API key", type="password", help="Get one free at console.groq.com")
    st.header("2. Add sources")
    files = st.file_uploader("PDF / DOCX / TXT", type=["pdf", "docx", "txt", "md"], accept_multiple_files=True)
    url = st.text_input("Web page URL")
    pasted = st.text_area("Or paste text", height=120)
    if st.button("Load sources", type="primary"):
        parts = []
        for f in files or []:
            parts.append(f"## {f.name}\n" + core.extract_text(f.name, f.read()))
        if url.strip():
            try:
                parts.append(f"## {url}\n" + core.fetch_url(url.strip()))
            except Exception as e:
                st.error(f"Could not fetch URL: {e}")
        if pasted.strip():
            parts.append(pasted)
        full = "\n\n".join(parts)
        if not full.strip():
            st.warning("Nothing to load.")
        else:
            st.session_state.src = core.clip(full)
            st.session_state.out = {}
            st.session_state.chat = []
            if len(full) > core.MAX_CHARS:
                st.info(f"Sources were long; using the first {core.MAX_CHARS:,} characters.")

src = st.session_state.get("src")
if not key:
    st.info("Add your Groq API key in the sidebar (or in Streamlit secrets as GROQ_API_KEY).")
    st.stop()
if not src:
    st.info("Add a source in the sidebar and click **Load sources**.")
    st.stop()

from groq import Groq
client = Groq(api_key=key)
out = st.session_state.setdefault("out", {})
st.caption(f"Source loaded: {len(src):,} characters")


def generate(name, fn, *a):
    """Run a generator once and cache the result."""
    if st.button(f"Generate {name}", key=f"gen_{name}"):
        with st.spinner(f"Generating {name}…"):
            try:
                out[name] = fn(client, src, *a)
            except Exception as e:
                st.error(f"Failed: {e}")
    return out.get(name)


tabs = st.tabs(["💬 Chat", "📝 Summary", "📄 Briefing", "📚 Study guide", "❓ FAQ",
                "🧠 Quiz", "🗺️ Mind map", "🎧 Audio overview", "🎬 Video overview"])

with tabs[0]:
    for m in st.session_state.setdefault("chat", []):
        st.chat_message(m["role"]).write(m["content"])
    if q := st.chat_input("Ask about your sources"):
        st.chat_message("user").write(q)
        with st.spinner("Thinking…"):
            ans = core.chat(client, src, st.session_state.chat, q)
        st.chat_message("assistant").write(ans)
        st.session_state.chat += [{"role": "user", "content": q}, {"role": "assistant", "content": ans}]

for tab, name, fn in [(tabs[1], "Summary", core.summary), (tabs[2], "Briefing", core.briefing),
                      (tabs[3], "Study guide", core.study_guide), (tabs[4], "FAQ", core.faq)]:
    with tab:
        res = generate(name, fn)
        if res:
            st.markdown(res)
            st.download_button("Download .md", res, f"{name}.md", key=f"dl_{name}")

with tabs[5]:
    qs = generate("Quiz", core.quiz)
    if qs:
        score = 0
        answered = 0
        for i, q in enumerate(qs):
            choice = st.radio(f"**{i+1}. {q['q']}**", q["options"], index=None, key=f"q{i}")
            if choice is not None:
                answered += 1
                ok = q["options"].index(choice) == q["answer_index"]
                score += ok
                (st.success if ok else st.error)(("Correct! " if ok else f"Not quite. Answer: {q['options'][q['answer_index']]}. ") + q.get("explanation", ""))
        if answered == len(qs):
            st.metric("Score", f"{score}/{len(qs)}")

with tabs[6]:
    dot = generate("Mind map", core.mindmap_dot)
    if dot:
        st.graphviz_chart(dot, use_container_width=True)

with tabs[7]:
    st.caption("Two-host podcast. Voices use gTTS (US and UK accents).")
    lines = generate("Audio script", core.podcast_script)
    if lines:
        if st.button("🔊 Create audio"):
            with st.spinner("Recording…"):
                out["audio"] = core.podcast_audio(lines)
        if out.get("audio"):
            st.audio(out["audio"], format="audio/mp3")
            st.download_button("Download MP3", out["audio"], "overview.mp3")
        with st.expander("Transcript"):
            for l in lines:
                st.markdown(f"**{l['speaker']}:** {l['text']}")

with tabs[8]:
    slides = generate("Video slides", core.video_slides)
    if slides:
        if st.button("🎞️ Render slides + narration"):
            with st.spinner("Rendering…"):
                out["vid"] = [(core.render_slide(s, i + 1, len(slides)), core.tts(s["narration"]))
                              for i, s in enumerate(slides)]
        if out.get("vid"):
            n = st.slider("Slide", 1, len(slides), 1)
            img, aud = out["vid"][n - 1]
            st.image(img)
            st.audio(aud, format="audio/mp3")
            st.caption(slides[n - 1]["narration"])
