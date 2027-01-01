"""Check anonymous access after a private deployment is provisioned."""

import argparse
from urllib.parse import urlsplit

import httpx


def origin(value: str) -> str:
    url = urlsplit(value)
    if (
        url.scheme != "https"
        or not url.hostname
        or not url.hostname.endswith(".vercel.app")
        or url.username
        or url.password
        or url.port
        or url.path not in {"", "/"}
        or url.query
        or url.fragment
    ):
        raise ValueError("Use an HTTPS vercel.app origin")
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
    args = parser.parse_args()
    try:
        origins = [origin(value) for value in args.vercel_url]
    except ValueError as error:
        parser.error(str(error))
    passed = True
    endpoints = [
        host + path
        for host in origins
        for path in ("/", "/healthz", "/api/v1/sim/scenarios", "/api/v1/sim/comparisons")
    ]
    with httpx.Client(timeout=65, follow_redirects=False, trust_env=False) as client:
        for endpoint in endpoints:
            try:
                response = client.get(endpoint)
            except httpx.RequestError:
                print(f"FAIL {endpoint} could not be reached")
                passed = False
                continue
            denied = protected(response)
            passed &= denied
            print(
                f"{'PASS' if denied else 'FAIL'} {endpoint} returned {response.status_code}"
            )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
