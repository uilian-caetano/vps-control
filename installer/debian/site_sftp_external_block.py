"""Read-only fail-closed blocker for external lease or unresolved control."""
import os
from pathlib import Path
LEASE=Path("/run/vps-control-sftp-external")
CONTROL=Path("/run/vps-control-sftp-external-control")

def busy():
    return os.path.lexists(LEASE) or os.path.lexists(CONTROL)
