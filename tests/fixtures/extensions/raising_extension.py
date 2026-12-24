"""An extension whose `register` raises after registering something."""


def register(registry) -> None:
    registry.add_authenticator(lambda token: None)
    raise RuntimeError("register went wrong")
