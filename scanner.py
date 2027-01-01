
import json
import urllib.request
from datetime import datetime, timezone

BASE_URL = "https://stockchartbd.com/api/v1.php"

def fetch_data(endpoint, **params):
    query = "&".join(
        f"{key}={value}" for key, value in params.items()
    )
    url = f"{BASE_URL}?endpoint={endpoint}&{query}"

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "DSE-Swing-Scanner/1.0"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))

def main():
    print("DSE Swing Scanner - API Test")
    print("Test time:", datetime.now(timezone.utc).isoformat())

    try:
        companies = fetch_data("companies")
        print("\nCOMPANIES API")
        print("Status:", companies.get("ok"))
        print("Count:", companies.get("count"))
        print("Top-level fields:", list(companies.keys()))

        history = fetch_data("history", symbol="GP", limit=100)
        print("\nGP HISTORY API")
        print("Status:", history.get("ok"))
        print("Count:", history.get("count"))
        print("Top-level fields:", list(history.keys()))

        if companies.get("ok") and history.get("ok"):
            print("\nRESULT: API CONNECTION TEST PASSED")
        else:
            print("\nRESULT: API RESPONSE NEEDS CHECKING")

    except Exception as error:
        print("\nAPI TEST FAILED:", str(error))

if __name__ == "__main__":
    main()
