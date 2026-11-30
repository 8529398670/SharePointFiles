"""All user settings live in one YAML file, ./config/config.yaml by default.

Layout:
  auth:     client_id, client_secret, tenant, redirect_port, scopes, default_account
  accounts: {name: {username, refresh_token}}
  rclone:   config_path
  remotes:  {name: {account, drive_type, drive_id, name, web_url, source}}
"""
import os
import sys
from pathlib import Path

import yaml

from .errors import SPFError

DEFAULT_PATH = Path("config") / "config.yaml"
REPO_PATH = Path(__file__).resolve().parent.parent / "config" / "config.yaml"


def default_path():
    """./config/config.yaml if it exists, else this project's own, so commands work from any folder."""
    return DEFAULT_PATH if DEFAULT_PATH.exists() else REPO_PATH
RCLONE_HIDDEN_SECRET = "_JUdzh3LnKNqSPcf4Wu5fgMFIQOI8glZu_akYgR8yf6egowNBg-R"

DEFAULTS = {
    "auth": {
        "client_id": "b15665d9-eda6-4092-8539-0eec376afd59",
        "client_secret": "",
        "tenant": "common",
        "redirect_port": 53682,
        "scopes": "Files.Read Files.ReadWrite Files.Read.All Files.ReadWrite.All "
                  "Sites.Read.All offline_access",
        "default_account": "",
    },
    "accounts": {},
    "rclone": {
        "config_path": "~/.config/rclone/rclone.conf",
    },
    "remotes": {},
}

HEADER = """\
# SharePointFiles configuration. sharepointfiles rewrites this file when a login token rotates,
# so comments added here are not kept; see config.example.yaml for field notes.
"""


def parse_data(raw):
    """Merge a loaded config.yaml over DEFAULTS. Returns (data, migrated).

    Single-login configs kept the token in auth.refresh_token; that is moved to account
    "default" (migrated=True), with every remote pinned to it so a later default moves nothing.
    """
    raw = raw or {}
    if not isinstance(raw, dict):
        raise SPFError("The config is not a YAML mapping", "invalid_config")
    data = {}
    for k, v in DEFAULTS.items():
        got = raw.get(k) or {}
        if not isinstance(got, dict):
            raise SPFError(f"'{k}' in the config is not a mapping", "invalid_config")
        data[k] = {**v, **got}
    old_rt = data["auth"].pop("refresh_token", None)
    if old_rt and not data["accounts"]:
        data["accounts"]["default"] = {"username": "", "refresh_token": old_rt}
        data["auth"]["default_account"] = "default"
        for r in data["remotes"].values():
            r.setdefault("account", "default")
        return data, True
    return data, False


class Config:
    def __init__(self, path=None):
        path = path or default_path()
        self.path = Path(path)
        if not self.path.exists():
            raise SPFError(f"No config at {self.path}. Copy config/config.example.yaml there and fill in "
                           f"auth.client_secret (rclone reveal {RCLONE_HIDDEN_SECRET}).", "no_config")
        raw = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
        self.data, migrated = parse_data(raw)
        if migrated:
            self.save()
            print(f"Moved the existing login to account [default] in {self.path}", file=sys.stderr)

    @property
    def auth(self):
        return self.data["auth"]

    @property
    def accounts(self):
        return self.data["accounts"]

    @property
    def remotes(self):
        return self.data["remotes"]

    @property
    def client_secret(self):
        s = str(self.auth.get("client_secret") or "").strip()
        if not s:
            raise SPFError(f"auth.client_secret is empty in {self.path}. "
                           f"Set it to the output of: rclone reveal {RCLONE_HIDDEN_SECRET}",
                           "no_client_secret")
        return s

    def ms_app(self):
        """The Microsoft app this config logs in with, for the functions in auth."""
        from .auth import MSApp
        return MSApp(self.auth["client_id"], self.client_secret, self.auth["tenant"],
                     self.auth["scopes"])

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

    # --- accounts ---

    def account_name(self, name=None):
        """Resolve an account name: the one given, else the default, else the only account."""
        if name:
            return name
        if self.auth.get("default_account"):
            return self.auth["default_account"]
        if len(self.accounts) == 1:
            return next(iter(self.accounts))
        if not self.accounts:
            raise SPFError("No accounts. Run: sharepointfiles login <account-name>", "no_account")
        raise SPFError(f"Several accounts and no default; pass --account NAME or run: "
                       f"sharepointfiles account default <name>  ({', '.join(self.accounts)})",
                       "no_default_account")

    def account(self, name=None):
        name = self.account_name(name)
        a = self.accounts.get(name)
        if not a or not a.get("refresh_token"):
            raise SPFError(f"No login for account [{name}]. Run: sharepointfiles login {name}",
                           "no_account")
        return name, a

    def save_refresh(self, name, rt, username=None):
        a = self.accounts.setdefault(name, {"username": "", "refresh_token": ""})
        a["refresh_token"] = rt
        if username:
            a["username"] = username
        if not self.auth.get("default_account"):
            self.auth["default_account"] = name
        self.save()

    def set_default(self, name):
        if name not in self.accounts:
            raise SPFError(f"No account named [{name}]. Run: sharepointfiles accounts", "no_account")
        self.auth["default_account"] = name
        self.save()
        print(f"Default account is now [{name}]")

    def remotes_of(self, name):
        default = self.auth.get("default_account")
        return [r for r, v in self.remotes.items() if (v.get("account") or default) == name]

    def remove_account(self, name):
        if name not in self.accounts:
            raise SPFError(f"No account named [{name}]", "no_account")
        used = self.remotes_of(name)
        if used:
            raise SPFError(f"Account [{name}] is used by remotes: {', '.join(used)}. Remove those first.",
                           "account_in_use")
        del self.accounts[name]
        if self.auth.get("default_account") == name:
            self.auth["default_account"] = next(iter(self.accounts), "")
        self.save()
        print(f"Removed account [{name}]")

    # --- remotes ---

    def save_remote(self, name, drive, source, account):
        if name == "me":
            raise SPFError('"me" is reserved; pick another remote name', "reserved_name")
        self.remotes[name] = {
            "account": account,
            "drive_type": drive.get("driveType", ""),
            "drive_id": drive["id"],
            "name": drive.get("name", ""),
            "web_url": drive.get("webUrl", ""),
            "source": source,
        }
        self.save()
        print(f"Saved remote [{name}] on account [{account}]: "
              f"{drive.get('driveType', '?')} {drive.get('name', '')}")

    def get_remote(self, name):
        r = self.remotes.get(name)
        if not r:
            raise SPFError(f"No remote named [{name}]. Run: sharepointfiles remotes", "no_remote")
        return r

    def remote_account(self, name):
        return self.get_remote(name).get("account") or self.account_name()

    def remove_remote(self, name):
        if self.remotes.pop(name, None) is None:
            raise SPFError(f"No remote named [{name}]", "no_remote")
        self.save()
        print(f"Removed remote [{name}]")
