import shutil
import sys

REQUIRED_TOOLS = ["git", "uv"]


def check_tools() -> None:
    missing = [tool for tool in REQUIRED_TOOLS if shutil.which(tool) is None]

    if missing:
        sys.exit(f"ERROR: Missing required tools: {', '.join(missing)}")


if __name__ == "__main__":
    check_tools()
