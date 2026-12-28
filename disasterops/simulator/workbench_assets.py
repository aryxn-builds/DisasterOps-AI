from base64 import b64encode
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path

WORKBENCH = Path(__file__).resolve().parents[2] / "frontend" / "out"


class _InlineScripts(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.current: list[str] | None = None
        self.hashes: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script" and "src" not in dict(attrs):
            self.current = []

    def handle_data(self, data: str) -> None:
        if self.current is not None:
            self.current.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self.current is not None:
            payload = "".join(self.current).encode("utf-8")
            digest = b64encode(sha256(payload).digest()).decode("ascii")
            self.hashes.append(f"'sha256-{digest}'")
            self.current = None


def workbench_policy(index: Path) -> str:
    parser = _InlineScripts()
    parser.feed(index.read_text(encoding="utf-8"))
    hashes = " ".join(parser.hashes)
    return (
        f"default-src 'none'; script-src 'self' {hashes}; style-src 'self' 'unsafe-inline'; "
        "connect-src 'self'; img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    )
