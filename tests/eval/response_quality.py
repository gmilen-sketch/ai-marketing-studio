"""Local LLM-as-judge for `custom_response_quality` (see eval_config.yaml)."""

from pydantic import BaseModel

from app.model_router import (
    build_generate_content_config,
    create_genai_client,
    get_fast_model,
    with_genai_retry,
)


class _Verdict(BaseModel):
    score: int  # 1-5
    explanation: str


def evaluate(instance):
    reference = instance.get("reference")
    rubric = (
        "Grade the agent's final response on a 1-5 scale (1 poor, 5 excellent) for "
        "accuracy, relevance, and clarity."
    )
    if reference:
        rubric += (
            " The response should agree with the expected answer below; penalize "
            "factual disagreement with it."
        )
    prompt = (
        f"You are an expert QA evaluator for an enterprise AI assistant. {rubric}\n"
        f"User Prompt: {instance.get('prompt', '')}\n"
        f"Final Response: {instance.get('response', '')}\n"
    )
    if reference:
        prompt += f"Expected Answer (ground truth): {reference}\n"
    prompt += f"Full Agent Trace: {instance.get('agent_data', '')}\n"

    client = create_genai_client()
    model_name = get_fast_model()
    response = with_genai_retry(
        lambda: client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=build_generate_content_config(
                model_name,
                response_mime_type="application/json",
                response_schema=_Verdict,
            ),
        )
    )
    verdict = response.parsed
    if verdict is None:  # model returned nothing usable
        return {"score": 0, "explanation": response.text or ""}
    return {"score": max(1, min(5, verdict.score)), "explanation": verdict.explanation}
