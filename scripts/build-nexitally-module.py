"""Build a device-only Host module from a local official Shadowrocket config."""

import argparse
import configparser
import os
from pathlib import Path
import re
from urllib.parse import urlsplit


def render(text):
    config = configparser.ConfigParser(interpolation=None, delimiters=("=",))
    # Rule lines are not INI assignments and must never enter the module.
    section = ""
    selected = []
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
        if section in ("General", "Host"):
            selected.append(line)
    config.read_string("\n".join(selected))
    resolvers = [value.strip() for value in config["General"]["dns-server"].split(",")]
    for value in resolvers:
        url = urlsplit(value)
        if (url.scheme != "https" or not url.hostname or url.username or url.password
                or url.query or url.fragment or not url.path.strip("/")
                or re.search(r"\s", value)):
            raise ValueError("Unexpected DoH endpoint")
    if len(set(resolvers)) != 3 or len(resolvers) != 3:
        raise ValueError("Expected three official DoH endpoints")

    aliases = dict(config["Host"])
    aliases.pop("localhost", None)
    # Refuse wildcard or shared DNS overrides; accept the verified alias format only.
    name = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\.([a-z0-9-]+\.[a-z]+)")
    if len(aliases) != 4 or len(set(aliases) | set(aliases.values())) != 8:
        raise ValueError("Unexpected alias count or overlapping hostnames")
    for src, dst in aliases.items():
        a, b = name.fullmatch(src), name.fullmatch(dst)
        if not a or not b or a[1] != b[1]:
            raise ValueError("Unexpected alias format")
    return "\n".join([
        "#!name=Nexitally scoped DNS",
        "#!desc=Private device module. Exact hostnames only; no global DNS overrides.",
        "", "[Host]", *(f"{src} = {dst}" for src, dst in aliases.items()),
        *(f"{dst} = server:{','.join(resolvers)}" for dst in aliases.values()), "",
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("official_config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if Path(__file__).resolve().parents[1] in output.parents:
        parser.error("Choose an output outside the public repository")
    try:
        module = render(args.official_config.read_text(encoding="utf-8-sig"))
    except (KeyError, ValueError, configparser.Error, OSError):
        parser.exit(1, "Not a matching official config; no module generated.\n")
    with os.fdopen(os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(module)


if __name__ == "__main__":
    main()
