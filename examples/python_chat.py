import os
from uag_client import Gateway

with Gateway(os.environ["UAG_BASE_URL"], os.environ["UAG_API_KEY"]) as gateway:
    model = gateway.models()["data"][0]["id"]
    for chunk in gateway.stream(model, [{"role": "user", "content": "Hello gateway"}]):
        print(chunk["choices"][0]["delta"].get("content", ""), end="", flush=True)
    print()
