"""Check signed-in CLI access without building, uploading or sending any media."""
import sys
from easylens import cli


def main():
    try:
        cli.find_binary()
        print("Easy Lens CLI found.")
        cli.check_auth()
    except cli.EasyLensError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Cannot launch the CLI. Check the path and permissions ({exc.strerror}).", file=sys.stderr)
        return 1
    print("Snapchat session verified. Open the Hello Lens template in ComfyUI.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
