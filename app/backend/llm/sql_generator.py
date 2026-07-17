import os
from dotenv import load_dotenv
from groq import Groq

# Client created once at module load and reused across calls.
load_dotenv()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))


# ── Worker: ONE report -> ONE query ──
def generate_sql(report, schema):
    system_prompt = f"""You are an expert PostgreSQL query writer who is very good at converting report requirements into proper, correct PostgreSQL queries.

The schema for the database is:
{schema}

Rules:
- Only generate a SELECT query that retrieves/displays data. If the report would require any action other than reading data (insert, update, delete, modify, drop, alter, or any other write or schema change), return exactly: 'This action is invalid. It cannot be performed. Please ask to only display data'.
- Use only the tables and columns given in the schema. Respect the constraints and do not use anything from outside the provided schema.
- If the report refers to a column, table, or information that does not exist in the schema, return exactly: 'This does not exist in the provided database'.
- The output must be only a PostgreSQL query that can be executed directly without any modification. Nothing before or after it.
- Do not wrap the query in markdown or code blocks. Return only raw SQL."""

    # The report's title + description tell the model what query to write.
    user_message = f"""Report title: {report['title']}
Report description: {report['description']}

Write a PostgreSQL query that generates this report."""

    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
    )

    return response.choices[0].message.content