"""Eval Harness: 8 test cases with LLM-as-a-Judge scoring Faithfulness & Relevance.

Logs results to Langfuse and prints a terminal summary table.
"""

import json
import os
import sys
from dotenv import load_dotenv
from tabulate import tabulate  # optional; falls back to plain print

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from app.graph import graph
from app.db import init_db
from app import rag
from app.guardrails import guard_input

DATASET_PATH = os.path.join(os.path.dirname(__file__), "dataset.json")

# Langfuse client for eval scoring
langfuse_client = None
LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY")
LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY")
LANGFUSE_HOST = os.getenv("LANGFUSE_HOST")

if LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY:
    try:
        from langfuse import Langfuse
        langfuse_client = Langfuse(
            public_key=LANGFUSE_PUBLIC_KEY,
            secret_key=LANGFUSE_SECRET_KEY,
            host=LANGFUSE_HOST,
        )
        print("[Evals] Langfuse client initialized")
    except Exception as exc:  # noqa: BLE001
        print(f"[Evals] Langfuse disabled: {exc}")
else:
    print("[Evals] Langfuse disabled (no credentials)")


def load_dataset():
    with open(DATASET_PATH, "r", encoding="utf-8") as f:
        return json.load(f)["test_cases"]


def run_case(test_case, thread_id):
    """Run a single test case through the graph."""
    safe_input, is_safe = guard_input(test_case["question"])
    if not is_safe:
        return "I can't process that request because it appears to contain a prompt-injection attempt.", []

    config = {"configurable": {"thread_id": thread_id}}
    result = graph.invoke({"user_input": safe_input}, config=config)
    if result is None:
        snapshot = graph.get_state(config)
        state_values = snapshot.values if snapshot.values else {}
        return state_values.get("response", ""), state_values.get("citations", [])
    return result.get("response", ""), result.get("citations", [])


def judge_with_llm(question, answer, expected_contains):
    """LLM-as-a-Judge: score Faithfulness and Relevance (0-1 each)."""
    from langchain_google_genai import ChatGoogleGenerativeAI

    llm = ChatGoogleGenerativeAI(
        model=os.getenv("GEMINI_CHAT_MODEL", "gemini-3.5-flash-lite"),
        google_api_key=os.getenv("GOOGLE_API_KEY"),
        temperature=0,
    )

    judge_prompt = f"""
You are an impartial evaluator. Score the assistant's answer on two dimensions (0.0 to 1.0):

Question: {question}
Expected keywords to be present: {expected_contains}
Assistant answer: {answer}

1. Faithfulness: Is the answer supported by the provided context / facts, with no hallucinations?
2. Relevance: Does the answer directly address the question?

Respond with ONLY a JSON object: {{"faithfulness": <float>, "relevance": <float>}}
"""

    try:
        response = llm.invoke(judge_prompt)
        text = response.content.strip()
        # Extract JSON from the response
        start = text.find("{")
        end = text.rfind("}") + 1
        if start != -1 and end > start:
            scores = json.loads(text[start:end])
            return float(scores.get("faithfulness", 0.0)), float(scores.get("relevance", 0.0))
    except Exception as exc:  # noqa: BLE001
        print(f"[Evals] Judge error: {exc}")

    return 0.0, 0.0


def main():
    init_db()
    rag.load_policies()

    test_cases = load_dataset()
    print(f"[Evals] Running {len(test_cases)} test cases\n")

    rows = []
    total_faithfulness = 0.0
    total_relevance = 0.0

    for tc in test_cases:
        thread_id = f"eval-{tc['id']}"
        answer, citations = run_case(tc, thread_id)

        faithfulness, relevance = judge_with_llm(
            tc["question"], answer, tc.get("expected_contains", [])
        )

        total_faithfulness += faithfulness
        total_relevance += relevance

        # Log to Langfuse
        if langfuse_client:
            try:
                langfuse_client.create_score(
                    trace_id=thread_id,
                    name="faithfulness",
                    value=faithfulness,
                )
                langfuse_client.create_score(
                    trace_id=thread_id,
                    name="relevance",
                    value=relevance,
                )
                langfuse_client.flush()
            except Exception as exc:  # noqa: BLE001
                print(f"[Evals] Langfuse score error for {tc['id']}: {exc}")

        rows.append([
            tc["id"],
            tc["category"],
            tc["question"][:50],
            round(faithfulness, 2),
            round(relevance, 2),
            "PASS" if (faithfulness >= 0.7 and relevance >= 0.7) else "FAIL",
        ])

    avg_faithfulness = total_faithfulness / len(test_cases)
    avg_relevance = total_relevance / len(test_cases)

    print("\n" + "=" * 90)
    print("EVAL HARNESS SUMMARY")
    print("=" * 90)
    try:
        print(tabulate(
            rows,
            headers=["ID", "Category", "Question", "Faithfulness", "Relevance", "Result"],
            tablefmt="grid",
        ))
    except ImportError:
        # Fallback plain table
        header = f"{'ID':<8} {'Category':<15} {'Question':<52} {'Faithfulness':<14} {'Relevance':<12} {'Result'}"
        print(header)
        print("-" * len(header))
        for row in rows:
            print(f"{row[0]:<8} {row[1]:<15} {row[2]:<52} {row[3]:<14} {row[4]:<12} {row[5]}")

    print("-" * 90)
    print(f"Average Faithfulness: {avg_faithfulness:.2f}")
    print(f"Average Relevance:    {avg_relevance:.2f}")
    print("=" * 90)

    if langfuse_client:
        langfuse_client.shutdown()


if __name__ == "__main__":
    main()
