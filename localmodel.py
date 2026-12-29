"""Talk to Ollama on this computer, and only on this computer."""
import json
import urllib.error
import urllib.request

SERVER = "http://127.0.0.1:11434"
HELP = "Install Ollama from https://ollama.com, start it, and pull a model (needs internet once)."


class ModelError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


# No proxy and no redirects: private text must go to 127.0.0.1 and nowhere else.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)


def _call(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(SERVER + path, data=data, headers={"Content-Type": "application/json"})
    try:
        with _opener.open(request, timeout=600) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read(300).decode("utf-8", "replace")
        raise ModelError(f"Ollama answered with error {error.code}: {detail}") from None
    except (OSError, ValueError) as error:
        raise ModelError(f"Could not reach Ollama ({error}). {HELP}") from None


def is_local(model):
    """Ollama can also list cloud models, which would send text off this computer."""
    name = model.get("name", "")
    return bool(name) and not model.get("remote_model") and not model.get("remote_host") \
        and not name.endswith((":cloud", "-cloud"))


def require(name, call=_call):
    """Return the installed local model called `name`, or explain why it cannot be used."""
    local = [m["name"] for m in call("/api/tags").get("models", []) if is_local(m)]
    for found in local:
        if found in (name, f"{name}:latest"):
            return found
    raise ModelError(f"No local model called '{name}'. Installed local models: {', '.join(local) or 'none'}. "
                     f"To add it: ollama pull {name}")


def embed(model, texts, call=_call):
    vectors = []
    for start in range(0, len(texts), 16):
        batch = texts[start:start + 16]
        # truncate=False: an error is better than silently ignoring the end of a passage.
        reply = call("/api/embed", {"model": model, "input": batch, "truncate": False})
        found = reply.get("embeddings")
        if not (isinstance(found, list) and len(found) == len(batch) and all(
                isinstance(v, list) and v and all(isinstance(x, (int, float)) for x in v) for v in found)):
            raise ModelError("The model did not return embeddings. Is it an embedding model?")
        vectors.extend(found)
    return vectors


def generate_json(model, prompt, schema, call=_call):
    reply = call("/api/generate", {"model": model, "prompt": prompt, "stream": False,
                                   "format": schema, "options": {"temperature": 0}})
    try:
        value = json.loads(reply.get("response", ""))
    except (TypeError, ValueError):
        raise ModelError("The model did not return valid JSON.") from None
    if not isinstance(value, dict):
        raise ModelError("The model did not return a JSON object.")
    return value
