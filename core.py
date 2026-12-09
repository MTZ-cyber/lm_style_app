"""Core logic for the NotebookLM-style app (UI-free so it can be tested)."""
import io
import json
import re
import textwrap

MODEL = "llama-3.3-70b-versatile"
MAX_CHARS = 20000  # keeps requests inside Groq free-tier token limits


# ---------- Sources ----------
def extract_text(name: str, data: bytes) -> str:
    n = name.lower()
    if n.endswith(".pdf"):
        from pypdf import PdfReader
        r = PdfReader(io.BytesIO(data))
        return "\n".join((p.extract_text() or "") for p in r.pages)
    if n.endswith(".docx"):
        import docx
        d = docx.Document(io.BytesIO(data))
        return "\n".join(p.text for p in d.paragraphs)
    return data.decode("utf-8", errors="ignore")


def fetch_url(url: str) -> str:
    import requests
    from bs4 import BeautifulSoup
    html = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"}).text
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "nav", "footer", "header"]):
        t.decompose()
    return re.sub(r"\n{3,}", "\n\n", soup.get_text("\n"))


def clip(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text).strip()
    return text[:MAX_CHARS]


# ---------- LLM ----------
def llm(client, system: str, user: str, json_mode: bool = False, temperature: float = 0.4) -> str:
    kwargs = dict(
        model=MODEL,
        temperature=temperature,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    return client.chat.completions.create(**kwargs).choices[0].message.content


def _json(raw: str):
    raw = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip()
    return json.loads(raw)


GROUND = "Use ONLY the provided source. If something is not in the source, say so. "


def briefing(client, src):
    return llm(client, GROUND + "You write executive briefing documents in Markdown.",
               f"Write a briefing doc: Overview, Key Points, Important Details, Implications.\n\nSOURCE:\n{src}")


def study_guide(client, src):
    return llm(client, GROUND + "You are a study-guide writer. Output Markdown.",
               "Create a study guide with: Key Concepts (with definitions), Short-Answer Questions "
               "(with answers), Essay Questions, and a Glossary.\n\nSOURCE:\n" + src)


def faq(client, src):
    return llm(client, GROUND + "Output Markdown.",
               "Write 8-10 FAQs a newcomer would ask, each with a concise answer.\n\nSOURCE:\n" + src)


def summary(client, src):
    return llm(client, GROUND, "Summarize in 5-7 bullet points.\n\nSOURCE:\n" + src)


def quiz(client, src, n=5):
    raw = llm(client, GROUND + "Return only JSON.",
              f'Make {n} multiple-choice questions. JSON format: {{"questions":[{{"q":"...",'
              f'"options":["A","B","C","D"],"answer_index":0,"explanation":"..."}}]}}\n\nSOURCE:\n{src}',
              json_mode=True)
    qs = _json(raw)["questions"]
    return [q for q in qs if len(q.get("options", [])) >= 2 and 0 <= q.get("answer_index", -1) < len(q["options"])]


def mindmap_dot(client, src) -> str:
    raw = llm(client, GROUND + "Return only JSON.",
              'Build a mind map. JSON: {"root":"title","branches":[{"name":"...","children":["...","..."]}]} '
              "with 4-7 branches, 2-4 short children each (max 5 words per label).\n\nSOURCE:\n" + src,
              json_mode=True)
    return to_dot(_json(raw))


def _esc(s):
    return str(s).replace('"', "'").replace("\\", "")


def to_dot(m: dict) -> str:
    lines = ["digraph G {", "rankdir=LR;", 'node [shape=box, style="rounded,filled", fillcolor="#eef2ff", fontname="Helvetica"];',
             f'root [label="{_esc(m["root"])}", fillcolor="#c7d2fe", fontsize=16];']
    for i, b in enumerate(m.get("branches", [])):
        lines.append(f'b{i} [label="{_esc(b["name"])}", fillcolor="#e0f2fe"];')
        lines.append(f"root -> b{i};")
        for j, c in enumerate(b.get("children", [])):
            lines.append(f'c{i}_{j} [label="{_esc(c)}", fillcolor="#f0fdf4"];')
            lines.append(f"b{i} -> c{i}_{j};")
    lines.append("}")
    return "\n".join(lines)


def podcast_script(client, src):
    raw = llm(client, GROUND + "Return only JSON.",
              'Write a lively two-host podcast dialogue (about 12-16 turns) explaining the source. '
              'Hosts: "Alex" and "Sam". JSON: {"lines":[{"speaker":"Alex","text":"..."}]}\n\nSOURCE:\n' + src,
              json_mode=True, temperature=0.7)
    return [l for l in _json(raw)["lines"] if l.get("text")]


def video_slides(client, src):
    raw = llm(client, GROUND + "Return only JSON.",
              'Create a 5-7 slide video overview. JSON: {"slides":[{"title":"...","bullets":["..",".."],'
              '"narration":"2-3 spoken sentences"}]}\n\nSOURCE:\n' + src, json_mode=True)
    return _json(raw)["slides"]


def chat(client, src, history, question):
    msgs = [{"role": "system", "content": GROUND + "Answer the user's questions about the source, concisely.\n\nSOURCE:\n" + src}]
    msgs += history[-6:] + [{"role": "user", "content": question}]
    return client.chat.completions.create(model=MODEL, messages=msgs, temperature=0.2).choices[0].message.content


# ---------- Audio / images ----------
def tts(text: str, tld: str = "com") -> bytes:
    from gtts import gTTS
    buf = io.BytesIO()
    gTTS(text=text, lang="en", tld=tld).write_to_fp(buf)
    return buf.getvalue()


def podcast_audio(lines) -> bytes:
    voices = {"Alex": "com", "Sam": "co.uk"}  # different accents = two "voices"
    return b"".join(tts(l["text"], voices.get(l["speaker"], "com")) for l in lines)


def _font(size):
    from PIL import ImageFont
    for p in ("DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default(size=size)


def render_slide(slide: dict, idx: int, total: int) -> bytes:
    from PIL import Image, ImageDraw
    W, H = 1280, 720
    img = Image.new("RGB", (W, H), "#0f172a")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 18, H], fill="#6366f1")
    d.text((70, 60), "\n".join(textwrap.wrap(slide["title"], 34)), font=_font(52), fill="#ffffff")
    y = 230
    for b in slide.get("bullets", [])[:5]:
        wrapped = textwrap.wrap(b, 55)
        d.text((90, y), "•  " + wrapped[0], font=_font(34), fill="#e2e8f0")
        for extra in wrapped[1:]:
            y += 44
            d.text((125, y), extra, font=_font(34), fill="#e2e8f0")
        y += 70
    d.text((W - 160, H - 50), f"{idx}/{total}", font=_font(26), fill="#94a3b8")
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()
