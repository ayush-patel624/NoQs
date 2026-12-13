import os
from pathlib import Path

from dotenv import load_dotenv
from crewai import Agent, Task, Crew, Process, LLM
from crewai_tools import SerperDevTool

# Load credentials from the local .env file.
load_dotenv()

required = ["GEMINI_API_KEY", "SERPER_API_KEY"]
missing = [name for name in required if not os.getenv(name)]
if missing:
    raise EnvironmentError(
        f"Missing environment variable(s): {', '.join(missing)}. "
        "Copy .env.example to .env and add your API keys."
    )

model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
llm = LLM(
    model=f"gemini/{model_name}",
    api_key=os.getenv("GEMINI_API_KEY"),
    temperature=0.3,
)

search_tool = SerperDevTool()

researcher = Agent(
    role="Senior Research Analyst",
    goal=(
        "Identify three well-supported breakthroughs or trends in agentic "
        "workflows relevant to 2026, explaining their technical significance "
        "and practical industry use cases."
    ),
    backstory=(
        "You are a meticulous AI research analyst specializing in agentic "
        "workflows, multi-agent architectures, tool use, evaluation, and "
        "enterprise adoption. You distinguish verified developments from "
        "speculation, prefer recent primary sources, and include source links."
    ),
    tools=[search_tool],
    llm=llm,
    verbose=True,
    allow_delegation=False,
)

writer = Agent(
    role="Content Strategist",
    goal=(
        "Turn the research report into a clear, engaging and technically "
        "accurate LinkedIn post using the Hook-Value-CTA structure."
    ),
    backstory=(
        "You are a content strategist experienced in professional storytelling "
        "and LinkedIn communication. You make complex technical ideas accessible "
        "without exaggerating claims or inventing facts."
    ),
    llm=llm,
    verbose=True,
    allow_delegation=False,
)

research_task = Task(
    description=(
        "Research current developments in agentic workflows relevant to 2026. "
        "Identify exactly three distinct breakthroughs or trends. For each, "
        "explain what it is, why it matters technically, one practical industry "
        "use case, and provide source URLs. Prioritize recent and credible "
        "sources. Clearly flag uncertainty and do not fabricate dates, products, "
        "benchmarks, or citations."
    ),
    expected_output=(
        "A structured research report with exactly three trends. Each trend "
        "must include an explanation, technical significance, an industry use "
        "case, and source URLs, followed by a short overall takeaway."
    ),
    agent=researcher,
)

writing_task = Task(
    description=(
        "Use only the Research Report supplied in the preceding task as the "
        "factual basis. Write a LinkedIn post with: HOOK (an attention-grabbing "
        "opening), VALUE (explain the three findings in accessible language and "
        "why they matter), and CTA (one thoughtful question inviting discussion). "
        "Keep it professional, concise, readable, and technically accurate. "
        "Do not invent facts or imply that the author personally built or deployed "
        "these systems. Include a small set of relevant hashtags."
    ),
    expected_output=(
        "A polished LinkedIn post with a strong hook, useful explanation of the "
        "three researched trends, a clear call to action, and relevant hashtags."
    ),
    agent=writer,
    context=[research_task],
)

crew = Crew(
    agents=[researcher, writer],
    tasks=[research_task, writing_task],
    process=Process.sequential,
    verbose=True,
)

def main():
    print("\n=== Starting Multi-Agent Research & Content Squad ===\n")
    result = crew.kickoff()

    output_dir = Path(__file__).parent
    post_path = output_dir / "linkedin_post.md"
    post_path.write_text(str(result), encoding="utf-8")

    print("\n=== AGENT HANDOFF LOG ===")
    print("1. Researcher searched for current agentic-workflow developments.")
    print("2. Researcher produced the Research Report.")
    print("3. CrewAI passed the research task output to the Writer as context.")
    print("4. Writer converted the findings into a Hook-Value-CTA LinkedIn post.")
    print(f"\nFinal post saved to: {post_path}")
    print("\n=== FINAL LINKEDIN POST ===\n")
    print(result)

if __name__ == "__main__":
    main()
