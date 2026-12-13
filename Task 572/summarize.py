
import os
from dotenv import load_dotenv
from google import genai
from google.genai import errors

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("Gemini API key not found. Check your .env file.")

client = genai.Client(api_key=api_key)

try:
    with open("input.txt", "r", encoding="utf-8") as file:
        text = file.read()

    if not text.strip():
        raise ValueError("Input file is empty.")

    prompt = f"""
    You are a professional text summarizer.
    Be concise and output exactly 3 bullet points.

    Summarize the following text:

    {text}
    """

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt
    )

    print("\n===== GENERATED SUMMARY =====\n")
    print(response.text)

except FileNotFoundError:
    print("Error: input.txt not found.")

except errors.APIError as e:
    print(f"Gemini API Error: {e.code} - {e.message}")

except Exception as e:
    print(f"Unexpected Error: {e}")

finally:
    client.close()
