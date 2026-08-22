from research_agent.ollama import parse_model_reply


def test_parse_model_reply_converts_ollama_tool_call_arguments() -> None:
    """Would catch loss of structured tool arguments from Ollama responses."""
    reply = parse_model_reply(
        {
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "function": {
                            "name": "search_technical",
                            "arguments": '{"query":"onsets"}',
                        }
                    }
                ],
            }
        }
    )

    assert reply.tool_calls[0].name == "search_technical"
    assert reply.tool_calls[0].arguments == {"query": "onsets"}
