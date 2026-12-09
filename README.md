# StudyLM (NotebookLM-style app on Groq + Streamlit)

## Run locally
    pip install -r requirements.txt
    streamlit run app.py

## Deploy
1. Push this folder to a GitHub repo.
2. share.streamlit.io -> New app -> pick repo, main file `app.py`.
3. App settings -> Secrets:  GROQ_API_KEY = "gsk_..."
