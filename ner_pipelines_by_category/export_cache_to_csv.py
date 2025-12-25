import json
import csv
import sys
import os
# Add current directory to sys.path to import from ner_pipeline_food
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from ner_pipeline_food import FIELD_MAP

CACHE_FILE = "ner_cache_rice.json"
OUTPUT_FILE = "ner_results_rice_preview.csv"
LIMIT = 10000 # Set a high limit to export all

def export_csv():
    if not os.path.exists(CACHE_FILE):
        print(f"Cache file {CACHE_FILE} not found.")
        return

    try:
        with open(CACHE_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except json.JSONDecodeError:
        print("Error decoding JSON.")
        return

    if not data:
        print("Cache is empty.")
        return

    print(f"Found {len(data)} items in cache. Exporting first {LIMIT} items...")

    # Prepare header
    header = ["barcode", "product_name"] + list(FIELD_MAP.values())

    with open(OUTPUT_FILE, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=header)
        writer.writeheader()

        count = 0
        for key, result in data.items():
            if count >= LIMIT:
                break
            
            # The cache key is typically "{barcode}_{product_name}"
            # But the result dict inside might have "id" as barcode or we need to parse the key if barcode is missing in result
            # Based on ner_pipeline_food.py template:
            # "id": "{barcode}" is in the JSON output from LLM.
            # Let's check the structure.
            
            # The result object from LLM usually contains the extracted fields.
            # We need to reconstruct barcode and product_name if they are not in the result dict directly.
            # ner_utils.py saves the result directly.
            # ner_pipeline_food.py prompt returns: "id": "{barcode}", and other fields.
            
            row = {
                "barcode": result.get("id", ""),
                "product_name": ""
            }
            
            # Attempt to parse key for product_name if not in result (usually key = barcode_productname)
            # But result might not have product_name.
            # Let's look at how ner_utils.py does it.
            # It writes: "product_name": item.get('product_name', item.get('name'))
            # But that's when iterating over input items. The cache ONLY stores the LLM result (JSON).
            # So we might lose product_name in the cache if it's not in the LLM output.
            # However, the prompt template uses {product_name} but the JSON output schema in prompt 
            # DOES NOT explicitly ask for product_name to be returned in the JSON, only "id" (barcode).
            # Wait, the prompt says:
            # Return single JSON object: { "id": "{barcode}", "企业": "", ... }
            
            # So `product_name` is NOT in the cache value. It is part of the cache KEY.
            # key = f"{b}_{n}"
            
            parts = key.split('_', 1)
            if len(parts) == 2:
                barcode_from_key, name_from_key = parts
                row["barcode"] = barcode_from_key
                row["product_name"] = name_from_key
            else:
                row["product_name"] = key

            # Map fields
            for ch_key, en_key in FIELD_MAP.items():
                row[en_key] = result.get(ch_key, "")

            writer.writerow(row)
            count += 1

    print(f"Exported {count} items to {OUTPUT_FILE}")

if __name__ == "__main__":
    export_csv()
