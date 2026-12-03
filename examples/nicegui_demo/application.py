"""Fixed local stock example. Each page starts with fresh synthetic data."""

from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from platform import python_version

ui = import_module("nicegui").ui


@ui.page("/")
def stock_page() -> None:
    label = ui.label("Available items: pending").props('data-testid="availability"')
    ui.button(
        "Check availability", on_click=lambda: label.set_text("Available items: 7")
    )


if __name__ == "__main__":
    if python_version() != "3.12.4":
        raise RuntimeError("The demo fixture requires Python 3.12.4")
    for requirement in (
        Path(__file__).with_name("requirements.txt").read_text().splitlines()
    ):
        if requirement and not requirement.startswith("#"):
            name, expected = requirement.split("==")
            if version(name) != expected:
                raise RuntimeError(f"Fixture dependency differs from the lock: {name}")
    application = import_module("fastapi").FastAPI()
    ui.run_with(application)
    import_module("uvicorn").run(application, host="127.0.0.1", port=0, workers=1)
