"""Exercise the real production Nginx config on isolated synthetic containers."""

import json
import subprocess
import urllib.error
import urllib.request


def request(path, headers=None):
    req = urllib.request.Request("http://127.0.0.1:18089" + path, headers=headers or {})
    try:
        response = urllib.request.urlopen(req, timeout=10)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        return response.status, dict(response.headers)


def peer_requests(network, address, url, expected):
    # A peer outside the allowlist cannot mint independent quotas or assert TLS.
    code = """
import urllib.request, urllib.error, json
results = []
for ip in ('198.51.100.91', '198.51.100.92'):
    req = urllib.request.Request(URL, headers={
        'X-Forwarded-For': ip, 'X-Forwarded-Proto': 'https'})
    try: r = urllib.request.urlopen(req, timeout=10)
    except urllib.error.HTTPError as e: r = e
    with r:
        assert r.headers.get('Strict-Transport-Security') is None
        results.append(r.status)
print(json.dumps(results))
""".replace("URL", repr(url))
    output = subprocess.check_output(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            network,
            "--ip",
            address,
            "vac-t08-local-20261211-backend",
            "/app/.venv/bin/python",
            "-c",
            code,
        ],
        text=True,
    )
    assert json.loads(output) == expected, output


def main():
    for path in ("/v1/probe", "/v1/auth/login"):
        alice = {"X-Forwarded-For": "203.0.113.50", "X-Forwarded-Proto": "https"}
        bob = {"X-Forwarded-For": "203.0.113.51", "X-Forwarded-Proto": "https"}
        status, headers = request(path, alice)
        assert (
            status == 200
            and headers.get("Strict-Transport-Security") == "max-age=86400"
        )
        # A forged prefix cannot change the rightmost identity seen by Nginx.
        spoof = dict(alice, **{"X-Forwarded-For": "192.0.2.99, 203.0.113.50"})
        assert request(path, spoof)[0] == 429
        assert request(path, bob)[0] == 200
    assert "Strict-Transport-Security" not in request("/health")[1]
    assert (
        request("/health", {"X-Forwarded-Proto": "http"})[1].get(
            "Strict-Transport-Security"
        )
        is None
    )
    # Internal frontend HTTP cannot be upgraded by an untrusted ingress peer.
    peer_requests(
        "vac-t08-proxy-test_ingress",
        "172.30.81.20",
        "http://172.30.81.10:8080/v1/probe",
        [200, 429],
    )
    # Direct backend access from an internal peer also ignores forged headers.
    peer_requests(
        "vac-t08-proxy-test_private",
        "172.30.80.20",
        "http://172.30.80.11:8000/probe",
        [200, 429],
    )
    print(
        "PASS: independent clients/auth limits, forged headers, trusted/untrusted "
        "peers, direct access, conditional HSTS"
    )


if __name__ == "__main__":
    main()
