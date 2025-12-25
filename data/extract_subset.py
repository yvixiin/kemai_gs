import pandas as pd
import os

input_file = r"c:\Users\Administrator\Desktop\kemai\data\ner_results_all_merged.csv"
output_file = r"c:\Users\Administrator\Desktop\kemai\data\ner_results_subset_88.csv"

if not os.path.exists(input_file):
    print(f"Error: Input file not found at {input_file}")
    exit(1)

try:
    # Read the first 88 rows
    df = pd.read_csv(input_file, encoding='utf-8-sig', nrows=88)
    
    # Save to new file
    df.to_csv(output_file, index=False, encoding='utf-8-sig')
    print(f"Successfully extracted {len(df)} rows to {output_file}")
    print("Columns:", list(df.columns))
except Exception as e:
    print(f"Error extracting subset: {e}")
