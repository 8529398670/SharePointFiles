"""All user settings live in one YAML file, ./config/config.yaml by default.

Layout:
  auth:     client_id, client_secret, tenant, redirect_port, scopes, refresh_token
  rclone:   config_path
  remotes:  {name: {drive_type, drive_id, name, web_url, source}}
"""
import os
import sys
from pathlib import Path

import yaml

DEFAULT_PATH = Path("config") / "config.yaml"
RCLONE_HIDDEN_SECRET = "_JUdzh3LnKNqSPcf4Wu5fgMFIQOI8glZu_akYgR8yf6egowNBg-R"

DEFAULTS = {
    "auth": {
        "client_id": "b15665d9-eda6-4092-8539-0eec376afd59",
        "client_secret": "",
        "tenant": "common",
        "redirect_port": 53682,
        "scopes": "Files.Read Files.ReadWrite Files.Read.All Files.ReadWrite.All "
                  "Sites.Read.All offline_access",
        "refresh_token": "",
    },
    "rclone": {
        "config_path": "~/.config/rclone/rclone.conf",
    },
    "remotes": {},
}

HEADER = """\
# SharePointFiles configuration. sharepointfiles rewrites this file when the login token rotates,
# so comments added here are not kept; see config.example.yaml for field notes.
"""


class Config:
    def __init__(self, path=DEFAULT_PATH):
        self.path = Path(path)
        if not self.path.exists():
            sys.exit(f"No config at {self.path}. Copy config/config.example.yaml there and fill in "
                     f"auth.client_secret (rclone reveal {RCLONE_HIDDEN_SECRET}).")
        data = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
        self.data = {k: {**v, **(data.get(k) or {})} for k, v in DEFAULTS.items()}

    @property
    def auth(self):
        return self.data["auth"]

    @property
    def remotes(self):
        return self.data["remotes"]

    @property
    def client_secret(self):
        s = str(self.auth.get("client_secret") or "").strip()
        if not s:
            sys.exit(f"auth.client_secret is empty in {self.path}. "
                     f"Set it to the output of: rclone reveal {RCLONE_HIDDEN_SECRET}")
        return s

    @property
    def rclone_conf(self):
        p = Path(self.data["rclone"]["config_path"]).expanduser()
        if not p.exists() and os.name == "nt" and os.environ.get("APPDATA"):
            p = Path(os.environ["APPDATA"]) / "rclone" / "rclone.conf"
        return p

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(HEADER)
            yaml.safe_dump(self.data, f, sort_keys=False, allow_unicode=True)
        os.chmod(tmp, 0o600)  # in case tmp already existed with looser permissions
        os.replace(tmp, self.path)

    def save_refresh(self, rt):
        self.auth["refresh_token"] = rt
        self.save()

    def save_remote(self, name, drive, source):
        if name == "me":
            sys.exit('"me" is reserved; pick another remote name')
        self.remotes[name] = {
            "drive_type": drive.get("driveType", ""),
            "drive_id": drive["id"],
            "name": drive.get("name", ""),
            "web_url": drive.get("webUrl", ""),
            "source": source,
        }
        self.save()
        print(f"Saved remote [{name}]: {drive.get('driveType', '?')} {drive.get('name', '')}")

    def get_remote(self, name):
        r = self.remotes.get(name)
        if not r:
            sys.exit(f"No remote named [{name}]. Run: sharepointfiles remotes")
        return r

    def remove_remote(self, name):
        if self.remotes.pop(name, None) is None:
            sys.exit(f"No remote named [{name}]")
        self.save()
        print(f"Removed remote [{name}]")
