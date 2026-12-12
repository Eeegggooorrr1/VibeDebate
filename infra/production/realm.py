import json
from pathlib import Path

realm = json.loads(Path("/local-realm.json").read_text(encoding="utf-8"))
realm["sslRequired"] = "external"
web = next(client for client in realm["clients"] if client["clientId"] == "vibedebate-web")
web["redirectUris"] = [
    "${PUBLIC_ORIGIN}/auth/callback",
    "${PUBLIC_ORIGIN}/silent-check-sso.html",
    "${PUBLIC_ORIGIN}/payments/return/*",
]
web["webOrigins"] = ["${PUBLIC_ORIGIN}"]
web["attributes"]["post.logout.redirect.uris"] = "${PUBLIC_ORIGIN}##${PUBLIC_ORIGIN}/"
Path("/vibedebate-realm.json").write_text(json.dumps(realm), encoding="utf-8")
