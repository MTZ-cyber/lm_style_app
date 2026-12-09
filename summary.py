import core


def generate(client, src):
    return core.llm(client, core.GROUND, "Summarize in 5-7 bullet points.\n\nSOURCE:\n" + src)


def render(st, client, src, out):
    res = core.generate_once(st, out, "Summary", generate, client=client, src=src)
    if res:
        st.markdown(res)
        st.download_button("Download .md", res, "summary.md", key="dl_summary")
