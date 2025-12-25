import pandas as pd
import os

file_path = r"c:\Users\Administrator\Desktop\kemai\ner_pipelines_by_category\ner_results_yogurt.csv"

try:
    # Try reading with utf-8 first
    df = pd.read_csv(file_path, encoding='utf-8')
except UnicodeDecodeError:
    try:
        # If utf-8 fails, try gbk
        df = pd.read_csv(file_path, encoding='gbk')
    except Exception as e:
        print(f"Failed to read file: {e}")
        exit(1)

# Save as utf-8-sig
df.to_csv(file_path, index=False, encoding='utf-8-sig')
print(f"Successfully converted {file_path} to utf-8-sig")
