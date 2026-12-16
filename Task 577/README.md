# YouTube-to-Knowledge Pipeline

A Python project that extracts a YouTube transcript, uses Gemini 3.5 Flash-Lite to create learning notes and exactly five MCQs, validates the response, and writes the result to a Google Doc.

## Features

- Accepts common YouTube URL formats (`watch`, `youtu.be`, `shorts`, `embed`, and `live`).
- Fetches accessible captions with `youtube-transcript-api`.
- Cleans caption artifacts and splits very long transcripts into segments.
- Uses Gemini structured output with Pydantic validation.
- Generates a professional summary and exactly five four-option questions with correct answers and rationales.
- Creates a formatted Google Doc using the Google Docs API.
- Uses OAuth 2.0 for Google Docs access; Gemini API keys do not grant permission to edit a user's Google Docs.

## Free-service note

The project does not require paid hosting, a database, or a paid third-party transcription service. Gemini API usage is subject to Google's current free-tier eligibility, model availability, and quotas. Check the model and account limits in Google AI Studio before running. Do not enable billing if you intend to keep the project strictly free. Google Docs API usage is not separately charged for this basic personal workflow, but normal Google account and API quotas apply.

## 1. Requirements

- Python 3.11 or newer
- A Gemini API key from <https://aistudio.google.com/apikey>
- A Google Cloud project with the Google Docs API enabled
- OAuth 2.0 Desktop app credentials for the Google account where the document should be created
- Internet access to reach YouTube, Gemini, and Google APIs

## 2. Set up the project (Windows PowerShell)

Open this folder in VS Code, then run:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell blocks activation, run this in the same terminal and activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## 3. Configure Gemini

1. Create a key at <https://aistudio.google.com/apikey>.
2. Copy `.env.example` to a new file named `.env`.
3. Replace `YOUR_GEMINI_API_KEY` with your key.
4. Keep the model setting as `gemini-3.5-flash-lite` unless you intentionally choose another available model.

Example `.env`:

```env
GEMINI_API_KEY=your_real_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
GOOGLE_OAUTH_CLIENT_FILE=credentials.json
GOOGLE_OAUTH_TOKEN_FILE=token.json
```

Do not commit `.env` or share your API key. The model ID is documented by Google, but availability on the free tier can vary by account, region, quota, and policy. Verify access in AI Studio before running; this project does not automatically switch to a paid model.

## 4. Configure Google Docs OAuth

A Gemini API key cannot authorize creation or editing of private Google Docs. This project uses OAuth 2.0 for that separate permission.

1. Open <https://console.cloud.google.com/> and create a Google Cloud project.
2. In **APIs & Services → Library**, enable **Google Docs API**.
3. Open **Google Auth Platform** and configure the app branding and audience.
4. For a personal Gmail account, choose **External** and leave the app in **Testing** mode.
5. Add your own Google account as a test user.
6. Under **Clients**, create an OAuth client with application type **Desktop app**.
7. Download the client JSON and save it in this project folder as `credentials.json`.

The first run opens a browser window. Sign in with the Google account that should own the document and approve the requested Docs permission. The program saves a local `token.json` for later runs. Keep both OAuth files private; neither belongs in GitHub.

## 5. Run the pipeline

```powershell
python main.py
```

Paste a YouTube URL when prompted. When processing succeeds, the console prints the new Google Doc URL.

## 6. Common issues

- **Gemini 403 / model unavailable:** Confirm the model is enabled for your API key and account. Check AI Studio's free-tier limits. Do not enable billing if you require a free-only setup.
- **Gemini 429:** You have reached a rate or quota limit. Wait for the quota to reset or reduce testing frequency.
- **No transcript available:** Choose a video with accessible captions. The library cannot guarantee transcripts for every video.
- **OAuth access blocked:** Confirm your Google account is listed as a test user and that the Google Docs API is enabled.
- **Invalid OAuth credentials:** Download a new Desktop app OAuth JSON file and replace `credentials.json`.
- **OAuth scope changed:** Delete `token.json` and authenticate again.

## 7. Project files

```text
youtube-knowledge-pipeline/
├── main.py
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
└── CASE_STUDY.md
```

`credentials.json`, `.env`, and `token.json` are intentionally not included in the ZIP because they contain account-specific secrets or tokens.

## 8. Push to GitHub

After testing, initialize Git and commit the project:

```powershell
git init
git add main.py requirements.txt .env.example .gitignore README.md CASE_STUDY.md
git commit -m "Build YouTube-to-Knowledge Pipeline"
```

Create a GitHub repository and follow GitHub's instructions to add the remote and push. Verify that `.env`, `credentials.json`, and `token.json` are not present in the repository.
