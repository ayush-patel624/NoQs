"""YouTube-to-Knowledge Pipeline.

Extracts a YouTube transcript, creates a summary and five MCQs with Gemini,
and saves the result to a new Google Doc using OAuth 2.0.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import random
from difflib import SequenceMatcher
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlparse
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from pydantic import BaseModel, Field, ValidationError, model_validator
from youtube_transcript_api import YouTubeTranscriptApi


load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
OAUTH_CLIENT_FILE = os.getenv("GOOGLE_OAUTH_CLIENT_FILE", "credentials.json").strip()
OAUTH_TOKEN_FILE = os.getenv("GOOGLE_OAUTH_TOKEN_FILE", "token.json").strip()

GOOGLE_DOCS_SCOPES = ["https://www.googleapis.com/auth/documents"]
SYSTEM_INSTRUCTION = """
You are a Senior Educator and expert learning designer.
Transform the supplied video transcript or transcript notes into an accurate,
useful learning resource.

SUMMARY REQUIREMENTS
- Extract the most important concepts, definitions, examples, and conclusions.
- Write concise, professional key takeaways that are understandable on their own.
- Preserve important technical terminology.
- Avoid repetition, filler, and unsupported claims.

QUIZ REQUIREMENTS
- Produce exactly five multiple-choice questions.
- Each question must have exactly four answer options, in A/B/C/D order.
- The correct_answer field must contain ONLY the option letter: A, B, C, or D.
- Do not put the option text, explanation, or any extra words in correct_answer.
- Test application, reasoning, and conceptual understanding rather than recall alone.
- Ensure exactly one option is correct for each question.
- Provide a concise rationale explaining why the correct option is correct.
- Base every question and answer on the supplied source material.
- Do not invent facts or rely on outside knowledge.
""".strip()


def normalize_correct_answer(raw_answer: str, options: list[str]) -> str:
    """Convert Gemini's answer letter or answer text into A/B/C/D.

    Gemini sometimes returns the selected option text instead of its letter,
    even when the prompt asks for A/B/C/D. This normalizer accepts common
    formats but refuses to guess when the answer cannot be matched reliably.
    """
    raw = str(raw_answer).strip()
    if not raw:
        raise ValueError("correct_answer cannot be empty")

    # Direct letter: "B".
    if re.fullmatch(r"[A-D]", raw, flags=re.IGNORECASE):
        return raw.upper()

    # Explicit label anywhere: "Option B", "Correct answer: B", "Answer B".
    labelled = re.search(
        r"\b(?:correct\s+answer|answer|option|choice)\s*(?:is\s*)?[:#-]?\s*([A-D])\b",
        raw,
        flags=re.IGNORECASE,
    )
    if labelled:
        return labelled.group(1).upper()

    # Letter prefix with punctuation: "B. Regression" or "(C) ...".
    prefixed = re.match(r"^\s*[\(\[]?([A-D])[\)\].:-]", raw, flags=re.IGNORECASE)
    if prefixed:
        return prefixed.group(1).upper()

    def canonical(value: str) -> str:
        value = value.casefold().strip()
        value = re.sub(r"^(?:option|choice|answer|correct answer)\s*[:#-]?\s*", "", value)
        value = re.sub(r"^[a-d]\s*[\).:\]-]\s*", "", value)
        return " ".join(re.findall(r"[a-z0-9]+", value))

    target = canonical(raw)
    normalized_options = [canonical(option) for option in options]

    # Exact match to the option text (the most common alternative format).
    exact_matches = [i for i, option in enumerate(normalized_options) if target == option]
    if len(exact_matches) == 1:
        return "ABCD"[exact_matches[0]]

    # Allow tiny formatting differences, but only when one match is clearly best.
    scores = [SequenceMatcher(None, target, option).ratio() for option in normalized_options]
    if scores:
        ranked = sorted(enumerate(scores), key=lambda item: item[1], reverse=True)
        best_index, best_score = ranked[0]
        second_score = ranked[1][1] if len(ranked) > 1 else 0.0
        if best_score >= 0.92 and best_score - second_score >= 0.08:
            return "ABCD"[best_index]

    raise ValueError(
        "correct_answer must be A, B, C, or D, or match one of the four options; "
        f"received: {raw_answer!r}"
    )


class QuizQuestion(BaseModel):
    question: str = Field(min_length=10)
    options: list[str] = Field(min_length=4, max_length=4)
    correct_answer: str = Field(
        description="ONLY the correct option letter: A, B, C, or D. Do not return option text."
    )
    rationale: str = Field(min_length=5)

    @model_validator(mode="after")
    def validate_answer(self) -> "QuizQuestion":
        if any(not option.strip() for option in self.options):
            raise ValueError("All four options must contain text")
        # Normalize Gemini's occasional option-text answer to the required letter.
        self.correct_answer = normalize_correct_answer(self.correct_answer, self.options)
        return self


class LearningMaterial(BaseModel):
    summary: list[str] = Field(min_length=1)
    questions: list[QuizQuestion] = Field(min_length=5, max_length=5)

    @model_validator(mode="after")
    def validate_output(self) -> "LearningMaterial":
        if len(self.questions) != 5:
            raise ValueError("The quiz must contain exactly five questions")
        if any(not point.strip() for point in self.summary):
            raise ValueError("Summary points cannot be empty")
        return self


def extract_video_id(url: str) -> str:
    """Return an 11-character video ID from common YouTube URL formats."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    video_id = None

    if host in {"youtu.be", "www.youtu.be"}:
        video_id = parsed.path.strip("/").split("/")[0]
    elif host.endswith("youtube.com") or host.endswith("youtube-nocookie.com"):
        if parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [None])[0]
        else:
            parts = [part for part in parsed.path.split("/") if part]
            if len(parts) >= 2 and parts[0] in {"embed", "shorts", "live"}:
                video_id = parts[1]

    if not video_id or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise ValueError("That does not look like a valid YouTube video URL.")
    return video_id


def get_video_title(video_url: str, fallback: str) -> str:
    """Fetch the public YouTube oEmbed title; fall back to the video ID."""
    endpoint = (
        "https://www.youtube.com/oembed?url="
        + quote(video_url, safe="")
        + "&format=json"
    )
    request = Request(endpoint, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urlopen(request, timeout=15) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return payload.get("title") or fallback
    except (HTTPError, URLError, TimeoutError, ValueError, OSError):
        return fallback


def extract_transcript(video_id: str, preferred_languages: list[str] | None = None) -> str:
    """Fetch a transcript using the current youtube-transcript-api interface."""
    languages = preferred_languages or ["en", "en-US", "en-GB"]
    api = YouTubeTranscriptApi()

    try:
        fetched = api.fetch(video_id, languages=languages)
    except Exception as direct_error:
        try:
            transcript_list = api.list(video_id)
            try:
                selected = transcript_list.find_transcript(languages)
            except Exception:
                # If English is unavailable, use the first available transcript.
                selected = next(iter(transcript_list), None)
                if selected is None:
                    raise RuntimeError("No transcript tracks are available.")
            fetched = selected.fetch()
        except Exception as list_error:
            raise RuntimeError(
                "Could not retrieve a transcript. The video may have captions "
                "disabled, captions may be unavailable in accessible languages, "
                "or YouTube may be blocking the request."
            ) from list_error

    transcript_text = " ".join(
        str(snippet.text) for snippet in fetched if getattr(snippet, "text", None)
    )
    transcript_text = clean_transcript(transcript_text)
    if not transcript_text:
        raise RuntimeError("The fetched transcript was empty.")
    return transcript_text


def clean_transcript(text: str) -> str:
    """Remove common caption artifacts and collapse whitespace."""
    text = re.sub(r"\[[^\]]{1,80}\]", " ", text)  # e.g. [Music]
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\b(?:um|uh)\b", "", text, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", text).strip()


def split_text(text: str, max_chars: int = 55_000) -> list[str]:
    """Split long transcript text near sentence boundaries where possible."""
    if len(text) <= max_chars:
        return [text]

    chunks: list[str] = []
    remaining = text
    while len(remaining) > max_chars:
        cut = remaining.rfind(". ", 0, max_chars)
        if cut < int(max_chars * 0.60):
            cut = remaining.rfind(" ", 0, max_chars)
        if cut <= 0:
            cut = max_chars
        else:
            cut += 1
        chunks.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    if remaining:
        chunks.append(remaining)
    return chunks


def generate_content_with_retry(
    client: genai.Client,
    *,
    contents: str,
    config: types.GenerateContentConfig | None = None,
    operation: str = "Gemini generation",
    max_attempts: int = 3,
):
    """Retry transient Gemini availability/rate errors with exponential backoff.

    A 503 means the service is temporarily overloaded/unavailable. This helper
    makes at most two retries after the initial request and does not retry
    ordinary client/configuration errors.
    """
    retryable_codes = {408, 429, 500, 502, 503, 504}

    for attempt in range(1, max_attempts + 1):
        try:
            return client.models.generate_content(
                model=GEMINI_MODEL,
                contents=contents,
                config=config,
            )
        except Exception as error:
            code = getattr(error, "code", None)
            if code is None:
                code = getattr(error, "status_code", None)
            try:
                code = int(code) if code is not None else None
            except (TypeError, ValueError):
                code = None

            message = str(error).lower()
            transient_text = any(
                marker in message
                for marker in (
                    "503", "unavailable", "high demand",
                    "temporarily overloaded", "500", "internal error",
                    "502", "504", "deadline_exceeded",
                    "408", "429", "resource_exhausted",
                )
            )
            retryable = code in retryable_codes or (code is None and transient_text)

            if not retryable or attempt >= max_attempts:
                if retryable:
                    raise RuntimeError(
                        f"{operation} is temporarily unavailable after "
                        f"{max_attempts} attempts. Your transcript is already "
                        "extracted; wait a little and run the program again. "
                        f"Last error: {error}"
                    ) from error
                raise

            delay = min(2 ** attempt, 8) + random.uniform(0, 0.5)
            print(
                f"Gemini is temporarily unavailable (attempt {attempt}/"
                f"{max_attempts}). Retrying in {delay:.1f} seconds..."
            )
            time.sleep(delay)


def generate_chunk_notes(client: genai.Client, chunk: str, part_number: int, total_parts: int) -> str:
    prompt = f"""
Create faithful, information-dense study notes from transcript segment
{part_number} of {total_parts}. Retain key concepts, definitions, examples,
steps, technical terms, and conclusions. Do not add facts not in the source.

TRANSCRIPT SEGMENT:
{chunk}
""".strip()

    response = generate_content_with_retry(
        client,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction="You are a careful educational note-taker. Be accurate and concise."
        ),
        operation=f"Gemini transcript segment {part_number}",
    )
    if not response.text:
        raise RuntimeError(f"Gemini returned no notes for transcript segment {part_number}.")
    return response.text.strip()


def generate_learning_material(transcript: str) -> LearningMaterial:
    """Use Gemini to create the summary and exactly five validated MCQs."""
    client = genai.Client(api_key=GEMINI_API_KEY)
    chunks = split_text(transcript)

    if len(chunks) == 1:
        source_material = transcript
        source_description = "the original video transcript"
    else:
        print(f"Long transcript: creating notes from {len(chunks)} segments...")
        notes = []
        for index, chunk in enumerate(chunks, start=1):
            print(f"  Processing segment {index}/{len(chunks)}")
            notes.append(generate_chunk_notes(client, chunk, index, len(chunks)))
        source_material = "\n\n".join(notes)
        source_description = "notes synthesized from all transcript segments"

    prompt = f"""
Create the final learning resource from {source_description} below.

The summary should be a set of standalone key takeaways. The quiz should
contain five distinct multiple-choice questions with four options each,
one correct option per question, and a rationale for each correct answer.
For every question, set correct_answer to ONLY the corresponding letter A, B,
C, or D. Never return the answer text in that field.
At least three questions should require applying or reasoning about the
concepts rather than repeating a definition. Do not refer to missing context.

SOURCE MATERIAL:
{source_material}
""".strip()

    response = generate_content_with_retry(
        client,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            response_mime_type="application/json",
            response_schema=LearningMaterial,
        ),
        operation="Gemini summary and quiz generation",
    )

    if not response.text:
        raise RuntimeError("Gemini returned an empty response for the learning material.")

    try:
        return LearningMaterial.model_validate_json(response.text)
    except (ValidationError, ValueError) as error:
        raise RuntimeError(f"Gemini output did not pass validation: {error}") from error


def get_google_credentials() -> Credentials:
    """Load/refresh OAuth credentials or run the one-time desktop consent flow."""
    credentials = None
    if os.path.exists(OAUTH_TOKEN_FILE):
        credentials = Credentials.from_authorized_user_file(
            OAUTH_TOKEN_FILE, GOOGLE_DOCS_SCOPES
        )

    if credentials and credentials.valid:
        return credentials

    if credentials and credentials.expired and credentials.refresh_token:
        credentials.refresh(GoogleAuthRequest())
    else:
        if not os.path.exists(OAUTH_CLIENT_FILE):
            raise FileNotFoundError(
                f"OAuth client file '{OAUTH_CLIENT_FILE}' was not found. "
                "Download a Desktop app OAuth JSON file from Google Cloud and "
                "save it in the project folder."
            )
        flow = InstalledAppFlow.from_client_secrets_file(
            OAUTH_CLIENT_FILE, GOOGLE_DOCS_SCOPES
        )
        credentials = flow.run_local_server(port=0, open_browser=True)

    with open(OAUTH_TOKEN_FILE, "w", encoding="utf-8") as token_file:
        token_file.write(credentials.to_json())
    return credentials


def utf16_length(text: str) -> int:
    """Google Docs API indexes are UTF-16 code units, not Python characters."""
    return len(text.encode("utf-16-le")) // 2


def create_google_doc(title: str, video_url: str, material: LearningMaterial) -> str:
    """Create and format a Google Doc containing the summary and quiz."""
    credentials = get_google_credentials()
    docs = build("docs", "v1", credentials=credentials, cache_discovery=False)

    document = docs.documents().create(
        body={"title": f"YouTube Notes - {title}"}
    ).execute()
    document_id = document["documentId"]

    paragraphs: list[dict[str, str]] = []

    def add(text: str, style: str = "NORMAL_TEXT") -> None:
        paragraphs.append({"text": text, "style": style})

    add("YOUTUBE TO KNOWLEDGE PIPELINE", "TITLE")
    add(f"Video title: {title}")
    add(f"Source URL: {video_url}")
    add(f"LLM model: {GEMINI_MODEL}")
    add("KEY TAKEAWAYS", "HEADING_1")

    for point in material.summary:
        add(point, "BULLET")

    add("", "NORMAL_TEXT")
    add("KNOWLEDGE ASSESSMENT", "HEADING_1")

    for number, question in enumerate(material.questions, start=1):
        add(f"Question {number}: {question.question}", "HEADING_2")
        for option_index, option in enumerate(question.options):
            label = "ABCD"[option_index]
            add(f"{label}. {option}", "BULLET")
        add(f"Correct answer: {question.correct_answer}", "NORMAL_TEXT")
        add(f"Rationale: {question.rationale}", "NORMAL_TEXT")
        add("", "NORMAL_TEXT")

    add("Generated by the YouTube-to-Knowledge Pipeline.", "NORMAL_TEXT")

    full_text_parts: list[str] = []
    ranges: list[dict[str, int | str]] = []
    current_index = 1  # The first editable document index is 1.

    for paragraph in paragraphs:
        paragraph_text = paragraph["text"] + "\n"
        paragraph_length = utf16_length(paragraph_text)
        start_index = current_index
        end_index = start_index + paragraph_length
        ranges.append({
            "start": start_index,
            "end": end_index,
            "style": paragraph["style"],
        })
        full_text_parts.append(paragraph_text)
        current_index = end_index

    insert_text = "".join(full_text_parts)
    requests: list[dict] = [
        {"insertText": {"location": {"index": 1}, "text": insert_text}}
    ]

    for item in ranges:
        paragraph_range = {
            "startIndex": int(item["start"]),
            "endIndex": int(item["end"]),
        }
        style = item["style"]

        if style in {"TITLE", "HEADING_1", "HEADING_2"}:
            requests.append({
                "updateParagraphStyle": {
                    "range": paragraph_range,
                    "paragraphStyle": {"namedStyleType": style},
                    "fields": "namedStyleType",
                }
            })
        elif style == "BULLET":
            requests.append({
                "createParagraphBullets": {
                    "range": paragraph_range,
                    "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE",
                }
            })

    docs.documents().batchUpdate(
        documentId=document_id,
        body={"requests": requests},
    ).execute()

    return f"https://docs.google.com/document/d/{document_id}/edit"


def main() -> int:
    print("\n====== YOUTUBE-TO-KNOWLEDGE PIPELINE ======\n")

    if not GEMINI_API_KEY or GEMINI_API_KEY == "YOUR_GEMINI_API_KEY":
        print("ERROR: Add your Gemini API key to the .env file first.")
        return 1

    video_url = input("Paste a YouTube video URL: ").strip()
    if not video_url:
        print("ERROR: A YouTube URL is required.")
        return 1

    try:
        print("\n[1/4] Validating video URL and retrieving title...")
        video_id = extract_video_id(video_url)
        title = get_video_title(video_url, video_id)
        print(f"Video: {title}")

        print("\n[2/4] Extracting and cleaning transcript...")
        transcript = extract_transcript(video_id)
        print(f"Transcript length: {len(transcript):,} characters")

        print("\n[3/4] Generating summary and five MCQs with Gemini...")
        material = generate_learning_material(transcript)
        print(f"Generated {len(material.summary)} summary points and {len(material.questions)} questions.")

        print("\n[4/4] Creating Google Doc...")
        document_url = create_google_doc(title, video_url, material)

        print("\n====== PIPELINE COMPLETED ======")
        print(f"Google Doc: {document_url}")
        return 0

    except KeyboardInterrupt:
        print("\nStopped by user.")
        return 130
    except Exception as error:
        print(f"\nPIPELINE FAILED: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
