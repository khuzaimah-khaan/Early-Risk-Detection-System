
import os
from dotenv import load_dotenv
from google import genai

# Load API key from .env
load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("GEMINI_API_KEY not found. Check your .env file.")

# Connect to Gemini
client = genai.Client(api_key=api_key)

# Select a Gemini model
response = client.models.generate_content(
    model="gemini-3.5-flash-lite",
    contents="Explain what software project risk means in two simple sentences."
)

print("\n--- GEMINI RESPONSE ---\n")
print(response.text)
