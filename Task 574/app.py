from __future__ import annotations

from datetime import datetime
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from rag_pipeline import RAGPipeline


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

st.set_page_config(
    page_title="Local PDF RAG Assistant",
    page_icon="📚",
    layout="wide",
)


@st.cache_resource(show_spinner=False)
def get_pipeline() -> RAGPipeline:
    return RAGPipeline()


def create_log(question: str, answer: str, retrieved: list[dict]) -> str:
    lines = [
        "LOCAL PDF RAG - QUERY LOG",
        f"Timestamp: {datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"Question: {question}",
        "",
        "RETRIEVED CHUNKS",
    ]

    for i, chunk in enumerate(retrieved, start=1):
        lines.extend(
            [
                f"\n[{i}] {chunk['source']} | Page {chunk['page']} | "
                f"Cosine similarity: {chunk['score']:.4f}",
                chunk["text"],
            ]
        )

    lines.extend(["", "GENERATED ANSWER", answer, ""])
    return "\n".join(lines)


pipeline = get_pipeline()
pipeline.log_dir.mkdir(parents=True, exist_ok=True)

st.title("📚 Local PDF RAG Assistant")
st.caption(
    "Ask questions about your PDFs. Hugging Face embeddings + FAISS retrieval + Gemini answers."
)

with st.sidebar:
    st.header("Knowledge base")
    pdf_files = pipeline.pdf_files()
    st.write(f"**PDF files:** {len(pdf_files)}")
    if pdf_files:
        for pdf in pdf_files:
            st.caption(f"• {pdf.name}")
    else:
        st.warning("No PDFs found. Place your files in the `data/` folder.")

    top_k = st.slider("Retrieved chunks (Top K)", min_value=1, max_value=8, value=4)
    st.caption(
        f"Chunk size: {pipeline.chunk_size} characters · "
        f"Overlap: {pipeline.chunk_overlap} characters"
    )

    if st.button("Build / Refresh index", use_container_width=True):
        with st.spinner("Reading PDFs, creating embeddings, and updating FAISS..."):
            try:
                result = pipeline.ingest(force_rebuild=True)
                st.session_state["ingest_status"] = result
                st.session_state["index_error"] = None
                st.session_state["initial_index_error"] = None
                st.session_state["initial_index_message"] = result["message"]
                for key in ("last_answer", "last_retrieved", "last_log"):
                    st.session_state.pop(key, None)
            except Exception as exc:
                st.session_state["index_error"] = str(exc)
                st.session_state["ingest_status"] = None

    if st.session_state.get("ingest_status"):
        status = st.session_state["ingest_status"]
        st.success(
            f"Index {status['status']}: {status['pdf_count']} PDFs, "
            f"{status['chunk_count']} chunks."
        )
        for error in status.get("errors", []):
            st.warning(error)

    if st.session_state.get("index_error"):
        st.error(st.session_state["index_error"])

# Check for an existing index or build one on first launch.
if "initial_index_checked" not in st.session_state:
    with st.spinner("Checking the PDF knowledge base..."):
        try:
            result = pipeline.ingest(force_rebuild=False)
            st.session_state["initial_index_message"] = result["message"]
            st.session_state["initial_index_error"] = None
        except Exception as exc:
            st.session_state["initial_index_error"] = str(exc)
        st.session_state["initial_index_checked"] = True

if st.session_state.get("initial_index_message"):
    st.info(st.session_state["initial_index_message"])
if st.session_state.get("initial_index_error") and not pipeline.chunks:
    st.warning(st.session_state["initial_index_error"])

stats = pipeline.stats()
metric1, metric2, metric3 = st.columns(3)
metric1.metric("PDF documents", stats["pdf_count"])
metric2.metric("Indexed chunks", stats["chunk_count"])
metric3.metric("Embedding model", pipeline.embedding_model_name.split("/")[-1])

st.divider()
st.subheader("Ask your documents")

with st.form("question_form", clear_on_submit=False):
    question = st.text_area(
        "Your question",
        placeholder="Example: What are the main objectives described in the document?",
        height=100,
    )
    submitted = st.form_submit_button("Search and answer", type="primary", use_container_width=True)

if submitted:
    if not question.strip():
        st.error("Please enter a question.")
    elif not pipeline.chunks:
        st.error("The index is empty. Add PDFs to data/ and click Build / Refresh index.")
    else:
        try:
            with st.spinner("Searching relevant chunks and generating a grounded answer..."):
                retrieved_chunks = pipeline.retrieve(question, top_k=top_k)
                answer = pipeline.generate_answer(question, retrieved_chunks)
                log_text = create_log(question, answer, retrieved_chunks)

            st.session_state["last_question"] = question
            st.session_state["last_answer"] = answer
            st.session_state["last_retrieved"] = retrieved_chunks
            st.session_state["last_log"] = log_text

            log_path = pipeline.log_dir / "latest_query_log.txt"
            log_path.write_text(log_text, encoding="utf-8")
        except Exception as exc:
            st.error(f"Something went wrong: {exc}")

if st.session_state.get("last_answer"):
    st.divider()
    st.subheader("AI answer")
    st.markdown(st.session_state["last_answer"])

    retrieved = st.session_state.get("last_retrieved", [])
    with st.expander(f"View retrieval results ({len(retrieved)} chunks)", expanded=True):
        st.caption("Higher cosine similarity scores indicate closer semantic matches.")
        for i, chunk in enumerate(retrieved, start=1):
            st.markdown(
                f"**{i}. {chunk['source']} · Page {chunk['page']} · "
                f"Similarity: {chunk['score']:.4f}**"
            )
            st.write(chunk["text"])
            if i != len(retrieved):
                st.divider()

    st.download_button(
        "Download retrieval + answer log",
        data=st.session_state["last_log"],
        file_name="rag_retrieval_log.txt",
        mime="text/plain",
        use_container_width=True,
    )

st.divider()
with st.expander("How this RAG pipeline works"):
    st.markdown(
        """
        1. **Load:** extract text from each PDF page and retain filename/page metadata.
        2. **Chunk:** split page text into overlapping character chunks.
        3. **Embed:** convert chunks into normalized Hugging Face sentence vectors.
        4. **Store:** save vectors in a local FAISS inner-product index.
        5. **Retrieve:** embed the question and fetch the Top K most similar chunks.
        6. **Generate:** pass only those excerpts to Gemini and ask it to cite the source pages.

        PDF text, embeddings, and the FAISS index remain local. The question and retrieved excerpts
        are sent to Gemini for answer generation.
        """
    )
