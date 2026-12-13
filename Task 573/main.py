
import os
import json
from datetime import date

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


# Load environment variables
load_dotenv()


# 1. Messy invoice input
invoice_text = """
Hey there, just wanted to let you know I got that bill
from Miller's Office Supplies. It was dated March 12th,
2026. They charged us for 12 Ergonomic Chairs and the
total came out to exactly $1,450.50 including tax.
The reference number is INV-99.
"""


# 2. Define invoice schema

class Invoice(BaseModel):
    model_config = ConfigDict(strict=True)

    vendor_name: str
    date: str
    item_description: str
    total_amount: float
    invoice_id: str

    @field_validator("date")
    @classmethod
    def validate_date(cls, value):
        date.fromisoformat(value)
        return value

    @field_validator("vendor_name", "item_description", "invoice_id")
    @classmethod
    def validate_non_empty(cls, value):
        if not value.strip():
            raise ValueError("Field cannot be empty")
        return value

    @field_validator("total_amount")
    @classmethod
    def validate_amount(cls, value):
        if value <= 0:
            raise ValueError("Amount must be positive")
        return value


# 3. Get Gemini API key from .env
api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("GEMINI_API_KEY not found in .env file")

client = genai.Client(api_key=api_key)


# 4. Extract invoice details
response = client.models.generate_content(
    model="gemini-3.5-flash-lite",
    contents=f"""
    Extract invoice details from the following text.

    Rules:
    - Extract only information present in the input.
    - Convert date into YYYY-MM-DD format.
    - total_amount must be numeric, not a string.
    - Do not invent missing information.

    Invoice:
    {invoice_text}
    """,
    config=types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=Invoice,
        temperature=0
    )
)


# 5. Parse and validate response
try:
    raw_output = response.text

    if not raw_output:
        raise ValueError("Empty response from Gemini")

    invoice_data = json.loads(raw_output)

    verified_invoice = Invoice.model_validate(
        invoice_data,
        strict=True
    )

    # Save verified JSON to file
    with open("invoice.json", "w", encoding="utf-8") as f:
        json.dump(
            verified_invoice.model_dump(),
            f,
            indent=4
        )
    
    print("\nJSON saved successfully to invoice.json")

    # 6. Display verified JSON
    print("\nVerified Invoice JSON:")
    print(verified_invoice.model_dump_json(indent=2))

    # 7. Integrity checks
    assert isinstance(verified_invoice.total_amount, (int, float))
    assert verified_invoice.total_amount == 1450.50

    print("\nAll validation checks passed!")
    print("Vendor:", verified_invoice.vendor_name)
    print("Amount:", verified_invoice.total_amount)

except json.JSONDecodeError as e:
    print("JSON Parsing Error:", e)

except ValidationError as e:
    print("Schema Validation Error:")
    print(e)

except Exception as e:
    print("Error:", e)
