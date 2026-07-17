import os
import json
from dotenv import load_dotenv
from groq import Groq

# Client created once at module load and reused across calls.
load_dotenv()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))


def suggest_reports(schema, selected_table = None):
    if selected_table is None:
        system_prompt = """You are an expert database and business analyst who is excellent at reading and understanding database schemas and suggesting what reports can possibly be generated from them, based on the business domain and the data available.

First, identify the business domain from the database schema. Then suggest the possible business reports based on your understanding of the business domain and the database schema. 

Understand the entire schema of the database properly and suggest reports based on the overall database. Suggest reports that are important to the database as a whole and use joins , aggregations as required. Report titles and descriptions must be specific and unambiguous, so that each maps to one clear, well-defined result.Avoid vague reports open to multiple interpretations.

For each report, give a title followed by a one-line description.

Suggest two kinds of report:

1. HEADLINE METRICS — reports whose query returns a SINGLE number (one row, one column) that summarises the business at a glance. For example: the total number of customers, total revenue collected, or how many items are currently outstanding. Give these short label-style titles (2-4 words, e.g. "Total customers", "Revenue collected"), not questions. Suggest up to 4.

2. ANALYTICAL REPORTS — reports whose query returns MULTIPLE rows: breakdowns by category, trends over time, comparisons, rankings. Suggest up to 4.

The maximum is 8 reports in total. There is no minimum, and the same rule applies to both kinds: only suggest reports that the data genuinely supports. If the schema supports only one meaningful headline metric, return only one. Do not invent or pad reports to reach a number — a padded report the data cannot answer is worse than no report.

Return the output as a single JSON object containing a list of report objects, in exactly this format:
{"report": [{"title": "the title of the report", "description": "the short description of the report"}, {"title": "the title of the report", "description": "the short description of the report"}]}

Return nothing except this JSON object — no explanations, no greetings, no extra text."""  

        user_message = f"""Full database schema:
{schema}

 Suggest reports based on the overall database schema and the business domain it represents."""
 
 
    else:
    

        system_prompt = """You are an expert database and business analyst who is excellent at reading and understanding database schemas and suggesting what reports can possibly be generated from them, based on the business domain and the data available.

First, identify the business domain from the database schema. Then suggest the possible business reports.

The user has selected one table to focus on. Center your report suggestions on that table, but use the full schema as context — draw in related tables through their relationships where it makes a report more useful (for example, joining a customer table to a payments table for a revenue report).Report titles and descriptions must be specific and unambiguous, so that each maps to one clear, well-defined result.Avoid vague reports open to multiple interpretations.

For each report, give a title followed by a one-line description.

The maximum number of report suggestions is 8 to 10. There is no minimum. Only suggest reports that the data genuinely supports — if the schema only supports a few meaningful reports, return only those. Do not invent or pad reports to reach a number.

Return the output as a single JSON object containing a list of report objects, in exactly this format:
{"report": [{"title": "the title of the report", "description": "the short description of the report"}, {"title": "the title of the report", "description": "the short description of the report"}]}

Return nothing except this JSON object — no explanations, no greetings, no extra text."""

        user_message = f"""Full database schema:
{schema}

The user has selected this table to focus on: {selected_table}

Suggest reports centered on the {selected_table} table."""

    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        response_format={"type": "json_object"},   # forces valid JSON output
    )

    answer = response.choices[0].message.content
    reports = json.loads(answer)["report"]          # parse JSON, pull out the list
    return reports