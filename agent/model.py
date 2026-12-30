"""Local Qwen tool calls over the llama.cpp chat API."""

import re
from typing import Literal

import httpx
from pydantic import BaseModel


class Call(BaseModel):
    tool: Literal["lookup", "summarize", "chart", "table", "audit"]


class Model:
    def __init__(self, url):
        self.url = url.rstrip("/") + "/v1/chat/completions"

    def chat(self, messages, schema=None):
        kwargs = {}
        if schema:
            kwargs["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "action", "schema": schema},
            }
        response = httpx.post(
            self.url,
            timeout=35,
            trust_env=False,
            json={
                "model": "qwen3",
                "temperature": 0,
                "max_tokens": 96,
                "messages": messages,
                **kwargs,
            },
        )
        response.raise_for_status()
        text = response.json()["choices"][0]["message"]["content"]
        if not isinstance(text, str) or not text.strip():
            raise ValueError("The model returned no text.")
        return text.strip()

    def route(self, question, history):
        content = self.chat(
            [
                {
                    "role": "system",
                    "content": "Call a Census tool. lookup for facts, comparisons or rankings. summarize for key findings or report highlights. chart for graphs. table for tabular output. audit for inconsistencies. Return JSON with tool only.",
                },
                *history,
                {"role": "user", "content": question},
            ],
            Call.model_json_schema(),
        )
        return Call.model_validate_json(content)

    def program(self, mode, error):
        task = {
            "descending": "Sort rows high to low by second element. Use sorted and lambda with reverse=True.",
            "keep": "Return all pairs in input order with a list comprehension. Iterate over rows.",
            "difference": "Compute the absolute difference of the two numeric values in rows. Return a single number. Use abs.",
        }[mode]
        # Describe the result shape, not the raw data, to avoid hard-coded answers.
        prompt = f"Write ONE Python expression only. An existing variable rows is a list of pairs (label,value). {task} No markdown."
        if error:
            prompt += f"\nRepair this failed attempt: {error[:350]}. {task}"
        text = self.chat([{"role": "user", "content": prompt}])
        return re.sub(r"^```(?:python)?\s*|\s*```$", "", text.strip()).strip()
