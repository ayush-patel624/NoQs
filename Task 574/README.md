# Local PDF RAG Assistant

A local Retrieval-Augmented Generation (RAG) application for PDF documents.

- **PDF extraction:** pypdf
- **Chunking:** 900 characters with 120 characters of overlap by default
- **Embeddings:** Hugging Face `sentence-transformers/all-MiniLM-L6-v2` (runs locally)
- **Vector store:** FAISS `IndexFlatIP` with normalized vectors (cosine similarity)
- **Answer generation:** Gemini API through the Google Gen AI Python SDK
- **UI:** Streamlit

## 1. Requirements

Use Python 3.10 or newer. Python 3.11 is a good choice.

## 2. Setup

```bash
python -m venv .venv
```

Activate it:

**Windows PowerShell**

```powershell
.venv\Scripts\Activate.ps1
```

**macOS / Linux**

```bash
source .venv/bin/activate
```

Install packages:

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 3. Configure Gemini

Copy `.env.example` to `.env` and add your Gemini API key:

```env
GEMINI_API_KEY=your_actual_api_key
GEMINI_MODEL=gemini-3.8-flash
```

Do not commit or share `.env`.

## 4. Add PDFs

Place one or more PDF files inside the `data/` directory. The app reads all files ending in `.pdf` (case-insensitive).

This version extracts selectable PDF text. Scanned/image-only PDFs need OCR and will not produce text chunks in this implementation.

## 5. Run the app

From the project directory:

```bash
streamlit run app.py
```

The app checks for PDFs and builds an index on the first launch. Use **Build / Refresh index** after adding, removing, or replacing PDF files.

## 6. Ask questions

Enter a question and click **Search and answer**. The app displays:

- Gemini's document-grounded answer
- the retrieved chunks
- source PDF filename and page number
- cosine similarity score for each retrieved chunk

Use **Download retrieval + answer log** to export a text log. A copy is also saved to `logs/latest_query_log.txt`.

## 7. Chunk overlap

The defaults are 900 characters per chunk and 120 overlapping characters (about 13.3%). Overlap preserves text at chunk boundaries. Without it, a definition, condition, or sentence split between two chunks may lose the surrounding context needed to interpret it. A small overlap lets adjacent chunks retain shared context while keeping chunks compact enough for focused retrieval.

## 8. Generated files

- `vector_store/pdf_index.faiss`: local FAISS vector index
- `vector_store/chunks.json`: chunk text and source metadata
- `vector_store/manifest.json`: corpus/config fingerprint used to detect changes
- `logs/latest_query_log.txt`: latest question, retrieval results, and answer

The index is rebuilt when the PDF contents, embedding model, chunk size, or overlap settings change.
