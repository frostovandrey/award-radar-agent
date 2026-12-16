"""Seller profile selection. Everything seller-specific lives in profiles/<id>/ (profile.md, customers.md, icp.md, segments.md, scoring.md).
Standard library only. Default profile: autogenai. Set with set_profile(id) or env GTM_PROFILE."""
import os, re
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT = "autogenai"
_ID = os.environ.get("GTM_PROFILE") or DEFAULT

def set_profile(pid):
    global _ID
    if not os.path.isdir(os.path.join(HERE, "profiles", pid)): raise SystemExit(f"unknown profile '{pid}': no folder profiles/{pid}/")
    _ID = pid

def profile_id(): return _ID
def profile_dir(pid=None): return os.path.join(HERE, "profiles", pid or _ID)
def path(name): return os.path.join(profile_dir(), name)
def out_dir(pid=None):
    pid = pid or _ID
    return os.path.join(HERE, "output") if pid == DEFAULT else os.path.join(HERE, "output", pid)

def load_profile(pid=None):
    """{key: str} from lines '- key: value | note' in profile.md (prose bullets without a key:value shape are ignored)."""
    out = {}
    for line in open(os.path.join(profile_dir(pid), "profile.md"), encoding="utf-8"):
        m = re.match(r"\s*-\s*([a-z][a-z0-9_]*)\s*:\s*([^|]*?)\s*(?:\||$)", line)
        if m: out[m.group(1)] = m.group(2)
    return out

def size_basis(pid=None): return load_profile(pid).get("size_basis", "writers")
def strategic_bonus(pid=None):
    try: return float(load_profile(pid).get("strategic_bonus", 0))
    except ValueError: return 0.0
