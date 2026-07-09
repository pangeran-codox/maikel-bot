from config.settings import (
    LLM_PROVIDER,
    GROQ_API_KEY, GROQ_MODEL,
    OLLAMA_BASE_URL, OLLAMA_MODEL,
    OPENROUTER_API_KEY, OPENROUTER_MODEL,
    STREAM_RESPONSE, MAX_TOKENS, TEMPERATURE,
)


def _get_client():
    """Buat client sesuai provider yang aktif."""
    if LLM_PROVIDER == "groq":
        from groq import Groq
        return Groq(api_key=GROQ_API_KEY), GROQ_MODEL

    elif LLM_PROVIDER == "ollama":
        from openai import OpenAI
        return OpenAI(base_url=OLLAMA_BASE_URL, api_key="ollama"), OLLAMA_MODEL

    elif LLM_PROVIDER == "openrouter":
        from openai import OpenAI
        return OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=OPENROUTER_API_KEY,
        ), OPENROUTER_MODEL

    else:
        raise ValueError(f"LLM_PROVIDER tidak dikenal: {LLM_PROVIDER}")


def chat(messages: list, system_prompt: str, stream: bool = None) -> str:
    """
    Kirim pesan ke LLM dan kembalikan response.

    Args:
        messages     : list of {"role": ..., "content": ...}
        system_prompt: instruksi sistem / persona
        stream       : override setting STREAM_RESPONSE jika diperlukan

    Returns:
        String response dari LLM
    """
    client, model = _get_client()
    use_stream = STREAM_RESPONSE if stream is None else stream

    full_messages = [{"role": "system", "content": system_prompt}] + messages

    response = client.chat.completions.create(
        model=model,
        messages=full_messages,
        stream=use_stream,
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
    )

    if use_stream:
        return _handle_stream(response)
    else:
        return response.choices[0].message.content


def _handle_stream(stream) -> str:
    """Handle streaming response, print live ke terminal."""
    print("\n🤖 Bot: ", end="", flush=True)
    full_response = ""
    for chunk in stream:
        delta = chunk.choices[0].delta.content or ""
        print(delta, end="", flush=True)
        full_response += delta
    print("\n")
    return full_response


def get_provider_info() -> dict:
    """Info provider yang sedang aktif."""
    if LLM_PROVIDER == "groq":
        return {"provider": "Groq", "model": GROQ_MODEL, "type": "online"}
    elif LLM_PROVIDER == "ollama":
        return {"provider": "Ollama", "model": OLLAMA_MODEL, "type": "local"}
    elif LLM_PROVIDER == "openrouter":
        return {"provider": "OpenRouter", "model": OPENROUTER_MODEL, "type": "online"}
    return {"provider": "unknown", "model": "unknown", "type": "unknown"}