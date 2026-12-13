# Multi-Agent Research & Content Squad

A small CrewAI project with two specialized agents:
- **Researcher:** finds three current agentic-workflow developments and produces a sourced research report.
- **Writer:** receives the research report and turns it into a LinkedIn post using Hook-Value-CTA.

The workflow uses **sequential execution**. The Writer task explicitly receives `context=[research_task]`, so it runs after the Researcher and can use the Researcher's output.

## 1. Requirements

- Python 3.10–3.13 (use a version supported by your installed CrewAI release)
- Gemini API key
- Serper API key

## 2. Setup

```bash
python -m venv .venv
```

Activate the environment:

**Windows PowerShell**
```powershell
.venv\Scripts\Activate.ps1
```

**macOS/Linux**
```bash
source .venv/bin/activate
```

Install packages:

```bash
pip install -r requirements.txt
```

## 3. Configure API keys

Copy `.env.example` to `.env` and fill in your credentials:

```env
GEMINI_API_KEY=your_new_gemini_key
GEMINI_MODEL=gemini-3.5-flash-lite
SERPER_API_KEY=your_new_serper_key
```

The API keys pasted into the chat should be treated as exposed. Revoke/rotate them in their provider dashboards, then put the newly generated keys in `.env`. Do not share `.env` or commit it to GitHub.

## 4. Run

```bash
python main.py
```

The script prints CrewAI's execution logs, a concise handoff log, and the final LinkedIn post. It saves the post to `linkedin_post.md`.

## 5. Architecture

```text
Researcher Agent
      |
      v
Research Task
      |
      | task output / context
      v
Writer Agent
      |
      v
Writing Task
      |
      v
linkedin_post.md
```

## 6. Concepts demonstrated

- **Agent:** a configured AI worker with a role, goal, backstory, LLM, and optional tools.
- **Task:** a defined unit of work with instructions, an assigned agent, and an expected output.
- **Crew:** coordinates the agents and tasks.
- **Sequential process:** runs tasks in the order supplied.
- **Context handoff:** `context=[research_task]` makes the Research Task output available to the Writing Task.
- **Tools:** `SerperDevTool` gives the Researcher web-search capability.
- **LLM:** both agents use the configured Gemini model.

## Troubleshooting

- If the model identifier is unavailable to your Gemini account, check the model name and access in Google's Gemini documentation and update `GEMINI_MODEL`.
- If search fails, verify that `SERPER_API_KEY` is valid and that your Serper account has available usage.
- If CrewAI reports a package/API compatibility error, upgrade the packages in the active virtual environment and consult the current CrewAI docs: https://docs.crewai.com/
