"""Check anonymous access after a private deployment is provisioned."""

import argparse
from urllib.parse import urlsplit

import httpx


def origin(value: str, suffix: str) -> str:
    url = urlsplit(value)
    if (
        url.scheme != "https"
        or not url.hostname
        or not url.hostname.endswith(suffix)
        or url.username
        or url.password
        or url.port
        or url.path not in {"", "/"}
        or url.query
        or url.fragment
    ):
        raise ValueError(f"Use the HTTPS provider origin ending in {suffix}")
    return f"https://{url.hostname}"


def protected(response: httpx.Response) -> bool:
    if response.status_code in {401, 403}:
        return True
    login_host = urlsplit(response.headers.get("location", "")).hostname
    return (
        response.status_code in {302, 303, 307, 308}
        and login_host is not None
        and (login_host == "vercel.com" or login_host.endswith(".vercel.com"))
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--vercel-url",
        action="append",
        required=True,
        help="Repeat for each alias and generated URL",
    )
    parser.add_argument("--render-url", required=True)
    args = parser.parse_args()
    try:
        frontends = [origin(value, ".vercel.app") for value in args.vercel_url]
        render = origin(args.render_url, ".onrender.com")
    except ValueError as error:
        parser.error(str(error))
    passed = True
    with httpx.Client(timeout=110, follow_redirects=False, trust_env=False) as client:
        for frontend in frontends:
            for path in ("/", "/api/v1/sim/scenarios", "/api/v1/sim/comparisons"):
                response = client.get(frontend + path)
                denied = protected(response)
                passed &= denied
                print(
                    f"{'PASS' if denied else 'FAIL'} {frontend}{path} returned {response.status_code}"
                )
        response = client.get(render + "/healthz")
        healthy = (
            response.status_code == 200
            and response.headers.get("content-type", "").startswith("application/json")
            and response.json() == {"status": "ok"}
        )
        passed &= healthy
        print(
            f"{'PASS' if healthy else 'FAIL'} Render health returned {response.status_code}"
        )
        for path in (
            "/api/v1/sim/scenarios",
            "/api/v1/sim/versions",
            "/api/v1/sim/comparisons",
        ):
            response = client.get(render + path)
            denied = response.status_code == 403
            passed &= denied
            print(
                f"{'PASS' if denied else 'FAIL'} Render {path} returned {response.status_code}"
            )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
