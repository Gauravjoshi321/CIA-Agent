import os
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from agent.tools.registry import TOOLS, run_tool

load_dotenv()
client = anthropic.Anthropic()

SYSTEM_PROMPT = (
    Path(__file__).parent.joinpath("prompts", "system.md").read_text(encoding="utf-8")
)


def call_llm(messages, max_tokens: int = 4000, tools=TOOLS):
    response = client.messages.create(
        model=os.environ["LLM_MODEL"],
        max_tokens=max_tokens,
        tools=tools,
        messages=messages,
        system=SYSTEM_PROMPT,
    )

    return response


def cost(step, total_in, total_out):
    # Haiku 5.5 prices per token
    cost = total_in * 0.10 / 1_000_000 + total_out * 0.50 / 1_000_000
    print(f"steps={step} tokens in={total_in} out={total_out} cost=${cost:.4f}")


def run_agent(
    repo: Path, task: str, max_steps: int = 30, usage: dict | None = None
) -> str:
    """Let Claude work on `repo` with tools until it's done. Returns Claude's final message.

    Pass a dict as `usage` to get steps / tokens / cost back (the benchmark uses this).
    """
    messages = [{"role": "user", "content": task}]

    total_in = total_out = 0
    if usage is None:
        usage = {}  # caller doesn't care: fill a throwaway dict

    for step in range(
        1, max_steps + 1
    ):  # like: for (let step = 1; step <= maxSteps; step++)
        # TODO 1: call Claude with model, max_tokens=4000, tools=TOOLS, messages
        response = call_llm(messages=messages)

        total_in += response.usage.input_tokens
        total_out += response.usage.output_tokens
        cost(step, total_in, total_out)
        usage.update(
            steps=step,
            tokens_in=total_in,
            tokens_out=total_out,
            cost=total_in * 0.10 / 1_000_000 + total_out * 0.50 / 1_000_000,
        )

        # TODO 2: append Claude's reply to messages ({"role": "assistant", "content": response.content})
        messages.append({"role": "assistant", "content": response.content})
        # TODO 3: if stop_reason is NOT "tool_use" -> Claude is done: return the text of the reply
        if response.stop_reason != "tool_use":
            return "\n".join(b.text for b in response.content if b.type == "text")
        # TODO 4: for each tool_use block:
        tool_responses = []
        for block in response.content:
            if block.type == "tool_use":
                result = run_tool(repo, block.name, block.input)
                print(f"[{step}] {block.name} {block.input}")
                tool_responses.append(
                    {"type": "tool_result", "tool_use_id": block.id, "content": result}
                )
        # TODO 5: append ONE user message whose content is that list of tool_results
        messages.append({"role": "user", "content": tool_responses})

    return "error: hit the step limit without finishing"


if __name__ == "__main__":
    repo = Path("../buggy_shop").resolve()
    print(
        run_agent(
            repo,
            "Briefly describe what this repo does. Read only, don't edit anything.",
        )
    )
