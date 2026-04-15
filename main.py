import sys
import os

# Root project di path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def main():
    interface = sys.argv[1] if len(sys.argv) > 1 else "cmd"

    if interface == "cmd":
        from interfaces.cmd import run
        run()
    else:
        print(f"Interface '{interface}' belum tersedia.")
        print("Interface tersedia: cmd")
        sys.exit(1)

if __name__ == "__main__":
    main()
