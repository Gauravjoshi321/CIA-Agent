import os
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from agent.tools.read import list_dir

load_dotenv()
client = anthropic.Anthropic()

REPO = Path("../buggy_shop").resolve()

tools = [
    {
        "name": "list_dir",
        "description": "List files and folders in a directory of the repo. Folders and with '/'.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Folder path relative to the repo root, eg: 'src'",
                }
            },
            "required": ["path"],
        },
    }
]


def call_llm(messages, max_tokens: int = 1000, tools=tools):
    response = client.messages.create(
        model=os.environ["LLM_MODEL"],
        max_tokens=max_tokens,
        tools=tools,
        messages=messages,
    )

    return response


call_1 = call_llm(
    [
        {
            "role": "user",
            "content": "What files are in the src folder",
        }
    ]
)

print(call_1)

# if call_1.stop_reason == "tool_use":
#     for block in call_1.content:
#         if block.type == "tool_use":
#             tool_result = list_dir(REPO, block.input["path"])

#             messages = [
#                 {
#                     "role": "user",
#                     "content": "What files are in the src folder",
#                 },
#                 {
#                     "role": "assistant",
#                     "content": call_1.content,
#                 },
#                 {
#                     "role": "user",
#                     "content": [
#                         {
#                             "type": "tool_result",
#                             "tool_use_id": block.id,
#                             "content": tool_result,
#                         }
#                     ],
#                 },
#             ]

#             call_2 = call_llm(messages=messages)

#             print("second stop_reason: ", call_2.stop_reason)

#             for b in call_2.content:
#                 if b.type == "text":
#                     print(b.text)
