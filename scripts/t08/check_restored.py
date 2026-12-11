import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

url = os.environ["T08_CHECK_URL"]
request = Request(
    url, headers={"Authorization": "Bearer " + os.environ["T08_CHECK_TOKEN"]}
)
try:
    with urlopen(request, timeout=5) as r:
        print(json.dumps({"status": r.status, "body": json.load(r)}))
except HTTPError as e:
    print(json.dumps({"status": e.code, "body": json.load(e)}))
