import csv
import os

subset_file = r"c:\Users\Administrator\Desktop\kemai\data\ner_results_subset_88_optimized.csv"
main_file = r"c:\Users\Administrator\Desktop\kemai\data\ner_results_all_merged.csv"

# Read subset (first 86 rows)
subset_rows = []
try:
    with open(subset_file, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        all_subset = list(reader)
        subset_rows = all_subset[:86]
        print(f"Read {len(subset_rows)} rows from subset (target 86).")
except Exception as e:
    print(f"Error reading subset: {e}")
    exit(1)

# Read main file
main_rows = []
fieldnames = []
try:
    with open(main_file, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        main_rows = list(reader)
        print(f"Read {len(main_rows)} rows from main file.")
except Exception as e:
    print(f"Error reading main file: {e}")
    exit(1)

# Update first 86 rows
# Ensure subset rows align with main file fieldnames
# Note: DictReader/Writer handles column mapping, but we must ensure we don't lose data if columns differ.
# We assume columns are compatible as they were generated from the same base.

if len(main_rows) < 86:
    print("Warning: Main file has fewer than 86 rows. Overwriting available rows.")

for i in range(len(subset_rows)):
    if i < len(main_rows):
        # Update row, preserving any extra fields in main if they exist (though subset likely has same schema)
        main_rows[i].update(subset_rows[i])
    else:
        # Append if main is shorter (unlikely given context)
        main_rows.append(subset_rows[i])

# Write back
try:
    with open(main_file, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(main_rows)
    print(f"Successfully updated {main_file}. First {len(subset_rows)} rows replaced.")
except Exception as e:
    print(f"Error writing main file: {e}")
