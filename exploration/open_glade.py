import os

# Resolve the path to GLADE+.txt relative to this script's directory
script_dir = os.path.dirname(os.path.abspath(__file__))
file_path = os.path.join(os.path.dirname(script_dir), "data", "raw", "GLADE+.txt")

with open(file_path, "r", encoding="utf-8") as f:
    for i in range(20):
        print(f.readline())