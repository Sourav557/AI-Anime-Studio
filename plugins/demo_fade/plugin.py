def register(api):
    api.register_effect("soft_fade", {"duration": 0.4})


def handle(payload):
    return {"duration": float(payload.get("duration", 0.4))}
