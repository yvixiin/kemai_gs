
import csv
import sys
import os

INPUT_FILE = r"c:\Users\Administrator\Desktop\kemai\ner_pipelines_by_category\ner_results_牙膏.csv"

if not os.path.exists(INPUT_FILE):
    print(f"File not found: {INPUT_FILE}")
    sys.exit(1)

try:
    with open(INPUT_FILE, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        items = list(reader)
        print(f"Successfully read {len(items)} items.")
        if items:
            print(f"First item keys: {list(items[0].keys())}")
            print(f"First item: {items[0]}")
except Exception as e:
    print(f"Error reading file: {e}")
