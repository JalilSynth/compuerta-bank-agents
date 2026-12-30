"""Downloads the GGUF of a model from Docker Hub's `ai/` namespace and checks its digest.

Usage: python scripts/fetch_model.py ai/gemma4 e4b models/gemma4-e4b.gguf
"""

import hashlib
import json
import sys
import urllib.request as web
from pathlib import Path

REGISTRY = "https://registry-1.docker.io/v2"
MANIFEST = "application/vnd.oci.image.manifest.v1+json"


class DropAuthOnRedirect(web.HTTPRedirectHandler):
    def redirect_request(self, *args):
        request = super().redirect_request(*args)
        request.headers.pop("Authorization", None)
        return request


def main(repo: str, tag: str, out: str) -> None:
    scope = f"service=registry.docker.io&scope=repository:{repo}:pull"
    token = json.load(web.urlopen(f"https://auth.docker.io/token?{scope}"))["token"]
    opener = web.build_opener(DropAuthOnRedirect())

    def get(path: str):
        headers = {"Authorization": f"Bearer {token}", "Accept": MANIFEST}
        return opener.open(web.Request(f"{REGISTRY}/{repo}/{path}", headers=headers))

    layer = next(
        item for item in json.load(get(f"manifests/{tag}"))["layers"]
        if item["annotations"]["org.cncf.model.filepath"].endswith(".gguf")
        and "mmproj" not in item["annotations"]["org.cncf.model.filepath"]
    )
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with get(f"blobs/{layer['digest']}") as source, open(out, "wb") as target:
        while chunk := source.read(1 << 20):
            digest.update(chunk)
            target.write(chunk)
    if f"sha256:{digest.hexdigest()}" != layer["digest"]:
        raise SystemExit("digest mismatch")
    print(out, layer["annotations"]["org.cncf.model.filepath"], layer["digest"])


if __name__ == "__main__":
    main(*sys.argv[1:])
